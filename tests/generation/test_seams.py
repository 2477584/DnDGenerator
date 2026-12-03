import asyncio
import dataclasses

import pytest

from dnd_creator.domain.truth import committed_locations
from dnd_creator.domain.skeleton import baseline_topology, build_skeleton, skeleton_seed, topology_facts
from dnd_creator.domain import (
    Adventure,
    AdventureId,
    AdventureSpec,
    BestiaryEntry,
    Canon,
    Character,
    Combat,
    Description,
    Err,
    Event,
    ExceptionSource,
    Finding,
    FindingAxis,
    ImageSlot,
    Item,
    LevelId,
    LocationKind,
    Location,
    MarkTarget,
    NodeInput,
    NodeMode,
    Ok,
    OrderType,
    Part,
    PartId,
    PartOrder,
    Quest,
    Region,
    ResolvedItem,
    Road,
    TruthCluster,
    TruthException,
    TruthResolver,
    Wish,
    WorldMap,
    validate,
)
from dnd_creator.generation.planner import plan_parts
from dnd_creator.generation import (
    AcceptAll,
    Candidate,
    Checked,
    ExecutionPolicy,
    PartRequest,
    PartSlot,
    StubCritic,
    StubImageModel,
    StubPartModel,
)
from dnd_creator.generation.ports import LEVEL_TYPES, image_set

from .test_pipeline import generation_spec

LOC_A = PartId("loc-a")
LOC_B = PartId("loc-b")
REGION = PartId("region-1")
BEAST = PartId("beast-1")

SLOT_PLACEMENT: dict[OrderType, tuple[type, dict[str, object]]] = {
    OrderType.WORLD_MAP: (WorldMap, {"places": (REGION, LOC_A, LOC_B), "locations": (LOC_A, LOC_B)}),
    OrderType.REGION: (Region, {"locations": (LOC_A, LOC_B)}),
    OrderType.LOCATION: (Location, {"region": REGION, "skirmishes": (BEAST,)}),
    OrderType.SUB_LOCATION: (Location, {"parent_location": LOC_A}),
    OrderType.QUEST: (Quest, {"locations": (LOC_A, LOC_B)}),
    OrderType.CHARACTER: (Character, {"location": LOC_A}),
    OrderType.COMBAT: (Combat, {"location": LOC_B, "enemies": (BEAST,)}),
    OrderType.BESTIARY: (BestiaryEntry, {"encountered_in": (LOC_B,)}),
    OrderType.ITEM: (Item, {"holder": LOC_A}),
    OrderType.EVENT: (Event, {"location": LOC_A}),
}


def _parent_items(kind: str | None, weight: str | None) -> tuple[ResolvedItem, ...]:
    pairs = (("kind", kind), ("weight", weight))
    return tuple(ResolvedItem(key, value, LevelId(LOC_A), None) for key, value in pairs if value is not None)


def _map_truth(part_type: OrderType) -> tuple[tuple[LevelId, tuple[ResolvedItem, ...]], ...]:
    world = LevelId("world")
    items = (
        ResolvedItem(f"map.road.{LOC_A}~{LOC_B}", "dir=E;days=1", world, None),
        ResolvedItem(f"map.cell.new-{part_type}", "0,0", world, None),
    )
    return ((world, items),) if part_type in (OrderType.WORLD_MAP, OrderType.REGION) else ()


def _request(part_type: OrderType, instructions: tuple[Finding | Wish, ...] = ()) -> PartRequest:
    slot = PartSlot(
        part_type=part_type,
        part_id=PartId(f"new-{part_type}"),
        weight=None,
        mode=NodeMode.AUTO,
        refinement=None,
        **SLOT_PLACEMENT[part_type][1],
    )
    parent_truth = ((LevelId(LOC_A), _parent_items("adventure", "2")),)
    return PartRequest(
        adventure_id=AdventureId("adv-1"),
        language="ru",
        slot=slot,
        nearest_truth=parent_truth if part_type is OrderType.SUB_LOCATION else _map_truth(part_type),
        wishes=(),
        instructions=instructions,
    )


def _produce(request: PartRequest) -> Candidate:
    result = asyncio.run(StubPartModel().produce(request))
    assert isinstance(result, Ok)
    return result.value


def _texts(value: object) -> list[str]:
    match value:
        case str():
            return [value]
        case tuple():
            return [t for v in value for t in _texts(v)]
        case _ if dataclasses.is_dataclass(value):
            return [t for f in dataclasses.fields(value) for t in _texts(getattr(value, f.name))]
        case _:
            return []


