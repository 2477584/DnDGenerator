import asyncio
import json

from dnd_creator.bot import refine
from dnd_creator.bot.ports import MarkerWishCanonCheck
from dnd_creator.bot.refine import Depth, Phase, Press, RefineState
from dnd_creator.bot.survey import SurveyState
from dnd_creator.domain.model import (
    AdventureSpec,
    Canon,
    NodeInput,
    NodeMode,
    OrderType,
    PartId,
    PartOrder,
    RefinementDepth,
    Wish,
)
from dnd_creator.domain.result import Ok
from dnd_creator.generation.planner import plan_parts

ALL, MAIN, NOTHING = RefinementDepth.ALL, RefinementDepth.MAIN_LINES, RefinementDepth.NOTHING


def _slots(**counts: int):  # type: ignore[no-untyped-def]
    order = tuple(PartOrder(OrderType(k), v) for k, v in counts.items())
    planned = plan_parts(AdventureSpec("ru", order))
    assert isinstance(planned, Ok)
    return planned.value


SLOTS = _slots(
    world_map=1, region=2, location=3, sub_location=2, quest=2,
    character=0, combat=0, bestiary=0, item=0, event=0,
)


def _walk(answers: dict[str, Depth]) -> list[str]:
    state, asked = RefineState(), []
    while (place := refine.current_place(SLOTS, state)) is not None:
        asked.append(str(place.part_id))
        state = refine.choose(state, place.part_id, answers.get(str(place.part_id)))
        if state.phase is Phase.WISH:
            state = refine.skip_wish(state)
    return asked


def test_only_world_map_asked_when_not_opened() -> None:
    assert _walk({}) == ["world_map-1"]
    for depth in (None, MAIN, NOTHING):
        assert _walk({"world_map-1": depth}) == ["world_map-1"]


def test_all_descends_level_by_level() -> None:
    region_of = {str(s.part_id): s.region for s in SLOTS if s.part_type is OrderType.LOCATION}
    opened = [loc for loc, region in region_of.items() if region == PartId("region-1")]
    asked = _walk({"world_map-1": ALL, "region-1": ALL})
    assert asked == ["world_map-1", "region-1", "region-2", *opened]


def test_quest_under_two_opened_locations_asked_once() -> None:
    quest = next(s for s in SLOTS if s.part_id == PartId("quest-1"))
    assert len(quest.locations) == 2
    everything = {str(s.part_id): ALL for s in SLOTS}
    asked = _walk(everything)
    assert asked.count("quest-1") == 1
    assert asked == [str(s.part_id) for s in refine.places(SLOTS)]


def test_quest_asked_when_any_of_its_locations_opened() -> None:
    quest = next(s for s in SLOTS if s.part_id == PartId("quest-1"))
    first, second = quest.locations
    answers = {"world_map-1": ALL, "region-1": ALL, "region-2": ALL, str(second): ALL}
    assert "quest-1" in _walk(answers)
    answers[str(second)] = MAIN
    assert "quest-1" not in _walk(answers)


def test_stop_ends_walk_and_spec_carries_inputs_and_wishes() -> None:
    state = refine.choose(RefineState(), PartId("world_map-1"), ALL)
    state = refine.record_wish(state, "Острова")
    state = refine.choose(state, PartId("region-1"), MAIN)
    state = refine.skip_wish(state)
    state = refine.stop(state)
    assert refine.current_place(SLOTS, state) is None
    spec = refine.spec(AdventureSpec("ru", ()), state)
    assert spec.node_inputs == (
        NodeInput(PartId("world_map-1"), NodeMode.COAUTHOR, ALL, None),
        NodeInput(PartId("region-1"), NodeMode.COAUTHOR, MAIN, None),
    )
    assert spec.wishes == (Wish("wish-world_map-1", PartId("world_map-1"), "Острова"),)
    auto = refine.spec(AdventureSpec("ru", ()), refine.choose(RefineState(), PartId("world_map-1"), None))
    assert auto.node_inputs == (NodeInput(PartId("world_map-1"), NodeMode.AUTO, None, None),)


def test_conflict_keep_and_change() -> None:
    state = refine.choose(RefineState(), PartId("world_map-1"), ALL)
    held = refine.hold_conflict(state, "Драконы", "нет драконов")
    assert (held.phase, held.draft) == (Phase.CANON, "Драконы")
    assert refine.keep_wish(held).wishes[-1].text == "Драконы"
    changed = refine.change_wish(held)
    assert (changed.phase, changed.draft, changed.wishes) == (Phase.WISH, "Драконы", ())


def test_state_roundtrip_and_buttons_fit() -> None:
    state = refine.record_wish(refine.choose(RefineState(), PartId("world_map-1"), ALL), "x")
    state = refine.choose(state, PartId("region-1"), None)
    state = refine.hold_conflict(refine.choose(state, PartId("region-2"), NOTHING), "y", "z")
    assert RefineState.from_data(json.loads(json.dumps(state.to_data()))) == Ok(state)
    assert not isinstance(RefineState.from_data({"revision": -1}), Ok)
    survey = SurveyState("a" * 12, revision=10**6)
    big = RefineState(revision=10**6)
    for press in Press:
        assert len(refine.button(survey, big, press).encode()) <= 64


def test_marker_stub_is_deterministic() -> None:
    canon = (Canon("world-rules", None, "Без магии"),)
    check = MarkerWishCanonCheck()
    wish = Wish("w", PartId("world_map-1"), "Магия !канон")
    assert isinstance(asyncio.run(check.check(wish, canon)).value, str)  # type: ignore[union-attr]
    assert asyncio.run(check.check(Wish("w", None, "Горы"), canon)) == Ok(None)


def test_state_with_phase_fields_out_of_step_is_err() -> None:
    held = refine.hold_conflict(refine.choose(RefineState(), PartId("world_map-1"), ALL), "y", "z")
    data = held.to_data()
    for broken in (
        {**data, "conflict": None},
        {**data, "place": None},
        {**data, "phase": "wish"},
        {**data, "phase": "depth"},
        {**RefineState().to_data(), "phase": "wish"},
        {**data, "stopped": True},
        {**data, "place": "region-9"},
        {**data, "answers": [None]},
    ):
        assert not isinstance(RefineState.from_data(broken), Ok), broken
