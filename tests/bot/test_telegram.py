import asyncio
import io
import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pytest
from aiogram.exceptions import TelegramNetworkError
from aiogram.methods import SendDocument
from aiogram.types import BufferedInputFile, InlineKeyboardMarkup

from dnd_creator.bot import __main__ as entry
from dnd_creator.bot.flow import Button, Document, Incoming, Outgoing, Text
from dnd_creator.bot.telegram import TelegramAdapter, TokenRedactingFilter
from dnd_creator.domain.result import Err, Ok, Result

SENTINEL = "987654:SENTINEL-telegram-token"


@dataclass
class FakeChat:
    id: int
    type: str = "private"


@dataclass
class FakeMessage:
    chat: FakeChat
    text: str | None = None


@dataclass
class FakeCallback:
    data: str | None
    message: FakeMessage | None
    answered: int = 0
    fail_answer: bool = False

    async def answer(self) -> None:
        self.answered += 1
        if self.fail_answer:
            raise TelegramNetworkError(SendDocument(chat_id=1, document="x"), f"bot{SENTINEL} timeout")


@dataclass
class FakeUpdate:
    update_id: int


@dataclass
class FakeBot:
    fail: bool = False
    sent: list[tuple[str, dict[str, Any]]] = field(default_factory=list)

    async def send_message(self, chat_id: int, text: str, reply_markup: Any = None) -> None:
        self._record("message", chat_id=chat_id, text=text, reply_markup=reply_markup)

    async def send_document(self, chat_id: int, document: BufferedInputFile) -> None:
        self._record("document", chat_id=chat_id, document=document)

    def _record(self, kind: str, **kwargs: Any) -> None:
        if self.fail:
            raise TelegramNetworkError(
                SendDocument(chat_id=1, document="x"), f"https://api.telegram.org/bot{SENTINEL}/send failed",
            )
        self.sent.append((kind, kwargs))


@dataclass
class FakeFlow:
    reply: tuple[Outgoing, ...] = ()
    handled: list[tuple[str, Incoming]] = field(default_factory=list)
    delivered_to: list[tuple[str, str]] = field(default_factory=list)

    async def handle(self, chat_key: str, incoming: Incoming) -> tuple[Outgoing, ...]:
        self.handled.append((chat_key, incoming))
        return self.reply

    async def delivered(self, chat_key: str, doc_id: str) -> Result[None, str]:
        self.delivered_to.append((chat_key, doc_id))
        return Ok(None)


def _adapter(reply: tuple[Outgoing, ...] = (), fail: bool = False) -> tuple[TelegramAdapter, FakeBot, FakeFlow]:
    bot, flow = FakeBot(fail=fail), FakeFlow(reply=reply)
    return TelegramAdapter(bot, flow), bot, flow  # type: ignore[arg-type]


def test_private_text_maps_to_incoming_and_sends_keyboard() -> None:
    adapter, bot, flow = _adapter((Text("q?", (Button("A", "a"), Button("B", "b"))),))
    asyncio.run(adapter.on_message(FakeMessage(FakeChat(42), "/start"), FakeUpdate(7)))  # type: ignore[arg-type]
    assert flow.handled == [("42", Incoming(update_id=7, text="/start"))]
    [(kind, sent)] = bot.sent
    assert (kind, sent["chat_id"], sent["text"]) == ("message", 42, "q?")
    markup = sent["reply_markup"]
    assert isinstance(markup, InlineKeyboardMarkup)
    assert [[(b.text, b.callback_data) for b in row] for row in markup.inline_keyboard] == [[("A", "a")], [("B", "b")]]


def test_text_without_buttons_has_no_keyboard() -> None:
    adapter, bot, _ = _adapter((Text("hi"),))
    asyncio.run(adapter.on_message(FakeMessage(FakeChat(42), "x"), FakeUpdate(1)))  # type: ignore[arg-type]
    assert bot.sent[0][1]["reply_markup"] is None


def test_non_private_chats_ignored() -> None:
    adapter, bot, flow = _adapter((Text("hi"),))
    asyncio.run(adapter.on_message(FakeMessage(FakeChat(-5, "group"), "/start"), FakeUpdate(1)))  # type: ignore[arg-type]
    callback = FakeCallback("a", FakeMessage(FakeChat(-5, "supergroup")))
    asyncio.run(adapter.on_callback(callback, FakeUpdate(2)))  # type: ignore[arg-type]
    assert flow.handled == [] and bot.sent == []
    assert callback.answered == 1


def test_callback_maps_to_button_and_is_always_answered() -> None:
    adapter, _, flow = _adapter()
    callback = FakeCallback("go:q1", FakeMessage(FakeChat(42)))
    asyncio.run(adapter.on_callback(callback, FakeUpdate(9)))  # type: ignore[arg-type]
    assert flow.handled == [("42", Incoming(update_id=9, button="go:q1"))]
    assert callback.answered == 1
    orphan = FakeCallback("go:q1", None)
    asyncio.run(adapter.on_callback(orphan, FakeUpdate(10)))  # type: ignore[arg-type]
    assert orphan.answered == 1 and len(flow.handled) == 1


def test_failed_callback_answer_still_handles() -> None:
    adapter, _, flow = _adapter()
    callback = FakeCallback("a", FakeMessage(FakeChat(42)), fail_answer=True)
    asyncio.run(adapter.on_callback(callback, FakeUpdate(3)))  # type: ignore[arg-type]
    assert flow.handled == [("42", Incoming(update_id=3, button="a"))]


