import json
from dataclasses import dataclass, field, replace
from typing import Any

from dnd_creator.bot import texts
from dnd_creator.domain.model import AdventureSpec, Canon, OrderType, PartOrder
from dnd_creator.domain.result import Err, Ok, Result

AUTO = "vol:auto"
NONE = "vol:none"
KEEP = "survey:keep"
WORLD_RULES_CANON_ID = "world-rules"
PART_TYPES: tuple[OrderType, ...] = tuple(OrderType)
STEPS = 1 + len(PART_TYPES)

type Volume = int | None


@dataclass(frozen=True)
class SurveyState:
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
        }

    def to_json(self) -> str:
        return json.dumps(self.to_data(), ensure_ascii=False)

    @staticmethod
    def from_data(data: Any) -> Result["SurveyState", str]:
        match data:
            case {
                "step": int(step),
                "revision": int(revision),
                "world_rules": str() | None as world_rules,
                "volumes": dict(volumes),
            } if type(step) is int and type(revision) is int and 0 <= step <= STEPS and revision >= 0:
                parsed: dict[OrderType, Volume] = {}
                for key, count in volumes.items():
                    if key not in OrderType or not (count is None or (type(count) is int and count >= 0)):
                        return Err(f"bad survey volume {key!r}={count!r}")
                    parsed[OrderType(key)] = count
                return Ok(SurveyState(step, revision, world_rules, parsed))
            case _:
                return Err("bad survey state shape")

    @staticmethod
    def parse(raw: str) -> Result["SurveyState", str]:
        try:
            data = json.loads(raw)
        except json.JSONDecodeError as error:
            return Err(f"survey state is not JSON: {error}")
        return SurveyState.from_data(data)


def is_complete(state: SurveyState) -> bool:
    return state.step == STEPS


def current_part(state: SurveyState) -> OrderType | None:
    return None if state.step == 0 else PART_TYPES[state.step - 1]


def saved_answer(state: SurveyState) -> str | None:
    if state.step == 0:
        return state.world_rules
    part = PART_TYPES[state.step - 1]
    return texts.volume_text(state.volumes[part]) if part in state.volumes else None


def _parse_volume(text: str) -> Result[Volume, str]:
    match text:
        case "vol:auto":
            return Ok(None)
        case "vol:none":
            return Ok(0)
        case _ if text.strip().isdecimal():
            return Ok(int(text.strip()))
        case _:
            return Err(texts.INVALID_VOLUME)


def answer(state: SurveyState, text: str) -> Result[SurveyState, str]:
    if is_complete(state):
        return Err("survey already complete")
    advanced = replace(state, step=state.step + 1, revision=state.revision + 1)
    if text == KEEP:
        return Ok(advanced) if saved_answer(state) is not None else Err(texts.NOTHING_TO_KEEP)
    if state.step == 0:
        rules = text.strip()
        return Ok(replace(advanced, world_rules=rules)) if rules else Err(texts.INVALID_WORLD_RULES)
    match _parse_volume(text):
        case Ok(count):
            part = PART_TYPES[state.step - 1]
            return Ok(replace(advanced, volumes={**state.volumes, part: count}))
        case Err() as error:
            return error


def restart_for_edit(state: SurveyState) -> SurveyState:
    return replace(state, step=0, revision=state.revision + 1)


def build_spec(state: SurveyState) -> AdventureSpec:
    canon = () if state.world_rules is None else (Canon(WORLD_RULES_CANON_ID, None, state.world_rules),)
    order = tuple(PartOrder(part, state.volumes.get(part)) for part in PART_TYPES)
    return AdventureSpec(language="ru", order=order, canon=canon)
