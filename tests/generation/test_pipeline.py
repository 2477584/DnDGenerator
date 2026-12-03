import asyncio
import dataclasses
from collections.abc import Callable

from dnd_creator.domain import (
    Adventure,
    AdventureSpec,
    BestiaryEntry,
    Canon,
    CharacterScope,
    CriticReview,
    Description,
    DocumentMark,
    Err,
    ExceptionSource,
    Finding,
    FindingAxis,
    Generator,
    LevelId,
    Location,
    MarkTarget,
    NodeInput,
    NodeMode,
    OrderType,
    PartOrder,
    Ok,
    Part,
    PartId,
    Region,
    TruthException,
    TruthItem,
    Wish,
    base_adventure,
    validate,
)
from dnd_creator.generation import (
    AcceptAll,
    Candidate,
    Checked,
    ExecutionPolicy,
    ModelError,
    PartRequest,
    StubImageModel,
    StubPartModel,
)
from dnd_creator.domain.generator import REFUSALS
from dnd_creator.generation.pipeline import PipelineGenerator

POLICY = ExecutionPolicy(critic_enabled=False, max_repeats=0, master_attempts=2)
CHARACTER = PartId("character-1")
LOCATION = PartId("location-1")
SUB_LOCATION = PartId("sub_location-1")


def generation_spec(**changes: object) -> AdventureSpec:
    order = (PartOrder(OrderType.LOCATION, 2), PartOrder(OrderType.SUB_LOCATION, 1), PartOrder(OrderType.QUEST, 1))
    return dataclasses.replace(AdventureSpec(language="ru", order=order, image_requests=(CHARACTER,)), **changes)



class RecordingGate:
    def __init__(self, findings_for: PartId | None = None) -> None:
        self.calls: list[tuple[PartId, tuple[str, ...]]] = []
        self.findings_for = findings_for

    async def check(self, candidate: Candidate, request: PartRequest, model: object) -> Ok[Checked]:
        self.calls.append((candidate.part.id, tuple(level for level, _ in request.nearest_truth)))
        findings = ()
        if candidate.part.id == self.findings_for:
            findings = (Finding("f-1", MarkTarget(candidate.part.id, None), FindingAxis.QUALITY, "flat", "Flat"),)
        return Ok(Checked(candidate=candidate, findings=findings))


class RecordingImages:
    def __init__(self) -> None:
        self.drawn: list[PartId] = []

    async def draw(self, part: object) -> Ok[str]:
        self.drawn.append(part.id)  # type: ignore[attr-defined]
        return Ok(f"img://{part.id}#{len(self.drawn)}")  # type: ignore[attr-defined]


class FailingModel:
    def __init__(self, fail_on: PartId) -> None:
        self.fail_on = fail_on

    async def produce(self, request: PartRequest):  # type: ignore[no-untyped-def]
        if request.slot.part_id == self.fail_on:
            return Err(ModelError("boom", "model down"))
        return await StubPartModel().produce(request)


class TruthProbeModel:
    """Records, per produced part, which part ids already exist in the truth it was given."""

    def __init__(self) -> None:
        self.seen: dict[PartId, tuple[str, ...]] = {}
        self.values: dict[PartId, set[str]] = {}

    async def produce(self, request: PartRequest):  # type: ignore[no-untyped-def]
        self.seen[request.slot.part_id] = tuple(level for level, _ in request.nearest_truth)
        self.values[request.slot.part_id] = {item.value for _, truth in request.nearest_truth for item in truth}
        return await StubPartModel().produce(request)


class Unchanged:
    async def produce(self, request: PartRequest):  # type: ignore[no-untyped-def]
        assert request.existing is not None
        return Ok(request.existing)


class RetryingGate:
    async def check(self, candidate: Candidate, request: PartRequest, model):  # type: ignore[no-untyped-def]
        match await model.produce(request):
            case Ok(retried):
                return Ok(Checked(candidate=retried, findings=()))
            case Err() as err:
                return err


class NestingGate(AcceptAll):
    async def check(self, candidate: Candidate, request: PartRequest, model: object) -> Ok[Checked]:
        part = candidate.part
        if part.id == SUB_LOCATION:
            part = dataclasses.replace(part, parent_location=PartId("sub_location-2"))
        return Ok(Checked(candidate=dataclasses.replace(candidate, part=part), findings=()))


def _generate(gen: PipelineGenerator, spec: AdventureSpec | None = None) -> Adventure:
    result = asyncio.run(gen.generate(spec or generation_spec()))
    assert isinstance(result, Ok), result
    return result.value


def _pipeline(gate: object = AcceptAll(), images: object = None, model: object = None) -> PipelineGenerator:
    return PipelineGenerator(
        model or StubPartModel(), images or StubImageModel(), gate, POLICY, id_factory=lambda: "adv-test"  # type: ignore[arg-type]
    )