def test_document_sent_as_html_file_then_delivered() -> None:
    adapter, bot, flow = _adapter((Document("adventure.html", "<html>й</html>", "doc-1"),))
    asyncio.run(adapter.on_message(FakeMessage(FakeChat(42), "go"), FakeUpdate(1)))  # type: ignore[arg-type]
    [(kind, sent)] = bot.sent
    document = sent["document"]
    assert kind == "document" and isinstance(document, BufferedInputFile)
    assert (document.filename, document.data) == ("adventure.html", "<html>й</html>".encode())
    assert flow.delivered_to == [("42", "doc-1")]


def test_failed_document_send_is_not_delivered_and_token_not_logged(caplog: pytest.LogCaptureFixture) -> None:
    adapter, _, flow = _adapter((Document("adventure.html", "<html/>", "doc-1"),), fail=True)
    caplog.handler.addFilter(TokenRedactingFilter(SENTINEL))
    with caplog.at_level(logging.DEBUG):
        asyncio.run(adapter.on_message(FakeMessage(FakeChat(42), "go"), FakeUpdate(1)))  # type: ignore[arg-type]
    assert flow.delivered_to == []
    assert caplog.records
    assert SENTINEL not in caplog.text
    assert "42" not in caplog.text


def test_send_returns_error_value() -> None:
    adapter, _, _ = _adapter(fail=True)
    assert isinstance(asyncio.run(adapter.send("42", (Text("x"),))), Err)
    adapter, bot, _ = _adapter()
    assert asyncio.run(adapter.send("42", (Text("x"),))) == Ok(None)
    assert bot.sent[0][1]["chat_id"] == 42


def test_filter_redacts_message_args_and_traceback() -> None:
    stream = io.StringIO()
    handler = logging.StreamHandler(stream)
    handler.addFilter(TokenRedactingFilter(SENTINEL))
    logger = logging.getLogger("test.redaction")
    logger.addHandler(handler)
    try:
        logger.error(f"url bot{SENTINEL}/getMe")
        logger.error("arg %s", f"bot{SENTINEL}")
        try:
            raise RuntimeError(f"https://api.telegram.org/bot{SENTINEL}/getUpdates")
        except RuntimeError:
            logger.exception("polling failed")
    finally:
        logger.removeHandler(handler)
    output = stream.getvalue()
    assert SENTINEL not in output
    assert output.count("<redacted>") >= 3
    assert "RuntimeError" in output


def test_entry_reports_missing_variable(monkeypatch: pytest.MonkeyPatch, capfd: pytest.CaptureFixture[str]) -> None:
    monkeypatch.delenv("TELEGRAM_BOT_TOKEN", raising=False)
    monkeypatch.setenv("DND_DATA_DIR", "/nowhere")
    monkeypatch.setenv("SESSION_RETENTION_DAYS", "90")
    assert entry.main() == 2
    assert "TELEGRAM_BOT_TOKEN" in capfd.readouterr().err


def test_entry_store_failure_never_prints_token(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capfd: pytest.CaptureFixture[str],
) -> None:
    blocker = tmp_path / "file"
    blocker.write_text("")
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", SENTINEL)
    monkeypatch.setenv("DND_DATA_DIR", str(blocker / "data"))
    monkeypatch.setenv("SESSION_RETENTION_DAYS", "90")
    assert entry.main() == 1
    captured = capfd.readouterr()
    assert captured.err
    assert SENTINEL not in captured.err + captured.out


def test_stub_ports_wired() -> None:
    from dnd_creator.domain.fixtures import base_adventure, base_spec

    match entry.StubEstimator().estimate(base_spec()):
        case Ok(quote):
            assert (quote.amount_text, quote.demo) == ("оценка недоступна: модели не подключены", True)
        case other:
            raise AssertionError(other)
    match entry.StubRenderer().render(base_adventure()):
        case Ok(html):
            assert html.startswith("<!doctype html>")
        case other:
            raise AssertionError(other)



def test_router_wiring_passes_update_id_through_dispatcher() -> None:
    from aiogram import Bot, Dispatcher
    from aiogram.types import Update

    adapter, _, flow = _adapter()
    dispatcher = Dispatcher()
    dispatcher.include_router(adapter.router())
    update = Update.model_validate({
        "update_id": 77,
        "message": {
            "message_id": 1, "date": 0, "text": "/start",
            "chat": {"id": 42, "type": "private"}, "from": {"id": 42, "is_bot": False, "first_name": "M"},
        },
    })

    async def run() -> None:
        bot = Bot(SENTINEL)
        try:
            await dispatcher.feed_update(bot, update)
        finally:
            await bot.session.close()

    asyncio.run(run())
    assert flow.handled == [("42", Incoming(update_id=77, text="/start"))]


def test_entry_runtime_failure_logged_redacted_through_every_handler(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capfd: pytest.CaptureFixture[str],
) -> None:
    async def boom(config: object, store: object) -> None:
        raise RuntimeError(f"https://api.telegram.org/bot{SENTINEL}/getMe")

    stream = io.StringIO()
    existing = logging.StreamHandler(stream)
    logging.getLogger().addHandler(existing)
    monkeypatch.setattr(entry, "_run", boom)
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", SENTINEL)
    monkeypatch.setenv("DND_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("SESSION_RETENTION_DAYS", "90")
    try:
        assert entry.main() == 1
    finally:
        logging.getLogger().removeHandler(existing)
    captured = capfd.readouterr()
    assert "RuntimeError" in captured.err and "RuntimeError" in stream.getvalue()
    assert SENTINEL not in captured.err + captured.out + stream.getvalue()
