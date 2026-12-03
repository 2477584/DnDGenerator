from dataclasses import dataclass, replace
from enum import Enum, StrEnum
from typing import Any

from dnd_creator.bot.survey import SurveyState
from dnd_creator.domain.model import AdventureSpec, NodeInput, NodeMode, OrderType, PartId, RefinementDepth, Wish
from dnd_creator.domain.result import Err, Ok, Result
from dnd_creator.generation.ports import PartSlot

PLACE_TYPES: tuple[OrderType, ...] = (
    OrderType.WORLD_MAP, OrderType.REGION, OrderType.LOCATION, OrderType.SUB_LOCATION, OrderType.QUEST,
)


type Depth = RefinementDepth | None


class Phase(StrEnum):
    DEPTH = "depth"
    WISH = "wish"
    CANON = "canon"


class Press(Enum):
    AUTO = "auto"
    ALL = "all"
    MAIN_LINES = "main"
    NOTHING = "nothing"
    REST_AUTO = "rest"
    NO_WISH = "nowish"
    KEEP_WISH = "keep"
    CHANGE_WISH = "change"


PHASE_PRESSES: dict[Phase, tuple[Press, ...]] = {
    Phase.DEPTH: (Press.AUTO, Press.ALL, Press.MAIN_LINES, Press.NOTHING, Press.REST_AUTO),
    Phase.WISH: (Press.NO_WISH,),
    Phase.CANON: (Press.KEEP_WISH, Press.CHANGE_WISH),
}

DEPTH_OF_PRESS: dict[Press, Depth] = {
    Press.AUTO: None,
    Press.ALL: RefinementDepth.ALL,
    Press.MAIN_LINES: RefinementDepth.MAIN_LINES,
    Press.NOTHING: RefinementDepth.NOTHING,
}


@dataclass(frozen=True, slots=True)
class RefineState:
    revision: int = 0
    answers: tuple[tuple[PartId, Depth], ...] = ()
    wishes: tuple[Wish, ...] = ()
    phase: Phase = Phase.DEPTH
    place: PartId | None = None
    draft: str | None = None
    conflict: str | None = None
    stopped: bool = False

    def to_data(self) -> dict[str, Any]:
        return {
            "revision": self.revision,
            "answers": [[str(node), depth] for node, depth in self.answers],
            "wishes": [{"id": w.id, "target": w.target, "text": w.text} for w in self.wishes],
            "phase": self.phase.value,
            "place": self.place,
            "draft": self.draft,
            "conflict": self.conflict,
            "stopped": self.stopped,
        }

    @staticmethod
    def from_data(data: Any) -> Result["RefineState", str]:
        match data:
            case {
                "revision": int(revision), "answers": list(answers), "wishes": list(wishes), "phase": str(phase),
                "place": str() | None as place, "draft": str() | None as draft,
                "conflict": str() | None as conflict, "stopped": bool(stopped),
            } if type(revision) is int and revision >= 0 and phase in Phase and _phase_fields_fit(
                Phase(phase), place, draft, conflict, stopped,
            ):
                parsed_answers: list[tuple[PartId, Depth]] = []
                for item in answers:
                    match item:
                        case [str(node), None]:
                            parsed_answers.append((PartId(node), None))
                        case [str(node), str(depth)] if depth in RefinementDepth:
                            parsed_answers.append((PartId(node), RefinementDepth(depth)))
                        case _:
                            return Err(f"bad refinement answer {item!r}")
                if place is not None and place not in {node for node, _ in parsed_answers}:
                    return Err(f"pending place {place!r} has no answer")
                parsed_wishes: list[Wish] = []
                for item in wishes:
                    match item:
                        case {"id": str(wid), "target": str(target), "text": str(text)}:
                            parsed_wishes.append(Wish(wid, PartId(target), text))
                        case _:
                            return Err(f"bad refinement wish {item!r}")
                return Ok(RefineState(
                    revision, tuple(parsed_answers), tuple(parsed_wishes), Phase(phase),
                    None if place is None else PartId(place), draft, conflict, stopped,
                ))
            case _:
                return Err("bad refinement state shape")


