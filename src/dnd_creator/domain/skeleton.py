from __future__ import annotations

import hashlib
import math
import re
import random
from collections import Counter
from collections.abc import Collection, Iterable, Iterator, Mapping
from dataclasses import dataclass
from enum import StrEnum
from typing import TYPE_CHECKING

from dnd_creator.domain.result import Err, Ok, Result
from dnd_creator.domain.truth import TruthException, TruthItem

if TYPE_CHECKING:
    from dnd_creator.domain.model import PartId

MIN_BLOCK_SIDE = 3
MAX_ROAD_DEGREE = 4
EXTRA_EDGE_PROPOSALS = 8
CANONICAL_INT = re.compile(r"0|-?[1-9][0-9]*")
POSITIVE_INT = re.compile(r"[1-9][0-9]*")
MAP_PREFIX = "map."
ROAD_PREFIX = "map.road."
CELL_PREFIX = "map.cell."
NEIGHBOUR_PREFIX = "map.neighbour."
PAIR_SEPARATOR = "~"
ROAD_REMOVED = "none"
NEIGHBOUR_VALUE = "yes"

type Point = tuple[int, int]
type Pair = tuple[PartId, PartId]


class Compass(StrEnum):
    E = "E"
    NE = "NE"
    N = "N"
    NW = "NW"
    W = "W"
    SW = "SW"
    S = "S"
    SE = "SE"


@dataclass(frozen=True, slots=True)
class RegionCell:
    region: PartId
    x: int
    y: int


@dataclass(frozen=True, slots=True)
class LocationPoint:
    location: PartId
    x: int
    y: int


@dataclass(frozen=True, slots=True)
class SkeletonRoad:
    a: PartId
    b: PartId


@dataclass(frozen=True, slots=True)
class MapSkeleton:
    block_side: int
    cells: tuple[RegionCell, ...]
    points: tuple[LocationPoint, ...]
    roads: tuple[SkeletonRoad, ...]


@dataclass(frozen=True, slots=True)
class RoadKey:
    a: PartId
    b: PartId


@dataclass(frozen=True, slots=True)
class CellKey:
    region: PartId


@dataclass(frozen=True, slots=True)
class RoadGeometry:
    direction: Compass
    days: int


@dataclass(frozen=True, slots=True)
class Topology:
    cells: Mapping[PartId, Point]
    roads: Mapping[Pair, RoadGeometry]
    neighbours: frozenset[Pair]


def skeleton_seed(adventure_id: str) -> str:
    return hashlib.sha256(adventure_id.encode()).hexdigest()


def block_side(locations_by_region: Mapping[PartId, tuple[PartId, ...]]) -> int:
    most = max((len(locations) for locations in locations_by_region.values()), default=0)
    side = max(MIN_BLOCK_SIDE, math.isqrt(most - 1) + 1 if most > 0 else 0)
    return side if side % 2 else side + 1


def canonical(a: PartId, b: PartId) -> Pair:
    return (a, b) if a < b else (b, a)


def road_geometry(a: Point, b: Point, side: int) -> RoadGeometry:
    dx, dy = b[0] - a[0], b[1] - a[1]
    sector = round(math.atan2(dy, dx) / (math.pi / 4)) % 8
    return RoadGeometry(tuple(Compass)[sector], max(1, math.ceil(max(abs(dx), abs(dy)) / side)))


