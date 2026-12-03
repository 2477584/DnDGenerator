import hashlib
import json
import logging
import uuid
from dataclasses import dataclass, replace
from enum import StrEnum
from typing import Any

from dnd_creator.bot import refine, texts
from dnd_creator.bot.ports import Estimator, Generator, PriceQuote, Renderer, SessionStore, WishCanonCheck
from dnd_creator.bot.refine import Phase, Press, RefineState
from dnd_creator.bot.survey import (
    Choice,
    SurveyState,
    answer,
    build_spec,
    choice_button,
    current_part,
    is_complete,
    pressed,
    restart_for_edit,
    saved_answer,
)
from dnd_creator.domain.codec import adventure_from_json, adventure_to_json
from dnd_creator.domain.generator import REFUSALS, GenerationError
from dnd_creator.domain.model import (
    Adventure,
    AdventureSpec,
    BestiaryEntry,
    Character,
    Combat,
    Event,
    Finding,
    FindingAxis,
    Item,
    Location,
    NodeMode,
    PartId,
    Quest,
    Region,
    WorldMap,
    mark_unresolved,
)
from dnd_creator.domain.result import Err, Ok, Result
from dnd_creator.generation.planner import plan_parts
from dnd_creator.generation.ports import PartSlot

log = logging.getLogger(__name__)

RECENT_UPDATES = 32
START = "/start"
CANCEL = "/cancel"
CANCEL_YES = "cancel:yes"
CANCEL_NO = "cancel:no"
GO_PREFIX = "go:"
EDIT_PREFIX = "edit:"
FIX_PREFIX = "fix:"
DELIVER_PREFIX = "deliver:"
RENDER_PREFIX = "render:"
PAGE_PREFIX = "page:"
REVIEW_PAGE = 10


@dataclass(frozen=True, slots=True)
class Button:
    label: str
    data: str


@dataclass(frozen=True, slots=True)
class Text:
    text: str
    buttons: tuple[Button, ...] = ()


@dataclass(frozen=True, slots=True)
class Document:
    filename: str
    html: str
    doc_id: str


@dataclass(frozen=True, slots=True)
class StartGeneration:
    chat_key: str


@dataclass(frozen=True, slots=True)
class StartCorrection:
    chat_key: str


type Outgoing = Text | Document | StartGeneration | StartCorrection


@dataclass(frozen=True, slots=True)
class Incoming:
    update_id: int
    text: str | None = None
    button: str | None = None


class Stage(StrEnum):
    SURVEY = "survey"
    REFINE = "refine"
    QUOTE = "quote"
    GENERATING = "generating"
    REVIEW = "review"
    CORRECTING = "correcting"
    RENDER_FAILED = "render_failed"
    READY = "ready"
    DELIVERED = "delivered"


