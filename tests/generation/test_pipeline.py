import asyncio
import dataclasses
from collections.abc import Callable

import pytest

from dnd_creator.domain import (
    Adventure,
    AdventureSpec,
    BestiaryEntry,
    Canon,
    Character,
    CharacterScope,
    Combat,
    CriticReview,
    Description,
    DocumentMark,
    Err,
    Event,
    ExceptionSource,
    Finding,
    FindingAxis,
    Generator,
    Item,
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
    Quest,
    Region,
    Road,
    TruthException,
    TruthItem,
    Wish,
    WorldMap,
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
from dnd_creator.domain.truth import committed_locations
from dnd_creator.domain.skeleton import RoadKey, Topology, effective_topology, parse_map_key, topology_facts
from dnd_creator.generation.pipeline import PipelineGenerator, _committed_slots, _dependents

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
        self.requests: dict[PartId, PartRequest] = {}
        self.findings_for = findings_for

    async def check(self, candidate: Candidate, request: PartRequest, model: object) -> Ok[Checked]:
        self.calls.append((candidate.part.id, tuple(level for level, _ in request.nearest_truth)))
        self.requests[candidate.part.id] = request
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


class WorldFactChanging:
    """A regenerated world map comes back with a changed non-map fact."""

    async def produce(self, request: PartRequest):  # type: ignore[no-untyped-def]
        result = await StubPartModel().produce(request)
        if request.slot.part_type is not OrderType.WORLD_MAP or request.existing is None or not isinstance(result, Ok):
            return result
        return Ok(dataclasses.replace(result.value, own_facts=(TruthItem("world_map-1.fact", "Changed"),)))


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
        assert all(checked.index(parent) < checked.index(pid) for parent in parents if parent != pid), pid
    assert model.seen[PartId("world_map-1")] == ("world_map-1",)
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
    resolved = TruthResolver(adventure, committed_locations(adventure)).effective_truth(LevelId(SUB_LOCATION))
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
    assert {CHARACTER, PartId("item-1")}.isdisjoint(pid for pid, _ in gate.calls)
    gate.calls.clear()
    _regenerate(_pipeline(gate=gate, model=WorldFactChanging()), adventure, PartId("world_map-1"), Wish("w", None, "x"))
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
    _regenerate(_pipeline(gate=gate, model=WorldFactChanging()), adventure, PartId("world_map-1"), Wish("w", None, "x"))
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


WORLD = PartId("world_map-1")
MAP_SPEC = generation_spec(
    order=(
        PartOrder(OrderType.REGION, 2),
        PartOrder(OrderType.LOCATION, 5),
        PartOrder(OrderType.SUB_LOCATION, 1),
        PartOrder(OrderType.QUEST, 2),
    ),
)


class MapRecordingModel:
    """Stub model that records every request and, on the world map, answers chosen wishes/canon with map exceptions,
    drawing its roads from the effective topology after them."""

    def __init__(self, overrides: dict[str, tuple[TruthException, ...]] | None = None) -> None:
        self.requests: list[PartRequest] = []
        self.overrides = overrides or {}

    async def produce(self, request: PartRequest):  # type: ignore[no-untyped-def]
        self.requests.append(request)
        result = await StubPartModel().produce(request)
        if request.slot.part_type is not OrderType.WORLD_MAP or not isinstance(result, Ok):
            return result
        asked = {w.id for w in (*request.wishes, *request.instructions)} | {c.id for c in request.canon}
        exceptions = tuple(e for key, found in self.overrides.items() if key in asked for e in found)
        if not exceptions:
            return result
        roads = {item.key: item.value for _, truth in request.nearest_truth for item in truth}
        roads.update({e.item_key: e.value for e in exceptions})
        parsed = ((parse_map_key(key), value) for key, value in roads.items())
        ends = sorted((key.a, key.b) for key, value in parsed if isinstance(key, RoadKey) and value != "none")
        part = dataclasses.replace(result.value.part, roads=tuple(Road(a, b, f"Road {a}-{b}") for a, b in ends))
        return Ok(dataclasses.replace(result.value, part=part, exceptions=exceptions))

    def last(self) -> dict[PartId, PartRequest]:
        return {r.slot.part_id: r for r in self.requests}


def _map_items(request: PartRequest) -> list[tuple[str, str]]:
    return [(i.key, i.value) for _, truth in request.nearest_truth for i in truth if i.key.startswith("map.")]


def _topology(adventure: Adventure) -> Topology:
    world_exceptions = [e for e in adventure.exceptions if e.level == WORLD]
    result = effective_topology(adventure.skeleton, world_exceptions, committed_locations(adventure))
    assert isinstance(result, Ok), result
    return result.value


def _hosts(adventure: Adventure, pid: PartId) -> set[PartId]:
    """Oracle: top locations whose roads a part is told about."""
    parts = {p.id: p for p in adventure.parts}

    def top(host: PartId | None) -> set[PartId]:
        match parts.get(host) if host is not None else None:
            case Location(parent_location=None) as location:
                return {location.id}
            case Location(parent_location=parent):
                return top(parent)
            case Character(location=location) | Combat(location=location):
                return top(location)
            case _:
                return set()

    match parts[pid]:
        case Location(parent_location=None):
            return {pid}
        case Location(parent_location=parent):
            return top(parent)
        case Quest(locations=locations):
            return {t for loc in locations for t in top(loc)}
        case Character(location=host) | Combat(location=host) | Event(location=host) | Item(holder=host):
            return top(host)
        case BestiaryEntry(encountered_in=hosts):
            return {t for host in hosts for t in top(host)}
        case _:
            return set()


def _expected_map(adventure: Adventure, pid: PartId) -> list[tuple[str, str]]:
    topology = _topology(adventure)
    part = next(p for p in adventure.parts if p.id == pid)
    if isinstance(part, WorldMap):
        relevant = topology
    elif isinstance(part, Region):
        relevant = Topology(
            {pid: topology.cells[pid]},
            {pair: r for pair, r in topology.roads.items() if set(pair) & set(part.locations)},
            frozenset(pair for pair in topology.neighbours if pid in pair),
        )
    else:
        anchors = _hosts(adventure, pid)
        relevant = Topology({}, {pair: r for pair, r in topology.roads.items() if set(pair) & anchors}, frozenset())
    return sorted((f.key, f.value) for f in topology_facts(relevant))


def test_world_map_gets_all_map_facts_and_every_other_part_only_its_own() -> None:
    model = MapRecordingModel()
    adventure = _generate(_pipeline(model=model), MAP_SPEC)
    assert validate(adventure) == ()
    requests = model.last()
    assert sorted(_map_items(requests[WORLD])) == sorted((f.key, f.value) for f in topology_facts(_topology(adventure)))
    assert len({r for r in adventure.parts if isinstance(r, Region)}) == 2
    assert _topology(adventure).neighbours, "the probe needs neighbouring regions"
    for part in adventure.parts:
        items = _map_items(requests[part.id])
        assert len(items) == len(set(items)), part.id
        assert sorted(items) == _expected_map(adventure, part.id), part.id
        if isinstance(part, Region):
            x, y = _topology(adventure).cells[part.id]
            assert part.map_position == f"{x},{y}"
    world = next(p for p in adventure.parts if isinstance(p, WorldMap))
    assert {(r.start, r.end) for r in world.roads} == set(_topology(adventure).roads)


def _road_touching_a_quest(adventure: Adventure) -> tuple[PartId, PartId]:
    quest_locations = {loc for p in adventure.parts if isinstance(p, Quest) for loc in p.locations}
    return next(pair for pair in _topology(adventure).roads if set(pair) & quest_locations)


def _missing_road(adventure: Adventure) -> tuple[PartId, PartId]:
    tops = sorted(p.id for p in adventure.parts if isinstance(p, Location) and p.parent_location is None)
    roads = _topology(adventure).roads
    return next((a, b) for a in tops for b in tops if a < b and (a, b) not in roads)


def _exception(key: str, value: str, source: ExceptionSource) -> TruthException:
    return TruthException(LevelId(WORLD), key, value, source, False)


def _overrides(adventure: Adventure) -> dict[str, tuple[TruthException, ...]]:
    cut_a, cut_b = _road_touching_a_quest(adventure)
    add_a, add_b = _missing_road(adventure)
    return {
        "w-cut": (_exception(f"map.road.{cut_a}~{cut_b}", "none", ExceptionSource.WISH),),
        "c-add": (_exception(f"map.road.{add_a}~{add_b}", "dir=E;days=1", ExceptionSource.MASTER_DECLARED),),
        "w-move": (_exception("map.cell.region-1", "7,7", ExceptionSource.WISH),),
    }


@pytest.mark.parametrize("override", ["w-cut", "c-add", "w-move"])
def test_world_map_exception_commits_and_rechecks_exactly_the_parts_whose_map_facts_moved(override: str) -> None:
    probe = _generate(_pipeline(), MAP_SPEC)
    spec = dataclasses.replace(MAP_SPEC, canon=(Canon("c-add", WORLD, "A road joins them"),))
    model = MapRecordingModel()
    gate = RecordingGate()
    gen = _pipeline(gate=gate, model=model)
    adventure = _generate(gen, spec)
    assert adventure.exceptions == () and adventure.skeleton == probe.skeleton
    gate.calls.clear()
    instruction = Wish(override, WORLD, "Change the map") if override.startswith("w-") else Wish("w-any", None, "x")
    model.overrides = {override: _overrides(probe)[override]}
    corrected = _regenerate(gen, adventure, WORLD, instruction)
    assert validate(corrected) == ()
    assert corrected.skeleton == adventure.skeleton
    assert {e.item_key for e in corrected.exceptions} == {e.item_key for e in _overrides(probe)[override]}
    moved = {
        p.id for p in adventure.parts
        if p.id != WORLD and _expected_map(adventure, p.id) != _expected_map(corrected, p.id)
    }
    rechecked = [pid for pid, _ in gate.calls]
    assert rechecked[0] == WORLD
    assert set(rechecked[1:]) == moved and len(rechecked) == len(set(rechecked))
    assert moved
    if override != "w-move":
        assert any(isinstance(p, Quest) and p.id in moved for p in adventure.parts)
    else:
        assert moved <= {p.id for p in adventure.parts if isinstance(p, Region)}
    requests = gate.requests
    assert sorted(_map_items(requests[WORLD])) == _expected_map(adventure, WORLD)
    for pid in moved:
        assert sorted(_map_items(requests[pid])) == _expected_map(corrected, pid), pid


def test_regenerating_the_world_keeps_the_skeleton_and_shows_its_existing_overrides() -> None:
    probe = _generate(_pipeline(), MAP_SPEC)
    spec = dataclasses.replace(MAP_SPEC, wishes=(Wish("w-cut", WORLD, "No road there"),))
    model = MapRecordingModel({"w-cut": _overrides(probe)["w-cut"]})
    gen = _pipeline(model=model)
    adventure = _generate(gen, spec)
    assert validate(adventure) == ()
    assert [e.item_key for e in adventure.exceptions] == [e.item_key for e in _overrides(probe)["w-cut"]]
    model.overrides = {}
    corrected = _regenerate(gen, adventure, WORLD, Wish("w-fog", WORLD, "More fog"))
    assert validate(corrected) == ()
    assert corrected.skeleton == probe.skeleton
    assert corrected.exceptions == adventure.exceptions
    world_request = model.last()[WORLD]
    assert world_request.existing is not None
    assert sorted(_map_items(world_request)) == _expected_map(corrected, WORLD)
    cut = _overrides(probe)["w-cut"][0].item_key
    assert cut not in {key for key, _ in _map_items(world_request)}


def test_world_exception_naming_an_unknown_id_stops_generation_at_the_next_request() -> None:
    ghost = _exception("map.road.ghost~location-1", "dir=E;days=1", ExceptionSource.WISH)
    model = MapRecordingModel({"w-ghost": (ghost,)})
    spec = dataclasses.replace(MAP_SPEC, wishes=(Wish("w-ghost", WORLD, "A road to nowhere"),))
    result = asyncio.run(_pipeline(model=model).generate(spec))
    assert isinstance(result, Err) and result.error.code == "truth", result
    assert "'ghost'" in result.error.detail
    assert [r.slot.part_id for r in model.requests] == [WORLD]


class RegionRevisingGate(RecordingGate):
    """The recheck of region-1 comes back revised, as a critic-driven repeat would: its non-map truth changes."""

    async def check(self, candidate: Candidate, request: PartRequest, model: object) -> Ok[Checked]:
        await super().check(candidate, request, model)
        if candidate.part.id == "region-1" and request.existing is not None:
            candidate = dataclasses.replace(candidate, own_facts=(TruthItem("climate", "volcanic now"),))
        return Ok(Checked(candidate=candidate, findings=()))


def test_truth_revised_during_a_world_recheck_reaches_the_revised_parts_dependents() -> None:
    probe = _generate(_pipeline(), MAP_SPEC)
    model = MapRecordingModel()
    gate = RegionRevisingGate()
    gen = _pipeline(gate=gate, model=model)
    adventure = _generate(gen, MAP_SPEC)
    gate.calls.clear()
    model.overrides = {"w-move": _overrides(probe)["w-move"]}
    corrected = _regenerate(gen, adventure, WORLD, Wish("w-move", WORLD, "Move the region"))
    assert validate(corrected) == ()
    region = PartId("region-1")
    below = set(_dependents(region, _committed_slots(corrected)))
    assert any(isinstance(p, Quest) and p.id in below for p in corrected.parts)
    rechecked = [pid for pid, _ in gate.calls]
    assert below <= set(rechecked)
    assert len(rechecked) == len(set(rechecked))
    assert all(rechecked.index(region) < rechecked.index(pid) for pid in below)


class TwoLevelRevisingGate(RecordingGate):
    """Rechecks of region-1 and of every location come back with a revised non-map fact."""

    async def check(self, candidate: Candidate, request: PartRequest, model: object) -> Ok[Checked]:
        await super().check(candidate, request, model)
        part = candidate.part
        if request.existing is not None and (part.id == "region-1" or isinstance(part, Location)):
            candidate = dataclasses.replace(candidate, own_facts=(TruthItem(f"{part.id}.mood", "changed"),))
        return Ok(Checked(candidate=candidate, findings=()))


@pytest.mark.parametrize("quests_first", [False, True])
def test_parts_reached_by_a_revision_are_rechecked_before_their_already_queued_children(quests_first: bool) -> None:
    probe = _generate(_pipeline(), MAP_SPEC)
    model = MapRecordingModel()
    gate = TwoLevelRevisingGate()
    gen = _pipeline(gate=gate, model=model)
    adventure = _generate(gen, MAP_SPEC)
    if quests_first:
        parts = sorted(adventure.parts, key=lambda p: not isinstance(p, Quest))
        adventure = dataclasses.replace(adventure, parts=tuple(parts))
    gate.calls.clear()
    region_2_road = _exception("map.road.location-2~location-4", "dir=S;days=9", ExceptionSource.WISH)
    model.overrides = {"w-both": (*_overrides(probe)["w-move"], region_2_road)}
    corrected = _regenerate(gen, adventure, WORLD, Wish("w-both", WORLD, "Move the region and lengthen a road"))
    assert validate(corrected) == ()
    rechecked = [pid for pid, _ in gate.calls][1:]
    assert len(rechecked) == len(set(rechecked))
    slots = _committed_slots(corrected)
    for pid in rechecked:
        for below in _dependents(pid, slots):
            if below in rechecked:
                assert rechecked.index(pid) < rechecked.index(below), (pid, below, rechecked)
