import hashlib
import json
import logging
import uuid
from dataclasses import dataclass, replace
from enum import StrEnum
from typing import Any

from dnd_creator.bot import refine, texts
from dnd_creator.bot.ports import Estimator, Generator, PriceQuote, Renderer, Reviewer, SessionStore, WishCanonCheck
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
from dnd_creator.domain.model import AdventureSpec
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


type Outgoing = Text | Document | StartGeneration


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

    def to_json(self) -> str:
        quote = None if self.quote is None else {
            "quote_id": self.quote.quote_id, "amount_text": self.quote.amount_text, "demo": self.quote.demo,
        }
        return json.dumps({
            "stage": self.stage.value, "survey": self.survey.to_data(), "quote": quote,
            "quote_revision": self.quote_revision, "html": self.html, "doc_id": self.doc_id,
            "recent_updates": list(self.recent_updates), "confirming_cancel": self.confirming_cancel,
            "refine": self.refine.to_data(),
        }, ensure_ascii=False)

    @staticmethod
    def parse(raw: str) -> Result["Session", str]:
        try:
            data: Any = json.loads(raw)
        except json.JSONDecodeError as error:
            return Err(f"session is not JSON: {error}")
        match data:
            case {
                "stage": str(stage), "survey": survey_data, "quote": quote_data,
                "quote_revision": int() | None as quote_revision, "html": str() | None as html,
                "doc_id": str() | None as doc_id,
                "recent_updates": list(recent), "confirming_cancel": bool(confirming), "refine": refine_data,
            } if (
                stage in Stage
                and (quote_revision is None or type(quote_revision) is int)
                and all(type(u) is int for u in recent)
            ):
                match quote_data:
                    case None:
                        quote = None
                    case {"quote_id": str(qid), "amount_text": str(amount), "demo": bool(demo)}:
                        quote = PriceQuote(qid, amount, demo)
                    case _:
                        return Err("bad session quote")
                match SurveyState.from_data(survey_data), RefineState.from_data(refine_data):
                    case Ok(survey), Ok(refined):
                        return Ok(Session(
                            Stage(stage), survey, quote, quote_revision, html, doc_id, tuple(recent), confirming,
                            refined,
                        ))
                    case Err() as error, _:
                        return error
                    case _, Err() as error:
                        return error
            case _:
                return Err("bad session shape")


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
        reviewer: Reviewer,
        store: SessionStore,
    ) -> None:
        self._generator = generator
        self._estimator = estimator
        self._renderer = renderer
        self._canon_check = canon_check
        self._reviewer = reviewer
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

    async def recover(self) -> tuple[tuple[str, tuple[Outgoing, ...]], ...]:
        match await self._store.keys_in_stage(Stage.GENERATING):
            case Err(error):
                log.error("session recovery could not list sessions: %s", error)
                return ()
            case Ok(keys):
                pass
        notices: list[tuple[str, tuple[Outgoing, ...]]] = []
        for chat_key in keys:
            async with self._store.locked(chat_key):
                match await self._load(chat_key):
                    case Ok(Session(stage=Stage.GENERATING, quote=PriceQuote() as quote) as session):
                        saved = await self._store.save(chat_key, replace(session, stage=Stage.QUOTE))
                        if isinstance(saved, Err):
                            log.error("session recovery save failed for %s: %s", chat_ref(chat_key), saved.error)
                            continue
                        notices.append((chat_key, (_quote_message(quote, texts.RECOVERED),)))
                    case Err(error):
                        log.error("session recovery skipped chat %s: %s", chat_ref(chat_key), error)
                    case _:
                        pass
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
            if session.stage in (Stage.GENERATING, Stage.READY):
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

    async def _generate(self, chat_key: str, generating: Session) -> tuple[Outgoing, ...]:
        quote = generating.quote
        assert quote is not None
        match await self._produce(generating):
            case Ok(html):
                doc_id: str | None = uuid.uuid4().hex
                stage, out = Stage.READY, (Document(texts.DOCUMENT_FILENAME, html, doc_id),)
            case Err():
                html, doc_id, stage = None, None, Stage.QUOTE
                out = (_quote_message(quote, texts.GENERATION_FAILED),)
        async with self._store.locked(chat_key):
            match await self._load(chat_key):
                case Ok(Session(stage=Stage.GENERATING) as current):
                    saved = await self._store.save(chat_key, replace(current, stage=stage, html=html, doc_id=doc_id))
                case Ok(current):
                    now = "deleted" if current is None else current.stage.value
                    log.error("session for %s left generating before completion: now %s", chat_ref(chat_key), now)
                    return (Text(texts.STORE_FAILED),)
                case Err():
                    return (Text(texts.STORE_FAILED),)
        if isinstance(saved, Err):
            log.error("session save after generation failed for %s: %s", chat_ref(chat_key), saved.error)
            return (Text(texts.STORE_FAILED),)
        return out

    async def _produce(self, session: Session) -> Result[str, str]:
        match await self._generator.generate(_spec(session)):
            case Err(error):
                log.error("generation failed: %s", error)
                return Err(error.code)
            case Ok(adventure):
                pass
        reviewed = await self._reviewer.review(adventure)
        match self._renderer.render(reviewed):
            case Err(error):
                log.error("render failed: %s", error)
                return Err(error)
            case Ok(html):
                return Ok(html)
