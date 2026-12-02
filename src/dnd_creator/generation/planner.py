from dataclasses import replace

from dnd_creator.domain.model import AdventureSpec, NodeMode, OrderType, PartId
from dnd_creator.domain.result import Err, Ok, Result
from dnd_creator.generation.ports import PartSlot

TOP_DOWN: tuple[OrderType, ...] = (
    OrderType.WORLD_MAP,
    OrderType.REGION,
    OrderType.LOCATION,
    OrderType.SUB_LOCATION,
    OrderType.QUEST,
    OrderType.CHARACTER,
    OrderType.COMBAT,
    OrderType.BESTIARY,
    OrderType.ITEM,
    OrderType.EVENT,
)

DEFAULT_COUNTS: dict[OrderType, int] = {
    OrderType.WORLD_MAP: 1,
    OrderType.REGION: 1,
    OrderType.LOCATION: 2,
    OrderType.SUB_LOCATION: 1,
    OrderType.QUEST: 1,
    OrderType.CHARACTER: 2,
    OrderType.COMBAT: 1,
    OrderType.BESTIARY: 1,
    OrderType.ITEM: 1,
    OrderType.EVENT: 1,
}

PLACEMENT_PARENT: dict[OrderType, OrderType] = {
    OrderType.LOCATION: OrderType.REGION,
    OrderType.SUB_LOCATION: OrderType.LOCATION,
    OrderType.QUEST: OrderType.LOCATION,
    OrderType.CHARACTER: OrderType.LOCATION,
    OrderType.COMBAT: OrderType.LOCATION,
    OrderType.ITEM: OrderType.LOCATION,
    OrderType.EVENT: OrderType.LOCATION,
}


def part_id(order_type: OrderType, n: int) -> PartId:
    return PartId(f"{order_type}-{n}")


def _counts(spec: AdventureSpec) -> Result[dict[OrderType, int], list[str]]:
    given: dict[OrderType, int | None] = {}
    errors: list[str] = []
    for order in spec.order:
        if order.part_type in given:
            errors.append(f"{order.part_type} ordered more than once")
            continue
        if order.count is not None and order.count < 0:
            errors.append(f"{order.part_type} count {order.count} is negative")
        given[order.part_type] = order.count
    counts = {t: given[t] if given.get(t) is not None else DEFAULT_COUNTS[t] for t in TOP_DOWN}
    if counts[OrderType.WORLD_MAP] != 1:
        errors.append(f"world_map count must be exactly 1, got {counts[OrderType.WORLD_MAP]}")
    for child, parent in PLACEMENT_PARENT.items():
        if counts[child] > 0 and counts[parent] == 0:
            errors.append(f"{child} needs {parent}, but {parent} is ordered 0")
    if counts[OrderType.COMBAT] > 0 and counts[OrderType.BESTIARY] == 0:
        errors.append("combat needs bestiary enemies, but bestiary is ordered 0")
    hosts = counts[OrderType.COMBAT] + counts[OrderType.LOCATION] + counts[OrderType.SUB_LOCATION]
    if counts[OrderType.BESTIARY] > 0 and hosts == 0:
        errors.append("bestiary needs a combat or a location to be encountered in, but none is ordered")
    return Err(errors) if errors else Ok(counts)


def _ids(order_type: OrderType, count: int) -> tuple[PartId, ...]:
    return tuple(part_id(order_type, n) for n in range(1, count + 1))


type Links = dict[PartId, tuple[PartId, ...]]


def _enemy_links(ids: dict[OrderType, tuple[PartId, ...]]) -> Links:
    """Stub-stage wiring, replaceable by the master's layout wishes (card C5): combat i % C meets bestiary
    i % B for i in range(max(C, B)); with no combats, locations and sub-locations host skirmishes instead."""
    beasts = ids[OrderType.BESTIARY]
    hosts = ids[OrderType.COMBAT] or ids[OrderType.LOCATION] + ids[OrderType.SUB_LOCATION]
    links: dict[PartId, list[PartId]] = {}
    if beasts and hosts:
        for i in range(max(len(hosts), len(beasts))):
            host, beast = hosts[i % len(hosts)], beasts[i % len(beasts)]
            links.setdefault(host, []).append(beast)
            links.setdefault(beast, []).append(host)
    return {pid: tuple(linked) for pid, linked in links.items()}


def _slot(order_type: OrderType, i: int, ids: dict[OrderType, tuple[PartId, ...]], links: Links) -> PartSlot:
    """Stub-stage layout: deterministic round-robin; replaceable by the master's layout wishes (card C5)."""
    pid = ids[order_type][i]
    slot = PartSlot(order_type, pid, weight=None, mode=NodeMode.AUTO, refinement=None)
    linked = links.get(pid, ())
    regions = ids[OrderType.REGION]
    locations = ids[OrderType.LOCATION]
    match order_type:
        case OrderType.WORLD_MAP:
            return replace(slot, places=regions + locations, locations=locations)
        case OrderType.REGION:
            return replace(slot, locations=locations[i :: len(regions)])
        case OrderType.LOCATION:
            return replace(slot, region=regions[i % len(regions)], skirmishes=linked)
        case OrderType.SUB_LOCATION:
            return replace(slot, parent_location=locations[i % len(locations)], skirmishes=linked)
        case OrderType.QUEST:
            span = min(2, len(locations))
            return replace(slot, locations=tuple(locations[(i + k) % len(locations)] for k in range(span)))
        case OrderType.BESTIARY:
            return replace(slot, encountered_in=linked)
        case OrderType.ITEM:
            return replace(slot, holder=locations[i % len(locations)])
        case OrderType.COMBAT:
            return replace(slot, location=locations[i % len(locations)], enemies=linked)
        case OrderType.CHARACTER | OrderType.EVENT:
            return replace(slot, location=locations[i % len(locations)])


def plan_parts(spec: AdventureSpec) -> Result[tuple[PartSlot, ...], list[str]]:
    match _counts(spec):
        case Err() as err:
            return err
        case Ok(counts):
            pass
    ids = {t: _ids(t, counts[t]) for t in TOP_DOWN}
    links = _enemy_links(ids)
    slots = {pid: _slot(t, i, ids, links) for t in TOP_DOWN for i, pid in enumerate(ids[t])}
    errors: list[str] = []
    seen: set[PartId] = set()
    for node_input in spec.node_inputs:
        if node_input.node in seen:
            errors.append(f"node input {node_input.node} given more than once")
            continue
        seen.add(node_input.node)
        slot = slots.get(node_input.node)
        if slot is None:
            errors.append(f"node input {node_input.node} matches no planned part")
            continue
        slots[node_input.node] = replace(
            slot, mode=node_input.mode, weight=node_input.weight, refinement=node_input.refinement
        )
    return Err(errors) if errors else Ok(tuple(slots.values()))