def test_pipeline_is_a_generator() -> None:
    generator: Generator = _pipeline()
    assert generator is not None


def test_generates_valid_adventure_from_generation_spec() -> None:
    adventure = _generate(_pipeline())
    assert validate(adventure) == ()
    assert adventure.id == "adv-test"
    assert adventure.master_attempts_left == POLICY.master_attempts
    assert adventure.marks == () and adventure.reviews == ()
    assert all(image.image_ref is not None for image in adventure.images)


def test_every_location_and_requested_part_gets_an_image() -> None:
    images = RecordingImages()
    adventure = _generate(_pipeline(images=images))
    locations = {p.id for p in adventure.parts if isinstance(p, Location)}
    assert SUB_LOCATION in locations
    assert set(images.drawn) == locations | {CHARACTER}
    off = _generate(_pipeline(), generation_spec(location_images=False))
    assert [i.part for i in off.images] == [CHARACTER]


def test_gate_sees_each_candidate_before_its_truth_and_parents_before_children() -> None:
    gate = RecordingGate()
    model = TruthProbeModel()
    _generate(_pipeline(gate=gate, model=model))
    checked = [pid for pid, _ in gate.calls]
    assert checked == list(model.seen)
    for pid, parents in model.seen.items():
        assert all(checked.index(parent) < checked.index(pid) for parent in parents), pid
    assert model.seen[SUB_LOCATION] == (LOCATION,)
    assert {"Fact of world_map-1", "Fact of region-1", "Fact of location-1"} <= model.values[SUB_LOCATION]
    assert model.seen[PartId("quest-1")] == (LOCATION, PartId("location-2"))


def test_findings_become_review_without_marks() -> None:
    adventure = _generate(_pipeline(gate=RecordingGate(findings_for=LOCATION)))
    assert [(r.part, [f.id for f in r.findings]) for r in adventure.reviews] == [(LOCATION, ["f-1"])]
    assert adventure.marks == ()


def test_model_error_is_err_naming_the_part() -> None:
    images = RecordingImages()
    result = asyncio.run(_pipeline(model=FailingModel(SUB_LOCATION), images=images).generate(generation_spec()))
    assert isinstance(result, Err)
    assert (result.error.code, result.error.part) == ("model", SUB_LOCATION)
    assert images.drawn == []


def test_invalid_adventure_draws_no_images() -> None:
    class Unplaced:
        async def produce(self, request: PartRequest):  # type: ignore[no-untyped-def]
            result = await StubPartModel().produce(request)
            if isinstance(result, Ok) and request.slot.part_id == CHARACTER:
                part = dataclasses.replace(result.value.part, location=PartId("nowhere"))
                return Ok(dataclasses.replace(result.value, part=part))
            return result

    images = RecordingImages()
    result = asyncio.run(_pipeline(model=Unplaced(), images=images).generate(generation_spec()))
    assert isinstance(result, Err) and result.error.code == "invalid_adventure"
    assert images.drawn == []


def test_unplanned_image_request_is_err() -> None:
    result = asyncio.run(_pipeline().generate(generation_spec(image_requests=(PartId("char-archmage"),))))
    assert isinstance(result, Err) and result.error.code == "plan"


def _regenerate(gen: PipelineGenerator, adventure: Adventure, target: PartId, wish: Wish) -> Adventure:
    result = asyncio.run(gen.regenerate(adventure, (target,), (wish,)))
    assert isinstance(result, Ok), result
    return result.value


def test_regenerate_replaces_target_and_rechecks_dependents_only() -> None:
    images = RecordingImages()
    gate = RecordingGate()
    gen = _pipeline(gate=gate, images=images)
    adventure = _generate(gen)
    gate.calls.clear()
    images.drawn.clear()
    corrected = _regenerate(gen, adventure, LOCATION, Wish("w-9", LOCATION, "More fog"))
    assert validate(corrected) == ()
    assert corrected.master_attempts_left == adventure.master_attempts_left - 1
    before = {p.id: p for p in adventure.parts}
    after = {p.id: p for p in corrected.parts}
    changed = {pid for pid in after if after[pid] != before[pid]}
    assert changed == {LOCATION}
    assert "[regenerated: w-9]" in after[LOCATION].description.lyrical_players.text  # type: ignore[union-attr]
    rechecked = [pid for pid, _ in gate.calls]
    assert rechecked[0] == LOCATION
    assert set(rechecked[1:]) == {SUB_LOCATION, PartId("quest-1"), CHARACTER, PartId("item-1"), PartId("event-1"),
                                  PartId("combat-1"), PartId("bestiary-1")}
    assert len(rechecked) == len(set(rechecked))
    assert PartId("location-2") not in rechecked and PartId("region-1") not in rechecked
    assert images.drawn == [LOCATION]
    unchanged = {i.part: i.image_ref for i in corrected.images if i.part != LOCATION}
    assert unchanged == {i.part: i.image_ref for i in adventure.images if i.part != LOCATION}


