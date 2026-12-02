import asyncio
from dataclasses import dataclass, field, replace

from dnd_creator.bot import texts
from dnd_creator.bot.flow import Document, Flow, Incoming, Outgoing, Session, Stage, Text
from dnd_creator.bot.ports import (
    PassthroughRefiner,
    PassthroughReviewer,
    PriceQuote,
)
from dnd_creator.bot.survey import AUTO, KEEP, NONE, PART_TYPES
from dnd_creator.domain.fixtures import base_adventure
from dnd_creator.domain.generator import GenerationError
from dnd_creator.domain.model import Adventure, AdventureSpec, OrderType
from dnd_creator.domain.result import Err, Ok, Result

CHAT = "chat-1"


class MemoryStore:
    def __init__(self) -> None:
        self.data: dict[str, str] = {}
        self.stages: dict[str, str] = {}
        self.loaded: list[str] = []
        self._locks: dict[str, asyncio.Lock] = {}

    async def get(self, chat_key: str) -> Result[Session | None, str]:
        self.loaded.append(chat_key)
        raw = self.data.get(chat_key)
        return Ok(None) if raw is None else Session.parse(raw)

    async def save(self, chat_key: str, session: Session) -> Result[None, str]:
        self.data[chat_key] = session.to_json()
        self.stages[chat_key] = session.stage.value
        return Ok(None)

    async def delete(self, chat_key: str) -> Result[None, str]:
        self.data.pop(chat_key, None)
        self.stages.pop(chat_key, None)
        return Ok(None)

    async def keys_in_stage(self, stage: Stage) -> Result[tuple[str, ...], str]:
        return Ok(tuple(key for key in self.data if self.stages.get(key) == stage.value))

    def locked(self, chat_key: str) -> asyncio.Lock:
        return self._locks.setdefault(chat_key, asyncio.Lock())


@dataclass
class FakeGenerator:
    fail: bool = False
    specs: list[AdventureSpec] = field(default_factory=list)

    async def generate(self, spec: AdventureSpec) -> Result[Adventure, GenerationError]:
        self.specs.append(spec)
        if self.fail:
            return Err(GenerationError("boom", None, "model down"))
        return Ok(base_adventure())

    async def regenerate(self, adventure, targets, instructions):  # type: ignore[no-untyped-def]
        return Ok(adventure)


@dataclass
class FakeEstimator:
    demo: bool = False
    count: int = 0

    def estimate(self, spec: AdventureSpec) -> Result[PriceQuote, str]:
        self.count += 1
        return Ok(PriceQuote(quote_id=f"q{self.count}", amount_text="100 ₽", demo=self.demo))


class FakeRenderer:
    def render(self, adventure: Adventure) -> Result[str, str]:
        return Ok(f"<html>{adventure.id}</html>")


@dataclass
class Harness:
    flow: Flow
    store: MemoryStore
    generator: FakeGenerator
    update: int = 0

    async def send(self, text: str | None = None, button: str | None = None) -> tuple[Outgoing, ...]:
        self.update += 1
        return await self.flow.handle(CHAT, Incoming(update_id=self.update, text=text, button=button))


def make(generator: FakeGenerator | None = None, demo: bool = False) -> Harness:
    store = MemoryStore()
    gen = generator or FakeGenerator()
    flow = Flow(gen, FakeEstimator(demo=demo), FakeRenderer(), PassthroughRefiner(), PassthroughReviewer(), store)
    return Harness(flow, store, gen)


def run(coro):  # type: ignore[no-untyped-def]
    return asyncio.run(coro)


def last_text(out: tuple[Outgoing, ...]) -> Text:
    item = out[-1]
    assert isinstance(item, Text)
    return item


def buttons(out: tuple[Outgoing, ...]) -> dict[str, str]:
    return {b.label: b.data for b in last_text(out).buttons}


async def to_quote(h: Harness) -> tuple[Outgoing, ...]:
    out = await h.send(text="/start")
    assert texts.question(None, None) in last_text(out).text
    out = await h.send(text="Низкое фэнтези")
    for _ in OrderType:
        out = await h.send(button=AUTO)
    return out


def test_happy_path_to_document_and_delivery() -> None:
    async def go() -> None:
        h = make()
        quote = await to_quote(h)
        assert "100 ₽" in last_text(quote).text
        out = await h.send(button=buttons(quote)[texts.BTN_GO])
        doc = out[-1]
        assert isinstance(doc, Document) and doc.html.startswith("<html>")
        assert len(h.generator.specs) == 1
        assert h.generator.specs[0].canon[0].text == "Низкое фэнтези"
        assert await h.flow.delivered(CHAT, doc.doc_id) == Ok(None)
        out = await h.send(text="/start")
        assert texts.question(None, None) in last_text(out).text

    run(go())


