import asyncio
import dataclasses

from dnd_creator.domain import (
    Adventure,
    AdventureSpec,
    Err,
    Finding,
    FindingAxis,
    Generator,
    Location,
    MarkTarget,
    OrderType,
    PartOrder,
    Ok,
    PartId,
    Wish,
    base_spec,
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
from dnd_creator.generation.pipeline import PipelineGenerator

POLICY = ExecutionPolicy(critic_enabled=False, max_repeats=0, master_attempts=2)
CHARACTER = PartId("character-1")
LOCATION = PartId("location-1")
SUB_LOCATION = PartId("sub_location-1")


def _spec(**changes: object) -> AdventureSpec:
    return dataclasses.replace(base_spec(), **{"image_requests": (CHARACTER,), **changes})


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


def _generate(gen: PipelineGenerator, spec: AdventureSpec | None = None) -> Adventure:
    result = asyncio.run(gen.generate(spec or _spec()))
    assert isinstance(result, Ok), result
    return result.value


def _pipeline(gate: object = AcceptAll(), images: object = None, model: object = None) -> PipelineGenerator:
    return PipelineGenerator(
        model or StubPartModel(), images or StubImageModel(), gate, POLICY, id_factory=lambda: "adv-test"  # type: ignore[arg-type]
    )


def test_pipeline_is_a_generator() -> None:
    generator: Generator = _pipeline()
    assert generator is not None


def test_generates_valid_adventure_from_base_spec() -> None:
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
    off = _generate(_pipeline(), _spec(location_images=False))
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
    result = asyncio.run(_pipeline(model=FailingModel(SUB_LOCATION), images=images).generate(_spec()))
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
    result = asyncio.run(_pipeline(model=Unplaced(), images=images).generate(_spec()))
    assert isinstance(result, Err) and result.error.code == "invalid_adventure"
    assert images.drawn == []


def test_unplanned_image_request_is_err() -> None:
    result = asyncio.run(_pipeline().generate(_spec(image_requests=(PartId("char-archmage"),))))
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
    spec = _spec(order=(*base_spec().order, PartOrder(OrderType.REGION, 2)))
    gate = MovingGate({
        PartId("region-1"): {"locations": (PartId("location-2"),)},
        PartId("region-2"): {"locations": (LOCATION,)},
    })
    adventure = _generate(_pipeline(gate=gate), spec)
    assert dict(gate.calls)[LOCATION] == ("region-2",)
    assert next(c for c in adventure.truth if c.level == LOCATION).parent == "region-2"
