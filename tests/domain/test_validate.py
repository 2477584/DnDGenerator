from collections.abc import Callable
from dataclasses import replace

import pytest

from dnd_creator import domain
from dnd_creator.domain.fixtures import fixture_skeleton
from dnd_creator.domain import (
    Adventure,
    Canon,
    CharacterScope,
    ContentPiece,
    CriticReview,
    Description,
    DocumentMark,
    ExceptionSource,
    Finding,
    FindingAxis,
    ImageSlot,
    LevelId,
    Location,
    LocationCharacteristic,
    MarkTarget,
    NodeInput,
    NodeMode,
    OrderType,
    Part,
    PartId,
    PartOrder,
    Quest,
    Region,
    Road,
    SkeletonRoad,
    LocationPoint,
    TruthCluster,
    TruthException,
    TruthItem,
    Wish,
    validate,
)

TOWN = PartId("loc-town")
RUINS = PartId("loc-ruins")
TAVERN = PartId("loc-town-tavern")
REGION = PartId("region-vale")
QUEST = PartId("quest-star-cult")
CHARACTER = PartId("char-archmage")
WORLD = PartId("world")
COMBAT = PartId("combat-ruins-gate")
BEAST = PartId("beast-star-wraith")


def _exception(level: str, key: str, value: str, source: ExceptionSource, conflict: bool = False) -> TruthException:
    return TruthException(LevelId(level), key, value, source, conflict)


def _add_exception(exception: TruthException) -> Adventure:
    return replace(_base(), exceptions=(*_base().exceptions, exception))


def _edit(adventure: Adventure, part_id: PartId, **changes: object) -> Adventure:
    return replace(
        adventure, parts=tuple(replace(part, **changes) if part.id == part_id else part for part in adventure.parts)
    )


def _edit_base(part_id: PartId, **changes: object) -> Adventure:
    return _edit(domain.base_adventure(), part_id, **changes)


def _cluster(adventure: Adventure, level: str, **changes: object) -> Adventure:
    truth = tuple(replace(c, **changes) if c.level == level else c for c in adventure.truth)
    return replace(adventure, truth=truth)


def _codes(adventure: Adventure) -> set[domain.ViolationCode]:
    return {violation.code for violation in validate(adventure)}


def _base() -> Adventure:
    return domain.base_adventure()


def _finding(target: PartId) -> Finding:
    return Finding("f-1", MarkTarget(target, None), FindingAxis.QUALITY, "flat", "text")


def _with_part(part: Part) -> Adventure:
    base = _base()
    return replace(base, parts=(*base.parts, part))


def _town() -> Location:
    town = next(part for part in _base().parts if part.id == TOWN)
    assert isinstance(town, Location)
    return town


def _beast() -> Part:
    return next(part for part in _base().parts if part.id == BEAST)


def _region(**changes: object) -> Region:
    region = next(part for part in _base().parts if part.id == REGION)
    assert isinstance(region, Region)
    return replace(region, **changes)


def _with_region(region: Region) -> Adventure:
    adventure = _with_part(region)
    return replace(adventure, truth=(*adventure.truth, TruthCluster(LevelId(region.id), LevelId(WORLD), ())))


def _quest() -> Quest:
    quest = next(part for part in _base().parts if part.id == QUEST)
    assert isinstance(quest, Quest)
    return quest


@pytest.mark.parametrize(
    "build",
    [
        domain.base_adventure,
        domain.contradiction_adventure,
        domain.quality_finding_adventure,
        domain.explicit_zero_order_adventure,
        domain.wish_canon_conflict_adventure,
        domain.divergent_quest_locations_adventure,
        domain.no_location_images_adventure,
    ],
)
def test_fixtures_are_valid(build: Callable[[], Adventure]) -> None:
    assert validate(build()) == ()