def _phase_fields_fit(phase: Phase, place: str | None, draft: str | None, conflict: str | None, stopped: bool) -> bool:
    match phase:
        case Phase.DEPTH:
            return place is None and draft is None and conflict is None
        case Phase.WISH:
            return place is not None and conflict is None and not stopped
        case Phase.CANON:
            return place is not None and draft is not None and conflict is not None and not stopped


def places(slots: tuple[PartSlot, ...]) -> tuple[PartSlot, ...]:
    return tuple(slot for slot in slots if slot.part_type in PLACE_TYPES)


def _opens(answers: dict[PartId, Depth], node: PartId | None) -> bool:
    return node is not None and answers.get(node) is RefinementDepth.ALL


def _eligible(slot: PartSlot, world_map: PartId | None, answers: dict[PartId, Depth]) -> bool:
    match slot.part_type:
        case OrderType.WORLD_MAP:
            return True
        case OrderType.REGION:
            return _opens(answers, world_map)
        case OrderType.LOCATION:
            return _opens(answers, slot.region)
        case OrderType.SUB_LOCATION:
            return _opens(answers, slot.parent_location)
        case _:
            return any(_opens(answers, location) for location in slot.locations)


def current_place(slots: tuple[PartSlot, ...], state: RefineState) -> PartSlot | None:
    candidates = places(slots)
    if state.phase is not Phase.DEPTH:
        return next(slot for slot in candidates if slot.part_id == state.place)
    if state.stopped:
        return None
    answers = dict(state.answers)
    world_map = next((s.part_id for s in candidates if s.part_type is OrderType.WORLD_MAP), None)
    return next(
        (s for s in candidates if s.part_id not in answers and _eligible(s, world_map, answers)), None,
    )


def button(survey: SurveyState, state: RefineState, press: Press) -> str:
    return f"refine:{survey.survey_id}.{survey.revision}.{state.revision}:{press.value}"


def pressed(survey: SurveyState, state: RefineState, data: str) -> Press | None:
    return next((p for p in PHASE_PRESSES[state.phase] if data == button(survey, state, p)), None)


def _next(state: RefineState, **changes: Any) -> RefineState:
    return replace(state, revision=state.revision + 1, **changes)


def choose(state: RefineState, place: PartId, depth: Depth) -> RefineState:
    answered = _next(state, answers=state.answers + ((place, depth),))
    if depth is None:
        return answered
    return replace(answered, phase=Phase.WISH, place=place, draft=None)


def stop(state: RefineState) -> RefineState:
    return _next(state, stopped=True)


def skip_wish(state: RefineState) -> RefineState:
    return _next(state, phase=Phase.DEPTH, place=None, draft=None, conflict=None)


def wish_for(state: RefineState, text: str) -> Wish:
    assert state.place is not None
    return Wish(f"wish-{state.place}", state.place, text)


def record_wish(state: RefineState, text: str) -> RefineState:
    wish = wish_for(state, text)
    return _next(state, wishes=state.wishes + (wish,), phase=Phase.DEPTH, place=None, draft=None, conflict=None)


def hold_conflict(state: RefineState, text: str, conflict: str) -> RefineState:
    return _next(state, phase=Phase.CANON, draft=text, conflict=conflict)


def keep_wish(state: RefineState) -> RefineState:
    assert state.draft is not None
    return record_wish(state, state.draft)


def change_wish(state: RefineState) -> RefineState:
    return _next(state, phase=Phase.WISH, conflict=None)


def spec(base: AdventureSpec, state: RefineState) -> AdventureSpec:
    node_inputs = tuple(
        NodeInput(node, NodeMode.AUTO if depth is None else NodeMode.COAUTHOR, depth, None)
        for node, depth in state.answers
    )
    return replace(base, node_inputs=node_inputs, wishes=state.wishes)
