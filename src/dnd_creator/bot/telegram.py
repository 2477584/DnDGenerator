import asyncio
import functools
import logging
from collections.abc import Awaitable, Callable
from typing import Protocol

from aiogram import Router
from aiogram.exceptions import TelegramAPIError
from aiogram.types import (
    BufferedInputFile,
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
    Update,
)

from dnd_creator.bot.flow import Document, Incoming, Outgoing, StartCorrection, StartGeneration, Text, chat_ref
from dnd_creator.domain.result import Err, Ok, Result

log = logging.getLogger(__name__)

PRIVATE = "private"
REDACTED = "<redacted>"


class TokenRedactingFilter(logging.Filter):
    def __init__(self, token: str) -> None:
        super().__init__()
        self._token = token

    def filter(self, record: logging.LogRecord) -> bool:
        try:
            message = record.getMessage()
        except Exception:
            template = record.msg if isinstance(record.msg, str) else type(record.msg).__name__
            message = f"unformattable log record: {template}"
        if record.exc_info and not record.exc_text:
            record.exc_text = logging.Formatter().formatException(record.exc_info)
        record.msg = message.replace(self._token, REDACTED)
        record.args = None
        record.exc_info = None
        if record.exc_text:
            record.exc_text = record.exc_text.replace(self._token, REDACTED)
        if record.stack_info:
            record.stack_info = record.stack_info.replace(self._token, REDACTED)
        return True


class FlowPort(Protocol):
    async def handle(self, chat_key: str, incoming: Incoming) -> tuple[Outgoing, ...]: ...

    async def delivered(self, chat_key: str, doc_id: str) -> Result[None, str]: ...

    async def generate(self, chat_key: str) -> tuple[Outgoing, ...]: ...

    async def correct(self, chat_key: str) -> tuple[Outgoing, ...]: ...


class BotPort(Protocol):
    async def send_message(
        self, chat_id: int, text: str, reply_markup: InlineKeyboardMarkup | None = None,
    ) -> object: ...

    async def send_document(self, chat_id: int, document: BufferedInputFile) -> object: ...


def _describe(error: TelegramAPIError) -> str:
    return f"{type(error).__name__} on {error.method.__api_method__}"


def _keyboard(message: Text) -> InlineKeyboardMarkup | None:
    if not message.buttons:
        return None
    rows = [[InlineKeyboardButton(text=b.label, callback_data=b.data)] for b in message.buttons]
    return InlineKeyboardMarkup(inline_keyboard=rows)


class TelegramAdapter:
    def __init__(self, bot: BotPort, flow: FlowPort) -> None:
        self._bot = bot
        self._flow = flow
        self._tasks: set[asyncio.Task[None]] = set()

    def router(self) -> Router:
        router = Router(name="dnd_creator")
        router.message.register(self.on_message)
        router.callback_query.register(self.on_callback)
        return router

    async def on_message(self, message: Message, event_update: Update) -> None:
        if message.chat.type != PRIVATE:
            return
        await self._dispatch(str(message.chat.id), Incoming(event_update.update_id, text=message.text))

    async def on_callback(self, callback: CallbackQuery, event_update: Update) -> None:
        try:
            await callback.answer()
        except TelegramAPIError as error:
            log.warning("callback answer failed: %s", _describe(error))
        message = callback.message
        if message is None or message.chat.type != PRIVATE or callback.data is None:
            return
        await self._dispatch(str(message.chat.id), Incoming(event_update.update_id, button=callback.data))

    async def _dispatch(self, chat_key: str, incoming: Incoming) -> None:
        await self._reply(chat_key, await self._flow.handle(chat_key, incoming))

    async def _reply(self, chat_key: str, outgoing: tuple[Outgoing, ...]) -> None:
        sent = await self.send(chat_key, outgoing)
        if isinstance(sent, Err):
            log.error("reply to %s not sent: %s", chat_ref(chat_key), sent.error)

    async def _background(self, chat_key: str, work: Callable[[str], Awaitable[tuple[Outgoing, ...]]]) -> None:
        await self._reply(chat_key, await work(chat_key))

    def _spawn(self, chat_key: str, work: Callable[[str], Awaitable[tuple[Outgoing, ...]]]) -> None:
        task = asyncio.create_task(self._background(chat_key, work))
        self._tasks.add(task)
        task.add_done_callback(functools.partial(self._task_done, chat_key))

    async def drain(self, timeout: float) -> None:
        if not self._tasks:
            return
        _, stalled = await asyncio.wait(set(self._tasks), timeout=timeout)
        for task in stalled:
            task.cancel()
        await asyncio.gather(*stalled, return_exceptions=True)

    def _task_done(self, chat_key: str, task: "asyncio.Task[None]") -> None:
        self._tasks.discard(task)
        if not task.cancelled() and (error := task.exception()) is not None:
            log.error("background task for %s crashed: %s", chat_ref(chat_key), type(error).__name__)

    async def send(self, chat_key: str, outgoing: tuple[Outgoing, ...]) -> Result[None, str]:
        failure: str | None = None
        for item in outgoing:
            match item:
                case StartGeneration():
                    self._spawn(item.chat_key, self._flow.generate)
                case StartCorrection():
                    self._spawn(item.chat_key, self._flow.correct)
                case Text() | Document() if failure is None:
                    sent = await self._deliver(chat_key, item)
                    if isinstance(sent, Err):
                        failure = sent.error
        return Ok(None) if failure is None else Err(failure)

    async def _deliver(self, chat_key: str, item: Text | Document) -> Result[None, str]:
        chat_id = int(chat_key)
        try:
            match item:
                case Text():
                    await self._bot.send_message(chat_id, item.text, reply_markup=_keyboard(item))
                case Document():
                    file = BufferedInputFile(item.html.encode(), filename=item.filename)
                    await self._bot.send_document(chat_id, file)
        except TelegramAPIError as error:
            return Err(_describe(error))
        if isinstance(item, Document):
            await self._flow.delivered(chat_key, item.doc_id)
        return Ok(None)