CASES: dict[str, tuple[Callable[[], Adventure], set[str]]] = {
    "duplicate part id": (
        lambda: _with_part(replace(_town(), name="Twin")),
        {"duplicate_id", "order_count_mismatch"},
    ),
    "duplicate finding id": (
        lambda: replace(
            _base(), reviews=(CriticReview(TOWN, (_finding(TOWN),)), CriticReview(RUINS, (_finding(RUINS),)))
        ),
        {"duplicate_id"},
    ),
    "dangling quest location": (lambda: _edit_base(QUEST, locations=(TOWN, PartId("nowhere"))), {"dangling_ref"}),
    "quest location is not a location": (lambda: _edit_base(QUEST, locations=(TOWN, CHARACTER)), {"wrong_ref_type"}),
    "location parent is not a location": (lambda: _edit_base(TAVERN, parent_location=QUEST), {"cluster_parent_mismatch", "wrong_ref_type"}),
    "region lists a non-location": (lambda: _edit_base(REGION, locations=(TOWN, RUINS, QUEST)), {"wrong_ref_type"}),
    "cluster level is not a part": (
        lambda: replace(_base(), truth=(*_base().truth, TruthCluster(LevelId("ghost"), None, ()))),
        {"dangling_ref"},
    ),
    "cluster parent has no cluster": (lambda: _cluster(_base(), TOWN, parent=LevelId("ghost")), {"cluster_parent_mismatch", "dangling_ref"}),
    "exception level has no cluster": (
        lambda: replace(
            _base(),
            exceptions=(
                *_base().exceptions,
                TruthException(LevelId("ghost"), "magic", "rare", ExceptionSource.MASTER_DECLARED, False),
            ),
        ),
        {"dangling_ref"},
    ),
    "two marks for one finding": (
        lambda: replace(
            _base(),
            reviews=(CriticReview(TOWN, (_finding(TOWN),)),),
            marks=(DocumentMark("f-1"), DocumentMark("f-1")),
        ),
        {"duplicate_id"},
    ),
    "finding target missing": (
        lambda: replace(_base(), reviews=(CriticReview(TOWN, (_finding(PartId("ghost")),)),)),
        {"dangling_ref"},
    ),
    "mark points at no finding": (lambda: replace(_base(), marks=(DocumentMark("nope"),)), {"dangling_ref"}),
    "image slot points at nothing": (
        lambda: replace(_base(), images=(*_base().images, ImageSlot(PartId("ghost"), None))),
        {"dangling_ref", "image_slots_mismatch"},
    ),
    "wish target missing": (
        lambda: replace(_base(), spec=replace(_base().spec, wishes=(Wish("w", PartId("ghost"), "t"),))),
        {"dangling_ref"},
    ),
    "canon target missing": (
        lambda: replace(_base(), spec=replace(_base().spec, canon=(Canon("c", PartId("ghost"), "t"),))),
        {"dangling_ref"},
    ),
    "node input missing": (
        lambda: replace(
            _base(), spec=replace(_base().spec, node_inputs=(NodeInput(PartId("ghost"), NodeMode.AUTO, None, None),))
        ),
        {"dangling_ref"},
    ),
    "cluster parent differs from structure": (
        lambda: _cluster(_base(), TAVERN, parent=LevelId(REGION)),
        {"cluster_parent_mismatch"},
    ),
    "location parent cycle": (lambda: _edit(_edit_base(TOWN, parent_location=TAVERN), TAVERN), {"cluster_parent_mismatch", "order_count_mismatch", "parent_cycle"}),
    "cluster parent cycle": (lambda: _cluster(_base(), WORLD, parent=LevelId(TAVERN)), {"cluster_parent_mismatch", "cycle", "parent_cycle"}),
    "exception changes weight": (
        lambda: replace(
            _base(),
            exceptions=(TruthException(LevelId(TAVERN), "weight", "2", ExceptionSource.MASTER_DECLARED, False),),
        ),
        {"location_field_drift"},
    ),
    "ordered count not met": (lambda: replace(_base(), spec=replace(_base().spec, order=(PartOrder(OrderType.QUEST, 2),))), {"order_count_mismatch"}),
    "sub-location counted apart": (
        lambda: replace(_base(), spec=replace(_base().spec, order=(PartOrder(OrderType.LOCATION, 3),))),
        {"order_count_mismatch"},
    ),
    "negative order count": (
        lambda: replace(_base(), spec=replace(_base().spec, order=(*_base().spec.order, PartOrder(OrderType.ITEM, -1)))),
        {"negative_count", "order_count_mismatch"},
    ),
    "negative attempts": (lambda: replace(_base(), master_attempts_left=-1), {"negative_count"}),
    "location without master side": (
        lambda: _edit_base(TOWN, description=Description(lyrical_players=ContentPiece("x"))),
        {"missing_master_truth", "missing_side"},
    ),
    "region without players side": (
        lambda: _edit_base(REGION, description=Description(functional_master=ContentPiece("x"))),
        {"missing_side"},
    ),
    "character with blank players side": (
        lambda: _edit_base(
            CHARACTER,
            description=Description(lyrical_players=ContentPiece("  "), functional_master=ContentPiece("x")),
        ),
        {"missing_side"},
    ),
    "combat without functional master": (
        lambda: _edit_base(COMBAT, description=Description(lyrical_master=ContentPiece("x"))),
        {"missing_master_truth"},
    ),
    "location without name": (lambda: _edit_base(TOWN, name=" "), {"missing_field"}),
    "location without characteristics": (lambda: _edit_base(TOWN, characteristics=()), {"missing_field"}),
    "blank characteristic": (
        lambda: _edit_base(TOWN, characteristics=(LocationCharacteristic("size", ""),)),
        {"missing_field"},
    ),
    "region without map position": (lambda: _edit_base(REGION, map_position=""), {"missing_field"}),
    "world without geography": (lambda: _edit_base(WORLD, geography=""), {"missing_field"}),
    "character without occupation": (lambda: _edit_base(CHARACTER, occupation=""), {"missing_field"}),
    "combat without setup": (lambda: _edit_base(COMBAT, setup=""), {"missing_field"}),
    "item without properties": (lambda: _edit_base(PartId("item-star-lens"), properties=""), {"missing_field"}),
    "event without trigger": (lambda: _edit_base(PartId("event-eclipse"), trigger=""), {"missing_field"}),
    "bestiary without behaviour": (lambda: _edit_base(PartId("beast-star-wraith"), behaviour=""), {"missing_field"}),
    "event affects an item": (
        lambda: _edit_base(PartId("event-eclipse"), affects=(PartId("item-star-lens"),)),
        {"wrong_ref_type"},
    ),
    "quest without paths": (lambda: _edit_base(QUEST, weight=1, paths_and_endings=()), {"missing_field"}),
    "combat without enemies": (lambda: _edit_base(COMBAT, enemies=()), {"bestiary_backlink_mismatch", "missing_field"}),
    "quest without hooks": (lambda: _edit_base(QUEST, hooks=()), {"missing_field"}),
    "location weight 0": (lambda: _edit_base(RUINS, weight=0), {"weight_out_of_range"}),
    "quest weight 6": (lambda: _edit_base(QUEST, weight=6), {"weight_out_of_range"}),
    "heavy quest with one ending": (
        lambda: _edit_base(QUEST, paths_and_endings=_quest().paths_and_endings[:1]),
        {"too_few_paths"},
    ),
    "main-line flag on side quest": (lambda: _edit_base(QUEST, through=False), {"main_line_flag"}),
    "through quest without flag": (lambda: _edit_base(QUEST, main_line=None), {"main_line_flag"}),
    "location without image slot": (
        lambda: replace(_base(), images=tuple(s for s in _base().images if s.part != RUINS)),
        {"image_slots_mismatch"},
    ),
    "unrequested image slot": (
        lambda: replace(_base(), images=(*_base().images, ImageSlot(QUEST, None))),
        {"image_slots_mismatch"},
    ),
    "duplicate image slot": (
        lambda: replace(_base(), images=(*_base().images, ImageSlot(TOWN, "x"))),
        {"image_slots_mismatch"},
    ),
    "skirmish names a non-bestiary part": (
        lambda: _edit_base(RUINS, skirmishes=(BEAST, CHARACTER)),
        {"wrong_ref_type"},
    ),
    "bestiary encountered in a quest": (
        lambda: _edit_base(BEAST, encountered_in=(COMBAT, RUINS, QUEST)),
        {"wrong_ref_type"},
    ),
    "bestiary lists a location without that skirmish": (
        lambda: _edit_base(BEAST, encountered_in=(COMBAT, RUINS, TOWN)),
        {"bestiary_backlink_mismatch"},
    ),
    "skirmish not listed by its bestiary entry": (
        lambda: _edit_base(BEAST, encountered_in=(COMBAT,)),
        {"bestiary_backlink_mismatch"},
    ),
    "bestiary lists a combat that does not name it": (
        lambda: _with_part(replace(_beast(), id=PartId("beast-2"), encountered_in=(COMBAT,))),
        {"bestiary_backlink_mismatch"},
    ),
    "combat enemy not listed by its bestiary entry": (
        lambda: _edit_base(BEAST, encountered_in=(RUINS,)),
        {"bestiary_backlink_mismatch"},
    ),
    "location without truth cluster": (
        lambda: replace(_base(), truth=tuple(c for c in _base().truth if c.level != RUINS)),
        {"dangling_ref"},
    ),
    "sub-location weight differs without exception": (
        lambda: replace(_base(), exceptions=tuple(e for e in _base().exceptions if e.item_key != "weight")),
        {"unexcepted_override"},
    ),
    "location cluster kind differs from field": (
        lambda: _cluster(_base(), TOWN, items=(TruthItem("kind", "adventure"),)),
        {"unexcepted_override"},
    ),
    "wish exception changes derived weight": (
        lambda: replace(
            _base(),
            exceptions=(
                _base().exceptions[0],
                _exception(TAVERN, "weight", "2", ExceptionSource.WISH),
            ),
        ),
        {"location_field_drift"},
    ),
    "quest fact contradicts a location": (
        lambda: _edit_base(QUEST, own_facts=(TruthItem("rule", "anarchy"),)),
        {"quest_contradicts_location"},
    ),
    "location in two regions": (
        lambda: _with_region(_region(id=PartId("region-2"), locations=(RUINS,))),
        {"location_in_many_regions", "skeleton_invalid"},
    ),
    "master-declared exception marked canon conflict": (
        lambda: _add_exception(_exception(TAVERN, "rule", "gnome elders", ExceptionSource.MASTER_DECLARED, True)),
        {"canon_conflict_source"},
    ),
    "node input weight 0": (
        lambda: replace(_base(), spec=replace(_base().spec, node_inputs=(NodeInput(TOWN, NodeMode.AUTO, None, 0),))),
        {"weight_out_of_range"},
    ),
    "node input weight 6": (
        lambda: replace(_base(), spec=replace(_base().spec, node_inputs=(NodeInput(TOWN, NodeMode.AUTO, None, 6),))),
        {"weight_out_of_range"},
    ),
    "two exceptions on one key at one level": (
        lambda: _add_exception(_exception(TAVERN, "population", "gnomes only", ExceptionSource.MASTER_DECLARED)),
        {"duplicate_exception"},
    ),
    "quest without locations": (lambda: _edit_base(QUEST, locations=()), {"missing_field"}),
    "local character without location": (
        lambda: _edit_base(CHARACTER, scope=CharacterScope.LOCAL, location=None),
        {"missing_field"},
    ),
    "location images off but location slots kept": (
        lambda: replace(_base(), spec=replace(_base().spec, location_images=False)),
        {"image_slots_mismatch"},
    ),
}