@dataclass(frozen=True, slots=True)
class Session:
    stage: Stage
    survey: SurveyState
    quote: PriceQuote | None = None
    quote_revision: int | None = None
    html: str | None = None
    doc_id: str | None = None
    recent_updates: tuple[int, ...] = ()
    confirming_cancel: bool = False
    refine: RefineState = RefineState()
    adventure: Adventure | None = None
    review_id: str | None = None
    correcting: int | None = None
    attempts_after: int | None = None

    def to_json(self) -> str:
        quote = None if self.quote is None else {
            "quote_id": self.quote.quote_id, "amount_text": self.quote.amount_text, "demo": self.quote.demo,
        }
        return json.dumps({
            "stage": self.stage.value, "survey": self.survey.to_data(), "quote": quote,
            "quote_revision": self.quote_revision, "html": self.html, "doc_id": self.doc_id,
            "recent_updates": list(self.recent_updates), "confirming_cancel": self.confirming_cancel,
            "refine": self.refine.to_data(),
            "adventure": None if self.adventure is None else adventure_to_json(self.adventure),
            "review_id": self.review_id, "correcting": self.correcting, "attempts_after": self.attempts_after,
        }, ensure_ascii=False)

    @staticmethod
    def parse(raw: str) -> Result["Session", str]:
        try:
            data: Any = json.loads(raw)
        except (ValueError, RecursionError) as error:
            return Err(f"session is not JSON: {error}")
        match data:
            case {
                "stage": str(stage), "survey": survey_data, "quote": quote_data,
                "quote_revision": int() | None as quote_revision, "html": str() | None as html,
                "doc_id": str() | None as doc_id,
                "recent_updates": list(recent), "confirming_cancel": bool(confirming), "refine": refine_data,
                "adventure": str() | None as adventure_data, "review_id": str() | None as review_id,
                "correcting": int() | None as correcting, "attempts_after": int() | None as attempts_after,
            } if (
                stage in Stage
                and all(n is None or type(n) is int for n in (quote_revision, correcting, attempts_after))
                and all(type(u) is int for u in recent)
            ):
                match quote_data:
                    case None:
                        quote = None
                    case {"quote_id": str(qid), "amount_text": str(amount), "demo": bool(demo)}:
                        quote = PriceQuote(qid, amount, demo)
                    case _:
                        return Err("bad session quote")
                adventure: Adventure | None = None
                if adventure_data is not None:
                    match adventure_from_json(adventure_data):
                        case Err(error):
                            return Err(f"bad session adventure: {error}")
                        case Ok(adventure):
                            pass
                match SurveyState.from_data(survey_data), RefineState.from_data(refine_data):
                    case Ok(survey), Ok(refined):
                        session = Session(
                            Stage(stage), survey, quote, quote_revision, html, doc_id, tuple(recent), confirming,
                            refined, adventure, review_id, correcting, attempts_after,
                        )
                        broken = _inconsistency(session)
                        return Ok(session) if broken is None else Err(f"inconsistent session: {broken}")
                    case Err() as error, _:
                        return error
                    case _, Err() as error:
                        return error
            case _:
                return Err("bad session shape")


def _inconsistency(session: Session) -> str | None:
    reviewing = session.stage in (Stage.REVIEW, Stage.CORRECTING, Stage.RENDER_FAILED)
    if any(reviewing != (value is not None) for value in (session.adventure, session.review_id)):
        return f"stage {session.stage} with adventure or review id present={not reviewing}"
    if (session.stage is Stage.SURVEY) == is_complete(session.survey):
        return f"stage {session.stage} with survey complete={is_complete(session.survey)}"
    if session.stage is Stage.GENERATING and session.quote is None:
        return "generating without a quote"
    ready = session.stage is Stage.READY
    if any(ready != (value is not None) for value in (session.html, session.doc_id)):
        return f"stage {session.stage} with document present={not ready}"
    if session.stage is Stage.REVIEW:
        assert session.adventure is not None
        if not unresolved(session.adventure) or session.adventure.master_attempts_left <= 0:
            return "review without findings or attempts left"
    if session.stage is Stage.REFINE and session.refine.place is not None:
        match plan_parts(build_spec(session.survey)):
            case Ok(slots) if session.refine.place in {s.part_id for s in refine.places(slots)}:
                pass
            case _:
                return f"refinement place {session.refine.place} is not a planned place"
    if session.stage is not Stage.CORRECTING:
        if session.correcting is not None or session.attempts_after is not None:
            return f"correction claim outside correcting at stage {session.stage}"
        return None
    assert session.adventure is not None
    if session.correcting is None or not 0 <= session.correcting < len(unresolved(session.adventure)):
        return f"correcting finding {session.correcting} that is not listed"
    if session.attempts_after != session.adventure.master_attempts_left - 1 or session.attempts_after < 0:
        return f"attempts after correction {session.attempts_after} do not follow the adventure"
    return None


def _new_session() -> Session:
    return Session(Stage.SURVEY, SurveyState(uuid.uuid4().hex[:12]))


def _question(survey: SurveyState) -> Text:
    saved = saved_answer(survey)
    choices = () if survey.step == 0 else ((texts.BTN_AUTO, Choice.AUTO), (texts.BTN_NONE, Choice.NONE))
    if saved is not None:
        choices += ((texts.keep_label(saved), Choice.KEEP),)
    buttons = tuple(Button(label, choice_button(survey, choice)) for label, choice in choices)
    return Text(texts.question(current_part(survey), saved), buttons)


