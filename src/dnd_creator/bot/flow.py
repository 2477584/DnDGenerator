import json
import logging
import uuid
from dataclasses import dataclass, replace
from enum import StrEnum
from typing import Any

from dnd_creator.bot import texts
from dnd_creator.bot.ports import Estimator, Generator, PriceQuote, Refiner, Renderer, Reviewer, SessionStore
from dnd_creator.bot.survey import (
    AUTO,
    KEEP,
    NONE,
    SurveyState,
    answer,
    build_spec,
    current_part,
    is_complete,
    restart_for_edit,
    saved_answer,
)
from dnd_creator.domain.result import Err, Ok, Result

log = logging.getLogger(__name__)

RECENT_UPDATES = 32
CONFLICT_ATTEMPTS = 3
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


type Outgoing = Text | Document


@dataclass(frozen=True, slots=True)
class Incoming:
    update_id: int
    text: str | None = None
    button: str | None = None


class Stage(StrEnum):
    SURVEY = "survey"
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
    recent_updates: tuple[int, ...] = ()
    confirming_cancel: bool = False
    claim: str | None = None

    def to_json(self) -> str:
        quote = None if self.quote is None else {
            "quote_id": self.quote.quote_id, "amount_text": self.quote.amount_text, "demo": self.quote.demo,
        }
        return json.dumps({
            "stage": self.stage.value, "survey": self.survey.to_data(), "quote": quote,
            "quote_revision": self.quote_revision, "html": self.html,
            "recent_updates": list(self.recent_updates), "confirming_cancel": self.confirming_cancel,
            "claim": self.claim,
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
                "recent_updates": list(recent), "confirming_cancel": bool(confirming),
                "claim": str() | None as claim,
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
                match SurveyState.from_data(survey_data):
                    case Ok(survey):
                        return Ok(Session(Stage(stage), survey, quote, quote_revision, html, tuple(recent), confirming, claim))
                    case Err() as error:
                        return error
            case _:
                return Err("bad session shape")


def _new_session() -> Session:
    return Session(Stage.SURVEY, SurveyState())


def _question(survey: SurveyState) -> Text:
    saved = saved_answer(survey)
    buttons = () if survey.step == 0 else (Button(texts.BTN_AUTO, AUTO), Button(texts.BTN_NONE, NONE))
    if saved is not None:
        buttons += (Button(texts.keep_label(saved), KEEP),)
    return Text(texts.question(current_part(survey), saved), buttons)


def _quote_message(quote: PriceQuote, prefix: str | None = None) -> Text:
    body = texts.quote(quote.amount_text, quote.demo)
    return Text(
        body if prefix is None else f"{prefix}\n{body}",
        (Button(texts.BTN_GO, GO_PREFIX + quote.quote_id), Button(texts.BTN_EDIT, EDIT_PREFIX + quote.quote_id)),
    )


def _document(session: Session) -> Document:
    assert session.html is not None
    return Document(texts.DOCUMENT_FILENAME, session.html)


class Flow:
    def __init__(
        self,
        generator: Generator,
        estimator: Estimator,
        renderer: Renderer,
        refiner: Refiner,
        reviewer: Reviewer,
        store: SessionStore,
    ) -> None:
        self._generator = generator
        self._estimator = estimator
        self._renderer = renderer
        self._refiner = refiner
        self._reviewer = reviewer
        self._store = store

    async def handle(self, chat_key: str, incoming: Incoming) -> tuple[Outgoing, ...]:
        for _ in range(CONFLICT_ATTEMPTS):
            match await self._load(chat_key):
                case Err():
                    return (Text(texts.STORE_FAILED),)
                case Ok((raw, session)):
                    pass
            if session is None:
                if incoming.text != START:
                    return (Text(texts.NO_SESSION),)
                session = _new_session()
            if incoming.update_id in session.recent_updates:
                return ()
            recent = (session.recent_updates + (incoming.update_id,))[-RECENT_UPDATES:]
            session = replace(session, recent_updates=recent)
            if not self._is_current_go(session, incoming):
                updated, out = await self._step(session, incoming)
            else:
                session = replace(session, confirming_cancel=False)
                match self._requote_if_changed(session):
                    case (Session() as requoted, out):
                        updated = requoted
                    case None:
                        generated = await self._go(chat_key, raw, session)
                        if generated is not None:
                            return generated
                        continue
            match await self._store.swap(chat_key, raw, None if updated is None else updated.to_json()):
                case Err(error):
                    log.error("session save failed for %s: %s", chat_key, error)
                    return (Text(texts.STORE_FAILED),)
                case Ok(True):
                    return out
                case Ok(False):
                    log.info("session for %s changed concurrently; reloading", chat_key)
        log.error("session for %s kept changing across %d attempts", chat_key, CONFLICT_ATTEMPTS)
        return (Text(texts.STORE_FAILED),)

    async def delivered(self, chat_key: str) -> Result[None, str]:
        match await self._load(chat_key):
            case Ok((str(raw), Session(stage=Stage.READY) as session)):
                delivered = replace(session, stage=Stage.DELIVERED, html=None)
                match await self._store.swap(chat_key, raw, delivered.to_json()):
                    case Ok(True):
                        return Ok(None)
                    case Ok(False):
                        return Err("session changed while marking delivery")
                    case Err() as error:
                        return error
            case Ok(_):
                return Err("session is not ready for delivery")
            case Err() as error:
                return error

    async def recover(self) -> tuple[tuple[str, tuple[Outgoing, ...]], ...]:
        match await self._store.keys():
            case Err(error):
                log.error("session recovery could not list sessions: %s", error)
                return ()
            case Ok(keys):
                pass
        notices: list[tuple[str, tuple[Outgoing, ...]]] = []
        for chat_key in keys:
            match await self._load(chat_key):
                case Ok((str(raw), Session(stage=Stage.GENERATING, quote=PriceQuote() as quote) as session)):
                    recovered = replace(session, stage=Stage.QUOTE, claim=None)
                    saved = await self._store.swap(chat_key, raw, recovered.to_json())
                    if saved != Ok(True):
                        log.error("session recovery save failed for %s: %s", chat_key, saved)
                        continue
                    notices.append((chat_key, (_quote_message(quote, texts.RECOVERED),)))
                case Err(error):
                    log.error("session recovery could not load %s: %s", chat_key, error)
                case _:
                    pass
        return tuple(notices)

    async def _load(self, chat_key: str) -> Result[tuple[str | None, Session | None], str]:
        match await self._store.get(chat_key):
            case Err(error):
                log.error("session load failed for %s: %s", chat_key, error)
                return Err(error)
            case Ok(None):
                return Ok((None, None))
            case Ok(str(raw)):
                match Session.parse(raw):
                    case Ok(session):
                        return Ok((raw, session))
                    case Err(error):
                        log.error("session for %s is corrupt: %s", chat_key, error)
                        return Err(error)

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
        if incoming.button is not None and incoming.button not in {b.data for b in question.buttons}:
            return session, (replace(question, text=f"{texts.STALE_BUTTON}\n{question.text}"),)
        reply = incoming.button if incoming.button is not None else incoming.text
        if reply is None or reply == START:
            return session, (question,)
        match answer(session.survey, reply):
            case Err(explanation):
                return session, (replace(question, text=f"{explanation}\n{question.text}"),)
            case Ok(survey):
                pass
        if not is_complete(survey):
            return replace(session, survey=survey), (_question(survey),)
        refined = await self._refiner.refine(survey)
        return self._estimate(replace(session, stage=Stage.QUOTE, survey=refined))

    def _estimate(self, session: Session) -> tuple[Session, tuple[Outgoing, ...]]:
        match self._estimator.estimate(build_spec(session.survey)):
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
            editing = replace(session, stage=Stage.SURVEY, survey=survey, quote=None, quote_revision=None)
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
        match self._estimator.estimate(build_spec(session.survey)):
            case Err(error):
                log.error("estimate before launch failed: %s", error)
                return replace(session, quote=None, quote_revision=None), (Text(texts.ESTIMATE_FAILED),)
            case Ok(fresh) if (fresh.demo, fresh.amount_text) != (session.quote.demo, session.quote.amount_text):
                requoted = replace(session, quote=fresh, quote_revision=session.survey.revision)
                return requoted, (_quote_message(fresh, texts.QUOTE_CHANGED),)
            case Ok(_):
                return None

    async def _go(self, chat_key: str, raw: str | None, session: Session) -> tuple[Outgoing, ...] | None:
        quote = session.quote
        assert quote is not None
        token = uuid.uuid4().hex
        generating = replace(session, stage=Stage.GENERATING, claim=token)
        match await self._store.swap(chat_key, raw, generating.to_json()):
            case Err(error):
                log.error("generation claim failed for %s: %s", chat_key, error)
                return (Text(texts.STORE_FAILED),)
            case Ok(False):
                return None
            case Ok(True):
                pass
        match await self._produce(generating):
            case Ok(html):
                outcome = (Stage.READY, html)
                out: tuple[Outgoing, ...] = (Document(texts.DOCUMENT_FILENAME, html),)
            case Err():
                outcome = (Stage.QUOTE, None)
                out = (_quote_message(quote, texts.GENERATION_FAILED),)
        return out if await self._finish(chat_key, token, *outcome) else (Text(texts.STORE_FAILED),)

    async def _finish(self, chat_key: str, token: str, stage: Stage, html: str | None) -> bool:
        while True:
            match await self._load(chat_key):
                case Ok((str(raw), Session(stage=Stage.GENERATING, claim=claim) as current)) if claim == token:
                    final = replace(current, stage=stage, html=html, claim=None)
                    match await self._store.swap(chat_key, raw, final.to_json()):
                        case Ok(True):
                            return True
                        case Ok(False):
                            continue
                        case Err(error):
                            log.error("session save after generation failed for %s: %s", chat_key, error)
                            return False
                case other:
                    log.error("generation claim for %s lost before completion: %s", chat_key, other)
                    return False

    async def _produce(self, session: Session) -> Result[str, str]:
        match await self._generator.generate(build_spec(session.survey)):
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
