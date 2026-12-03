import hashlib
from dataclasses import replace
from collections import Counter
from itertools import combinations

import pytest

from dnd_creator.domain import (
    Compass,
    Err,
    ExceptionSource,
    LevelId,
    MapSkeleton,
    Ok,
    PartId,
    RoadGeometry,
    Topology,
    TruthException,
    baseline_topology,
    build_skeleton,
    effective_topology,
    skeleton_seed,
    topology_facts,
)
from dnd_creator.domain.skeleton import CellKey, RoadKey, parse_map_key, skeleton_errors

WORLD = LevelId("world")


def _membership(*sizes: int) -> dict[PartId, tuple[PartId, ...]]:
    return {
        PartId(f"r{region}"): tuple(PartId(f"r{region}-l{index:02}") for index in range(size))
        for region, size in enumerate(sizes)
    }


NONTRIVIAL = _membership(5, 0, 12, 3, 1, 7)


def _build(seed: str, membership: dict[PartId, tuple[PartId, ...]]) -> MapSkeleton:
    built = build_skeleton(seed, membership)
    assert isinstance(built, Ok), built
    return built.value


def _connected(skeleton: MapSkeleton) -> bool:
    nodes = {point.location for point in skeleton.points}
    if not nodes:
        return True
    links: dict[str, set[str]] = {node: set() for node in nodes}
    for road in skeleton.roads:
        links[road.a].add(road.b)
        links[road.b].add(road.a)
    seen = {min(nodes)}
    stack = list(seen)
    while stack:
        for other in links[stack.pop()] - seen:
            seen.add(other)
            stack.append(other)
    return seen == nodes


def test_seed_is_sha256_of_adventure_id() -> None:
    assert skeleton_seed("adv-1") == hashlib.sha256(b"adv-1").hexdigest()
    assert skeleton_seed("adv-1") != skeleton_seed("adv-2")


def test_same_seed_is_identical_other_seed_differs() -> None:
    first = _build(skeleton_seed("adv-1"), NONTRIVIAL)
    assert _build(skeleton_seed("adv-1"), NONTRIVIAL) == first
    assert _build(skeleton_seed("adv-2"), NONTRIVIAL) != first


def test_nontrivial_skeleton_is_well_formed_connected_and_bounded() -> None:
    skeleton = _build(skeleton_seed("adv-1"), NONTRIVIAL)
    locations = [location for found in NONTRIVIAL.values() for location in found]
    assert skeleton_errors(skeleton, NONTRIVIAL, locations, ()) == []
    assert _connected(skeleton)
    degree = Counter(end for road in skeleton.roads for end in (road.a, road.b))
    assert max(degree.values()) <= 4
    locations = sum(len(found) for found in NONTRIVIAL.values())
    assert locations - 1 <= len(skeleton.roads) <= locations - 1 + locations // 4
    assert all(road.a < road.b for road in skeleton.roads)


