import asyncio
import dataclasses
from collections.abc import Callable

import pytest

import dnd_creator.domain as domain
from dnd_creator.domain import (
    Adventure,
    AdventureSpec,
    Event,
    ExceptionSource,
    FindingAxis,
    LevelId,
    Location,
    OrderType,
    Part,
    PartId,
    PartOrder,
    Quest,
    StubGenerator,
)

FIXTURES: tuple[Callable[[], Adventure], ...] = (
    domain.base_adventure,
    domain.contradiction_adventure,
    domain.quality_finding_adventure,
    domain.explicit_zero_order_adventure,
    domain.wish_canon_conflict_adventure,
    domain.divergent_quest_locations_adventure,
    domain.no_location_images_adventure,
)


def _part(adventure: Adventure, part_id: str) -> Part:
    return next(part for part in adventure.parts if part.id == part_id)


def _mutable_nodes(value: object) -> list[object]:
    if isinstance(value, list | dict | set | bytearray):
        return [value]
    if dataclasses.is_dataclass(value) and not isinstance(value, type):
        return [n for f in dataclasses.fields(value) for n in _mutable_nodes(getattr(value, f.name))]
    if isinstance(value, tuple):
        return [n for item in value for n in _mutable_nodes(item)]
    return []


@pytest.mark.parametrize("build", FIXTURES)
def test_fixture_builds_with_unique_ids_and_no_mutable_state(build: Callable[[], Adventure]) -> None:
    first, second = build(), build()
    ids = [part.id for part in first.parts]
    assert len(ids) == len(set(ids))
    assert first == second
    assert first is not second
    assert _mutable_nodes(first) == []
    with pytest.raises(dataclasses.FrozenInstanceError):
        first.master_attempts_left = 0  # type: ignore[misc]


def test_base_fixture_shape() -> None:
    adventure = domain.base_adventure()
    locations = [p for p in adventure.parts if isinstance(p, Location)]
    assert len([loc for loc in locations if loc.parent_location is None]) == 2
    assert len([loc for loc in locations if loc.parent_location is not None]) == 1
    quest = next(p for p in adventure.parts if isinstance(p, Quest))
    assert quest.through and quest.weight == 3 and len(quest.paths_and_endings) == 2
    assert len(quest.locations) == 2
    assert {slot.part for slot in adventure.images} == {loc.id for loc in locations} | set(
        adventure.spec.image_requests
    )
    assert adventure.spec.image_requests
    assert adventure.spec.location_images is True
    ruins = _part(adventure, "loc-ruins")
    beast = _part(adventure, "beast-star-wraith")
    assert isinstance(ruins, Location) and ruins.skirmishes == (beast.id,)
    assert isinstance(beast, domain.BestiaryEntry) and set(beast.encountered_in) == {"combat-ruins-gate", "loc-ruins"}
    exception_keys = [(e.level, e.item_key) for e in domain.wish_canon_conflict_adventure().exceptions]
    assert len(exception_keys) == len(set(exception_keys))
    assert len(adventure.truth) == len({cluster.level for cluster in adventure.truth})
    assert [e.item_key for e in adventure.exceptions] == ["population", "weight"]
    assert all(e.source is ExceptionSource.MASTER_DECLARED for e in adventure.exceptions)


def test_variants_carry_their_case() -> None:
    contradiction = domain.contradiction_adventure()
    (review,) = contradiction.reviews
    (finding,) = review.findings
    assert finding.axis is FindingAxis.CONSISTENCY
    assert [mark.finding_id for mark in contradiction.marks] == [finding.id]

    quality = domain.quality_finding_adventure()
    assert all(f.axis is FindingAxis.QUALITY for r in quality.reviews for f in r.findings)
    assert quality.reviews and not quality.marks

    zero = domain.explicit_zero_order_adventure()
    assert PartOrder(OrderType.EVENT, 0) in zero.spec.order
    assert not any(isinstance(p, Event) for p in zero.parts)

    wish = domain.wish_canon_conflict_adventure()
    assert any(e.source is ExceptionSource.WISH and e.canon_conflict for e in wish.exceptions)
    assert wish.spec.wishes
    assert [canon.target for canon in wish.spec.canon] == ["loc-town"]

    no_images = domain.no_location_images_adventure()
    assert no_images.spec.location_images is False
    assert {slot.part for slot in no_images.images} == set(no_images.spec.image_requests)

    divergent = domain.divergent_quest_locations_adventure()
    quest = _part(divergent, "quest-star-cult")
    assert isinstance(quest, Quest)
    values = {
        item.value
        for cluster in divergent.truth
        if cluster.level in quest.locations
        for item in cluster.items
        if item.key == "rule"
    }
    assert len(values) == 2


def test_stub_generator_is_deterministic() -> None:
    generator = StubGenerator()
    spec = AdventureSpec(language="en", order=())

    async def run() -> tuple[object, object, object]:
        first = await generator.generate(spec)
        second = await generator.generate(domain.base_spec())
        assert isinstance(first, domain.Ok)
        again = await generator.regenerate(first.value, (PartId("loc-town"),), ())
        return first, second, again

    first, second, again = asyncio.run(run())
    assert first == second == domain.Ok(domain.base_adventure())
    assert isinstance(again, domain.Ok) and isinstance(first, domain.Ok)
    assert again.value is first.value


def test_generation_error_is_a_value() -> None:
    error = domain.GenerationError("model_failed", PartId("loc-town"), "timeout")
    assert domain.Err(error).error.part == "loc-town"


def test_everything_public_is_exported() -> None:
    assert sorted(domain.__all__) == sorted(set(domain.__all__))
    for name in domain.__all__:
        assert hasattr(domain, name)


def test_canon_is_kept_apart_from_wishes() -> None:
    spec = domain.base_spec()
    assert spec.canon == ()
    canon = domain.Canon("c", None, "Magic is rare.")
    assert domain.AdventureSpec(spec.language, spec.order, canon=(canon,)).canon == (canon,)


def test_additive_fields_default_to_previous_behaviour() -> None:
    town = _part(domain.base_adventure(), "loc-town")
    assert isinstance(town, Location) and town.skirmishes == ()
    assert AdventureSpec(language="en", order=()).location_images is True


def test_mark_unresolved_marks_each_unmarked_finding_once() -> None:
    plain = domain.base_adventure()
    assert not plain.reviews and domain.mark_unresolved(plain) == plain

    contradiction = domain.contradiction_adventure()
    (review,) = contradiction.reviews
    (marked,) = review.findings
    extra = dataclasses.replace(marked, id="f-extra", axis=FindingAxis.QUALITY)
    two = dataclasses.replace(
        contradiction, reviews=(dataclasses.replace(review, findings=(marked, extra)),), marks=()
    )
    once = domain.mark_unresolved(two)
    assert [m.finding_id for m in once.marks] == [marked.id, "f-extra"]
    mixed = domain.mark_unresolved(dataclasses.replace(two, marks=contradiction.marks))
    assert mixed.marks == once.marks
    assert domain.validate(once) == ()
    assert domain.mark_unresolved(once) == once
    assert domain.mark_unresolved(contradiction) == contradiction