def test_regenerate_redraws_dependent_image_when_part_changed() -> None:
    class Rewriting(RecordingGate):
        async def check(self, candidate: Candidate, request: PartRequest, model: object) -> Ok[Checked]:
            await super().check(candidate, request, model)
            if candidate.part.id == SUB_LOCATION and self.armed:
                candidate = dataclasses.replace(candidate, part=dataclasses.replace(candidate.part, name="Renamed"))
            return Ok(Checked(candidate=candidate, findings=()))

    images = RecordingImages()
    gate = Rewriting()
    gate.armed = False
    gen = _pipeline(gate=gate, images=images)
    adventure = _generate(gen)
    gate.armed = True
    images.drawn.clear()
    corrected = _regenerate(gen, adventure, LOCATION, Wish("w-9", LOCATION, "More fog"))
    assert sorted(images.drawn) == sorted([LOCATION, SUB_LOCATION])
    assert validate(corrected) == ()


def test_regenerate_needs_one_target_and_attempts() -> None:
    gen = _pipeline()
    adventure = _generate(gen)
    wish = Wish("w-1", None, "x")
    two = asyncio.run(gen.regenerate(adventure, (LOCATION, CHARACTER), (wish,)))
    assert isinstance(two, Err) and two.error.code == "targets"
    spent = dataclasses.replace(adventure, master_attempts_left=0)
    none_left = asyncio.run(gen.regenerate(spent, (LOCATION,), (wish,)))
    assert isinstance(none_left, Err) and none_left.error.code == "no_attempts_left"
    unknown = asyncio.run(gen.regenerate(adventure, (PartId("ghost"),), (wish,)))
    assert isinstance(unknown, Err) and unknown.error.code == "unknown_target"


def test_regenerate_model_error_is_err() -> None:
    adventure = _generate(_pipeline())
    result = asyncio.run(_pipeline(model=FailingModel(LOCATION)).regenerate(adventure, (LOCATION,), ()))
    assert isinstance(result, Err) and result.error.part == LOCATION



def test_regenerate_follows_committed_placement() -> None:
    class Relocating:
        async def produce(self, request: PartRequest):  # type: ignore[no-untyped-def]
            result = await StubPartModel().produce(request)
            if isinstance(result, Ok) and request.slot.part_id == CHARACTER:
                part = dataclasses.replace(result.value.part, location=PartId("location-2"))
                return Ok(dataclasses.replace(result.value, part=part))
            return result

    gate = RecordingGate()
    gen = _pipeline(gate=gate, model=Relocating())
    adventure = _generate(gen)
    gate.calls.clear()
    corrected = _regenerate(gen, adventure, PartId("location-2"), Wish("w-2", None, "Rain"))
    rechecked = [pid for pid, _ in gate.calls]
    assert CHARACTER in rechecked
    assert dict(gate.calls)[CHARACTER] == ("location-2",)
    assert validate(corrected) == ()
    gate.calls.clear()
    other = _regenerate(gen, adventure, LOCATION, Wish("w-3", None, "Sun"))
    assert CHARACTER not in [pid for pid, _ in gate.calls]
    assert other.master_attempts_left == adventure.master_attempts_left - 1


def test_default_id_factory_gives_distinct_ids() -> None:
    gen = PipelineGenerator(StubPartModel(), StubImageModel(), AcceptAll(), POLICY)
    assert _generate(gen).id != _generate(gen).id


def test_regenerate_resolves_truth_through_moved_dependents_and_character_holders() -> None:
    class Moving(RecordingGate):
        armed = False

        async def check(self, candidate: Candidate, request: PartRequest, model: object) -> Ok[Checked]:
            await super().check(candidate, request, model)
            part = candidate.part
            if self.armed and part.id == PartId("combat-1"):
                part = dataclasses.replace(part, location=PartId("location-2"))
            if part.id == PartId("item-1"):
                part = dataclasses.replace(part, holder=CHARACTER)
            return Ok(Checked(candidate=dataclasses.replace(candidate, part=part), findings=()))

    gate = Moving()
    gen = _pipeline(gate=gate)
    adventure = _generate(gen)
    held = _regenerate(gen, adventure, PartId("item-1"), Wish("w-4", None, "Shine"))
    assert dict(gate.calls)[PartId("item-1")] == (LOCATION,)
    gate.armed = True
    gate.calls.clear()
    moved = _regenerate(gen, held, LOCATION, Wish("w-5", None, "Fog"))
    assert dict(gate.calls)[PartId("bestiary-1")] == ("location-2",)
    assert validate(moved) == ()


class MovingGate(RecordingGate):
    def __init__(self, moves: dict[PartId, dict[str, object]]) -> None:
        super().__init__()
        self.moves = moves

    async def check(self, candidate: Candidate, request: PartRequest, model: object) -> Ok[Checked]:
        await super().check(candidate, request, model)
        part = dataclasses.replace(candidate.part, **self.moves.get(candidate.part.id, {}))
        return Ok(Checked(candidate=dataclasses.replace(candidate, part=part), findings=()))


