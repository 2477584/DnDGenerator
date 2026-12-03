from dataclasses import dataclass, field, replace
from enum import Enum
from typing import Any

from dnd_creator.bot import texts
from dnd_creator.domain.model import AdventureSpec, Canon, OrderType, PartOrder
from dnd_creator.domain.result import Err, Ok, Result

WORLD_RULES_CANON_ID = "world-rules"
WORLD_MAPS = 1
PART_TYPES: tuple[OrderType, ...] = tuple(part for part in OrderType if part is not OrderType.WORLD_MAP)
STEPS = 1 + len(PART_TYPES)
MAX_PART_COUNT = 50

type Volume = int | None


class Choice(Enum):
    AUTO = "auto"
    NONE = "none"
    KEEP = "keep"


@dataclass(frozen=True)
class SurveyState:
    survey_id: str
    step: int = 0
    revision: int = 0
    world_rules: str | None = None
    volumes: dict[OrderType, Volume] = field(default_factory=dict)

    def to_data(self) -> dict[str, Any]:
        return {
            "step": self.step,
            "revision": self.revision,
            "world_rules": self.world_rules,
            "volumes": {part.value: count for part, count in self.volumes.items()},
            "survey_id": self.survey_id,
        }

    @staticmethod
    def from_data(data: Any) -> Result["SurveyState", str]:
        match data:
            case {
                "step": int(step),
                "revision": int(revision),
                "world_rules": str() | None as world_rules,
                "volumes": dict(volumes),
                "survey_id": str(survey_id),
            } if type(step) is int and type(revision) is int and 0 <= step <= STEPS and revision >= 0:
                parsed: dict[OrderType, Volume] = {}
                for key, count in volumes.items():
                    if key not in PART_TYPES or not (count is None or (type(count) is int and count >= 0)):
                        return Err(f"bad survey volume {key!r}={count!r}")
                    parsed[OrderType(key)] = count
                return Ok(SurveyState(survey_id, step, revision, world_rules, parsed))
            case _:
                return Err("bad survey state shape")


def is_complete(state: SurveyState) -> bool:
    return state.step == STEPS


def current_part(state: SurveyState) -> OrderType | None:
    return None if state.step == 0 else PART_TYPES[state.step - 1]


def saved_answer(state: SurveyState) -> str | None:
    if state.step == 0:
        return state.world_rules
    part = PART_TYPES[state.step - 1]
    return texts.volume_text(state.volumes[part]) if part in state.volumes else None


def choice_button(state: SurveyState, choice: Choice) -> str:
    return f"survey:{state.survey_id}.{state.step}.{state.revision}:{choice.value}"


def pressed(state: SurveyState, data: str) -> Choice | None:
    return next((choice for choice in Choice if data == choice_button(state, choice)), None)


def _parse_volume(reply: str | Choice) -> Result[Volume, str]:
    match reply:
        case Choice.AUTO:
            return Ok(None)
        case Choice.NONE:
            return Ok(0)
        case str() if reply.strip().isdecimal():
            count = int(reply.strip())
            return Ok(count) if count <= MAX_PART_COUNT else Err(texts.volume_too_large(MAX_PART_COUNT))
        case _:
            return Err(texts.INVALID_VOLUME)


def answer(state: SurveyState, reply: str | Choice) -> Result[SurveyState, str]:
    if is_complete(state):
        return Err("survey already complete")
    advanced = replace(state, step=state.step + 1, revision=state.revision + 1)
    if reply is Choice.KEEP:
        return Ok(advanced) if saved_answer(state) is not None else Err(texts.NOTHING_TO_KEEP)
    if state.step == 0:
        rules = reply.strip() if isinstance(reply, str) else ""
        return Ok(replace(advanced, world_rules=rules)) if rules else Err(texts.INVALID_WORLD_RULES)
    match _parse_volume(reply):
        case Ok(count):
            part = PART_TYPES[state.step - 1]
            return Ok(replace(advanced, volumes={**state.volumes, part: count}))
        case Err() as error:
            return error


def restart_for_edit(state: SurveyState) -> SurveyState:
    return replace(state, step=0, revision=state.revision + 1)


def build_spec(state: SurveyState) -> AdventureSpec:
    canon = () if state.world_rules is None else (Canon(WORLD_RULES_CANON_ID, None, state.world_rules),)
    order = tuple(
        PartOrder(part, WORLD_MAPS if part is OrderType.WORLD_MAP else state.volumes.get(part)) for part in OrderType
    )
    return AdventureSpec(language="ru", order=order, canon=canon)
