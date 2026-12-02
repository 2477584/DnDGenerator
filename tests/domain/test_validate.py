from collections.abc import Callable
from dataclasses import replace

import pytest

from dnd_creator import domain
from dnd_creator.domain import (
    Adventure,
    Canon,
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
    TruthCluster,
    TruthException,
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
    ],
)
def test_fixtures_are_valid(build: Callable[[], Adventure]) -> None:
    assert validate(build()) == ()


CASES: dict[str, tuple[Callable[[], Adventure], str]] = {
    "duplicate part id": (
        lambda: _with_part(replace(_town(), name="Twin")),
        "duplicate_id",
    ),
    "duplicate finding id": (
        lambda: replace(
            _base(), reviews=(CriticReview(TOWN, (_finding(TOWN),)), CriticReview(RUINS, (_finding(RUINS),)))
        ),
        "duplicate_id",
    ),
    "dangling quest location": (lambda: _edit_base(QUEST, locations=(TOWN, PartId("nowhere"))), "dangling_ref"),
    "quest location is not a location": (lambda: _edit_base(QUEST, locations=(TOWN, CHARACTER)), "wrong_ref_type"),
    "location parent is not a location": (lambda: _edit_base(TAVERN, parent_location=QUEST), "wrong_ref_type"),
    "region lists a non-location": (lambda: _edit_base(REGION, locations=(TOWN, RUINS, QUEST)), "wrong_ref_type"),
    "cluster level is not a part": (
        lambda: replace(_base(), truth=(*_base().truth, TruthCluster(LevelId("ghost"), None, ()))),
        "dangling_ref",
    ),
    "cluster parent has no cluster": (lambda: _cluster(_base(), TOWN, parent=LevelId("ghost")), "dangling_ref"),
    "exception level has no cluster": (
        lambda: replace(
            _base(),
            exceptions=(TruthException(LevelId("ghost"), "magic", "rare", ExceptionSource.MASTER_DECLARED, False),),
        ),
        "dangling_ref",
    ),
    "finding target missing": (
        lambda: replace(_base(), reviews=(CriticReview(TOWN, (_finding(PartId("ghost")),)),)),
        "dangling_ref",
    ),
    "mark points at no finding": (lambda: replace(_base(), marks=(DocumentMark("nope"),)), "dangling_ref"),
    "image slot points at nothing": (
        lambda: replace(_base(), images=(*_base().images, ImageSlot(PartId("ghost"), None))),
        "dangling_ref",
    ),
    "wish target missing": (
        lambda: replace(_base(), spec=replace(_base().spec, wishes=(Wish("w", PartId("ghost"), "t"),))),
        "dangling_ref",
    ),
    "canon target missing": (
        lambda: replace(_base(), spec=replace(_base().spec, canon=(Canon("c", PartId("ghost"), "t"),))),
        "dangling_ref",
    ),
    "node input missing": (
        lambda: replace(
            _base(), spec=replace(_base().spec, node_inputs=(NodeInput(PartId("ghost"), NodeMode.AUTO, None, None),))
        ),
        "dangling_ref",
    ),
    "cluster parent differs from structure": (
        lambda: _cluster(_base(), TAVERN, parent=LevelId(REGION)),
        "cluster_parent_mismatch",
    ),
    "location parent cycle": (lambda: _edit(_edit_base(TOWN, parent_location=TAVERN), TAVERN), "parent_cycle"),
    "cluster parent cycle": (lambda: _cluster(_base(), WORLD, parent=LevelId(TAVERN)), "parent_cycle"),
    "exception changes weight": (
        lambda: replace(
            _base(),
            exceptions=(TruthException(LevelId(TAVERN), "weight", "2", ExceptionSource.MASTER_DECLARED, False),),
        ),
        "location_field_drift",
    ),
    "ordered count not met": (lambda: replace(_base(), spec=replace(_base().spec, order=(PartOrder(OrderType.QUEST, 2),))), "order_count_mismatch"),
    "sub-location counted apart": (
        lambda: replace(_base(), spec=replace(_base().spec, order=(PartOrder(OrderType.LOCATION, 3),))),
        "order_count_mismatch",
    ),
    "negative order count": (
        lambda: replace(_base(), spec=replace(_base().spec, order=(*_base().spec.order, PartOrder(OrderType.ITEM, -1)))),
        "negative_count",
    ),
    "negative attempts": (lambda: replace(_base(), master_attempts_left=-1), "negative_count"),
    "location without master side": (
        lambda: _edit_base(TOWN, description=Description(lyrical_players=ContentPiece("x"))),
        "missing_side",
    ),
    "region without players side": (
        lambda: _edit_base(REGION, description=Description(functional_master=ContentPiece("x"))),
        "missing_side",
    ),
    "character with blank players side": (
        lambda: _edit_base(
            CHARACTER,
            description=Description(lyrical_players=ContentPiece("  "), functional_master=ContentPiece("x")),
        ),
        "missing_side",
    ),
    "combat without functional master": (
        lambda: _edit_base(COMBAT, description=Description(lyrical_master=ContentPiece("x"))),
        "missing_master_truth",
    ),
    "location without name": (lambda: _edit_base(TOWN, name=" "), "missing_field"),
    "location without characteristics": (lambda: _edit_base(TOWN, characteristics=()), "missing_field"),
    "blank characteristic": (
        lambda: _edit_base(TOWN, characteristics=(LocationCharacteristic("size", ""),)),
        "missing_field",
    ),
    "region without map position": (lambda: _edit_base(REGION, map_position=""), "missing_field"),
    "world without geography": (lambda: _edit_base(WORLD, geography=""), "missing_field"),
    "character without occupation": (lambda: _edit_base(CHARACTER, occupation=""), "missing_field"),
    "combat without setup": (lambda: _edit_base(COMBAT, setup=""), "missing_field"),
    "item without properties": (lambda: _edit_base(PartId("item-star-lens"), properties=""), "missing_field"),
    "event without trigger": (lambda: _edit_base(PartId("event-eclipse"), trigger=""), "missing_field"),
    "bestiary without behaviour": (lambda: _edit_base(PartId("beast-star-wraith"), behaviour=""), "missing_field"),
    "event affects an item": (
        lambda: _edit_base(PartId("event-eclipse"), affects=(PartId("item-star-lens"),)),
        "wrong_ref_type",
    ),
    "quest without paths": (lambda: _edit_base(QUEST, weight=1, paths_and_endings=()), "missing_field"),
    "combat without enemies": (lambda: _edit_base(COMBAT, enemies=()), "missing_field"),
    "quest without hooks": (lambda: _edit_base(QUEST, hooks=()), "missing_field"),
    "location weight 0": (lambda: _edit_base(RUINS, weight=0), "weight_out_of_range"),
    "quest weight 6": (lambda: _edit_base(QUEST, weight=6), "weight_out_of_range"),
    "heavy quest with one ending": (
        lambda: _edit_base(QUEST, paths_and_endings=_quest().paths_and_endings[:1]),
        "too_few_paths",
    ),
    "main-line flag on side quest": (lambda: _edit_base(QUEST, through=False), "main_line_flag"),
    "through quest without flag": (lambda: _edit_base(QUEST, main_line=None), "main_line_flag"),
    "location without image slot": (
        lambda: replace(_base(), images=tuple(s for s in _base().images if s.part != RUINS)),
        "image_slots_mismatch",
    ),
    "unrequested image slot": (
        lambda: replace(_base(), images=(*_base().images, ImageSlot(QUEST, None))),
        "image_slots_mismatch",
    ),
    "duplicate image slot": (
        lambda: replace(_base(), images=(*_base().images, ImageSlot(TOWN, "x"))),
        "image_slots_mismatch",
    ),
}


@pytest.mark.parametrize("name", sorted(CASES))
def test_each_rule_reports_its_violation(name: str) -> None:
    build, code = CASES[name]
    assert code in _codes(build())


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