def test_generate_follows_a_combat_moved_by_the_model() -> None:
    gate = MovingGate({PartId("combat-1"): {"location": PartId("location-2")}})
    adventure = _generate(_pipeline(gate=gate))
    assert dict(gate.calls)[PartId("bestiary-1")] == ("location-2",)
    assert validate(adventure) == ()


def test_generate_moved_sub_location_takes_its_final_parent() -> None:
    from dnd_creator.domain import LevelId, TruthResolver

    gate = MovingGate({SUB_LOCATION: {"parent_location": PartId("location-2")}})
    adventure = _generate(_pipeline(gate=gate))
    cluster = next(c for c in adventure.truth if c.level == SUB_LOCATION)
    assert cluster.parent == "location-2"
    resolved = TruthResolver(adventure).effective_truth(LevelId(SUB_LOCATION))
    assert isinstance(resolved, Ok)
    assert "Fact of location-2" in {item.value for item in resolved.value}
    assert validate(adventure) == ()


def test_generate_location_takes_truth_of_the_committed_region_listing_it() -> None:
    spec = generation_spec(order=(*generation_spec().order, PartOrder(OrderType.REGION, 2)))
    gate = MovingGate({
        PartId("region-1"): {"locations": (PartId("location-2"),)},
        PartId("region-2"): {"locations": (LOCATION,)},
    })
    adventure = _generate(_pipeline(gate=gate), spec)
    assert dict(gate.calls)[LOCATION] == ("region-2",)
    assert next(c for c in adventure.truth if c.level == LOCATION).parent == "region-2"


def _regenerate_result(gen: PipelineGenerator, adventure: Adventure, target: PartId, instructions: tuple = ()):  # type: ignore[no-untyped-def]
    return asyncio.run(gen.regenerate(adventure, (target,), instructions))


def test_regenerate_keeps_the_targets_declared_exceptions() -> None:
    adventure = base_adventure()
    tavern = PartId("loc-town-tavern")
    before = {(e.item_key, e.value, e.source) for e in adventure.exceptions if e.level == tavern}
    assert len(before) == 2
    model = TruthProbeModel()
    seen: list[Candidate | None] = []

    class Recording:
        async def produce(self, request: PartRequest):  # type: ignore[no-untyped-def]
            seen.append(request.existing)
            return await model.produce(request)

    corrected = _regenerate(_pipeline(model=Recording()), adventure, tavern, Wish("w-1", tavern, "Louder"))
    assert seen[0] is not None and seen[0].part.id == tavern
    assert {(e.item_key, e.value) for e in seen[0].exceptions} == {(k, v) for k, v, _ in before}
    assert {(e.item_key, e.value, e.source) for e in corrected.exceptions if e.level == tavern} == before
    assert validate(corrected) == ()


def test_new_candidate_revises_only_the_exception_it_names() -> None:
    adventure = base_adventure()
    tavern = PartId("loc-town-tavern")

    class Revising:
        async def produce(self, request: PartRequest):  # type: ignore[no-untyped-def]
            assert request.existing is not None
            population = next(e for e in request.existing.exceptions if e.item_key == "population")
            revised = dataclasses.replace(population, value="elves and two gnomes")
            return Ok(dataclasses.replace(request.existing, exceptions=(revised,)))

    corrected = _regenerate(_pipeline(model=Revising()), adventure, tavern, Wish("w-1", tavern, "Gnomes"))
    values = {e.item_key: e.value for e in corrected.exceptions if e.level == tavern}
    assert values["population"] == "elves and two gnomes"
    assert "weight" in values


def test_request_carries_applicable_canon_and_stub_reflects_it() -> None:
    canon = (
        Canon("c-all", None, "Magic is rare."),
        Canon("c-loc", LOCATION, "Location-1 is ruled by mages."),
        Canon("c-other", PartId("location-2"), "Location-2 is a ruin."),
        Canon("c-region", PartId("region-1"), "The region is cold."),
    )
    model = TruthProbeModel()
    canons: dict[PartId, tuple[str, ...]] = {}

    class Recording:
        async def produce(self, request: PartRequest):  # type: ignore[no-untyped-def]
            canons[request.slot.part_id] = tuple(c.id for c in request.canon)
            return await model.produce(request)

    adventure = _generate(_pipeline(model=Recording()), generation_spec(canon=canon))
    assert canons[SUB_LOCATION] == ("c-all", "c-loc", "c-region")
    assert canons[LOCATION] == ("c-all", "c-loc", "c-region")
    assert canons[PartId("world_map-1")] == ("c-all",)
    sub = next(p for p in adventure.parts if p.id == SUB_LOCATION)
    assert "[canon: c-all,c-loc,c-region]" in sub.description.lyrical_players.text  # type: ignore[union-attr]
    assert validate(adventure) == ()