def _quote_message(quote: PriceQuote, prefix: str | None = None) -> Text:
    body = texts.quote(quote.amount_text, quote.demo)
    return Text(
        body if prefix is None else f"{prefix}\n{body}",
        (Button(texts.BTN_GO, GO_PREFIX + quote.quote_id), Button(texts.BTN_EDIT, EDIT_PREFIX + quote.quote_id)),
    )


def _spec(session: Session) -> AdventureSpec:
    return refine.spec(build_spec(session.survey), session.refine)


def _refine_question(session: Session, place: PartSlot) -> Text:
    state = session.refine
    name = texts.place_name(place.part_type, place.part_id.rsplit("-", 1)[-1])
    match state.phase:
        case Phase.DEPTH:
            labels = {
                Press.AUTO: texts.BTN_DEPTH_AUTO, Press.ALL: texts.BTN_DEPTH_ALL,
                Press.MAIN_LINES: texts.BTN_DEPTH_MAIN, Press.NOTHING: texts.BTN_DEPTH_NOTHING,
                Press.REST_AUTO: texts.BTN_REST_AUTO,
            }
            body = texts.depth_question(name)
        case Phase.WISH:
            labels = {Press.NO_WISH: texts.BTN_NO_WISH}
            body = texts.wish_question(name, state.draft)
        case Phase.CANON:
            assert state.draft is not None and state.conflict is not None
            labels = {Press.KEEP_WISH: texts.BTN_KEEP_WISH, Press.CHANGE_WISH: texts.BTN_CHANGE_WISH}
            body = texts.canon_warning(name, state.draft, state.conflict)
    return Text(body, tuple(Button(label, refine.button(session.survey, state, p)) for p, label in labels.items()))


def unresolved(adventure: Adventure) -> tuple[Finding, ...]:
    return tuple(f for review in adventure.reviews for f in review.findings)


def _part_name(adventure: Adventure, part_id: PartId) -> str:
    part = next((p for p in adventure.parts if p.id == part_id), None)
    match part:
        case Region() | Location() | BestiaryEntry() | Item() | Event():
            return part.name
        case WorldMap():
            return texts.PART_WORLD_MAP
        case Quest():
            return texts.PART_QUEST
        case Character():
            return texts.PART_CHARACTER
        case Combat():
            return texts.PART_COMBAT
        case None:
            return str(part_id)


def _frozen_parts(adventure: Adventure) -> frozenset[PartId]:
    return frozenset(n.node for n in adventure.spec.node_inputs if n.mode is NodeMode.FROZEN)