def _all_fields_filled(value: object) -> None:
    for field in dataclasses.fields(value):
        v = getattr(value, field.name)
        if field.name in ("parent_location", "quest", "polity"):
            continue
        assert v is not None, field.name
        if isinstance(v, Description):
            assert all(getattr(v, f.name) is not None for f in dataclasses.fields(v))


@pytest.mark.parametrize("part_type", list(OrderType))
def test_stub_candidate_for_every_part_type(part_type: OrderType) -> None:
    request = _request(part_type)
    candidate = _produce(request)
    kind, placement = SLOT_PLACEMENT[part_type]
    assert isinstance(candidate.part, kind)
    assert candidate.part.id == request.slot.part_id
    _all_fields_filled(candidate.part)
    assert bool(candidate.own_facts) == (part_type in LEVEL_TYPES)
    for name, value in placement.items():
        match part_type, name:
            case OrderType.LOCATION, "region":
                assert candidate.part.parent_location is None
            case OrderType.WORLD_MAP, "locations":
                assert candidate.part.roads == (Road(LOC_A, LOC_B, "Road loc-a-loc-b"),)
            case _:
                assert getattr(candidate.part, name) == value


def test_stub_is_deterministic() -> None:
    for part_type in OrderType:
        assert _produce(_request(part_type)) == _produce(_request(part_type))


def test_stub_reflects_instructions() -> None:
    finding = Finding("f-1", MarkTarget(PartId("new-location"), None), FindingAxis.QUALITY, "flat", "Too flat")
    wish = Wish("w-1", None, "More fog")
    plain = _produce(_request(OrderType.LOCATION))
    again = _produce(_request(OrderType.LOCATION, (finding, wish)))
    assert plain != again
    assert any("[regenerated: f-1,w-1]" in t for t in _texts(again.part))
    assert not any("regenerated" in t for t in _texts(plain.part))


def test_stub_copies_the_place_wish_into_the_master_piece_until_a_finding_on_it_returns() -> None:
    place = PartId(f"new-{OrderType.LOCATION}")
    own = Wish("w-own", place, "Город !противоречие")
    other = Wish("w-other", None, "Общий туман")
    request = dataclasses.replace(_request(OrderType.LOCATION), wishes=(own, other))
    master = _produce(request).part.description.functional_master
    assert master is not None and master.text.endswith(" Город !противоречие")
    assert "Общий туман" not in master.text
    critic = StubCritic("!противоречие")
    [finding] = asyncio.run(critic.review(_produce(request), request)).value
    elsewhere = dataclasses.replace(finding, target=MarkTarget(PartId("loc-a"), None))
    kept = _produce(dataclasses.replace(request, instructions=(elsewhere,)))
    assert "!противоречие" in kept.part.description.functional_master.text
    fixed = _produce(dataclasses.replace(request, instructions=(finding,)))
    assert asyncio.run(critic.review(fixed, request)) == Ok(())
    assert "!противоречие" not in "".join(_texts(fixed.part))


@pytest.mark.parametrize("part_type", list(OrderType))
def test_stub_echoes_its_own_wish_once_for_every_part_type(part_type: OrderType) -> None:
    own = Wish("w-own", PartId(f"new-{part_type}"), "Ледяной Тракт")
    other = Wish("w-other", PartId("loc-a"), "Чужой туман")
    texts = _texts(_produce(dataclasses.replace(_request(part_type), wishes=(own, other))).part)
    assert "".join(texts).count(own.text) == 1
    assert other.text not in "".join(texts)


def test_stub_reflects_canon_deterministically() -> None:
    canon = (Canon("c-1", None, "Magic is rare."), Canon("c-2", LOC_A, "Mages rule."))
    request = dataclasses.replace(_request(OrderType.LOCATION), canon=canon)
    candidate = _produce(request)
    assert candidate == _produce(request)
    assert any("[canon: c-1,c-2]" in t for t in _texts(candidate.part))
    assert not any("canon" in t for t in _texts(_produce(_request(OrderType.LOCATION)).part))


@pytest.mark.parametrize("part_type", [OrderType.COMBAT, OrderType.EVENT])
def test_located_slot_without_location_is_error(part_type: OrderType) -> None:
    request = _request(part_type)
    request = dataclasses.replace(request, slot=dataclasses.replace(request.slot, location=None))
    result = asyncio.run(StubPartModel().produce(request))
    assert isinstance(result, Err)
    assert result.error.code == "missing_placement"


def test_accept_all_passes_candidate_through() -> None:
    request = _request(OrderType.QUEST)
    candidate = _produce(request)
    result = asyncio.run(AcceptAll().check(candidate, request, StubPartModel()))
    assert result == Ok(Checked(candidate=candidate, findings=()))