class Substituting:
    def __init__(self, target: PartId, change: Callable[[Part], Part]) -> None:
        self.target, self.change = target, change

    async def produce(self, request: PartRequest):  # type: ignore[no-untyped-def]
        result = await StubPartModel().produce(request)
        if isinstance(result, Ok) and request.slot.part_id == self.target:
            return Ok(dataclasses.replace(result.value, part=self.change(result.value.part)))
        return result


def test_candidate_with_other_id_or_type_is_err() -> None:
    images = RecordingImages()
    renamed = Substituting(PartId("event-1"), lambda p: dataclasses.replace(p, id=PartId("changed-id")))
    result = asyncio.run(_pipeline(model=renamed, images=images).generate(generation_spec()))
    assert isinstance(result, Err) and (result.error.code, result.error.part) == ("slot_mismatch", PartId("event-1"))
    retyped = Substituting(PartId("world_map-1"), lambda p: Region(p.id, "R", "c", (), Description()))
    result = asyncio.run(_pipeline(model=retyped).generate(generation_spec()))
    assert isinstance(result, Err) and result.error.code == "slot_mismatch"
    adventure = _generate(_pipeline())
    sub = Substituting(LOCATION, lambda p: dataclasses.replace(p, parent_location=PartId("location-2")))
    result = _regenerate_result(_pipeline(model=sub), adventure, LOCATION)
    assert isinstance(result, Err) and result.error.code == "slot_mismatch"
    assert images.drawn == []


def test_location_listed_in_no_region_hangs_under_the_world_map() -> None:
    gate = MovingGate({PartId("region-1"): {"locations": (PartId("location-2"),)}})
    adventure = _generate(_pipeline(gate=gate))
    assert dict(gate.calls)[LOCATION] == ("world_map-1",)
    assert next(c for c in adventure.truth if c.level == LOCATION).parent == "world_map-1"
    assert validate(adventure) == ()
    corrected = _regenerate(_pipeline(), adventure, LOCATION, Wish("w-1", LOCATION, "Fog"))
    assert next(c for c in corrected.truth if c.level == LOCATION).parent == "world_map-1"
    assert validate(corrected) == ()


def test_replaced_review_drops_only_its_own_marks() -> None:
    adventure = _generate(_pipeline(gate=RecordingGate(findings_for=LOCATION)))
    other = Finding("f-2", MarkTarget(PartId("location-2"), None), FindingAxis.QUALITY, "flat", "Flat")
    adventure = dataclasses.replace(
        adventure,
        reviews=(*adventure.reviews, CriticReview(PartId("location-2"), (other,))),
        marks=(DocumentMark("f-1"), DocumentMark("f-2")),
    )
    assert validate(adventure) == ()
    corrected = _regenerate(_pipeline(), adventure, LOCATION, Wish("w-1", LOCATION, "Fog"))
    assert corrected.marks == (DocumentMark("f-2"),)
    assert validate(corrected) == ()


def test_unchanged_target_is_not_redrawn() -> None:
    adventure = _generate(_pipeline())
    images = RecordingImages()
    corrected = _regenerate(_pipeline(model=Unchanged(), images=images), adventure, LOCATION, Wish("w", None, "x"))
    assert images.drawn == []
    assert corrected.images == adventure.images


def test_dangling_host_and_missing_world_are_err_values() -> None:
    adventure = _generate(_pipeline())
    dangling = dataclasses.replace(
        adventure,
        parts=tuple(dataclasses.replace(p, holder=PartId("nowhere")) if p.id == "item-1" else p for p in adventure.parts),
    )
    result = _regenerate_result(_pipeline(), dangling, PartId("item-1"))
    assert isinstance(result, Err) and result.error.code == "target_truth"
    worldless = dataclasses.replace(adventure, parts=tuple(p for p in adventure.parts if p.id != "world_map-1"))
    result = _regenerate_result(_pipeline(), worldless, PartId("region-1"))
    assert isinstance(result, Err) and result.error.code == "no_world_map"


def test_bestiary_follows_committed_enemies() -> None:
    spec = generation_spec(order=(*generation_spec().order, PartOrder(OrderType.BESTIARY, 2), PartOrder(OrderType.COMBAT, 2)))
    gate = MovingGate({PartId("combat-1"): {"enemies": (PartId("bestiary-2"),)}})
    adventure = _generate(_pipeline(gate=gate), spec)
    beasts = {p.id: p.encountered_in for p in adventure.parts if isinstance(p, BestiaryEntry)}
    assert beasts == {PartId("bestiary-1"): (), PartId("bestiary-2"): ("combat-1", "combat-2")}
    assert validate(adventure) == ()


