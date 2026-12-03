import asyncio
import html
import logging
import os
import sys
import time
import uuid

from aiogram import Bot, Dispatcher

from dnd_creator.bot import texts
from dnd_creator.bot.config import BotConfig, load_config
from dnd_creator.bot.flow import Flow, chat_ref
from dnd_creator.bot.ports import MarkerWishCanonCheck, PassthroughReviewer, PriceQuote
from dnd_creator.bot.sessions import SqliteSessionStore
from dnd_creator.bot.telegram import TelegramAdapter, TokenRedactingFilter
from dnd_creator.domain.generator import StubGenerator
from dnd_creator.domain.model import Adventure, AdventureSpec
from dnd_creator.domain.result import Err, Ok, Result

log = logging.getLogger("dnd_creator.bot")

PURGE_INTERVAL_SECONDS = 86400
SESSIONS_FILE = "sessions.sqlite3"
HANDLER_SHUTDOWN_SECONDS = 30


class StubEstimator:
    def estimate(self, spec: AdventureSpec) -> Result[PriceQuote, str]:
        return Ok(PriceQuote(uuid.uuid4().hex, texts.STUB_AMOUNT, demo=True))


class StubRenderer:
    def render(self, adventure: Adventure) -> Result[str, str]:
        return Ok(f"<!doctype html><meta charset=\"utf-8\"><p>{html.escape(str(adventure.id))}</p>")


async def _purge(store: SqliteSessionStore) -> None:
    purged = await store.purge_expired()
    if isinstance(purged, Err):
        log.error("session purge failed: %s", purged.error)


async def _purge_daily(store: SqliteSessionStore) -> None:
    while True:
        await asyncio.sleep(PURGE_INTERVAL_SECONDS)
        await _purge(store)


async def _run(config: BotConfig, store: SqliteSessionStore) -> None:
    await _purge(store)
    flow = Flow(StubGenerator(), StubEstimator(), StubRenderer(), MarkerWishCanonCheck(), PassthroughReviewer(), store)
    bot = Bot(config.token)
    adapter = TelegramAdapter(bot, flow)
    dispatcher = Dispatcher(disable_fsm=True)
    dispatcher.include_router(adapter.router())
    purging = asyncio.create_task(_purge_daily(store))
    try:
        for chat_key, notices in await flow.recover():
            sent = await adapter.send(chat_key, notices)
            if isinstance(sent, Err):
                log.error("recovery notice to %s not sent: %s", chat_ref(chat_key), sent.error)
        await dispatcher.start_polling(
            bot,
            allowed_updates=dispatcher.resolve_used_update_types(),
            close_bot_session=False,
            tasks_shutdown_timeout=HANDLER_SHUTDOWN_SECONDS,
        )
    finally:
        purging.cancel()
        await asyncio.gather(purging, return_exceptions=True)
        await adapter.drain(HANDLER_SHUTDOWN_SECONDS)
        await bot.session.close()


def main() -> int:
    match load_config(os.environ):
        case Err(error):
            print(f"configuration error: {error}", file=sys.stderr)
            return 2
        case Ok(config):
            pass
    handler = logging.StreamHandler(sys.stderr)
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    redactor = TokenRedactingFilter(config.token)
    root = logging.getLogger()
    root.addHandler(handler)
    root.setLevel(logging.INFO)
    for existing in root.handlers:
        existing.addFilter(redactor)
    try:
        try:
            config.data_dir.mkdir(parents=True, exist_ok=True)
        except OSError as error:
            log.error("cannot create %s: %s", config.data_dir, error)
            return 1
        match SqliteSessionStore.open(config.data_dir / SESSIONS_FILE, config.retention_days, time.time):
            case Err(error):
                log.error("cannot open session store: %s", error)
                return 1
            case Ok(store):
                pass
        try:
            asyncio.run(_run(config, store))
        except Exception:
            log.exception("bot stopped with error")
            return 1
        finally:
            store.close()
        return 0
    finally:
        for existing in root.handlers:
            existing.removeFilter(redactor)
        root.removeHandler(handler)


if __name__ == "__main__":
    raise SystemExit(main())
