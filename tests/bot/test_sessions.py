import asyncio
import logging
import sqlite3
from dataclasses import replace
from pathlib import Path

import pytest

from dnd_creator.bot.flow import Session, Stage
from dnd_creator.bot.sessions import SqliteSessionStore
from dnd_creator.bot.survey import SurveyState
from dnd_creator.domain.result import Err, Ok

DAY = 86400.0
KEY = "123456789"


class Clock:
    def __init__(self) -> None:
        self.now = 1_000_000.0

    def __call__(self) -> float:
        return self.now


def _session(stage: Stage = Stage.SURVEY) -> Session:
    return Session(stage, SurveyState("s1"))


def _open(path: Path, clock: Clock, days: int = 90) -> SqliteSessionStore:
    match SqliteSessionStore.open(path, days, clock):
        case Ok(store):
            return store
        case Err(error):
            raise AssertionError(error)


def test_save_get_delete_keys(tmp_path: Path) -> None:
    async def run() -> None:
        store = _open(tmp_path / "s.db", Clock())
        assert await store.get(KEY) == Ok(None)
        assert await store.save(KEY, _session()) == Ok(None)
        assert await store.get(KEY) == Ok(_session())
        assert await store.save(KEY, _session(Stage.QUOTE)) == Ok(None)
        assert await store.get(KEY) == Ok(_session(Stage.QUOTE))
        assert await store.keys_in_stage(Stage.QUOTE) == Ok((KEY,))
        assert await store.keys_in_stage(Stage.SURVEY) == Ok(())
        assert await store.delete(KEY) == Ok(None)
        assert await store.get(KEY) == Ok(None)
        assert await store.keys_in_stage(Stage.QUOTE) == Ok(())
    asyncio.run(run())


def test_survives_reopen(tmp_path: Path) -> None:
    async def run() -> None:
        path = tmp_path / "s.db"
        clock = Clock()
        await _open(path, clock).save(KEY, _session(Stage.READY))
        assert await _open(path, clock).get(KEY) == Ok(_session(Stage.READY))
    asyncio.run(run())


def test_corrupt_row_is_error_not_crash(tmp_path: Path) -> None:
    async def run() -> None:
        path = tmp_path / "s.db"
        store = _open(path, Clock())
        await store.save(KEY, _session())
        with sqlite3.connect(path) as db:
            db.execute("UPDATE sessions SET state = 'nope'")
        assert isinstance(await store.get(KEY), Err)
    asyncio.run(run())


def test_open_failure_is_error(tmp_path: Path) -> None:
    assert isinstance(SqliteSessionStore.open(tmp_path / "missing" / "s.db", 90, Clock()), Err)


@pytest.mark.parametrize("stage, purged", [
    (Stage.SURVEY, True), (Stage.REFINE, True), (Stage.QUOTE, True),
    (Stage.GENERATING, False), (Stage.READY, False), (Stage.DELIVERED, False),
])
def test_purge_by_stage_and_age(tmp_path: Path, stage: Stage, purged: bool) -> None:
    async def run() -> None:
        clock = Clock()
        store = _open(tmp_path / "s.db", clock, days=90)
        await store.save(KEY, _session(stage))
        clock.now += 90 * DAY
        assert await store.purge_expired() == Ok(0)
        clock.now += 1
        assert await store.purge_expired() == Ok(1 if purged else 0)
        assert (await store.get(KEY) == Ok(None)) is purged
    asyncio.run(run())


def test_save_refreshes_age(tmp_path: Path) -> None:
    async def run() -> None:
        clock = Clock()
        store = _open(tmp_path / "s.db", clock, days=1)
        await store.save(KEY, _session())
        clock.now += DAY
        await store.save(KEY, replace(_session(), recent_updates=(1,)))
        clock.now += DAY
        assert await store.purge_expired() == Ok(0)
    asyncio.run(run())


def test_lock_serialises_and_is_evicted(tmp_path: Path) -> None:
    async def run() -> None:
        store = _open(tmp_path / "s.db", Clock())
        order: list[str] = []

        async def worker(name: str) -> None:
            async with store.locked(KEY):
                order.append(name + "-in")
                await asyncio.sleep(0)
                order.append(name + "-out")

        await asyncio.gather(worker("a"), worker("b"), worker("c"))
        assert order == ["a-in", "a-out", "b-in", "b-out", "c-in", "c-out"]
        assert len(store._locks) == 0
        async with store.locked(KEY):
            assert len(store._locks) == 1
        assert len(store._locks) == 0
    asyncio.run(run())


def test_lock_released_on_exception(tmp_path: Path) -> None:
    async def run() -> None:
        store = _open(tmp_path / "s.db", Clock())
        with pytest.raises(RuntimeError):
            async with store.locked(KEY):
                raise RuntimeError("boom")
        assert len(store._locks) == 0
    asyncio.run(run())


def test_no_raw_chat_key_in_logs(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    async def run() -> None:
        path = tmp_path / "s.db"
        store = _open(path, Clock())
        await store.save(KEY, _session())
        with sqlite3.connect(path) as db:
            db.execute("UPDATE sessions SET state = 'nope'")
        await store.get(KEY)
        await store.purge_expired()
    caplog.set_level(logging.DEBUG)
    asyncio.run(run())
    assert caplog.records
    assert all(KEY not in r.getMessage() for r in caplog.records)


def test_keys_in_stage_uses_stage_index(tmp_path: Path) -> None:
    async def run() -> None:
        store = _open(tmp_path / "s.db", Clock())
        await store.save("a", _session(Stage.GENERATING))
        await store.save("b", _session(Stage.DELIVERED))
        await store.save("c", _session(Stage.GENERATING))
        assert await store.keys_in_stage(Stage.GENERATING) == Ok(("a", "c"))
        store.close()
        db = sqlite3.connect(tmp_path / "s.db")
        plan = db.execute(
            "EXPLAIN QUERY PLAN SELECT chat_key FROM sessions WHERE stage = ? ORDER BY chat_key", ("generating",),
        ).fetchall()
        db.close()
        assert any("sessions_stage" in str(row) for row in plan)
    asyncio.run(run())


def test_purge_uses_expiring_index_covering_refine(tmp_path: Path) -> None:
    path = tmp_path / "s.db"
    with sqlite3.connect(path) as db:
        db.execute("CREATE TABLE sessions (chat_key TEXT PRIMARY KEY, stage TEXT, state TEXT, updated_at REAL)")
        db.execute("CREATE INDEX sessions_expiring ON sessions (updated_at) WHERE stage IN ('survey', 'quote')")
    _open(path, Clock()).close()
    db = sqlite3.connect(path)
    indexes = dict(db.execute("SELECT name, sql FROM sqlite_master WHERE type = 'index' AND sql IS NOT NULL"))
    db.close()
    assert "sessions_expiring" not in indexes
    assert "'refine'" in indexes["sessions_expiring_v2"]