def test_negative_policy_is_err_before_any_model_call() -> None:
    calls: list[PartId] = []

    class Counting:
        async def produce(self, request: PartRequest):  # type: ignore[no-untyped-def]
            calls.append(request.slot.part_id)
            return await StubPartModel().produce(request)

    adventure = _generate(_pipeline())
    for policy in (
        ExecutionPolicy(critic_enabled=False, max_repeats=0, master_attempts=-1),
        ExecutionPolicy(critic_enabled=True, max_repeats=-1, master_attempts=1),
    ):
        gen = PipelineGenerator(Counting(), StubImageModel(), AcceptAll(), policy)
        generated = asyncio.run(gen.generate(generation_spec()))
        assert isinstance(generated, Err) and generated.error.code == "policy"
        corrected = _regenerate_result(gen, adventure, LOCATION)
        assert isinstance(corrected, Err) and corrected.error.code == "policy"
    assert calls == []


def test_illegal_override_is_reported_at_the_ancestor() -> None:
    adventure = _generate(_pipeline())
    truth = tuple(
        dataclasses.replace(c, items=(*c.items, TruthItem("region-1.fact", "Other")))
        if c.level == LOCATION
        else c
        for c in adventure.truth
    )
    result = _regenerate_result(_pipeline(), dataclasses.replace(adventure, truth=truth), SUB_LOCATION)
    assert isinstance(result, Err) and (result.error.code, result.error.part) == ("target_truth", LOCATION)


def test_key_characters_and_holderless_items_take_the_world_truth() -> None:
    gate = MovingGate({
        CHARACTER: {"location": None, "scope": CharacterScope.KEY},
        PartId("item-1"): {"holder": None},
    })
    adventure = _generate(_pipeline(gate=gate))
    gate.calls.clear()
    for pid in (CHARACTER, PartId("item-1")):
        _regenerate(_pipeline(gate=gate), adventure, pid, Wish("w", None, "x"))
        assert dict(gate.calls)[pid] == ("world_map-1",)
    gate.calls.clear()
    _regenerate(_pipeline(gate=gate), adventure, PartId("world_map-1"), Wish("w", None, "x"))
    assert {CHARACTER, PartId("item-1")} <= {pid for pid, _ in gate.calls}


def test_explicit_target_weight_revises_its_exception_even_to_the_inherited_value() -> None:
    adventure = base_adventure()
    tavern = PartId("loc-town-tavern")
    explicit = NodeInput(tavern, NodeMode.AUTO, None, 2)
    adventure = dataclasses.replace(adventure, spec=dataclasses.replace(adventure.spec, node_inputs=(explicit,)))
    corrected = _regenerate(_pipeline(), adventure, tavern, Wish("w-1", tavern, "Busier"))
    weight = next(e for e in corrected.exceptions if e.level == tavern and e.item_key == "weight")
    assert (weight.value, weight.source) == ("2", ExceptionSource.MASTER_DECLARED)
    assert {e.item_key for e in corrected.exceptions if e.level == tavern} == {"population", "weight"}
    assert validate(corrected) == ()


def test_no_op_regenerate_keeps_a_wish_exception_restoring_the_inherited_value() -> None:
    adventure = base_adventure()
    town, region = PartId("loc-town"), PartId("region-vale")
    truth = tuple(
        dataclasses.replace(c, items=(*c.items, TruthItem("climate", "cold and misty" if c.level == region else "hot")))
        if c.level in (town, region)
        else c
        for c in adventure.truth
    )
    wish = TruthException(LevelId(town), "climate", "cold and misty", ExceptionSource.WISH, canon_conflict=True)
    adventure = dataclasses.replace(adventure, truth=truth, exceptions=(*adventure.exceptions, wish))
    assert validate(adventure) == ()
    corrected = _regenerate(_pipeline(model=Unchanged()), adventure, town, Wish("w-1", town, "Same"))
    assert wish in corrected.exceptions
    assert validate(corrected) == ()


def _with_weight(adventure: Adventure, node: PartId, weight: int) -> Adventure:
    inputs = (NodeInput(node, NodeMode.AUTO, None, weight),)
    return dataclasses.replace(adventure, spec=dataclasses.replace(adventure.spec, node_inputs=inputs))


def test_dependents_weight_exception_survives_parent_weight_changes() -> None:
    adventure = base_adventure()
    town, tavern = PartId("loc-town"), PartId("loc-town-tavern")
    declared = next(e for e in adventure.exceptions if e.level == tavern and e.item_key == "weight")
    for weight in (1, 3):
        adventure = _regenerate(_pipeline(), _with_weight(adventure, town, weight), town, Wish("w", town, "Resize"))
        assert declared in adventure.exceptions
        assert next(p for p in adventure.parts if p.id == tavern).weight == 1  # type: ignore[union-attr]
        assert validate(adventure) == ()