def test_block_side_is_uniform_odd_and_blocks_do_not_overlap() -> None:
    membership = _membership(10, 11)
    skeleton = _build("s", membership)
    assert skeleton.block_side == 5
    cells = {cell.region: (cell.x, cell.y) for cell in skeleton.cells}
    assert cells == {"r0": (0, 0), "r1": (1, 0)}
    side = skeleton.block_side
    for point in skeleton.points:
        region = point.location.split("-")[0]
        assert (point.x // side, point.y // side) == cells[region]
    assert len({(point.x, point.y) for point in skeleton.points}) == 21


@pytest.mark.parametrize(("largest", "side"), [(0, 3), (1, 3), (9, 3), (10, 5), (25, 5), (26, 7)])
def test_block_side_formula(largest: int, side: int) -> None:
    assert _build("s", _membership(largest)).block_side == side


def test_regions_spiral_from_origin_and_empty_regions_keep_cells() -> None:
    skeleton = _build("s", _membership(0, 0, 0, 0, 0, 0, 0, 0, 0, 0))
    assert [(cell.x, cell.y) for cell in skeleton.cells] == [
        (0, 0), (1, 0), (1, 1), (0, 1), (-1, 1), (-1, 0), (-1, -1), (0, -1), (1, -1), (2, -1),
    ]  # fmt: skip
    assert skeleton.points == () and skeleton.roads == ()


def test_one_location_has_a_point_and_no_roads() -> None:
    skeleton = _build("s", _membership(1))
    assert len(skeleton.points) == 1 and skeleton.roads == ()


def test_two_locations_in_one_region_get_direction_and_days() -> None:
    skeleton = _build("s", _membership(2))
    topology = baseline_topology(skeleton)
    assert list(topology.roads) == [("r0-l00", "r0-l01")]
    road = topology.roads[(PartId("r0-l00"), PartId("r0-l01"))]
    at = {point.location: (point.x, point.y) for point in skeleton.points}
    assert at["r0-l00"][1] == at["r0-l01"][1] and at["r0-l00"][0] < at["r0-l01"][0]
    assert road.direction is Compass.E
    assert road.days == 1


def test_duplicate_location_is_err() -> None:
    assert isinstance(build_skeleton("s", {PartId("a"): (PartId("x"),), PartId("b"): (PartId("x"),)}), Err)


def test_neighbours_are_derived_from_grid_adjacency() -> None:
    topology = baseline_topology(_build("s", _membership(0, 0, 0)))
    assert topology.neighbours == {("r0", "r1"), ("r1", "r2")}


def test_facts_are_canonically_ordered_and_encoded() -> None:
    facts = topology_facts(baseline_topology(_build("s", _membership(2, 0))))
    keys = [fact.key for fact in facts]
    assert keys == sorted(keys)
    by_key = {fact.key: fact.value for fact in facts}
    assert by_key["map.cell.r0"] == "0,0" and by_key["map.cell.r1"] == "1,0"
    assert by_key["map.neighbour.r0~r1"] == "yes"
    assert by_key["map.road.r0-l00~r0-l01"].startswith("dir=")


def _exception(key: str, value: str, source: ExceptionSource = ExceptionSource.MASTER_DECLARED) -> TruthException:
    return TruthException(WORLD, key, value, source, False)


ALLOWED = frozenset({"r0-l00", "r0-l01", "r0-l02", "r0-l00-cellar"})


def _effective(*exceptions: TruthException) -> Topology:
    result = effective_topology(_build("s", _membership(3, 0)), exceptions, ALLOWED)
    assert isinstance(result, Ok), result
    return result.value


@pytest.mark.parametrize("source", list(ExceptionSource))
def test_exceptions_remove_add_and_change_roads(source: ExceptionSource) -> None:
    baseline = baseline_topology(_build("s", _membership(3, 0)))
    removed, kept = sorted(baseline.roads)
    (added,) = [pair for pair in combinations(("r0-l00", "r0-l01", "r0-l02"), 2) if pair not in baseline.roads]
    topology = _effective(
        _exception(f"map.road.{removed[0]}~{removed[1]}", "none", source),
        _exception(f"map.road.{kept[0]}~{kept[1]}", "dir=N;days=4", source),
        _exception(f"map.road.{added[0]}~{added[1]}", "dir=E;days=2", source),
    )
    assert set(topology.roads) == {kept, added}
    assert topology.roads[kept] == RoadGeometry(Compass.N, 4)
    assert topology.roads[added] == RoadGeometry(Compass.E, 2)


def test_cell_move_is_pointwise_and_rederives_neighbours() -> None:
    baseline = baseline_topology(_build("s", _membership(3, 0)))
    topology = _effective(_exception("map.cell.r1", "5,5", ExceptionSource.WISH))
    assert topology.cells == {"r0": (0, 0), "r1": (5, 5)}
    assert topology.neighbours == frozenset()
    assert topology.roads == baseline.roads


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("map.road.r0-l01~r0-l00", "dir=N;days=1"),
        ("map.road.r0-l00", "dir=N;days=1"),
        ("map.road.r0-l00~r0-l02", "dir=UP;days=1"),
        ("map.road.r0-l00~r0-l02", "dir=N;days=0"),
        ("map.road.ghost~r0-l00", "none"),
        ("map.cell.r1", "five"),
        ("map.cell.r1", " 7, 7"),
        ("map.cell.r1", "+1,2"),
        ("map.cell.r1", "1_0,2"),
        ("map.cell.r1", "01,2"),
        ("map.cell.r1", "-0,2"),
        ("map.road.r0-l00~r0-l02", "dir=N;days=01"),
        ("map.road.r0-l00~r0-l02", "dir=N;days=+1"),
        ("map.cell.ghost", "1,1"),
        ("map.neighbour.r0~r1", "no"),
        ("map.legend", "x"),
    ],
)
def test_malformed_map_exception_is_err(key: str, value: str) -> None:
    assert isinstance(effective_topology(_build("s", _membership(3, 0)), (_exception(key, value),), ALLOWED), Err)


