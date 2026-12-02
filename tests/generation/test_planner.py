from dnd_creator.domain import (
    AdventureSpec,
    Err,
    NodeInput,
    NodeMode,
    Ok,
    OrderType,
    PartId,
    PartOrder,
    RefinementDepth,
    base_spec,
)
from dnd_creator.generation import PartSlot
from dnd_creator.generation.planner import DEFAULT_COUNTS, TOP_DOWN, part_id, plan_parts


def _spec(*orders: PartOrder, node_inputs: tuple[NodeInput, ...] = ()) -> AdventureSpec:
    return AdventureSpec(language="ru", order=orders, node_inputs=node_inputs)


def _plan(spec: AdventureSpec) -> tuple[PartSlot, ...]:
    result = plan_parts(spec)
    assert isinstance(result, Ok), result
    return result.value


def _count(slots: tuple[PartSlot, ...], order_type: OrderType) -> int:
    return sum(1 for s in slots if s.part_type is order_type)


def _errors(spec: AdventureSpec) -> list[str]:
    result = plan_parts(spec)
    assert isinstance(result, Err), result
    return result.error


def test_part_id_rule() -> None:
    assert part_id(OrderType.SUB_LOCATION, 1) == PartId("sub_location-1")
    assert part_id(OrderType.QUEST, 12) == PartId("quest-12")


def test_explicit_counts_and_unordered_types_take_defaults() -> None:
    slots = _plan(_spec(PartOrder(OrderType.LOCATION, 3), PartOrder(OrderType.QUEST, 2)))
    assert _count(slots, OrderType.LOCATION) == 3
    assert _count(slots, OrderType.QUEST) == 2
    assert _count(slots, OrderType.CHARACTER) == DEFAULT_COUNTS[OrderType.CHARACTER]


def test_none_takes_default_and_zero_means_none() -> None:
    slots = _plan(_spec(PartOrder(OrderType.CHARACTER, None), PartOrder(OrderType.COMBAT, 0)))
    assert _count(slots, OrderType.CHARACTER) == 2
    assert _count(slots, OrderType.COMBAT) == 0


def test_all_defaults() -> None:
    slots = _plan(_spec())
    assert {t: _count(slots, t) for t in TOP_DOWN} == DEFAULT_COUNTS


def test_ids_are_allocated_per_type_from_one() -> None:
    slots = _plan(_spec(PartOrder(OrderType.LOCATION, 3)))
    locations = [s.part_id for s in slots if s.part_type is OrderType.LOCATION]
    assert locations == ["location-1", "location-2", "location-3"]
    assert len({s.part_id for s in slots}) == len(slots)


def test_top_down_order() -> None:
    slots = _plan(_spec())
    expected = [
        "world_map", "region", "location", "location", "sub_location", "quest",
        "character", "character", "combat", "bestiary", "item", "event",
    ]
    assert [s.part_type for s in slots] == expected


def test_placement_round_robin() -> None:
    slots = _plan(
        _spec(
            PartOrder(OrderType.REGION, 2),
            PartOrder(OrderType.LOCATION, 3),
            PartOrder(OrderType.SUB_LOCATION, 2),
            PartOrder(OrderType.QUEST, 3),
        )
    )
    by_id = {s.part_id: s for s in slots}
    assert by_id[PartId("world_map-1")].places == (
        "region-1", "region-2", "location-1", "location-2", "location-3",
    )
    assert by_id[PartId("region-1")].locations == ("location-1", "location-3")
    assert by_id[PartId("region-2")].locations == ("location-2",)
    assert [by_id[PartId(f"location-{n}")].region for n in (1, 2, 3)] == ["region-1", "region-2", "region-1"]
    assert by_id[PartId("sub_location-2")].parent_location == "location-2"
    assert by_id[PartId("quest-1")].locations == ("location-1", "location-2")
    assert by_id[PartId("quest-3")].locations == ("location-3", "location-1")
    assert by_id[PartId("character-2")].location == "location-2"
    assert by_id[PartId("world_map-1")].locations == ("location-1", "location-2", "location-3")
    assert by_id[PartId("combat-1")].enemies == ("bestiary-1",)
    assert by_id[PartId("bestiary-1")].encountered_in == ("combat-1",)
    assert by_id[PartId("item-1")].holder == "location-1"
    assert by_id[PartId("event-1")].location == "location-1"


def test_quest_spans_one_location_when_only_one_exists() -> None:
    slots = _plan(_spec(PartOrder(OrderType.LOCATION, 1)))
    quest = next(s for s in slots if s.part_type is OrderType.QUEST)
    assert quest.locations == ("location-1",)


def test_parent_ordered_zero_is_conflict() -> None:
    errors = _errors(_spec(PartOrder(OrderType.LOCATION, 0), PartOrder(OrderType.SUB_LOCATION, 1)))
    assert any("sub_location needs location" in e for e in errors)
    errors = _errors(_spec(PartOrder(OrderType.REGION, 0)))
    assert any("location needs region" in e for e in errors)


def test_zero_children_with_zero_parent_is_fine() -> None:
    zero = tuple(PartOrder(t, 0) for t in TOP_DOWN if t is not OrderType.WORLD_MAP)
    slots = _plan(_spec(*zero))
    assert [s.part_type for s in slots] == [OrderType.WORLD_MAP]