def test_inheriting_sub_location_follows_its_parents_new_weight() -> None:
    adventure = _generate(_pipeline())
    corrected = _regenerate(_pipeline(), _with_weight(adventure, LOCATION, 3), LOCATION, Wish("w", LOCATION, "Bigger"))
    assert next(p for p in corrected.parts if p.id == SUB_LOCATION).weight == 3  # type: ignore[union-attr]
    assert not any(e.level == SUB_LOCATION for e in corrected.exceptions)
    assert validate(corrected) == ()


def test_dangling_reference_names_the_referring_part() -> None:
    adventure = _generate(_pipeline())
    dangling = dataclasses.replace(
        adventure,
        parts=tuple(dataclasses.replace(p, holder=PartId("nowhere")) if p.id == "item-1" else p for p in adventure.parts),
    )
    result = _regenerate_result(_pipeline(), dangling, PartId("item-1"))
    assert isinstance(result, Err) and (result.error.code, result.error.part) == ("target_truth", "item-1")
    assert "nowhere" in result.error.detail


def test_hostless_bestiary_takes_the_world_truth() -> None:
    spec = generation_spec(order=(*generation_spec().order, PartOrder(OrderType.BESTIARY, 2), PartOrder(OrderType.COMBAT, 2)))
    gate = MovingGate({PartId("combat-1"): {"enemies": (PartId("bestiary-2"),)}})
    adventure = _generate(_pipeline(gate=gate), spec)
    beast = PartId("bestiary-1")
    assert next(p for p in adventure.parts if p.id == beast).encountered_in == ()  # type: ignore[union-attr]
    gate.calls.clear()
    _regenerate(_pipeline(gate=gate), adventure, beast, Wish("w", None, "x"))
    assert dict(gate.calls)[beast] == ("world_map-1",)
    gate.calls.clear()
    _regenerate(_pipeline(gate=gate), adventure, PartId("world_map-1"), Wish("w", None, "x"))
    assert beast in {pid for pid, _ in gate.calls}


def test_regenerated_key_character_stays_key() -> None:
    gate = MovingGate({CHARACTER: {"location": None, "scope": CharacterScope.KEY}})
    adventure = _generate(_pipeline(gate=gate))
    corrected = _regenerate(_pipeline(), adventure, CHARACTER, Wish("w", None, "x"))
    character = next(p for p in corrected.parts if p.id == CHARACTER)
    assert (character.scope, character.location) == (CharacterScope.KEY, None)  # type: ignore[union-attr]
    assert validate(corrected) == ()


def test_explicit_top_location_weight_revises_its_existing_exception() -> None:
    adventure = base_adventure()
    town = PartId("loc-town")
    declared = TruthException(LevelId(town), "weight", "2", ExceptionSource.MASTER_DECLARED, canon_conflict=False)
    adventure = dataclasses.replace(adventure, exceptions=(*adventure.exceptions, declared))
    corrected = _regenerate(_pipeline(), _with_weight(adventure, town, 3), town, Wish("w", town, "Bigger"))
    assert [e.value for e in corrected.exceptions if e.level == town and e.item_key == "weight"] == ["3"]
    assert validate(corrected) == ()


def test_explicit_sub_location_weight_equal_to_inherited_declares_nothing_and_a_retry_keeps_inheritance() -> None:
    adventure = _generate(_pipeline())
    inputs = (NodeInput(SUB_LOCATION, NodeMode.AUTO, None, 1),)
    adventure = dataclasses.replace(adventure, spec=dataclasses.replace(adventure.spec, node_inputs=inputs))
    corrected = _regenerate(_pipeline(gate=RetryingGate()), adventure, SUB_LOCATION, Wish("w", SUB_LOCATION, "x"))
    assert not any(e.level == SUB_LOCATION for e in corrected.exceptions)
    inputs = (*inputs, NodeInput(LOCATION, NodeMode.AUTO, None, 3))
    corrected = dataclasses.replace(corrected, spec=dataclasses.replace(corrected.spec, node_inputs=inputs))
    corrected = _regenerate(_pipeline(gate=RetryingGate()), corrected, LOCATION, Wish("w", LOCATION, "Bigger"))
    assert next(p for p in corrected.parts if p.id == SUB_LOCATION).weight == 3  # type: ignore[union-attr]
    assert not any(e.level == SUB_LOCATION for e in corrected.exceptions)
    assert validate(corrected) == ()


def test_nested_sub_location_stored_before_its_parent_is_rechecked_after_it() -> None:
    order = (PartOrder(OrderType.LOCATION, 1), PartOrder(OrderType.SUB_LOCATION, 2), PartOrder(OrderType.QUEST, 1))
    adventure = _generate(_pipeline(gate=NestingGate()), generation_spec(order=order))
    ids = [p.id for p in adventure.parts]
    assert ids.index(SUB_LOCATION) < ids.index(PartId("sub_location-2"))
    corrected = _regenerate(_pipeline(), _with_weight(adventure, LOCATION, 3), LOCATION, Wish("w", LOCATION, "Bigger"))
    weights = {p.id: p.weight for p in corrected.parts if p.id.startswith("sub_location")}  # type: ignore[union-attr]
    assert weights == {SUB_LOCATION: 3, PartId("sub_location-2"): 3}
    assert validate(corrected) == ()