def test_no_generation_without_yes() -> None:
    async def go() -> None:
        h = make()
        await to_quote(h)
        await h.send(text="давай уже")
        await h.send(text="/start")
        assert h.generator.specs == []

    run(go())


def test_abandoned_survey_resumes_where_left() -> None:
    async def go() -> None:
        h = make()
        await h.send(text="/start")
        await h.send(text="Мир")
        await h.send(text="2")
        out = await h.send(text="/start")
        assert texts.question(PART_TYPES[1], None) in last_text(out).text

    run(go())


def test_invalid_answer_reasks_with_explanation() -> None:
    async def go() -> None:
        h = make()
        await h.send(text="/start")
        await h.send(text="Мир")
        out = await h.send(text="много")
        assert texts.INVALID_VOLUME in last_text(out).text
        assert texts.question(PART_TYPES[0], None) in last_text(out).text

    run(go())


def test_auto_and_not_needed_reach_spec() -> None:
    async def go() -> None:
        h = make()
        await h.send(text="/start")
        await h.send(text="Мир")
        await h.send(button=AUTO)
        out = None
        for _ in list(OrderType)[1:]:
            out = await h.send(button=NONE)
        assert out is not None
        await h.send(button=buttons(out)[texts.BTN_GO])
        order = h.generator.specs[0].order
        assert order[0].count is None and all(o.count == 0 for o in order[1:])

    run(go())


def test_cancel_needs_confirmation_then_deletes() -> None:
    async def go() -> None:
        h = make()
        await h.send(text="/start")
        await h.send(text="Мир")
        out = await h.send(text="/cancel")
        assert CHAT in h.store.data
        out = await h.send(button=buttons(out)[texts.BTN_CANCEL_NO])
        assert CHAT in h.store.data
        out = await h.send(text="/cancel")
        await h.send(button=buttons(out)[texts.BTN_CANCEL_YES])
        assert CHAT not in h.store.data

    run(go())


def test_generator_error_returns_to_quote() -> None:
    async def go() -> None:
        h = make(FakeGenerator(fail=True))
        quote = await to_quote(h)
        out = await h.send(button=buttons(quote)[texts.BTN_GO])
        assert texts.GENERATION_FAILED in last_text(out).text
        assert "model down" not in last_text(out).text
        h.generator.fail = False
        again = await h.send(text="/start")
        out = await h.send(button=buttons(again)[texts.BTN_GO])
        assert isinstance(out[-1], Document)

    run(go())


def test_stale_quote_button_rejected() -> None:
    async def go() -> None:
        h = make()
        quote = await to_quote(h)
        old = buttons(quote)[texts.BTN_GO]
        edit = await h.send(button=buttons(quote)[texts.BTN_EDIT])
        for _ in range(len(OrderType) + 1):
            edit = await h.send(button=KEEP)
        out = await h.send(button=old)
        assert texts.STALE_BUTTON in last_text(out).text
        assert h.generator.specs == []
        out = await h.send(button="go:foreign")
        assert texts.STALE_BUTTON in last_text(out).text
        assert isinstance((await h.send(button=buttons(edit)[texts.BTN_GO]))[-1], Document)

    run(go())


def test_duplicate_update_ignored() -> None:
    async def go() -> None:
        h = make()
        quote = await to_quote(h)
        go_data = buttons(quote)[texts.BTN_GO]
        incoming = Incoming(update_id=999, text=None, button=go_data)
        first = await h.flow.handle(CHAT, incoming)
        second = await h.flow.handle(CHAT, incoming)
        assert isinstance(first[-1], Document) and second == ()
        assert len(h.generator.specs) == 1

    run(go())


def test_ready_resends_without_regenerating() -> None:
    async def go() -> None:
        h = make()
        quote = await to_quote(h)
        first = await h.send(button=buttons(quote)[texts.BTN_GO])
        again = await h.send(text="/start")
        assert again[-1] == first[-1]
        assert len(h.generator.specs) == 1

    run(go())