@pytest.mark.parametrize("name", sorted(CASES))
def test_each_rule_reports_its_violation(name: str) -> None:
    build, codes = CASES[name]
    assert _codes(build()) == codes


def test_light_quest_with_one_ending_and_side_quest_without_flag_are_valid() -> None:
    adventure = _edit_base(QUEST, weight=2, through=False, main_line=None, paths_and_endings=("One ending.",))
    assert validate(adventure) == ()


def test_location_without_quests_is_valid() -> None:
    assert validate(_edit_base(TOWN, quests=())) == ()


def test_violation_names_the_part() -> None:
    (violation,) = validate(_edit_base(RUINS, weight=9))
    assert (violation.code, violation.part) == ("weight_out_of_range", RUINS)
    assert "9" in violation.message


def test_region_cluster_parent_is_world() -> None:
    adventure = _cluster(_base(), REGION, parent=None)
    assert {(v.code, v.part) for v in validate(adventure)} == {("cluster_parent_mismatch", REGION)}


def test_region_type_is_exported() -> None:
    assert Region is domain.Region


def test_resolving_and_world_wide_canon_is_valid() -> None:
    canon = (Canon("c-town", TOWN, "The town never sleeps."), Canon("c-world", None, "Magic is rare."))
    assert validate(replace(_base(), spec=replace(_base().spec, canon=canon))) == ()