def test_world_map_count_must_be_one() -> None:
    for count in (0, 2):
        errors = _errors(_spec(PartOrder(OrderType.WORLD_MAP, count)))
        assert any(f"world_map count must be exactly 1, got {count}" in e for e in errors)
    assert _count(_plan(_spec(PartOrder(OrderType.WORLD_MAP, 1))), OrderType.WORLD_MAP) == 1


def test_duplicate_and_negative_orders_are_errors() -> None:
    errors = _errors(_spec(PartOrder(OrderType.QUEST, 1), PartOrder(OrderType.QUEST, 2)))
    assert any("more than once" in e for e in errors)
    errors = _errors(_spec(PartOrder(OrderType.QUEST, -1)))
    assert any("negative" in e for e in errors)


def test_node_inputs_applied() -> None:
    node = NodeInput(part_id(OrderType.LOCATION, 2), NodeMode.FROZEN, RefinementDepth.MAIN_LINES, 5)
    slots = _plan(_spec(node_inputs=(node,)))
    slot = next(s for s in slots if s.part_id == "location-2")
    assert (slot.mode, slot.refinement, slot.weight) == (NodeMode.FROZEN, RefinementDepth.MAIN_LINES, 5)
    other = next(s for s in slots if s.part_id == "location-1")
    assert (other.mode, other.refinement, other.weight) == (NodeMode.AUTO, None, None)


def test_duplicate_node_input_is_error() -> None:
    node = NodeInput(part_id(OrderType.QUEST, 1), NodeMode.FROZEN, None, None)
    assert any("more than once" in e for e in _errors(_spec(node_inputs=(node, node))))


def test_unknown_node_input_is_error() -> None:
    node = NodeInput(PartId("location-9"), NodeMode.FROZEN, None, None)
    assert any("location-9" in e for e in _errors(_spec(node_inputs=(node,))))


def test_base_spec_plans() -> None:
    slots = _plan(base_spec())
    assert _count(slots, OrderType.SUB_LOCATION) == 1


def _by_id(*orders: PartOrder) -> dict[PartId, PartSlot]:
    return {s.part_id: s for s in _plan(_spec(*orders))}


def _back_links_consistent(by_id: dict[PartId, PartSlot]) -> None:
    naming = {
        (host.part_id, beast)
        for host in by_id.values()
        for beast in host.enemies + host.skirmishes
    }
    listed = {
        (host, slot.part_id)
        for slot in by_id.values()
        if slot.part_type is OrderType.BESTIARY
        for host in slot.encountered_in
    }
    assert naming == listed


def test_enemy_wiring_with_combats_wraps_to_the_larger_count() -> None:
    by_id = _by_id(PartOrder(OrderType.COMBAT, 3), PartOrder(OrderType.BESTIARY, 2))
    assert [by_id[part_id(OrderType.COMBAT, n)].enemies for n in (1, 2, 3)] == [
        ("bestiary-1",), ("bestiary-2",), ("bestiary-1",),
    ]
    assert by_id[PartId("bestiary-1")].encountered_in == ("combat-1", "combat-3")
    assert all(not s.skirmishes for s in by_id.values())
    _back_links_consistent(by_id)
    by_id = _by_id(PartOrder(OrderType.COMBAT, 1), PartOrder(OrderType.BESTIARY, 3))
    assert by_id[PartId("combat-1")].enemies == ("bestiary-1", "bestiary-2", "bestiary-3")
    assert sum(1 for s in by_id.values() if s.part_type is OrderType.BESTIARY) == 3
    _back_links_consistent(by_id)


def test_enemy_wiring_without_combats_uses_locations_as_skirmishes() -> None:
    by_id = _by_id(PartOrder(OrderType.COMBAT, 0), PartOrder(OrderType.BESTIARY, 1))
    assert by_id[PartId("location-1")].skirmishes == ("bestiary-1",)
    assert by_id[PartId("location-2")].skirmishes == ("bestiary-1",)
    assert by_id[PartId("sub_location-1")].skirmishes == ("bestiary-1",)
    assert by_id[PartId("bestiary-1")].encountered_in == ("location-1", "location-2", "sub_location-1")
    _back_links_consistent(by_id)


def test_no_bestiary_means_no_wiring() -> None:
    by_id = _by_id(PartOrder(OrderType.COMBAT, 0), PartOrder(OrderType.BESTIARY, 0))
    assert all(not (s.enemies or s.skirmishes or s.encountered_in) for s in by_id.values())


def test_combat_without_bestiary_is_error() -> None:
    errors = _errors(_spec(PartOrder(OrderType.COMBAT, 1), PartOrder(OrderType.BESTIARY, 0)))
    assert any("combat needs bestiary" in e for e in errors)


def test_bestiary_without_any_host_is_error() -> None:
    zero = tuple(PartOrder(t, 0) for t in TOP_DOWN if t not in (OrderType.WORLD_MAP, OrderType.BESTIARY))
    errors = _errors(_spec(*zero, PartOrder(OrderType.BESTIARY, 1)))
    assert any("bestiary needs a combat or a location" in e for e in errors)


def test_quests_and_characters_always_placed() -> None:
    for count in (1, 2, 3):
        slots = _plan(_spec(PartOrder(OrderType.LOCATION, count), PartOrder(OrderType.CHARACTER, 3)))
        assert all(s.locations for s in slots if s.part_type is OrderType.QUEST)
        assert all(s.location is not None for s in slots if s.part_type is OrderType.CHARACTER)
