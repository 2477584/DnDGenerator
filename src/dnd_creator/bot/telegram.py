import logging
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

from dnd_creator.bot.flow import Document, Incoming, Outgoing, Text, chat_ref
from dnd_creator.domain.result import Err, Ok, Result

log = logging.getLogger(__name__)

PRIVATE = "private"
REDACTED = "<redacted>"


class TokenRedactingFilter(logging.Filter):
    def __init__(self, token: str) -> None:
        super().__init__()
        self._token = token

    def filter(self, record: logging.LogRecord) -> bool:
        message = record.getMessage()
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


class BotPort(Protocol):
    async def send_message(
        self, chat_id: int, text: str, reply_markup: InlineKeyboardMarkup | None = None,
    ) -> object: ...

    async def send_document(self, chat_id: int, document: BufferedInputFile) -> object: ...


def _keyboard(message: Text) -> InlineKeyboardMarkup | None:
    if not message.buttons:
        return None
    rows = [[InlineKeyboardButton(text=b.label, callback_data=b.data)] for b in message.buttons]
    return InlineKeyboardMarkup(inline_keyboard=rows)


class TelegramAdapter:
    def __init__(self, bot: BotPort, flow: FlowPort) -> None:
        self._bot = bot
        self._flow = flow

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
            log.warning("callback answer failed: %s", error)
        message = callback.message
        if message is None or message.chat.type != PRIVATE or callback.data is None:
            return
        await self._dispatch(str(message.chat.id), Incoming(event_update.update_id, button=callback.data))

    async def _dispatch(self, chat_key: str, incoming: Incoming) -> None:
        await self.send(chat_key, await self._flow.handle(chat_key, incoming))

    async def send(self, chat_key: str, outgoing: tuple[Outgoing, ...]) -> Result[None, str]:
        chat_id = int(chat_key)
        for item in outgoing:
            try:
                match item:
                    case Text():
                        await self._bot.send_message(chat_id, item.text, reply_markup=_keyboard(item))
                    case Document():
                        file = BufferedInputFile(item.html.encode(), filename=item.filename)
                        await self._bot.send_document(chat_id, file)
            except TelegramAPIError as error:
                log.error("send to %s failed: %s", chat_ref(chat_key), error)
                return Err(str(error))
            if isinstance(item, Document):
                delivered = await self._flow.delivered(chat_key, item.doc_id)
                if isinstance(delivered, Err):
                    log.error("delivery not recorded for %s: %s", chat_ref(chat_key), delivered.error)
        return Ok(None)