def test_wish_exception_overriding_generated_item_is_valid() -> None:
    adventure = _add_exception(_exception(TAVERN, "rule", "gnome elders", ExceptionSource.WISH))
    assert validate(adventure) == ()


def test_cluster_item_plus_exception_on_one_key_is_valid() -> None:
    adventure = _cluster(_base(), TAVERN, items=(TruthItem("population", "dwarves"),))
    assert validate(adventure) == ()


def test_quest_fact_equal_to_location_truth_is_valid() -> None:
    assert validate(_edit_base(QUEST, own_facts=(TruthItem("climate", "cold and misty"),))) == ()


def test_empty_region_and_key_character_without_location_are_valid() -> None:
    adventure = _edit(_with_region(_region(id=PartId("region-empty"), locations=())), CHARACTER, location=None)
    skeleton = fixture_skeleton("adv-base", {REGION: (TOWN, RUINS), PartId("region-empty"): ()})
    assert validate(replace(adventure, skeleton=skeleton)) == ()


def _world_map(**changes: object) -> Adventure:
    return _edit_base(WORLD, **changes)


def _world() -> domain.WorldMap:
    world = next(part for part in _base().parts if part.id == WORLD)
    assert isinstance(world, domain.WorldMap)
    return world


def _skeleton(**changes: object) -> Adventure:
    return replace(_base(), skeleton=replace(_base().skeleton, **changes))


