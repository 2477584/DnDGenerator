import asyncio
import dataclasses
import json
from collections.abc import Callable

import pytest

from dnd_creator.domain import (
    Adventure,
    AdventureSpec,
    BestiaryEntry,
    Canon,
    Character,
    Combat,
    Err,
    Event,
    Item,
    Location,
    NodeInput,
    NodeMode,
    Ok,
    OrderType,
    PartId,
    PartOrder,
    Quest,
    RefinementDepth,
    Region,
    Wish,
    WorldMap,
    base_adventure,
    contradiction_adventure,
    divergent_quest_locations_adventure,
    explicit_zero_order_adventure,
    no_location_images_adventure,
    quality_finding_adventure,
    wish_canon_conflict_adventure,
)
from dnd_creator.domain.codec import adventure_from_json, adventure_to_json
from dnd_creator.generation import AcceptAll, ExecutionPolicy, StubImageModel, StubPartModel
from dnd_creator.generation.pipeline import PipelineGenerator


def _stub_pipeline_adventure() -> Adventure:
    spec = AdventureSpec(
        language="ru",
        order=(PartOrder(OrderType.LOCATION, 2), PartOrder(OrderType.SUB_LOCATION, 1), PartOrder(OrderType.QUEST, 1)),
        image_requests=(PartId("character-1"),),
    )
    generator = PipelineGenerator(
        StubPartModel(),
        StubImageModel(),
        AcceptAll(),
        ExecutionPolicy(critic_enabled=False, max_repeats=0, master_attempts=2),
        id_factory=lambda: "adv-codec",
    )
    result = asyncio.run(generator.generate(spec))
    assert isinstance(result, Ok), result
    return result.value


def _full_spec_adventure() -> Adventure:
    base = base_adventure()
    spec = dataclasses.replace(
        base.spec,
        order=(*base.spec.order, PartOrder(OrderType.EVENT, None)),
        wishes=(Wish("wish-1", PartId("loc-town"), "More towers."), Wish("wish-2", None, "Darker tone.")),
        canon=(Canon("canon-1", None, "Magic is rare."),),
        node_inputs=(
            NodeInput(PartId("loc-town"), NodeMode.FROZEN, None, None),
            NodeInput(PartId("loc-ruins"), NodeMode.COAUTHOR, RefinementDepth.MAIN_LINES, 3),
        ),
    )
    return dataclasses.replace(base, spec=spec)


FIXTURES: dict[str, Callable[[], Adventure]] = {
    "base": base_adventure,
    "contradiction": contradiction_adventure,
    "quality-only": quality_finding_adventure,
    "canon-conflict": wish_canon_conflict_adventure,
    "no-location-images": no_location_images_adventure,
    "explicit-zero-order": explicit_zero_order_adventure,
    "divergent-quest-locations": divergent_quest_locations_adventure,
    "stub-pipeline": _stub_pipeline_adventure,
    "full-spec": _full_spec_adventure,
}


@pytest.mark.parametrize("name", FIXTURES)
def test_round_trip_is_equal(name: str) -> None:
    adventure = FIXTURES[name]()
    assert adventure_from_json(adventure_to_json(adventure)) == Ok(adventure)


def test_fixtures_cover_every_shape() -> None:
    adventures = [make() for make in FIXTURES.values()]
    part_types = {type(part) for a in adventures for part in a.parts}
    assert part_types == {WorldMap, Region, Location, Quest, Character, Combat, BestiaryEntry, Item, Event}
    assert all(any(getattr(a, field) for a in adventures) for field in ("truth", "exceptions", "reviews", "marks"))
    assert any(i.image_ref is None for a in adventures for i in a.images)
    assert any(i.image_ref is not None for a in adventures for i in a.images)
    specs = [a.spec for a in adventures]
    assert any(s.wishes and s.canon and s.node_inputs for s in specs)
    assert not all(s.location_images for s in specs)
    assert {a.master_attempts_left for a in adventures} >= {0, 2, 3}
    assert any(f.target.slot is not None for a in adventures for r in a.reviews for f in r.findings)


def _edited(edit: Callable[[dict], None]) -> str:
    data = json.loads(adventure_to_json(contradiction_adventure()))
    edit(data)
    return json.dumps(data)


@pytest.mark.parametrize(
    "edit",
    [
        lambda d: d.pop("marks"),
        lambda d: d.update(extra=1),
        lambda d: d["spec"].pop("canon"),
        lambda d: d["parts"][0].update(type="dragon"),
        lambda d: d["parts"][2].pop("mode"),
        lambda d: d["parts"][2]["description"].update(other=None),
        lambda d: d["reviews"][0]["findings"][0]["target"].update(slot=["lyrical"]),
        lambda d: d.update(master_attempts_left=True),
        lambda d: d["parts"][2].update(kind="castle"),
        lambda d: d.update(parts={}),
        lambda d: d.pop("skeleton"),
        lambda d: d["skeleton"].pop("block_side"),
        lambda d: d["skeleton"]["cells"][0].update(x="0"),
        lambda d: d["skeleton"]["roads"].append({"a": "x"}),
    ],
)
def test_unknown_missing_or_ill_typed_fields_are_err(edit: Callable[[dict], None]) -> None:
    assert isinstance(adventure_from_json(_edited(edit)), Err)


def test_invalid_json_is_err() -> None:
    assert isinstance(adventure_from_json("{"), Err)
    assert isinstance(adventure_from_json("[]"), Err)


def test_deep_or_oversized_json_is_err_not_exception() -> None:
    assert isinstance(adventure_from_json("[" * 100_000), Err)
    assert isinstance(adventure_from_json('{"id": 1' + "0" * 5000 + "}"), Err)