def _frozen(adventure: Adventure, *nodes: PartId) -> Adventure:
    inputs = tuple(NodeInput(node, NodeMode.FROZEN, None, None) for node in nodes)
    return dataclasses.replace(adventure, spec=dataclasses.replace(adventure.spec, node_inputs=inputs))


def test_frozen_target_is_err_without_any_model_call() -> None:
    gate = RecordingGate()
    adventure = _frozen(_generate(_pipeline()), LOCATION)
    result = _regenerate_result(_pipeline(gate=gate, model=FailingModel(LOCATION)), adventure, LOCATION)
    assert isinstance(result, Err) and (result.error.code, result.error.part) == ("frozen_target", LOCATION)
    assert gate.calls == []


def test_frozen_dependent_is_neither_reproduced_nor_rechecked() -> None:
    gate = RecordingGate()
    adventure = _frozen(_generate(_pipeline()), SUB_LOCATION)
    corrected = _regenerate(
        _pipeline(gate=gate, model=FailingModel(SUB_LOCATION)), adventure, LOCATION, Wish("w", LOCATION, "More fog")
    )
    rechecked = {pid for pid, _ in gate.calls}
    assert LOCATION in rechecked and SUB_LOCATION not in rechecked
    before = next(p for p in adventure.parts if p.id == SUB_LOCATION)
    assert next(p for p in corrected.parts if p.id == SUB_LOCATION) == before
    assert validate(corrected) == ()


def test_correction_changing_a_frozen_descendants_inherited_weight_is_refused_before_dependents() -> None:
    gate = RecordingGate()
    generated = _generate(_pipeline())
    assert next(p for p in generated.parts if p.id == SUB_LOCATION).weight == 1  # type: ignore[union-attr]
    inputs = (NodeInput(LOCATION, NodeMode.AUTO, None, 3), NodeInput(SUB_LOCATION, NodeMode.FROZEN, None, None))
    adventure = dataclasses.replace(generated, spec=dataclasses.replace(generated.spec, node_inputs=inputs))
    result = _regenerate_result(_pipeline(gate=gate), adventure, LOCATION, (Wish("w", LOCATION, "Bigger"),))
    assert isinstance(result, Err) and (result.error.code, result.error.part) == ("frozen_conflict", SUB_LOCATION)
    assert [pid for pid, _ in gate.calls] == [LOCATION]
    assert "frozen_conflict" not in REFUSALS


def test_refusals_before_any_model_call_are_listed_as_refusals() -> None:
    adventure = _generate(_pipeline())
    worldless = dataclasses.replace(adventure, parts=tuple(p for p in adventure.parts if p.id != "world_map-1"))
    dangling = dataclasses.replace(
        adventure,
        parts=tuple(dataclasses.replace(p, holder=PartId("nowhere")) if p.id == "item-1" else p for p in adventure.parts),
    )
    cases = (
        (adventure, (LOCATION, SUB_LOCATION)),
        (dataclasses.replace(adventure, master_attempts_left=0), (LOCATION,)),
        (adventure, (PartId("nowhere"),)),
        (_frozen(adventure, LOCATION), (LOCATION,)),
        (worldless, (PartId("region-1"),)),
        (dangling, (PartId("item-1"),)),
    )
    for given, targets in cases:
        result = asyncio.run(_pipeline(model=FailingModel(targets[0])).regenerate(given, targets, ()))
        assert isinstance(result, Err) and result.error.code in REFUSALS, result
    failed = _regenerate_result(_pipeline(model=FailingModel(LOCATION)), adventure, LOCATION)
    assert isinstance(failed, Err) and failed.error.code not in REFUSALS


def test_frozen_conflict_is_found_through_an_unfrozen_intermediate_sub_location() -> None:
    order = (PartOrder(OrderType.LOCATION, 1), PartOrder(OrderType.SUB_LOCATION, 2), PartOrder(OrderType.QUEST, 1))
    generated = _generate(_pipeline(gate=NestingGate()), generation_spec(order=order))
    inputs = (NodeInput(LOCATION, NodeMode.AUTO, None, 3), NodeInput(SUB_LOCATION, NodeMode.FROZEN, None, None))
    adventure = dataclasses.replace(generated, spec=dataclasses.replace(generated.spec, node_inputs=inputs))
    gate = RecordingGate()
    result = _regenerate_result(_pipeline(gate=gate), adventure, LOCATION, (Wish("w", LOCATION, "Bigger"),))
    assert isinstance(result, Err) and (result.error.code, result.error.part) == ("frozen_conflict", SUB_LOCATION)
    assert [pid for pid, _ in gate.calls] == [LOCATION]