MAP_CASES: dict[str, tuple[Callable[[], Adventure], set[str]]] = {
    "skeleton road removed (disconnected)": (lambda: _skeleton(roads=()), {"skeleton_invalid", "roads_mismatch"}),
    "skeleton road not canonical": (
        lambda: _skeleton(roads=(SkeletonRoad(TOWN, RUINS),)),
        {"skeleton_invalid", "roads_mismatch"},
    ),
    "skeleton point of an unknown location": (
        lambda: _skeleton(points=(*_base().skeleton.points, LocationPoint(PartId("ghost"), 9, 9))),
        {"skeleton_invalid"},
    ),
    "skeleton points coincide": (
        lambda: _skeleton(points=tuple(replace(p, x=0, y=0) for p in _base().skeleton.points)),
        {"skeleton_invalid"},
    ),
    "skeleton missing a region cell": (lambda: _skeleton(cells=()), {"skeleton_invalid"}),
    "malformed map exception": (
        lambda: _add_exception(_exception(WORLD, "map.road.loc-ruins~loc-town", "far", ExceptionSource.WISH)),
        {"map_topology_invalid"},
    ),
    "map exception below the world map": (
        lambda: _add_exception(_exception(TOWN, "map.cell.region-vale", "1,1", ExceptionSource.MASTER_DECLARED)),
        {"map_exception_invalid"},
    ),
    "added road to a non-location": (
        lambda: _add_exception(_exception(WORLD, "map.road.loc-town~quest-star-cult", "dir=N;days=1", ExceptionSource.WISH)),
        {"map_topology_invalid"},
    ),
    "map key in quest own facts": (
        lambda: _edit_base(QUEST, own_facts=(TruthItem("map.road.loc-ruins~loc-town", "none"),)),
        {"map_key_in_own_facts", "quest_contradicts_location"},
    ),
    "skeleton block side zero": (lambda: _skeleton(block_side=0), {"map_topology_invalid"}),
    "skeleton points removed, roads kept": (lambda: _skeleton(points=()), {"skeleton_invalid", "map_topology_invalid"}),
    "map key in a truth cluster": (
        lambda: _cluster(_base(), WORLD, items=(TruthItem("magic", "common"), TruthItem("map.legend", "forged"))),
        {"map_key_in_own_facts"},
    ),
    "world map road not on the skeleton": (lambda: _world_map(roads=()), {"roads_mismatch"}),
    "world map road drawn twice": (
        lambda: _world_map(roads=(*_world().roads, *_world().roads)),
        {"roads_mismatch"},
    ),
}


