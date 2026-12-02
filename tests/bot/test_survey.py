from dnd_creator.bot.survey import (
    AUTO,
    KEEP,
    NONE,
    SurveyState,
    answer,
    build_spec,
    is_complete,
    restart_for_edit,
)
from dnd_creator.domain.model import Canon, OrderType, PartOrder
from dnd_creator.domain.result import Err, Ok


def _run(state: SurveyState, *inputs: str) -> SurveyState:
    for item in inputs:
        result = answer(state, item)
        assert isinstance(result, Ok), result
        state = result.value
    return state


def _complete() -> SurveyState:
    volumes = ["3", AUTO, NONE] + ["1"] * (len(OrderType) - 3)
    return _run(SurveyState(), "Мир без магии", *volumes)


def test_first_question_is_world_rules_stored_as_canon() -> None:
    state = _complete()
    assert is_complete(state)
    spec = build_spec(state)
    assert spec.language == "ru"
    assert spec.canon == (Canon(id="world-rules", target=None, text="Мир без магии"),)
    assert spec.wishes == ()


def test_one_volume_question_per_part_type_auto_is_none_and_not_needed_is_zero() -> None:
    spec = build_spec(_complete())
    types = list(OrderType)
    assert [o.part_type for o in spec.order] == types
    assert spec.order[0] == PartOrder(types[0], 3)
    assert spec.order[1] == PartOrder(types[1], None)
    assert spec.order[2] == PartOrder(types[2], 0)


def test_invalid_answer_is_rejected_and_state_unchanged() -> None:
    state = _run(SurveyState(), "Мир")
    for bad in ("много", "-2", "", "1.5"):
        result = answer(state, bad)
        assert isinstance(result, Err)
        assert result.error
    assert isinstance(answer(SurveyState(), "   "), Err)


def test_revision_bumps_on_every_change_and_json_round_trip() -> None:
    state = _run(SurveyState(), "Мир", "2")
    assert state.revision == 2
    restored = SurveyState.parse(state.to_json())
    assert restored == Ok(state)
    assert not is_complete(state)


def test_from_json_rejects_garbage() -> None:
    assert isinstance(SurveyState.parse("{}"), Err)
    assert isinstance(SurveyState.parse("not json"), Err)
    bool_step = '{"step": true, "revision": 0, "world_rules": null, "volumes": {}}'
    assert isinstance(SurveyState.parse(bool_step), Err)


def test_edit_restarts_at_first_question_keeping_answers() -> None:
    done = _complete()
    edited = restart_for_edit(done)
    assert edited.step == 0 and edited.revision == done.revision + 1
    assert not is_complete(edited)
    kept = _run(edited, *([KEEP] * (len(OrderType) + 1)))
    assert build_spec(kept) == build_spec(done)


def test_keep_without_saved_answer_is_rejected() -> None:
    assert isinstance(answer(SurveyState(), KEEP), Err)