def build_skeleton(seed: str, locations_by_region: Mapping[PartId, tuple[PartId, ...]]) -> Result[MapSkeleton, list[str]]:
    errors = _membership_errors(locations_by_region)
    if errors:
        return Err(errors)
    rng = random.Random(seed)
    side = block_side(locations_by_region)
    cells = tuple(RegionCell(region, x, y) for region, (x, y) in zip(locations_by_region, _spiral(), strict=False))
    points: list[LocationPoint] = []
    for cell in cells:
        slots = rng.sample(range(side * side), len(locations_by_region[cell.region]))
        placed = sorted(zip(slots, locations_by_region[cell.region], strict=True))
        points.extend(
            LocationPoint(location, cell.x * side + slot % side, cell.y * side + slot // side) for slot, location in placed
        )
    roads = {canonical(a.location, b.location) for a, b in zip(points, points[1:], strict=False)}
    by_block: dict[Point, list[LocationPoint]] = {}
    for point in points:
        by_block.setdefault((point.x // side, point.y // side), []).append(point)
    degree: dict[PartId, int] = {}
    for a, b in roads:
        degree[a] = degree.get(a, 0) + 1
        degree[b] = degree.get(b, 0) + 1
    extra = 0
    for _ in range(EXTRA_EDGE_PROPOSALS * (len(points) // 4)):
        if extra == len(points) // 4:
            break
        point = rng.choice(points)
        block = by_block.get((point.x // side + rng.randint(-1, 1), point.y // side + rng.randint(-1, 1)))
        if not block:
            continue
        other = rng.choice(block)
        if other.location == point.location or max(abs(point.x - other.x), abs(point.y - other.y)) > side:
            continue
        pair = canonical(point.location, other.location)
        a, b = pair
        if pair not in roads and degree[a] < MAX_ROAD_DEGREE and degree[b] < MAX_ROAD_DEGREE:
            roads.add(pair)
            degree[a] += 1
            degree[b] += 1
            extra += 1
    return Ok(MapSkeleton(side, cells, tuple(points), tuple(SkeletonRoad(a, b) for a, b in sorted(roads))))


def baseline_topology(skeleton: MapSkeleton) -> Topology:
    points = {point.location: (point.x, point.y) for point in skeleton.points}
    cells = {cell.region: (cell.x, cell.y) for cell in skeleton.cells}
    roads = {
        (road.a, road.b): road_geometry(points[road.a], points[road.b], skeleton.block_side) for road in skeleton.roads
    }
    return Topology(cells, roads, _neighbours(cells))


def topology_facts(topology: Topology) -> tuple[TruthItem, ...]:
    facts = [
        *(TruthItem(_pair_key(ROAD_PREFIX, pair), _road_value(road)) for pair, road in topology.roads.items()),
        *(TruthItem(f"{CELL_PREFIX}{region}", f"{x},{y}") for region, (x, y) in topology.cells.items()),
        *(TruthItem(_pair_key(NEIGHBOUR_PREFIX, pair), NEIGHBOUR_VALUE) for pair in topology.neighbours),
    ]
    return tuple(sorted(facts, key=lambda item: item.key))


def topology_keys(topology: Topology) -> frozenset[str]:
    return frozenset((
        *(_pair_key(ROAD_PREFIX, pair) for pair in topology.roads),
        *(f"{CELL_PREFIX}{region}" for region in topology.cells),
        *(_pair_key(NEIGHBOUR_PREFIX, pair) for pair in topology.neighbours),
    ))


def parse_map_key(key: str) -> RoadKey | CellKey | None:
    """The one reader of map fact keys: a canonical road pair or a region cell; anything else is None."""
    if key.startswith(ROAD_PREFIX):
        pair = _parse_pair(key[len(ROAD_PREFIX) :])
        return RoadKey(*pair) if pair is not None else None
    if key.startswith(CELL_PREFIX) and len(key) > len(CELL_PREFIX):
        return CellKey(_part_id(key[len(CELL_PREFIX) :]))
    return None


def map_facts(
    skeleton: MapSkeleton, world_exceptions: Iterable[TruthException], allowed: Collection[str]
) -> Result[tuple[TruthItem, ...], list[str]]:
    """Baseline road and cell facts (exceptions override them in the cascade) with neighbours of the effective cells."""
    match checked_baseline(skeleton):
        case Err() as failure:
            return failure
        case Ok(value=baseline):
            pass
    match apply_map_exceptions(baseline, world_exceptions, allowed):
        case Err() as failure:
            return failure
        case Ok(value=effective):
            return Ok(topology_facts(Topology(baseline.cells, baseline.roads, effective.neighbours)))


def checked_baseline(skeleton: MapSkeleton) -> Result[Topology, list[str]]:
    structural = _structural_errors(skeleton)
    return Err(structural) if structural else Ok(baseline_topology(skeleton))


def effective_topology(
    skeleton: MapSkeleton, exceptions: Iterable[TruthException], allowed: Collection[str]
) -> Result[Topology, list[str]]:
    """Apply world-level map exceptions to the baseline; non-map exceptions are ignored."""
    match checked_baseline(skeleton):
        case Err() as failure:
            return failure
        case Ok(value=baseline):
            return apply_map_exceptions(baseline, exceptions, allowed)


def apply_map_exceptions(
    baseline: Topology, exceptions: Iterable[TruthException], allowed: Collection[str]
) -> Result[Topology, list[str]]:
    """A road exception may name only allowed ids: the planned locations, sub-locations included."""
    cells = dict(baseline.cells)
    roads = dict(baseline.roads)
    errors: list[str] = []
    for exception in exceptions:
        key, value = exception.item_key, exception.value
        match parse_map_key(key):
            case RoadKey(a=a, b=b) if a not in allowed or b not in allowed:
                unknown = a if a not in allowed else b
                errors.append(f"{key!r} names {unknown!r}, which is not a planned location")
            case RoadKey(a=a, b=b) if value == ROAD_REMOVED:
                if roads.pop((a, b), None) is None:
                    errors.append(f"{key!r} removes a road the map does not have")
            case RoadKey(a=a, b=b):
                geometry = _parse_road_value(value)
                if geometry is None:
                    errors.append(f"{key!r}: malformed road value {value!r}")
                else:
                    roads[(a, b)] = geometry
            case CellKey(region=region):
                cell = _parse_cell(value)
                if region not in cells:
                    errors.append(f"{key!r}: unknown region {region!r}")
                elif cell is None:
                    errors.append(f"{key!r}: malformed cell value {value!r}")
                else:
                    cells[region] = cell
            case None if key.startswith(ROAD_PREFIX):
                errors.append(f"malformed road key {key!r}")
            case None if key.startswith(MAP_PREFIX):
                errors.append(f"{key!r} is not an overridable map key")
            case None:
                pass
    if errors:
        return Err(errors)
    return Ok(Topology(cells, roads, _neighbours(cells)))


def _structural_errors(skeleton: MapSkeleton) -> list[str]:
    if skeleton.block_side < 1:
        return [f"block side {skeleton.block_side} is not positive"]
    points = {point.location for point in skeleton.points}
    return [f"road {road.a!r}~{road.b!r} has an endpoint without a point" for road in skeleton.roads
            if road.a not in points or road.b not in points]  # fmt: skip


def skeleton_errors(
    skeleton: MapSkeleton, regions: Iterable[PartId], top_locations: Iterable[PartId], skipped: Iterable[PartId]
) -> list[str]:
    """Baseline geometry checks against the committed parts; membership is not checked. Points stand for top-level
    locations only; a point of a skipped part (one already reported as broken) is not reported again."""
    region_set, skipped_set = set(regions), set(skipped)
    top_set = set(top_locations) - skipped_set
    location_set = top_set | skipped_set
    cells = Counter(cell.region for cell in skeleton.cells)
    points = Counter(point.location for point in skeleton.points)
    errors = [f"region {region!r} has no cell" for region in sorted(region_set - cells.keys())]
    errors += [f"location {location!r} has no point" for location in sorted(top_set - points.keys())]
    errors += [f"cell of unknown region {region!r}" for region in sorted(cells.keys() - region_set)]
    errors += [
        f"point of {location!r}, which is not a top-level location" for location in sorted(points.keys() - location_set)
    ]
    errors += [f"region {region!r} has {seen} cells" for region, seen in cells.items() if seen > 1]
    cell_at = Counter((cell.x, cell.y) for cell in skeleton.cells)
    errors += [f"{seen} regions share cell {at}" for at, seen in cell_at.items() if seen > 1]
    errors += [
        f"location {location!r} has {seen} points"
        for location, seen in points.items()
        if seen > 1 and location not in skipped_set
    ]
    coordinates = Counter((point.x, point.y) for point in skeleton.points)
    errors += [f"{seen} locations share point {at}" for at, seen in coordinates.items() if seen > 1]
    errors += [f"road {road.a!r}~{road.b!r} is not canonical" for road in skeleton.roads if not road.a < road.b]
    pairs = [(road.a, road.b) for road in skeleton.roads]
    errors += [f"road {a!r}~{b!r} references a non-location" for a, b in pairs if a not in location_set or b not in location_set]
    if not errors and not _connected(points.keys(), pairs):
        errors.append("roads do not connect every location")
    return errors


def _membership_errors(locations_by_region: Mapping[PartId, tuple[PartId, ...]]) -> list[str]:
    seen: set[str] = set()
    errors: list[str] = []
    for region, locations in locations_by_region.items():
        for location in locations:
            if location in seen:
                errors.append(f"location {location!r} placed twice (region {region!r})")
            seen.add(location)
    return errors


def _spiral() -> Iterator[Point]:
    x = y = 0
    yield x, y
    step = 1
    while True:
        for dx, dy, length in ((1, 0, step), (0, 1, step), (-1, 0, step + 1), (0, -1, step + 1)):
            for _ in range(length):
                x, y = x + dx, y + dy
                yield x, y
        step += 2


def _neighbours(cells: Mapping[PartId, Point]) -> frozenset[Pair]:
    at: dict[Point, list[PartId]] = {}
    for region, cell in cells.items():
        at.setdefault(cell, []).append(region)
    found: set[Pair] = set()
    for region, (x, y) in cells.items():
        for near in ((x + 1, y), (x, y + 1)):
            found.update(canonical(region, other) for other in at.get(near, ()))
    return frozenset(found)


def _connected(nodes: Iterable[PartId], pairs: list[Pair]) -> bool:
    remaining = set(nodes)
    if not remaining:
        return True
    links: dict[PartId, list[PartId]] = {}
    for a, b in pairs:
        links.setdefault(a, []).append(b)
        links.setdefault(b, []).append(a)
    stack = [next(iter(remaining))]
    remaining.discard(stack[0])
    while stack:
        for other in links.get(stack.pop(), ()):
            if other in remaining:
                remaining.discard(other)
                stack.append(other)
    return not remaining


def _pair_key(prefix: str, pair: Pair) -> str:
    return f"{prefix}{pair[0]}{PAIR_SEPARATOR}{pair[1]}"


def _road_value(road: RoadGeometry) -> str:
    return f"dir={road.direction.value};days={road.days}"


def _part_id(value: str) -> PartId:
    from dnd_creator.domain.model import PartId

    return PartId(value)


def _parse_pair(text: str) -> Pair | None:
    parts = text.split(PAIR_SEPARATOR)
    if len(parts) != 2 or not all(parts) or not parts[0] < parts[1]:
        return None
    return _part_id(parts[0]), _part_id(parts[1])


def _parse_road_value(value: str) -> RoadGeometry | None:
    fields = value.split(";")
    if len(fields) != 2 or not fields[0].startswith("dir=") or not fields[1].startswith("days="):
        return None
    direction, days = fields[0][len("dir=") :], fields[1][len("days=") :]
    if direction not in Compass.__members__ or POSITIVE_INT.fullmatch(days) is None:
        return None
    return RoadGeometry(Compass(direction), int(days))


def _parse_cell(value: str) -> Point | None:
    parts = value.split(",")
    if len(parts) != 2 or not all(CANONICAL_INT.fullmatch(part) for part in parts):
        return None
    return int(parts[0]), int(parts[1])