def test_added_road_may_reach_an_allowed_sub_location_but_not_an_unknown_id() -> None:
    cellar = _effective(_exception("map.road.r0-l00~r0-l00-cellar", "dir=S;days=1"))
    assert ("r0-l00", "r0-l00-cellar") in cellar.roads
    ghost = effective_topology(
        _build("s", _membership(3, 0)), (_exception("map.road.ghost~r0-l00", "dir=E;days=1"),), ALLOWED
    )
    assert ghost == Err(["'map.road.ghost~r0-l00' names 'ghost', which is not a planned location"])


def test_canonical_negative_cell_is_accepted() -> None:
    assert _effective(_exception("map.cell.r1", "-7,0")).cells["r1"] == (-7, 0)


def test_two_regions_on_one_cell_is_a_skeleton_error() -> None:
    skeleton = _build("s", _membership(3, 0))
    shared = replace(skeleton, cells=tuple(replace(cell, x=0, y=0) for cell in skeleton.cells))
    top = [p.location for p in skeleton.points]
    assert "2 regions share cell (0, 0)" in skeleton_errors(shared, ["r0", "r1"], top, ())


def test_skipped_location_is_not_reported_again_for_its_point() -> None:
    skeleton = _build("s", _membership(3, 0))
    missing = replace(skeleton, points=tuple(p for p in skeleton.points if p.location != "r0-l00"),
                      roads=tuple(r for r in skeleton.roads if "r0-l00" not in (r.a, r.b)))
    top = ["r0-l00", "r0-l01", "r0-l02"]
    assert "location 'r0-l00' has no point" in skeleton_errors(missing, ["r0", "r1"], top, ())
    assert not [e for e in skeleton_errors(missing, ["r0", "r1"], top, ["r0-l00"]) if "'r0-l00'" in e]


def test_degree_never_exceeds_four_on_dense_blocks() -> None:
    membership = _membership(9, 9, 9, 9, 9)
    for seed in range(300):
        skeleton = _build(str(seed), membership)
        degree = Counter(end for road in skeleton.roads for end in (road.a, road.b))
        assert max(degree.values()) <= 4, seed



@pytest.mark.parametrize(
    ("key", "parsed"),
    [
        ("map.road.a~b", RoadKey(PartId("a"), PartId("b"))),
        ("map.cell.region-1", CellKey(PartId("region-1"))),
        ("map.road.b~a", None),
        ("map.road.a~b~c", None),
        ("map.road.a~", None),
        ("map.road.", None),
        ("map.cell.", None),
        ("map.neighbour.a~b", None),
        ("weight", None),
    ],
)
def test_map_key_parser_gives_typed_road_pair_or_region_cell(key: str, parsed: object) -> None:
    assert parse_map_key(key) == parsed