def test_stub_image_model_ref() -> None:
    part = _produce(_request(OrderType.CHARACTER)).part
    assert asyncio.run(StubImageModel().draw(part)) == Ok("stub://image/new-character")


def test_execution_policy_is_frozen() -> None:
    policy = ExecutionPolicy(critic_enabled=False, max_repeats=0, master_attempts=3)
    with pytest.raises(dataclasses.FrozenInstanceError):
        policy.max_repeats = 1  # type: ignore[misc]


def test_combat_without_enemies_is_error() -> None:
    request = _request(OrderType.COMBAT)
    request = dataclasses.replace(request, slot=dataclasses.replace(request.slot, enemies=()))
    result = asyncio.run(StubPartModel().produce(request))
    assert isinstance(result, Err) and "enemies" in result.error.detail


def _quest(locations: tuple[PartId, ...], weight: int | None) -> Quest:
    request = _request(OrderType.QUEST)
    slot = dataclasses.replace(request.slot, locations=locations, weight=weight)
    part = _produce(dataclasses.replace(request, slot=slot)).part
    assert isinstance(part, Quest)
    return part


def test_main_line_only_on_through_quests() -> None:
    assert (_quest((LOC_A, LOC_B), None).through, _quest((LOC_A, LOC_B), None).main_line) == (True, True)
    assert (_quest((LOC_A,), None).through, _quest((LOC_A,), None).main_line) == (False, None)


def test_heavy_quest_gets_two_endings() -> None:
    assert len(_quest((LOC_A,), 2).paths_and_endings) == 1
    assert [len(_quest((LOC_A,), w).paths_and_endings) for w in (3, 4, 5)] == [2, 2, 2]


def _sub_location(weight: int | None, parent_weight: str) -> Candidate:
    request = _request(OrderType.SUB_LOCATION)
    truth = ((LevelId(LOC_A), _parent_items("settlement", parent_weight)),)
    slot = dataclasses.replace(request.slot, weight=weight)
    return _produce(dataclasses.replace(request, slot=slot, nearest_truth=truth))


def test_sub_location_inherits_parent_weight() -> None:
    candidate = _sub_location(None, "4")
    assert (candidate.part.weight, candidate.exceptions) == (4, ())
    assert _sub_location(4, "4").exceptions == ()


def test_sub_location_without_parent_weight_is_error() -> None:
    for parent_weight in (None, "heavy", "\u00b2"):
        request = _request(OrderType.SUB_LOCATION)
        truth = ((LevelId(LOC_A), _parent_items("settlement", parent_weight)),)
        result = asyncio.run(StubPartModel().produce(dataclasses.replace(request, nearest_truth=truth)))
        assert isinstance(result, Err) and result.error.code == "missing_parent_weight"


def test_sub_location_inherits_parent_kind_and_needs_it() -> None:
    request = _request(OrderType.SUB_LOCATION)
    assert _produce(request).part.kind is LocationKind.ADVENTURE
    for kind in (None, "castle"):
        truth = ((LevelId(LOC_A), _parent_items(kind, "2")),)
        result = asyncio.run(StubPartModel().produce(dataclasses.replace(request, nearest_truth=truth)))
        assert isinstance(result, Err) and result.error.code == "missing_parent_kind"


def test_regenerated_location_keeps_its_kind_and_weight() -> None:
    request = _request(OrderType.SUB_LOCATION)
    existing = _produce(request)
    kept = dataclasses.replace(existing.part, kind=LocationKind.SETTLEMENT, weight=5)
    again = _produce(dataclasses.replace(request, existing=dataclasses.replace(existing, part=kept)))
    assert (again.part.kind, again.part.weight, again.exceptions) == (LocationKind.SETTLEMENT, 5, ())
    explicit = dataclasses.replace(request, slot=dataclasses.replace(request.slot, weight=2))
    again = _produce(dataclasses.replace(explicit, existing=dataclasses.replace(existing, part=kept)))
    assert (again.part.kind, again.part.weight, again.exceptions) == (LocationKind.SETTLEMENT, 2, ())
    explicit = dataclasses.replace(request, slot=dataclasses.replace(request.slot, weight=3))
    again = _produce(dataclasses.replace(explicit, existing=dataclasses.replace(existing, part=kept)))
    declared = TruthException(LevelId("new-sub_location"), "weight", "3", ExceptionSource.MASTER_DECLARED, False)
    assert (again.part.kind, again.part.weight, again.exceptions) == (LocationKind.SETTLEMENT, 3, (declared,))