@pytest.mark.parametrize("name", MAP_CASES)
def test_map_rule_reports_its_violation(name: str) -> None:
    build, codes = MAP_CASES[name]
    assert _codes(build()) == codes


@pytest.mark.parametrize("source", list(ExceptionSource))
def test_deliberate_map_deviations_are_valid(source: ExceptionSource) -> None:
    removed = _add_exception(_exception(WORLD, "map.road.loc-ruins~loc-town", "none", source))
    assert validate(_edit(removed, WORLD, roads=())) == ()
    changed = _add_exception(_exception(WORLD, "map.road.loc-ruins~loc-town", "dir=N;days=40", source))
    assert validate(changed) == ()
    moved = _add_exception(_exception(WORLD, "map.cell.region-vale", "7,-3", source))
    assert validate(moved) == ()
    with_tavern = _add_exception(_exception(WORLD, "map.road.loc-town~loc-town-tavern", "dir=E;days=1", source))
    tavern_road = Road(TOWN, TAVERN, "Up the stairs")
    world = next(part for part in _base().parts if part.id == WORLD)
    assert validate(_edit(with_tavern, WORLD, roads=(*world.roads, tavern_road))) == ()  # type: ignore[union-attr]


def test_connected_sub_location_point_is_a_skeleton_violation() -> None:
    skeleton = _base().skeleton
    tavern = replace(
        skeleton,
        points=(*skeleton.points, LocationPoint(TAVERN, 9, 9)),
        roads=(*skeleton.roads, SkeletonRoad(TOWN, TAVERN)),
    )
    world = next(part for part in _base().parts if part.id == WORLD)
    adventure = _edit(replace(_base(), skeleton=tavern), WORLD, roads=(*world.roads, Road(TOWN, TAVERN, "Up")))  # type: ignore[union-attr]
    violations = validate(adventure)
    assert {v.code for v in violations} == {domain.ViolationCode.SKELETON_INVALID}
    assert f"point of {TAVERN!r}, which is not a top-level location" in [v.message for v in violations]


def test_duplicate_mark_names_the_finding() -> None:
    build, _ = CASES["two marks for one finding"]
    messages = [violation.message for violation in validate(build())]
    assert messages == ["mark finding id 'f-1' used 2 times"]