def _pages(findings: int) -> int:
    return max(1, -(-findings // REVIEW_PAGE))


def _review_message(session: Session, prefix: str | None = None, page: int = 0) -> Text:
    adventure, review_id = session.adventure, session.review_id
    assert adventure is not None and review_id is not None
    frozen = _frozen_parts(adventure)
    first = page * REVIEW_PAGE
    every = unresolved(adventure)
    shown = tuple(enumerate(every[first:first + REVIEW_PAGE], first))
    lines = [
        texts.review_line(
            i + 1, f.axis is FindingAxis.CONSISTENCY, _part_name(adventure, f.target.part), f.text,
            f.target.part in frozen,
        )
        for i, f in shown
    ]
    pages = _pages(len(every))
    any_frozen = any(f.target.part in frozen for _, f in shown)
    body = texts.review(lines, any_frozen, page + 1, pages, adventure.master_attempts_left)
    fixes = tuple(
        Button(texts.fix_label(i + 1), f"{FIX_PREFIX}{review_id}:{i}") for i, f in shown if f.target.part not in frozen
    )
    turns = tuple(
        Button(label, f"{PAGE_PREFIX}{review_id}:{to}")
        for label, to in ((texts.BTN_PREV_PAGE, page - 1), (texts.BTN_NEXT_PAGE, page + 1)) if 0 <= to < pages
    )
    return Text(
        body if prefix is None else f"{prefix}\n{body}",
        (*fixes, *turns, Button(texts.BTN_DELIVER_AS_IS, DELIVER_PREFIX + review_id)),
    )


def _button_index(button: str | None, prefix: str, count: int) -> int | None:
    if button is None or not button.startswith(prefix):
        return None
    number = button.removeprefix(prefix)
    if not (number.isascii() and number.isdecimal()) or (len(number) > 1 and number.startswith("0")):
        return None
    index = int(number)
    return index if index < count else None


def _render_retry_message(session: Session, prefix: str | None = None) -> Text:
    assert session.review_id is not None
    body = texts.RENDER_FAILED
    return Text(
        body if prefix is None else f"{prefix}\n{body}",
        (Button(texts.BTN_RETRY_RENDER, RENDER_PREFIX + session.review_id),),
    )


def _fix_index(session: Session, incoming: Incoming) -> int | None:
    if session.stage is not Stage.REVIEW or session.adventure is None or incoming.button is None:
        return None
    findings = unresolved(session.adventure)
    index = _button_index(incoming.button, f"{FIX_PREFIX}{session.review_id}:", len(findings))
    if index is None or findings[index].target.part in _frozen_parts(session.adventure):
        return None
    return index


def _new_review_id() -> str:
    return uuid.uuid4().hex[:12]


def _document(session: Session) -> Document:
    assert session.html is not None and session.doc_id is not None
    return Document(texts.DOCUMENT_FILENAME, session.html, session.doc_id)


def _command_form(incoming: Incoming) -> Incoming:
    text = incoming.text
    if text is None or not text.startswith("/"):
        return incoming
    return replace(incoming, text=text.split(maxsplit=1)[0].split("@", 1)[0])


def chat_ref(chat_key: str) -> str:
    return hashlib.sha256(chat_key.encode()).hexdigest()[:12]


class Flow:
    def __init__(
        self,
        generator: Generator,
        estimator: Estimator,
        renderer: Renderer,
        canon_check: WishCanonCheck,
        store: SessionStore,
    ) -> None:
        self._generator = generator
        self._estimator = estimator
        self._renderer = renderer
        self._canon_check = canon_check
        self._store = store

    async def handle(self, chat_key: str, incoming: Incoming) -> tuple[Outgoing, ...]:
        incoming = _command_form(incoming)
        async with self._store.locked(chat_key):
            match await self._load(chat_key):
                case Err():
                    return (Text(texts.STORE_FAILED),)
                case Ok(None):
                    if incoming.text != START:
                        return (Text(texts.NO_SESSION),)
                    session = _new_session()
                case Ok(Session() as session):
                    pass
            if incoming.update_id in session.recent_updates:
                return ()
            recent = (session.recent_updates + (incoming.update_id,))[-RECENT_UPDATES:]
            session = replace(session, recent_updates=recent)
            if self._is_current_go(session, incoming):
                session = replace(session, confirming_cancel=False)
                match self._requote_if_changed(session):
                    case (Session() as updated, out):
                        pass
                    case None:
                        updated = replace(session, stage=Stage.GENERATING)
                        out = (Text(texts.GENERATION_STARTED), StartGeneration(chat_key))
            elif (index := _fix_index(session, incoming)) is not None:
                assert session.adventure is not None
                updated = replace(
                    session, stage=Stage.CORRECTING, confirming_cancel=False, correcting=index,
                    attempts_after=session.adventure.master_attempts_left - 1,
                )
                out = (Text(texts.CORRECTION_STARTED), StartCorrection(chat_key))
            else:
                updated, out = await self._step(session, incoming)
            saved = await (self._store.delete(chat_key) if updated is None else self._store.save(chat_key, updated))
            if isinstance(saved, Err):
                log.error("session save failed for %s: %s", chat_ref(chat_key), saved.error)
                return (Text(texts.STORE_FAILED),)
        return out

    async def generate(self, chat_key: str) -> tuple[Outgoing, ...]:
        async with self._store.locked(chat_key):
            match await self._load(chat_key):
                case Ok(Session(stage=Stage.GENERATING) as generating):
                    pass
                case _:
                    log.warning("generation for %s not started: session is not generating", chat_ref(chat_key))
                    return ()
        return await self._generate(chat_key, generating)

    async def delivered(self, chat_key: str, doc_id: str) -> Result[None, str]:
        async with self._store.locked(chat_key):
            match await self._load(chat_key):
                case Ok(Session(stage=Stage.READY) as session) if session.doc_id == doc_id:
                    saved = await self._store.save(
                        chat_key, replace(session, stage=Stage.DELIVERED, html=None, doc_id=None),
                    )
                    if isinstance(saved, Err):
                        log.error("delivery save failed for %s: %s", chat_ref(chat_key), saved.error)
                    return saved
                case Ok(_):
                    log.warning("stale delivery ack ignored for %s", chat_ref(chat_key))
                    return Err("no ready document with this id")
                case Err() as error:
                    return error

    async def correct(self, chat_key: str) -> tuple[Outgoing, ...]:
        async with self._store.locked(chat_key):
            match await self._load(chat_key):
                case Ok(
                    Session(stage=Stage.CORRECTING, adventure=Adventure() as adventure, correcting=int(index)) as claimed
                ):
                    pass
                case _:
                    log.warning("correction for %s not started: session is not correcting", chat_ref(chat_key))
                    return ()
        finding = unresolved(adventure)[index]
        result = await self._generator.regenerate(adventure, (finding.target.part,), (finding,))
        async with self._store.locked(chat_key):
            match await self._load(chat_key):
                case Ok(Session(stage=Stage.CORRECTING) as current) if current.review_id == claimed.review_id:
                    pass
                case Ok(current):
                    now = "deleted" if current is None else current.stage.value
                    log.error("session for %s left correcting before completion: now %s", chat_ref(chat_key), now)
                    return (Text(texts.STORE_FAILED),)
                case Err():
                    return (Text(texts.STORE_FAILED),)
            match result:
                case Ok(corrected):
                    updated, out = self._after_adventure(current, corrected)
                case Err(error):
                    updated, out = self._correction_failed(current, adventure, error)
            saved = await self._store.save(chat_key, updated)
        if isinstance(saved, Err):
            log.error("session save after correction failed for %s: %s", chat_ref(chat_key), saved.error)
            return (Text(texts.STORE_FAILED),)
        return out

    def _correction_failed(
        self, session: Session, adventure: Adventure, error: GenerationError,
    ) -> tuple[Session, tuple[Outgoing, ...]]:
        log.error("correction failed: %s", error.code)
        if error.code in REFUSALS:
            refused = texts.CORRECTION_FROZEN if error.code == "frozen_target" else texts.CORRECTION_REFUSED
            return self._after_adventure(session, adventure, refused)
        assert session.attempts_after is not None
        spent = replace(adventure, master_attempts_left=session.attempts_after)
        match error:
            case GenerationError(code="frozen_conflict", part=str() as frozen):
                failed = texts.correction_frozen_conflict(_part_name(adventure, frozen))
            case _:
                failed = texts.CORRECTION_FAILED
        return self._after_adventure(session, spent, failed)

    async def recover(self) -> tuple[tuple[str, tuple[Outgoing, ...]], ...]:
        notices: list[tuple[str, tuple[Outgoing, ...]]] = []
        for stage in (Stage.GENERATING, Stage.CORRECTING):
            match await self._store.keys_in_stage(stage):
                case Err(error):
                    log.error("session recovery could not list sessions: %s", error)
                    continue
                case Ok(keys):
                    pass
            for chat_key in keys:
                async with self._store.locked(chat_key):
                    match await self._load(chat_key):
                        case Ok(Session(stage=Stage.GENERATING, quote=PriceQuote() as quote) as session):
                            updated = replace(session, stage=Stage.QUOTE)
                            out = (_quote_message(quote, texts.RECOVERED),)
                        case Ok(Session(stage=Stage.CORRECTING, adventure=Adventure() as adventure) as session):
                            assert session.attempts_after is not None
                            spent = replace(adventure, master_attempts_left=session.attempts_after)
                            updated, out = self._after_adventure(session, spent, texts.CORRECTION_RECOVERED)
                        case Err(error):
                            log.error("session recovery skipped chat %s: %s", chat_ref(chat_key), error)
                            continue
                        case _:
                            continue
                    saved = await self._store.save(chat_key, updated)
                if isinstance(saved, Err):
                    log.error("session recovery save failed for %s: %s", chat_ref(chat_key), saved.error)
                    continue
                notices.append((chat_key, out))
        return tuple(notices)

    async def _load(self, chat_key: str) -> Result[Session | None, str]:
        loaded = await self._store.get(chat_key)
        if isinstance(loaded, Err):
            log.error("session load failed for %s: %s", chat_ref(chat_key), loaded.error)
        return loaded

    async def _step(self, session: Session, incoming: Incoming) -> tuple[Session | None, tuple[Outgoing, ...]]:
        if session.confirming_cancel and incoming.button in (CANCEL_YES, CANCEL_NO):
            if incoming.button == CANCEL_YES:
                return None, (Text(texts.CANCELLED),)
            return replace(session, confirming_cancel=False), (Text(texts.CANCEL_KEPT),)
        session = replace(session, confirming_cancel=False)
        if incoming.text == CANCEL:
            if session.stage in (Stage.GENERATING, Stage.REVIEW, Stage.CORRECTING, Stage.RENDER_FAILED, Stage.READY):
                return session, (Text(texts.CANCEL_NOT_NOW),)
            buttons = (Button(texts.BTN_CANCEL_YES, CANCEL_YES), Button(texts.BTN_CANCEL_NO, CANCEL_NO))
            return replace(session, confirming_cancel=True), (Text(texts.CANCEL_CONFIRM, buttons),)
        match session.stage:
            case Stage.SURVEY:
                return await self._survey(session, incoming)
            case Stage.REFINE:
                return await self._refine(session, incoming)
            case Stage.QUOTE:
                return self._quote(session, incoming)
            case Stage.GENERATING:
                return session, (Text(texts.GENERATING),)
            case Stage.REVIEW:
                return self._review(session, incoming)
            case Stage.CORRECTING:
                return session, (Text(texts.CORRECTING),)
            case Stage.RENDER_FAILED:
                return self._render_failed(session, incoming)
            case Stage.READY:
                return session, (_document(session),)
            case Stage.DELIVERED:
                if incoming.text == START:
                    fresh = replace(_new_session(), recent_updates=session.recent_updates)
                    return fresh, (_question(fresh.survey),)
                return session, (Text(texts.NO_SESSION),)

    async def _survey(self, session: Session, incoming: Incoming) -> tuple[Session, tuple[Outgoing, ...]]:
        question = _question(session.survey)
        reply: str | Choice | None = incoming.text
        if incoming.button is not None:
            reply = pressed(session.survey, incoming.button)
            if reply is None:
                return session, (replace(question, text=f"{texts.STALE_BUTTON}\n{question.text}"),)
        if reply is None or reply == START:
            return session, (question,)
        if isinstance(reply, str) and reply.startswith("/"):
            return session, (replace(question, text=f"{texts.UNKNOWN_COMMAND}\n{question.text}"),)
        match answer(session.survey, reply):
            case Err(explanation):
                return session, (replace(question, text=f"{explanation}\n{question.text}"),)
            case Ok(survey):
                pass
        if not is_complete(survey):
            return replace(session, survey=survey), (_question(survey),)
        return self._start_refine(replace(session, survey=survey))

    def _start_refine(self, session: Session) -> tuple[Session, tuple[Outgoing, ...]]:
        walking = replace(session, stage=Stage.REFINE, refine=RefineState())
        match plan_parts(build_spec(session.survey)):
            case Err(errors):
                return self._back_to_survey(walking, errors)
            case Ok(slots):
                return self._refine_next(walking, slots, texts.REFINE_INTRO)

    def _back_to_survey(self, session: Session, errors: list[str]) -> tuple[Session, tuple[Outgoing, ...]]:
        survey = restart_for_edit(session.survey)
        editing = replace(session, stage=Stage.SURVEY, survey=survey, refine=RefineState())
        question = _question(survey)
        return editing, (replace(question, text=f"{texts.plan_conflict(errors)}\n{question.text}"),)

    def _refine_next(
        self, session: Session, slots: tuple[PartSlot, ...], prefix: str | None = None,
    ) -> tuple[Session, tuple[Outgoing, ...]]:
        place = refine.current_place(slots, session.refine)
        if place is None:
            return self._estimate(replace(session, stage=Stage.QUOTE))
        question = _refine_question(session, place)
        return session, (question if prefix is None else replace(question, text=f"{prefix}\n{question.text}"),)

    async def _refine(self, session: Session, incoming: Incoming) -> tuple[Session, tuple[Outgoing, ...]]:
        base = build_spec(session.survey)
        match plan_parts(base):
            case Err(errors):
                return self._back_to_survey(session, errors)
            case Ok(slots):
                pass
        state = session.refine
        if incoming.button is not None:
            press = refine.pressed(session.survey, state, incoming.button)
            if press is None:
                return self._refine_next(session, slots, texts.STALE_BUTTON)
            return self._refine_next(replace(session, refine=self._apply(slots, state, press)), slots)
        text = incoming.text
        if state.phase is not Phase.WISH or text is None or text == START:
            return self._refine_next(session, slots)
        if text.startswith("/"):
            return self._refine_next(session, slots, texts.UNKNOWN_COMMAND)
        if not text.strip():
            return self._refine_next(session, slots)
        return await self._wish(session, slots, base, text.strip())

    @staticmethod
    def _apply(slots: tuple[PartSlot, ...], state: RefineState, press: Press) -> RefineState:
        match press:
            case Press.REST_AUTO:
                return refine.stop(state)
            case Press.NO_WISH:
                return refine.skip_wish(state)
            case Press.KEEP_WISH:
                return refine.keep_wish(state)
            case Press.CHANGE_WISH:
                return refine.change_wish(state)
            case _:
                place = refine.current_place(slots, state)
                assert place is not None
                return refine.choose(state, place.part_id, refine.DEPTH_OF_PRESS[press])

    async def _wish(
        self, session: Session, slots: tuple[PartSlot, ...], base: AdventureSpec, text: str,
    ) -> tuple[Session, tuple[Outgoing, ...]]:
        state = session.refine
        match await self._canon_check.check(refine.wish_for(state, text), base.canon):
            case Ok(None):
                return self._refine_next(replace(session, refine=refine.record_wish(state, text)), slots)
            case Ok(str(conflict)):
                return self._refine_next(replace(session, refine=refine.hold_conflict(state, text, conflict)), slots)
            case Err(error):
                log.error("wish canon check failed: %s", error)
                recorded = replace(session, refine=refine.record_wish(state, text))
                return self._refine_next(recorded, slots, texts.CANON_CHECK_FAILED)

    def _estimate(self, session: Session) -> tuple[Session, tuple[Outgoing, ...]]:
        match self._estimator.estimate(_spec(session)):
            case Err(error):
                log.error("estimate failed: %s", error)
                return replace(session, quote=None, quote_revision=None), (Text(texts.ESTIMATE_FAILED),)
            case Ok(quote):
                quoted = replace(session, quote=quote, quote_revision=session.survey.revision)
                return quoted, (_quote_message(quote),)

    def _quote(self, session: Session, incoming: Incoming) -> tuple[Session, tuple[Outgoing, ...]]:
        if session.quote is None:
            return self._estimate(session)
        if incoming.button == EDIT_PREFIX + session.quote.quote_id and self._is_current(session):
            survey = restart_for_edit(session.survey)
            editing = replace(
                session, stage=Stage.SURVEY, survey=survey, quote=None, quote_revision=None, refine=RefineState(),
            )
            return editing, (_question(survey),)
        if incoming.button is not None:
            return session, (Text(texts.STALE_BUTTON),)
        return session, (_quote_message(session.quote),)

    @staticmethod
    def _is_current(session: Session) -> bool:
        return session.quote is not None and session.quote_revision == session.survey.revision

    def _is_current_go(self, session: Session, incoming: Incoming) -> bool:
        return (
            session.stage is Stage.QUOTE
            and session.quote is not None
            and self._is_current(session)
            and incoming.button == GO_PREFIX + session.quote.quote_id
        )

    def _requote_if_changed(self, session: Session) -> tuple[Session, tuple[Outgoing, ...]] | None:
        assert session.quote is not None
        match self._estimator.estimate(_spec(session)):
            case Err(error):
                log.error("estimate before launch failed: %s", error)
                return replace(session, quote=None, quote_revision=None), (Text(texts.ESTIMATE_FAILED),)
            case Ok(fresh) if (fresh.demo, fresh.amount_text) != (session.quote.demo, session.quote.amount_text):
                requoted = replace(session, quote=fresh, quote_revision=session.survey.revision)
                return requoted, (_quote_message(fresh, texts.QUOTE_CHANGED),)
            case Ok(_):
                return None

    def _review(self, session: Session, incoming: Incoming) -> tuple[Session, tuple[Outgoing, ...]]:
        assert session.adventure is not None
        if incoming.button == DELIVER_PREFIX + str(session.review_id):
            return self._deliver(session, session.adventure)
        turned = _button_index(incoming.button, f"{PAGE_PREFIX}{session.review_id}:", _pages(len(unresolved(session.adventure))))
        if turned is not None:
            return session, (_review_message(session, page=turned),)
        stale = texts.STALE_BUTTON if incoming.button is not None else None
        return session, (_review_message(session, stale),)

    def _render_failed(self, session: Session, incoming: Incoming) -> tuple[Session, tuple[Outgoing, ...]]:
        assert session.adventure is not None
        if incoming.button == RENDER_PREFIX + str(session.review_id):
            return self._deliver(session, session.adventure)
        stale = texts.STALE_BUTTON if incoming.button is not None else None
        return session, (_render_retry_message(session, stale),)

    def _after_adventure(
        self, session: Session, adventure: Adventure, prefix: str | None = None,
    ) -> tuple[Session, tuple[Outgoing, ...]]:
        if unresolved(adventure) and adventure.master_attempts_left > 0:
            reviewing = replace(
                session, stage=Stage.REVIEW, adventure=adventure, review_id=_new_review_id(),
                correcting=None, attempts_after=None,
            )
            return reviewing, (_review_message(reviewing, prefix),)
        delivered, out = self._deliver(session, adventure)
        return delivered, out if prefix is None else (Text(prefix), *out)

    def _deliver(self, session: Session, adventure: Adventure) -> tuple[Session, tuple[Outgoing, ...]]:
        marked = mark_unresolved(adventure)
        cleared = replace(session, correcting=None, attempts_after=None)
        match self._renderer.render(marked):
            case Ok(html):
                doc_id = uuid.uuid4().hex
                ready = replace(cleared, stage=Stage.READY, adventure=None, review_id=None, html=html, doc_id=doc_id)
                return ready, (Document(texts.DOCUMENT_FILENAME, html, doc_id),)
            case Err(error):
                log.error("render failed: %s", error)
                failed = replace(cleared, stage=Stage.RENDER_FAILED, adventure=marked, review_id=_new_review_id())
                return failed, (_render_retry_message(failed),)

    async def _generate(self, chat_key: str, generating: Session) -> tuple[Outgoing, ...]:
        quote = generating.quote
        assert quote is not None
        result = await self._generator.generate(_spec(generating))
        async with self._store.locked(chat_key):
            match await self._load(chat_key):
                case Ok(Session(stage=Stage.GENERATING) as current):
                    pass
                case Ok(current):
                    now = "deleted" if current is None else current.stage.value
                    log.error("session for %s left generating before completion: now %s", chat_ref(chat_key), now)
                    return (Text(texts.STORE_FAILED),)
                case Err():
                    return (Text(texts.STORE_FAILED),)
            match result:
                case Ok(adventure):
                    updated, out = self._after_adventure(current, adventure)
                case Err(error):
                    log.error("generation failed: %s", error)
                    updated = replace(current, stage=Stage.QUOTE)
                    out = (_quote_message(quote, texts.GENERATION_FAILED),)
            saved = await self._store.save(chat_key, updated)
        if isinstance(saved, Err):
            log.error("session save after generation failed for %s: %s", chat_ref(chat_key), saved.error)
            return (Text(texts.STORE_FAILED),)
        return out
