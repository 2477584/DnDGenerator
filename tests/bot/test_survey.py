from dnd_creator.bot.survey import (
    MAX_PART_COUNT,
    PART_TYPES,
    Choice,
    SurveyState,
    answer,
    build_spec,
    choice_button,
    is_complete,
    pressed,
    restart_for_edit,
)
from dnd_creator.domain.model import Canon, OrderType, PartOrder
from dnd_creator.domain.result import Err, Ok


def _run(state: SurveyState, *inputs: str | Choice) -> SurveyState:
    for item in inputs:
        result = answer(state, item)
        assert isinstance(result, Ok), result
        state = result.value
    return state


def _complete() -> SurveyState:
    volumes: list[str | Choice] = ["3", Choice.AUTO, Choice.NONE] + ["1"] * (len(PART_TYPES) - 3)
    return _run(SurveyState("s1"), "Мир без магии", *volumes)


def test_first_question_is_world_rules_stored_as_canon() -> None:
    state = _complete()
    assert is_complete(state)
    spec = build_spec(state)
    assert spec.language == "ru"
    assert spec.canon == (Canon(id="world-rules", target=None, text="Мир без магии"),)
    assert spec.wishes == ()


def test_world_map_never_asked_and_fixed_at_one() -> None:
    assert OrderType.WORLD_MAP not in PART_TYPES
    spec = build_spec(_complete())
    assert [o.part_type for o in spec.order] == list(OrderType)
    counts = {o.part_type: o.count for o in spec.order}
    assert counts[OrderType.WORLD_MAP] == 1
    assert spec.order[1:4] == (
        PartOrder(PART_TYPES[0], 3), PartOrder(PART_TYPES[1], None), PartOrder(PART_TYPES[2], 0),
    )


def test_invalid_answer_is_rejected_and_state_unchanged() -> None:
    state = _run(SurveyState("s1"), "Мир")
    for bad in ("много", "-2", "", "1.5", "auto", "none", "keep"):
        result = answer(state, bad)
        assert isinstance(result, Err)
        assert result.error
    assert isinstance(answer(SurveyState("s1"), "   "), Err)


def test_revision_bumps_on_every_change_and_data_round_trip() -> None:
    state = _run(SurveyState("s1"), "Мир", "2")
    assert state.revision == 2
    assert SurveyState.from_data(state.to_data()) == Ok(state)
    assert not is_complete(state)


def test_from_data_rejects_garbage() -> None:
    assert isinstance(SurveyState.from_data({}), Err)
    bad_step = {"step": True, "revision": 0, "world_rules": None, "volumes": {}}
    assert isinstance(SurveyState.from_data(bad_step), Err)
    world_map = {"step": 1, "revision": 1, "world_rules": "x", "volumes": {"world_map": 2}}
    assert isinstance(SurveyState.from_data(world_map), Err)


def test_edit_restarts_at_first_question_keeping_answers() -> None:
    done = _complete()
    edited = restart_for_edit(done)
    assert edited.step == 0 and edited.revision == done.revision + 1
    assert not is_complete(edited)
    kept = _run(edited, *([Choice.KEEP] * (len(PART_TYPES) + 1)))
    assert build_spec(kept) == build_spec(done)


def test_keep_without_saved_answer_is_rejected() -> None:
    assert isinstance(answer(SurveyState("s1"), Choice.KEEP), Err)


def test_button_is_bound_to_its_question() -> None:
    at_first_volume = _run(SurveyState("s1"), "Мир")
    data = choice_button(at_first_volume, Choice.NONE)
    assert pressed(at_first_volume, data) is Choice.NONE
    answered = _run(at_first_volume, Choice.NONE)
    assert pressed(answered, data) is None
    edited = restart_for_edit(_complete())
    assert pressed(edited, choice_button(SurveyState("s1"), Choice.KEEP)) is None
    assert pressed(at_first_volume, "go:q1") is None


def test_survey_id_is_required() -> None:
    import pytest

    with pytest.raises(TypeError):
        SurveyState()  # type: ignore[call-arg]


def test_volume_above_limit_is_reasked_naming_the_limit() -> None:
    state = _run(SurveyState("s1"), "Мир")
    assert answer(state, str(MAX_PART_COUNT)) == Ok(_run(state, str(MAX_PART_COUNT)))
    match answer(state, str(MAX_PART_COUNT + 1)):
        case Err(explanation):
            assert str(MAX_PART_COUNT) in explanation
        case other:
            raise AssertionError(other)
    assert MAX_PART_COUNT == 50
