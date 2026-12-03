import asyncio
import logging
import sqlite3
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from pathlib import Path

from dnd_creator.bot.flow import Session, Stage, chat_ref
from dnd_creator.domain.result import Err, Ok, Result

__all__ = ["SqliteSessionStore"]

log = logging.getLogger(__name__)

_SECONDS_PER_DAY = 86400
_EXPIRING = "stage IN ('survey', 'refine', 'quote')"

_SCHEMA = f"""
CREATE TABLE IF NOT EXISTS sessions (
    chat_key TEXT PRIMARY KEY,
    stage TEXT NOT NULL,
    state TEXT NOT NULL,
    updated_at REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS sessions_expiring ON sessions (updated_at) WHERE {_EXPIRING};
CREATE INDEX IF NOT EXISTS sessions_stage ON sessions (stage, chat_key);
"""


class _KeyLock:
    __slots__ = ("lock", "users")

    def __init__(self) -> None:
        self.lock = asyncio.Lock()
        self.users = 0


class SqliteSessionStore:
    def __init__(self, db: sqlite3.Connection, retention_days: int, clock: Callable[[], float]) -> None:
        self._db = db
        self._retention_seconds = retention_days * _SECONDS_PER_DAY
        self._clock = clock
        self._locks: dict[str, _KeyLock] = {}

    @staticmethod
    def open(path: Path, retention_days: int, clock: Callable[[], float]) -> Result["SqliteSessionStore", str]:
        try:
            db = sqlite3.connect(path, isolation_level=None)
        except sqlite3.Error as error:
            return Err(f"session store open failed: {error}")
        try:
            db.executescript(_SCHEMA)
        except sqlite3.Error as error:
            db.close()
            return Err(f"session store open failed: {error}")
        return Ok(SqliteSessionStore(db, retention_days, clock))

    async def get(self, chat_key: str) -> Result[Session | None, str]:
        try:
            row = self._db.execute("SELECT stage, state FROM sessions WHERE chat_key = ?", (chat_key,)).fetchone()
        except sqlite3.Error as error:
            return Err(f"session read failed: {error}")
        if row is None:
            return Ok(None)
        parsed = Session.parse(row[1])
        if isinstance(parsed, Ok) and parsed.value.stage != row[0]:
            parsed = Err(f"row stage {row[0]!r} disagrees with stored state stage {parsed.value.stage.value!r}")
        if isinstance(parsed, Err):
            log.warning("unreadable session for %s: %s", chat_ref(chat_key), parsed.error)
        return parsed

    async def save(self, chat_key: str, session: Session) -> Result[None, str]:
        try:
            self._db.execute(
                "INSERT INTO sessions (chat_key, stage, state, updated_at) VALUES (?, ?, ?, ?) "
                "ON CONFLICT(chat_key) DO UPDATE SET stage = excluded.stage, state = excluded.state, "
                "updated_at = excluded.updated_at",
                (chat_key, session.stage.value, session.to_json(), self._clock()),
            )
        except sqlite3.Error as error:
            return Err(f"session write failed: {error}")
        return Ok(None)

    async def delete(self, chat_key: str) -> Result[None, str]:
        try:
            self._db.execute("DELETE FROM sessions WHERE chat_key = ?", (chat_key,))
        except sqlite3.Error as error:
            return Err(f"session delete failed: {error}")
        return Ok(None)

    async def keys_in_stage(self, stage: Stage) -> Result[tuple[str, ...], str]:
        try:
            rows = self._db.execute(
                "SELECT chat_key FROM sessions WHERE stage = ? ORDER BY chat_key", (stage.value,),
            ).fetchall()
        except sqlite3.Error as error:
            return Err(f"session list failed: {error}")
        return Ok(tuple(row[0] for row in rows))

    async def purge_expired(self) -> Result[int, str]:
        cutoff = self._clock() - self._retention_seconds
        try:
            cursor = self._db.execute(
                f"DELETE FROM sessions WHERE {_EXPIRING} AND updated_at < ?", (cutoff,),
            )
        except sqlite3.Error as error:
            return Err(f"session purge failed: {error}")
        if cursor.rowcount:
            log.info("purged %d expired sessions", cursor.rowcount)
        return Ok(cursor.rowcount)

    def close(self) -> None:
        self._db.close()

    @asynccontextmanager
    async def locked(self, chat_key: str) -> AsyncIterator[None]:
        entry = self._locks.setdefault(chat_key, _KeyLock())
        entry.users += 1
        try:
            async with entry.lock:
                yield
        finally:
            entry.users -= 1
            if entry.users == 0:
                del self._locks[chat_key]