def test_sub_location_weight_differing_from_parent_is_master_declared() -> None:
    candidate = _sub_location(2, "4")
    assert candidate.part.weight == 2
    assert candidate.exceptions == (
        TruthException(LevelId("new-sub_location"), "weight", "2", ExceptionSource.MASTER_DECLARED, False),
    )


def _structural_parent(slot: PartSlot, world: PartId) -> LevelId | None:
    match slot.part_type:
        case OrderType.WORLD_MAP:
            return None
        case OrderType.REGION:
            return LevelId(world)
        case OrderType.LOCATION:
            return LevelId(slot.region)
        case _:
            return LevelId(slot.parent_location)


def _stub_adventure(spec: AdventureSpec) -> Adventure:
    planned = plan_parts(spec)
    assert isinstance(planned, Ok), planned
    slots = planned.value
    world = slots[0].part_id
    parts: list[Part] = []
    clusters: list[TruthCluster] = []
    exceptions: list[TruthException] = []
    built = build_skeleton(
        skeleton_seed("probe"), {slot.part_id: slot.locations for slot in slots if slot.part_type is OrderType.REGION}
    )
    assert isinstance(built, Ok), built
    skeleton = built.value
    map_items = tuple(
        ResolvedItem(f.key, f.value, LevelId(world), None) for f in topology_facts(baseline_topology(skeleton))
    )
    for slot in slots:
        nearest = ((LevelId(world), map_items),) if slot.part_type in (OrderType.WORLD_MAP, OrderType.REGION) else ()
        if slot.part_type is OrderType.SUB_LOCATION:
            adventure = Adventure(
                AdventureId("probe"), spec, tuple(parts), tuple(clusters), tuple(exceptions), (), (), 0, (), skeleton
            )
            resolved = TruthResolver(adventure, committed_locations(adventure)).effective_truth(LevelId(slot.parent_location))
            assert isinstance(resolved, Ok), resolved
            nearest = ((LevelId(slot.parent_location), resolved.value),)
        request = PartRequest(AdventureId("probe"), spec.language, slot, nearest, (), ())
        candidate = _produce(request)
        parts.append(candidate.part)
        exceptions.extend(candidate.exceptions)
        if slot.part_type in LEVEL_TYPES:
            clusters.append(TruthCluster(LevelId(slot.part_id), _structural_parent(slot, world), candidate.own_facts))
    images = tuple(ImageSlot(pid, f"stub://image/{pid}") for pid in sorted(image_set(spec, slots)))
    return Adventure(AdventureId("probe"), spec, tuple(parts), tuple(clusters), tuple(exceptions), (), (), 0, images, skeleton)


PROBE_SPECS = {
    "generation_spec": generation_spec(image_requests=()),
    "generation_spec_character_image": generation_spec(),
    "no_location_images": generation_spec(image_requests=(), location_images=False),
    "sub_location_weight_declared": generation_spec(
        image_requests=(),
        node_inputs=(NodeInput(PartId("sub_location-1"), NodeMode.AUTO, None, 3),),
    ),
    "sub_location_inherits_heavy_parent": generation_spec(
        image_requests=(),
        node_inputs=(NodeInput(PartId("location-1"), NodeMode.AUTO, None, 4),),
    ),
    "skirmishes_without_combats": AdventureSpec(
        language="ru", order=(PartOrder(OrderType.COMBAT, 0), PartOrder(OrderType.BESTIARY, 3))
    ),
}


@pytest.mark.parametrize("name", list(PROBE_SPECS))
def test_full_stub_adventure_validates(name: str) -> None:
    adventure = _stub_adventure(PROBE_SPECS[name])
    violations = validate(adventure)
    if name == "sub_location_inherits_heavy_parent":
        assert {p.id: p.weight for p in adventure.parts if isinstance(p, Location)}["sub_location-1"] == 4
        assert adventure.exceptions == ()
    assert violations == ()


@pytest.mark.parametrize("part_type", list(OrderType))
def test_stub_critic_flags_a_marker_wish_once_for_every_part_type_and_not_once_corrected(part_type: OrderType) -> None:
    place = PartId(f"new-{part_type}")
    request = dataclasses.replace(_request(part_type), wishes=(Wish("w-own", place, "Тракт !противоречие"),))
    critic = StubCritic("!противоречие")
    [finding] = asyncio.run(critic.review(_produce(request), request)).value
    assert finding.target == MarkTarget(place, None)
    fixed = dataclasses.replace(request, instructions=(finding,))
    assert asyncio.run(critic.review(_produce(fixed), fixed)) == Ok(())