def test_generating_session_recovered_to_quote_at_startup() -> None:
    async def go() -> None:
        h = make()
        snapshot: dict[str, str] = {}
        real_generate = h.generator.generate

        async def dying_generate(spec: AdventureSpec) -> Result[Adventure, GenerationError]:
            snapshot.update(h.store.data)
            return await real_generate(spec)

        h.generator.generate = dying_generate  # type: ignore[method-assign]
        quote = await to_quote(h)
        await h.send(button=buttons(quote)[texts.BTN_GO])
        restarted = make()
        restarted.store.data = dict(snapshot)
        restarted.store.stages = {CHAT: Stage.GENERATING.value}
        restarted.update = h.update
        notices = await restarted.flow.recover()
        assert [key for key, _ in notices] == [CHAT]
        assert texts.RECOVERED in last_text(notices[0][1]).text
        out = await restarted.send(button=buttons(notices[0][1])[texts.BTN_GO])
        assert isinstance(out[-1], Document)
        assert len(restarted.generator.specs) == 1

    run(go())


def test_edit_offers_saved_answers_as_keep_button() -> None:
    async def go() -> None:
        h = make()
        quote = await to_quote(h)
        out = await h.send(button=buttons(quote)[texts.BTN_EDIT])
        assert texts.question(None, "Низкое фэнтези") in last_text(out).text
        assert buttons(out)[texts.keep_label("Низкое фэнтези")] == KEEP

    run(go())


def test_demo_quote_is_labelled() -> None:
    async def go() -> None:
        h = make(demo=True)
        quote = await to_quote(h)
        assert texts.DEMO_LABEL in last_text(quote).text

    run(go())


def test_old_quote_button_during_edit_is_not_taken_as_answer() -> None:
    async def go() -> None:
        h = make()
        quote = await to_quote(h)
        await h.send(button=buttons(quote)[texts.BTN_EDIT])
        out = await h.send(button=buttons(quote)[texts.BTN_GO])
        assert texts.STALE_BUTTON in last_text(out).text
        assert texts.question(None, "Низкое фэнтези") in last_text(out).text
        assert h.generator.specs == []

    run(go())


def test_concurrent_go_presses_generate_once() -> None:
    async def go() -> None:
        h = make()
        gate = asyncio.Event()
        real_generate = h.generator.generate

        async def slow_generate(spec: AdventureSpec) -> Result[Adventure, GenerationError]:
            await gate.wait()
            return await real_generate(spec)

        h.generator.generate = slow_generate  # type: ignore[method-assign]
        quote = await to_quote(h)
        data = buttons(quote)[texts.BTN_GO]
        first = asyncio.create_task(h.flow.handle(CHAT, Incoming(update_id=501, button=data)))
        await asyncio.sleep(0)
        second = await h.flow.handle(CHAT, Incoming(update_id=502, button=data))
        third = await h.flow.handle(CHAT, Incoming(update_id=503, text="/start"))
        gate.set()
        assert isinstance((await first)[-1], Document)
        assert texts.GENERATING in last_text(second).text and texts.GENERATING in last_text(third).text
        assert len(h.generator.specs) == 1

    run(go())


def test_demo_consent_never_launches_paid_run() -> None:
    async def go() -> None:
        h = make(demo=True)
        quote = await to_quote(h)
        h.flow._estimator.demo = False  # type: ignore[attr-defined]  # paid wiring deployed
        out = await h.send(button=buttons(quote)[texts.BTN_GO])
        assert texts.QUOTE_CHANGED in last_text(out).text and texts.DEMO_LABEL not in last_text(out).text
        assert h.generator.specs == []
        out = await h.send(button=buttons(out)[texts.BTN_GO])
        assert isinstance(out[-1], Document)

    run(go())


def test_update_seen_during_generation_is_not_replayed() -> None:
    async def go() -> None:
        h = make(FakeGenerator(fail=True))
        gate = asyncio.Event()
        real_generate = h.generator.generate

        async def slow_generate(spec: AdventureSpec) -> Result[Adventure, GenerationError]:
            await gate.wait()
            return await real_generate(spec)

        h.generator.generate = slow_generate  # type: ignore[method-assign]
        quote = await to_quote(h)
        data = buttons(quote)[texts.BTN_GO]
        first = asyncio.create_task(h.flow.handle(CHAT, Incoming(update_id=601, button=data)))
        await asyncio.sleep(0)
        await h.flow.handle(CHAT, Incoming(update_id=602, button=data))
        gate.set()
        await first
        assert await h.flow.handle(CHAT, Incoming(update_id=602, button=data)) == ()
        assert len(h.generator.specs) == 1

    run(go())


def test_old_volume_button_at_world_rules_question_is_rejected() -> None:
    async def go() -> None:
        h = make()
        quote = await to_quote(h)
        await h.send(button=buttons(quote)[texts.BTN_EDIT])
        out = await h.send(button=AUTO)
        assert texts.STALE_BUTTON in last_text(out).text
        assert texts.question(None, "Низкое фэнтези") in last_text(out).text

    run(go())


