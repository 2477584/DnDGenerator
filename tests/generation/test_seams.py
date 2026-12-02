import asyncio
import dataclasses

import pytest

from dnd_creator.domain import (
    AdventureId,
    BestiaryEntry,
    Character,
    Combat,
    Description,
    Err,
    Event,
    Finding,
    FindingAxis,
    Item,
    Location,
    MarkTarget,
    NodeMode,
    Ok,
    OrderType,
    PartId,
    Quest,
    Region,
    Wish,
    WorldMap,
)
from dnd_creator.generation import (
    AcceptAll,
    Candidate,
    Checked,
    ExecutionPolicy,
    PartRequest,
    PartSlot,
    StubImageModel,
    StubPartModel,
)

LOC_A = PartId("loc-a")
LOC_B = PartId("loc-b")
REGION = PartId("region-1")

SLOT_PLACEMENT: dict[OrderType, tuple[type, dict[str, object]]] = {
    OrderType.WORLD_MAP: (WorldMap, {"places": (REGION, LOC_A, LOC_B)}),
    OrderType.REGION: (Region, {"locations": (LOC_A, LOC_B)}),
    OrderType.LOCATION: (Location, {"region": REGION}),
    OrderType.SUB_LOCATION: (Location, {"parent_location": LOC_A}),
    OrderType.QUEST: (Quest, {"locations": (LOC_A, LOC_B)}),
    OrderType.CHARACTER: (Character, {"location": LOC_A}),
    OrderType.COMBAT: (Combat, {"location": LOC_B}),
    OrderType.BESTIARY: (BestiaryEntry, {"encountered_in": (LOC_B,)}),
    OrderType.ITEM: (Item, {"holder": LOC_A}),
    OrderType.EVENT: (Event, {"location": LOC_A}),
}
LEVELS = {OrderType.WORLD_MAP, OrderType.REGION, OrderType.LOCATION, OrderType.SUB_LOCATION}


def _request(part_type: OrderType, instructions: tuple[Finding | Wish, ...] = ()) -> PartRequest:
    slot = PartSlot(
        part_type=part_type,
        part_id=PartId(f"new-{part_type}"),
        weight=None,
        mode=NodeMode.AUTO,
        refinement=None,
        **SLOT_PLACEMENT[part_type][1],
    )
    return PartRequest(
        adventure_id=AdventureId("adv-1"),
        language="ru",
        slot=slot,
        nearest_truth=(),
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
    assert bool(candidate.own_facts) == (part_type in LEVELS)
    for name, value in placement.items():
        if part_type is OrderType.LOCATION:
            assert candidate.part.parent_location is None
        else:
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
