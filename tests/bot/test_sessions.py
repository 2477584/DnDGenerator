import asyncio
import json
import logging
import sqlite3
from dataclasses import replace
from pathlib import Path

import pytest

from dnd_creator.bot.flow import Session, Stage
from dnd_creator.bot.sessions import SqliteSessionStore
from dnd_creator.bot.ports import PriceQuote
from dnd_creator.bot.refine import RefineState
from dnd_creator.bot.survey import STEPS, SurveyState
from dnd_creator.domain.codec import adventure_to_json
from dnd_creator.domain.fixtures import base_adventure, contradiction_adventure
from dnd_creator.domain.result import Err, Ok

DAY = 86400.0
KEY = "123456789"


class Clock:
    def __init__(self) -> None:
        self.now = 1_000_000.0

    def __call__(self) -> float:
        return self.now


def _session(stage: Stage = Stage.SURVEY) -> Session:
    survey = SurveyState("s1") if stage is Stage.SURVEY else SurveyState("s1", step=STEPS)
    session = Session(stage, survey)
    match stage:
        case Stage.GENERATING:
            return replace(session, quote=PriceQuote("q1", "100", demo=True))
        case Stage.READY:
            return replace(session, html="<html></html>", doc_id="d1")
        case _:
            return session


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
    (Stage.REVIEW, False), (Stage.CORRECTING, False), (Stage.RENDER_FAILED, False),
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


def test_fresh_store_has_plain_expiring_index_covering_refine(tmp_path: Path) -> None:
    path = tmp_path / "s.db"
    _open(path, Clock()).close()
    db = sqlite3.connect(path)
    indexes = dict(db.execute("SELECT name, sql FROM sqlite_master WHERE type = 'index' AND sql IS NOT NULL"))
    db.close()
    assert set(indexes) == {"sessions_expiring", "sessions_stage"}
    assert "'refine'" in indexes["sessions_expiring"]


def _stored(**changes: object) -> str:
    data = json.loads(_session(Stage(str(changes.get("stage", Stage.SURVEY)))).to_json())
    data.update(changes)
    return json.dumps(data)


def _adventure_json(attempts: int = 2) -> str:
    return adventure_to_json(replace(contradiction_adventure(), master_attempts_left=attempts))


@pytest.mark.parametrize("raw", [
    "[" * 100_000,
    '{"stage": 1' + "0" * 5000 + "}",
    _stored(stage="review"),
    _stored(stage="review", adventure=_adventure_json(attempts=0), review_id="r1"),
    _stored(stage="review", adventure=adventure_to_json(base_adventure()), review_id="r1"),
    _stored(stage="correcting", adventure=_adventure_json(), review_id="r1"),
    _stored(stage="correcting", adventure=_adventure_json(), review_id="r1", correcting=99, attempts_after=1),
    _stored(stage="correcting", adventure=_adventure_json(), review_id="r1", correcting=0, attempts_after=5),
    _stored(stage="generating", quote=None),
    _stored(stage="ready", html=None, doc_id=None),
    _stored(stage="survey", adventure=_adventure_json()),
    _stored(refine={**RefineState().to_data(), "phase": "canon"}),
    _stored(stage="refine", refine={
        **RefineState().to_data(), "phase": "wish", "place": "missing", "answers": [["missing", "all"]],
    }),
    _stored(stage="refine", survey=SurveyState("s1", step=STEPS - 1).to_data()),
    _stored(stage="quote", survey=SurveyState("s1").to_data()),
    _stored(stage="delivered", survey=SurveyState("s1", step=3).to_data()),
    _stored(survey=SurveyState("s1", step=STEPS).to_data()),
])
def test_malformed_or_inconsistent_session_is_err_not_exception(raw: str) -> None:
    assert isinstance(Session.parse(raw), Err)


@pytest.mark.parametrize("stage", [s for s in Stage if s not in (Stage.REVIEW, Stage.CORRECTING, Stage.RENDER_FAILED)])
def test_every_unreviewed_stage_with_its_survey_completion_parses(stage: Stage) -> None:
    assert isinstance(Session.parse(_session(stage).to_json()), Ok)


def test_consistent_review_and_correcting_sessions_parse() -> None:
    review = _stored(stage="review", adventure=_adventure_json(), review_id="r1")
    assert isinstance(Session.parse(review), Ok)
    correcting = _stored(stage="correcting", adventure=_adventure_json(), review_id="r1", correcting=0, attempts_after=1)
    assert isinstance(Session.parse(correcting), Ok)


def test_row_stage_disagreeing_with_its_state_is_err(tmp_path: Path) -> None:
    async def run() -> None:
        path = tmp_path / "s.db"
        store = _open(path, Clock())
        await store.save(KEY, _session())
        with sqlite3.connect(path) as db:
            db.execute("UPDATE sessions SET stage = 'generating'")
        assert isinstance(await store.get(KEY), Err)
    asyncio.run(run())