def test_paid_price_change_requires_new_consent() -> None:
    async def go() -> None:
        h = make()
        quote = await to_quote(h)
        h.flow._estimator.estimate = lambda spec: Ok(PriceQuote("q9", "150 ₽", False))  # type: ignore[attr-defined]
        out = await h.send(button=buttons(quote)[texts.BTN_GO])
        assert texts.QUOTE_CHANGED in last_text(out).text and "150 ₽" in last_text(out).text
        assert h.generator.specs == []

    run(go())


def test_recover_logs_unreadable_session_hashed_and_recovers_others(caplog) -> None:  # type: ignore[no-untyped-def]
    import hashlib
    import logging

    async def go() -> None:
        h = make()
        snapshot: dict[str, str] = {}
        real_generate = h.generator.generate

        async def dying_generate(spec: AdventureSpec) -> Result[Adventure, GenerationError]:
            snapshot.update(h.store.data)
            return await real_generate(spec)

        h.generator.generate = dying_generate  # type: ignore[method-assign]
        quote = await to_quote(h)
        await h.send(button=buttons(quote)[texts.BTN_GO])
        restarted = make()
        restarted.store.data = {"broken-chat-77": "not json", **snapshot}
        restarted.store.stages = {"broken-chat-77": Stage.GENERATING.value, CHAT: Stage.GENERATING.value}
        with caplog.at_level(logging.ERROR, logger="dnd_creator.bot.flow"):
            notices = await restarted.flow.recover()
        assert [key for key, _ in notices] == [CHAT]
        digest = hashlib.sha256(b"broken-chat-77").hexdigest()[:12]
        recover_lines = [r.getMessage() for r in caplog.records if "recovery" in r.getMessage()]
        assert any(digest in line for line in recover_lines)
        assert all("broken-chat-77" not in r.getMessage() for r in caplog.records)

    run(go())


def test_stale_delivery_ack_leaves_newer_document_ready() -> None:
    async def go() -> None:
        h = make()
        quote = await to_quote(h)
        first = (await h.send(button=buttons(quote)[texts.BTN_GO]))[-1]
        assert isinstance(first, Document)
        loaded = await h.store.get(CHAT)
        assert isinstance(loaded, Ok) and isinstance(loaded.value, Session)
        newer = replace(loaded.value, doc_id="doc-B", html="<html>B</html>")
        await h.store.save(CHAT, newer)
        assert first.doc_id != "doc-B"
        assert isinstance(await h.flow.delivered(CHAT, first.doc_id), Err)
        assert await h.store.get(CHAT) == Ok(newer)
        assert await h.flow.delivered(CHAT, "doc-B") == Ok(None)
        after = await h.store.get(CHAT)
        assert isinstance(after, Ok) and after.value is not None
        assert (after.value.stage, after.value.html) == (Stage.DELIVERED, None)

    run(go())


def test_resent_ready_document_keeps_its_id() -> None:
    async def go() -> None:
        h = make()
        quote = await to_quote(h)
        first = (await h.send(button=buttons(quote)[texts.BTN_GO]))[-1]
        again = (await h.send(text="ещё раз"))[-1]
        assert isinstance(first, Document) and isinstance(again, Document)
        assert first.doc_id and again.doc_id == first.doc_id

    run(go())


def test_edit_prompt_with_huge_answer_fits_telegram_limit() -> None:
    async def go() -> None:
        h = make()
        await h.send(text="/start")
        huge = "Мир" * 1366
        assert len(huge) >= 4096
        await h.send(text=huge)
        for _ in OrderType:
            out = await h.send(button=AUTO)
        out = await h.send(button=buttons(out)[texts.BTN_EDIT])
        message = last_text(out)
        assert len(message.text) <= 4096
        assert "…" in message.text
        out = await h.send(button=KEEP)
        for _ in OrderType:
            out = await h.send(button=AUTO)
        out = await h.send(button=buttons(out)[texts.BTN_GO])
        assert h.generator.specs[-1].canon[0].text == huge

    run(go())


def test_recover_never_loads_delivered_sessions() -> None:
    async def go() -> None:
        h = make()
        quote = await to_quote(h)
        doc = (await h.send(button=buttons(quote)[texts.BTN_GO]))[-1]
        assert isinstance(doc, Document)
        await h.flow.delivered(CHAT, doc.doc_id)
        h.store.loaded.clear()
        assert await h.flow.recover() == ()
        assert h.store.loaded == []

    run(go())
