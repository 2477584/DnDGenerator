import asyncio
from dataclasses import dataclass, field, replace

from dnd_creator.bot import texts
from dnd_creator.bot.flow import (
    Document,
    Flow,
    Incoming,
    Outgoing,
    Session,
    Stage,
    StartCorrection,
    StartGeneration,
    Text,
)
from dnd_creator.bot.ports import (
    MarkerWishCanonCheck,
    PriceQuote,
)
from dnd_creator.bot.survey import PART_TYPES
from dnd_creator.domain.fixtures import base_adventure, quality_finding_adventure
from dnd_creator.domain.generator import GenerationError
from dnd_creator.domain.model import (
    Adventure,
    AdventureSpec,
    CriticReview,
    Finding,
    FindingAxis,
    MarkTarget,
    NodeInput,
    NodeMode,
    OrderType,
    PartId,
    PartOrder,
    RefinementDepth,
    Wish,
)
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
    produced: Adventure = field(default_factory=base_adventure)
    corrections: list[Result[Adventure, GenerationError]] = field(default_factory=list)
    regenerated: list[tuple[Adventure, tuple[PartId, ...], tuple[Finding | Wish, ...]]] = field(default_factory=list)

    async def generate(self, spec: AdventureSpec) -> Result[Adventure, GenerationError]:
        self.specs.append(spec)
        if self.fail:
            return Err(GenerationError("boom", None, "model down"))
        return Ok(self.produced)

    async def regenerate(
        self, adventure: Adventure, targets: tuple[PartId, ...], instructions: tuple[Finding | Wish, ...],
    ) -> Result[Adventure, GenerationError]:
        self.regenerated.append((adventure, targets, instructions))
        return self.corrections.pop(0)


@dataclass
class FakeEstimator:
    demo: bool = False
    count: int = 0

    def estimate(self, spec: AdventureSpec) -> Result[PriceQuote, str]:
        self.count += 1
        return Ok(PriceQuote(quote_id=f"q{self.count}", amount_text="100 ₽", demo=self.demo))


@dataclass
class FakeRenderer:
    failures: int = 0
    rendered: list[Adventure] = field(default_factory=list)

    def render(self, adventure: Adventure) -> Result[str, str]:
        self.rendered.append(adventure)
        if self.failures:
            self.failures -= 1
            return Err("template broke")
        return Ok(f"<html>{adventure.id}</html>")


@dataclass
class Harness:
    flow: Flow
    store: MemoryStore
    generator: FakeGenerator
    renderer: FakeRenderer
    update: int = 0

    last: tuple[Outgoing, ...] = ()

    async def send(self, text: str | None = None, button: str | None = None) -> tuple[Outgoing, ...]:
        self.update += 1
        self.last = await handled(self.flow, Incoming(update_id=self.update, text=text, button=button))
        return self.last

    async def press(self, label: str) -> tuple[Outgoing, ...]:
        return await self.send(button=label_data(self.last, label))

    async def keep(self) -> tuple[Outgoing, ...]:
        [data] = [b.data for b in last_text(self.last).buttons if b.label.startswith("Оставить")]
        return await self.send(button=data)


async def handled(flow: Flow, incoming: Incoming) -> tuple[Outgoing, ...]:
    out = await flow.handle(CHAT, incoming)
    if out and isinstance(out[-1], StartGeneration):
        assert out[-1].chat_key == CHAT
        return out[:-1] + await flow.generate(CHAT)
    if out and isinstance(out[-1], StartCorrection):
        assert out[-1].chat_key == CHAT
        return out[:-1] + await flow.correct(CHAT)
    return out


def make(
    generator: FakeGenerator | None = None, demo: bool = False, renderer: FakeRenderer | None = None,
) -> Harness:
    store = MemoryStore()
    gen = generator or FakeGenerator()
    rend = renderer or FakeRenderer()
    flow = Flow(gen, FakeEstimator(demo=demo), rend, MarkerWishCanonCheck(), store)
    return Harness(flow, store, gen, rend)


def run(coro):  # type: ignore[no-untyped-def]
    return asyncio.run(coro)


def last_text(out: tuple[Outgoing, ...]) -> Text:
    item = out[-1]
    assert isinstance(item, Text)
    return item


def buttons(out: tuple[Outgoing, ...]) -> dict[str, str]:
    return {b.label: b.data for b in last_text(out).buttons}


def label_data(out: tuple[Outgoing, ...], label: str) -> str:
    return buttons(out)[label]


async def to_quote(h: Harness) -> tuple[Outgoing, ...]:
    out = await h.send(text="/start")
    assert texts.question(None, None) in last_text(out).text
    out = await h.send(text="Низкое фэнтези")
    for _ in PART_TYPES:
        out = await h.press(texts.BTN_AUTO)
    return await h.press(texts.BTN_REST_AUTO)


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
        await h.press(texts.BTN_AUTO)
        out = None
        for _ in PART_TYPES[1:]:
            out = await h.press(texts.BTN_NONE)
        assert out is not None
        out = await h.press(texts.BTN_REST_AUTO)
        await h.send(button=buttons(out)[texts.BTN_GO])
        counts = {o.part_type: o.count for o in h.generator.specs[0].order}
        assert counts[OrderType.WORLD_MAP] == 1
        assert counts[PART_TYPES[0]] is None and all(counts[p] == 0 for p in PART_TYPES[1:])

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
        for _ in range(len(PART_TYPES) + 1):
            edit = await h.keep()
        edit = await h.press(texts.BTN_REST_AUTO)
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
        first = await handled(h.flow, incoming)
        second = await handled(h.flow, incoming)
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
        assert texts.keep_label("Низкое фэнтези") in buttons(out)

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
        first = asyncio.create_task(handled(h.flow, Incoming(update_id=501, button=data)))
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
        first = asyncio.create_task(handled(h.flow, Incoming(update_id=601, button=data)))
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
        await h.send(text="/start")
        first_volume = await h.send(text="Низкое фэнтези")
        old_auto = label_data(first_volume, texts.BTN_AUTO)
        for _ in PART_TYPES:
            await h.press(texts.BTN_AUTO)
        quote = await h.press(texts.BTN_REST_AUTO)
        await h.send(button=buttons(quote)[texts.BTN_EDIT])
        out = await h.send(button=old_auto)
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
        for _ in PART_TYPES:
            out = await h.press(texts.BTN_AUTO)
        out = await h.press(texts.BTN_REST_AUTO)
        out = await h.send(button=buttons(out)[texts.BTN_EDIT])
        message = last_text(out)
        assert len(message.text) <= 4096
        assert "…" in message.text
        out = await h.keep()
        for _ in PART_TYPES:
            out = await h.press(texts.BTN_AUTO)
        out = await h.press(texts.BTN_REST_AUTO)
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


def run_sync_get(h: Harness) -> Session:
    parsed = Session.parse(h.store.data[CHAT])
    assert isinstance(parsed, Ok)
    return parsed.value


def test_double_tap_not_needed_records_only_current_question() -> None:
    async def go() -> None:
        h = make()
        await h.send(text="/start")
        first_volume = await h.send(text="Мир")
        tap = label_data(first_volume, texts.BTN_NONE)
        await h.send(button=tap)
        out = await h.send(button=tap)
        assert texts.STALE_BUTTON in last_text(out).text
        survey = run_sync_get(h).survey
        assert survey.volumes == {PART_TYPES[0]: 0}
        assert texts.question(PART_TYPES[1], None) in last_text(out).text

    run(go())


def test_old_volume_button_at_later_question_is_rejected() -> None:
    async def go() -> None:
        h = make()
        await h.send(text="/start")
        first_volume = await h.send(text="Мир")
        old_none = label_data(first_volume, texts.BTN_NONE)
        await h.send(text="3")
        await h.send(text="2")
        out = await h.send(button=old_none)
        assert texts.STALE_BUTTON in last_text(out).text
        assert run_sync_get(h).survey.volumes == {PART_TYPES[0]: 3, PART_TYPES[1]: 2}

    run(go())


def test_old_keep_button_after_new_answer_is_rejected() -> None:
    async def go() -> None:
        h = make()
        quote = await to_quote(h)
        edit = await h.send(button=buttons(quote)[texts.BTN_EDIT])
        [keep_world] = [b.data for b in last_text(edit).buttons if b.label.startswith("Оставить")]
        await h.send(button=keep_world)
        out = await h.send(button=keep_world)
        assert texts.STALE_BUTTON in last_text(out).text
        assert run_sync_get(h).survey.step == 1

    run(go())


def test_world_map_question_never_shown() -> None:
    async def go() -> None:
        h = make()
        shown = [last_text(await h.send(text="/start")).text, last_text(await h.send(text="Мир")).text]
        for _ in PART_TYPES:
            shown.append(last_text(await h.press(texts.BTN_AUTO)).text)
        assert all("карт мира" not in text for text in shown)

    run(go())


def test_command_at_free_text_question_is_not_stored() -> None:
    async def go() -> None:
        h = make()
        await h.send(text="/start")
        out = await h.send(text="/help")
        assert texts.UNKNOWN_COMMAND in last_text(out).text
        assert run_sync_get(h).survey.world_rules is None
        out = await h.send(text="/start@dnd_bot payload")
        assert texts.question(None, None) in last_text(out).text
        assert run_sync_get(h).survey.step == 0

    run(go())


def test_left_generating_logs_stage_only(caplog) -> None:  # type: ignore[no-untyped-def]
    import logging

    async def go() -> None:
        h = make()
        real_generate = h.generator.generate

        async def hijacked(spec: AdventureSpec) -> Result[Adventure, GenerationError]:
            current = run_sync_get(h)
            secret = replace(current, stage=Stage.QUOTE, survey=replace(current.survey, world_rules="SECRET-RULES"))
            h.store.data[CHAT] = secret.to_json()
            return await real_generate(spec)

        h.generator.generate = hijacked  # type: ignore[method-assign]
        quote = await to_quote(h)
        with caplog.at_level(logging.ERROR, logger="dnd_creator.bot.flow"):
            await h.send(button=buttons(quote)[texts.BTN_GO])
        lines = [r.getMessage() for r in caplog.records if "left generating" in r.getMessage()]
        assert lines and "quote" in lines[0]
        assert all("SECRET-RULES" not in r.getMessage() for r in caplog.records)

    run(go())


def test_button_from_cancelled_survey_is_rejected_in_new_survey() -> None:
    async def go() -> None:
        h = make()
        await h.send(text="/start")
        old_none = label_data(await h.send(text="Мир"), texts.BTN_NONE)
        confirm = await h.send(text="/cancel")
        await h.send(button=buttons(confirm)[texts.BTN_CANCEL_YES])
        await h.send(text="/start")
        await h.send(text="Другой мир")
        out = await h.send(button=old_none)
        assert texts.STALE_BUTTON in last_text(out).text
        assert run_sync_get(h).survey.volumes == {}

    run(go())


def test_go_claims_generation_and_returns_start_marker_without_generating() -> None:
    async def go() -> None:
        h = make()
        quote = await to_quote(h)
        h.update += 1
        out = await h.flow.handle(CHAT, Incoming(update_id=h.update, button=buttons(quote)[texts.BTN_GO]))
        assert out == (Text(texts.GENERATION_STARTED), StartGeneration(CHAT))
        assert h.generator.specs == []
        assert run_sync_get(h).stage is Stage.GENERATING
        result = await h.flow.generate(CHAT)
        assert isinstance(result[-1], Document) and len(h.generator.specs) == 1
        assert await h.flow.generate(CHAT) == ()
        assert len(h.generator.specs) == 1

    run(go())


def test_delivery_ack_store_failure_is_error_and_stale_ack_is_warning(caplog) -> None:  # type: ignore[no-untyped-def]
    import logging

    async def go() -> None:
        h = make()
        quote = await to_quote(h)
        doc = (await h.send(button=buttons(quote)[texts.BTN_GO]))[-1]
        assert isinstance(doc, Document)
        with caplog.at_level(logging.WARNING, logger="dnd_creator.bot.flow"):
            assert isinstance(await h.flow.delivered(CHAT, "other-doc"), Err)
            assert [r.levelno for r in caplog.records] == [logging.WARNING]
            caplog.clear()

            async def failing_save(chat_key: str, session: Session) -> Result[None, str]:
                return Err("disk full")

            h.store.save = failing_save  # type: ignore[method-assign]
            assert isinstance(await h.flow.delivered(CHAT, doc.doc_id), Err)
            assert [r.levelno for r in caplog.records] == [logging.ERROR]

    run(go())


SMALL = ("1", "2", "1", "1", "0", "0", "0", "0", "0")


async def to_walk(h: Harness, volumes: tuple[str, ...] = SMALL, rules: str = "Без драконов") -> tuple[Outgoing, ...]:
    await h.send(text="/start")
    out = await h.send(text=rules)
    for count in volumes:
        out = await h.send(text=count)
    return out


@dataclass
class FakeCanonCheck:
    result: Result[str | None, str] = field(default_factory=lambda: Ok(None))
    seen: list[str] = field(default_factory=list)

    async def check(self, wish, canon):  # type: ignore[no-untyped-def]
        self.seen.append(wish.text)
        return self.result


def with_check(check: FakeCanonCheck) -> Harness:
    h = make()
    h.flow._canon_check = check  # type: ignore[attr-defined]
    return h


def test_refine_walk_descends_and_reaches_spec() -> None:
    from dnd_creator.domain.model import NodeInput, NodeMode, PartId, RefinementDepth, Wish

    async def go() -> None:
        h = make()
        out = await to_walk(h)
        assert texts.REFINE_INTRO in last_text(out).text and "Карта мира" in last_text(out).text
        assert run_sync_get(h).stage is Stage.REFINE
        await h.press(texts.BTN_DEPTH_ALL)
        out = await h.press(texts.BTN_NO_WISH)
        assert "Регион 1" in last_text(out).text
        await h.press(texts.BTN_DEPTH_ALL)
        out = await h.send(text="  Горы и туман  ")
        assert "Локация 1" in last_text(out).text
        await h.press(texts.BTN_DEPTH_MAIN)
        out = await h.press(texts.BTN_NO_WISH)
        assert "Локация 2" in last_text(out).text
        await h.press(texts.BTN_DEPTH_ALL)
        out = await h.press(texts.BTN_NO_WISH)
        assert "Квест 1" in last_text(out).text
        await h.press(texts.BTN_DEPTH_NOTHING)
        out = await h.press(texts.BTN_NO_WISH)
        assert texts.BTN_GO in buttons(out)
        await h.send(button=buttons(out)[texts.BTN_GO])
        spec = h.generator.specs[0]
        coauthor = NodeMode.COAUTHOR
        assert spec.node_inputs == (
            NodeInput(PartId("world_map-1"), coauthor, RefinementDepth.ALL, None),
            NodeInput(PartId("region-1"), coauthor, RefinementDepth.ALL, None),
            NodeInput(PartId("location-1"), coauthor, RefinementDepth.MAIN_LINES, None),
            NodeInput(PartId("location-2"), coauthor, RefinementDepth.ALL, None),
            NodeInput(PartId("quest-1"), coauthor, RefinementDepth.NOTHING, None),
        )
        assert spec.wishes == (Wish("wish-region-1", PartId("region-1"), "Горы и туман"),)

    run(go())


def test_refine_auto_stops_descent_and_rest_auto_ends_walk() -> None:
    async def go() -> None:
        h = make()
        await to_walk(h)
        out = await h.press(texts.BTN_DEPTH_AUTO)
        assert texts.BTN_GO in buttons(out)
        h2 = make()
        await to_walk(h2)
        await h2.press(texts.BTN_DEPTH_ALL)
        await h2.press(texts.BTN_NO_WISH)
        out = await h2.press(texts.BTN_REST_AUTO)
        assert texts.BTN_GO in buttons(out)
        await h2.send(button=buttons(out)[texts.BTN_GO])
        assert [str(n.node) for n in h2.generator.specs[0].node_inputs] == ["world_map-1"]

    run(go())


def test_refine_plan_conflict_returns_to_survey() -> None:
    async def go() -> None:
        h = make()
        out = await to_walk(h, ("0", "2", "0", "0", "0", "0", "0", "0", "0"))
        text = last_text(out).text
        assert texts.PLAN_CONFLICT in text and texts.needs_parent(OrderType.LOCATION, OrderType.REGION) in text
        assert "needs" not in text
        assert texts.question(None, "Без драконов") in text
        session = run_sync_get(h)
        assert session.stage is Stage.SURVEY and session.survey.volumes[OrderType.REGION] == 0

    run(go())


def test_every_survey_reachable_plan_conflict_is_russian() -> None:
    from dnd_creator.generation.planner import PLACEMENT_PARENT

    from dnd_creator.generation.planner import plan_parts

    def planner_errors(zero: tuple[OrderType, ...]) -> list[str]:
        order = tuple(PartOrder(t, 0 if t in zero else None) for t in OrderType if t is not OrderType.WORLD_MAP)
        match plan_parts(AdventureSpec(language="ru", order=(PartOrder(OrderType.WORLD_MAP, 1), *order))):
            case Err(errors):
                return errors
            case other:
                raise AssertionError(other)

    raw = [e for parent in set(PLACEMENT_PARENT.values()) for e in planner_errors((parent,))]
    raw += planner_errors((OrderType.BESTIARY,))
    raw += planner_errors((OrderType.REGION, OrderType.COMBAT))
    assert all(error in texts.PLANNER_WORDING for error in raw)
    raw.append("something new from the planner")
    shown = texts.plan_conflict(raw)
    assert not any("a" <= ch.lower() <= "z" for ch in shown)
    assert shown.count("\n— ") == len(raw)


def test_refine_canon_conflict_keep_and_change() -> None:
    async def go() -> None:
        h = with_check(FakeCanonCheck(Ok("в мире нет драконов")))
        await to_walk(h)
        await h.press(texts.BTN_DEPTH_ALL)
        out = await h.send(text="Дракон на горе")
        text = last_text(out).text
        assert "в мире нет драконов" in text and "Дракон на горе" in text
        assert "сильнее правил мира" in text
        out = await h.press(texts.BTN_CHANGE_WISH)
        assert "Вы написали: Дракон на горе" in last_text(out).text
        h.flow._canon_check.result = Ok(None)  # type: ignore[attr-defined]
        out = await h.send(text="Горы")
        assert "Регион 1" in last_text(out).text
        assert [w.text for w in run_sync_get(h).refine.wishes] == ["Горы"]
        h.flow._canon_check.result = Ok("нельзя")  # type: ignore[attr-defined]
        await h.press(texts.BTN_DEPTH_ALL)
        await h.send(text="Вулкан")
        await h.press(texts.BTN_KEEP_WISH)
        assert [w.text for w in run_sync_get(h).refine.wishes] == ["Горы", "Вулкан"]

    run(go())


def test_refine_canon_checker_error_keeps_wish() -> None:
    async def go() -> None:
        h = with_check(FakeCanonCheck(Err("checker down")))
        await to_walk(h)
        await h.press(texts.BTN_DEPTH_ALL)
        out = await h.send(text="Острова")
        assert texts.CANON_CHECK_FAILED in last_text(out).text and "checker down" not in last_text(out).text
        assert "Регион 1" in last_text(out).text
        assert [w.text for w in run_sync_get(h).refine.wishes] == ["Острова"]

    run(go())


def test_refine_stale_buttons_rejected() -> None:
    async def go() -> None:
        h = make()
        first = await to_walk(h)
        old_all = label_data(first, texts.BTN_DEPTH_ALL)
        await h.press(texts.BTN_DEPTH_NOTHING)
        wish = await h.send(button=old_all)
        assert texts.STALE_BUTTON in last_text(wish).text
        assert dict(run_sync_get(h).refine.answers) == {"world_map-1": RefinementDepth.NOTHING}
        old_no_wish = label_data(wish, texts.BTN_NO_WISH)
        quote = await h.press(texts.BTN_NO_WISH)
        out = await h.send(button=old_no_wish)
        assert texts.STALE_BUTTON in last_text(out).text
        edit = await h.send(button=buttons(quote)[texts.BTN_EDIT])
        for _ in range(len(PART_TYPES) + 1):
            edit = await h.keep()
        out = await h.send(button=old_all)
        assert texts.STALE_BUTTON in last_text(out).text and run_sync_get(h).refine.answers == ()

    run(go())


def test_refine_messages_fit_telegram_limit() -> None:
    async def go() -> None:
        h = with_check(FakeCanonCheck(Ok("к" * 5000)))
        await to_walk(h)
        await h.press(texts.BTN_DEPTH_ALL)
        huge = "ж" * 4096
        out = await h.send(text=huge)
        assert len(last_text(out).text) <= 4096
        out = await h.press(texts.BTN_CHANGE_WISH)
        assert len(last_text(out).text) <= 4096
        out = await h.press(texts.BTN_NO_WISH)
        assert all(len(b.data.encode()) <= 64 for b in last_text(out).buttons)

    run(go())


def test_refine_resumes_mid_walk() -> None:
    async def go() -> None:
        h = make()
        await to_walk(h)
        await h.press(texts.BTN_DEPTH_ALL)
        out = await h.send(text="/start")
        assert texts.wish_question("Карта мира", None) in last_text(out).text
        out = await h.send(text="/help")
        assert texts.UNKNOWN_COMMAND in last_text(out).text
        await h.press(texts.BTN_NO_WISH)
        out = await h.send(text="что-то")
        assert "Регион 1" in last_text(out).text and run_sync_get(h).refine.wishes == ()

    run(go())


def test_edit_at_quote_clears_refinement_and_walks_again() -> None:
    async def go() -> None:
        h = make()
        await to_walk(h)
        await h.press(texts.BTN_DEPTH_ALL)
        await h.send(text="Острова")
        quote = await h.press(texts.BTN_REST_AUTO)
        edit = await h.send(button=buttons(quote)[texts.BTN_EDIT])
        assert run_sync_get(h).refine.answers == ()
        for _ in range(len(PART_TYPES) + 1):
            edit = await h.keep()
        assert "Карта мира" in last_text(edit).text and run_sync_get(h).stage is Stage.REFINE
        out = await h.press(texts.BTN_REST_AUTO)
        await h.send(button=buttons(out)[texts.BTN_GO])
        assert h.generator.specs[0].wishes == () and h.generator.specs[0].node_inputs == ()

    run(go())


FIX_LABEL = texts.fix_label(1)


def with_findings(attempts: int = 3, findings: int = 1, text: str = "Город одновременно пуст и полон.") -> Adventure:
    base = quality_finding_adventure()
    target = base.reviews[0].findings[0].target
    found = tuple(
        Finding(f"f{i}", target, FindingAxis.CONSISTENCY, "contradiction", f"{text} #{i}") for i in range(findings)
    )
    return replace(base, reviews=(CriticReview(target.part, found),), master_attempts_left=attempts)


def resolved(adventure: Adventure) -> Adventure:
    return replace(adventure, reviews=(), master_attempts_left=adventure.master_attempts_left - 1)


async def to_review(h: Harness) -> tuple[Outgoing, ...]:
    quote = await to_quote(h)
    return await h.send(button=buttons(quote)[texts.BTN_GO])


def test_no_findings_goes_straight_to_delivery() -> None:
    async def go() -> None:
        h = make()
        out = await to_review(h)
        assert isinstance(out[-1], Document)
        assert h.renderer.rendered == [base_adventure()]
        assert h.generator.regenerated == []

    run(go())


def test_review_shows_findings_attempts_and_buttons() -> None:
    async def go() -> None:
        h = make(FakeGenerator(produced=with_findings(attempts=2)))
        out = await to_review(h)
        message = last_text(out)
        assert "Город одновременно пуст и полон. #0" in message.text
        assert "1. [противоречие] Lumen: Город" in message.text
        assert "замечания" in message.text and "противоречия" not in message.text
        assert "Осталось попыток на поправку: 2" in message.text
        assert [b.label for b in message.buttons] == [FIX_LABEL, texts.BTN_DELIVER_AS_IS]
        session = run_sync_get(h)
        assert session.stage is Stage.REVIEW and session.adventure == with_findings(attempts=2)
        assert message.buttons[0].data == f"fix:{session.review_id}:0"
        assert h.renderer.rendered == []

    run(go())


def test_correction_then_delivery_decrements_once() -> None:
    async def go() -> None:
        produced = with_findings(attempts=3, findings=2)
        fixed_one = replace(
            produced, reviews=(CriticReview(produced.reviews[0].part, produced.reviews[0].findings[1:]),),
            master_attempts_left=2,
        )
        h = make(FakeGenerator(produced=produced, corrections=[Ok(fixed_one), Ok(resolved(fixed_one))]))
        await to_review(h)
        out = await h.press(texts.fix_label(1))
        assert texts.CORRECTION_STARTED in [o.text for o in out if isinstance(o, Text)]
        [(given, targets, instructions)] = h.generator.regenerated
        assert given == produced and targets == (produced.reviews[0].part,)
        assert instructions == (produced.reviews[0].findings[0],)
        assert "Осталось попыток на поправку: 2" in last_text(out).text
        assert run_sync_get(h).adventure == fixed_one
        out = await h.press(FIX_LABEL)
        assert isinstance(out[-1], Document)
        assert h.renderer.rendered == [resolved(fixed_one)]

    run(go())


def test_correction_claim_is_persisted_before_work_and_duplicate_click_rejected() -> None:
    async def go() -> None:
        h = make(FakeGenerator(produced=with_findings(attempts=3), corrections=[Ok(resolved(with_findings(3)))]))
        review = await to_review(h)
        data = buttons(review)[FIX_LABEL]
        h.update += 1
        claim = await h.flow.handle(CHAT, Incoming(h.update, button=data))
        assert isinstance(claim[-1], StartCorrection)
        session = run_sync_get(h)
        assert session.stage is Stage.CORRECTING and session.attempts_after == 2
        assert session.adventure == with_findings(attempts=3)
        out = await h.send(button=data)
        assert [o.text for o in out if isinstance(o, Text)] == [texts.CORRECTING]
        assert not any(isinstance(o, StartCorrection) for o in out)
        assert await h.send(text="/cancel") == (Text(texts.CANCEL_NOT_NOW),)
        out = await h.flow.correct(CHAT)
        assert isinstance(out[-1], Document)
        assert len(h.generator.regenerated) == 1
        assert await h.flow.correct(CHAT) == ()

    run(go())


def test_exhausted_attempts_deliver_with_marks() -> None:
    async def go() -> None:
        still_broken = with_findings(attempts=0)
        h = make(FakeGenerator(produced=with_findings(attempts=1), corrections=[Ok(still_broken)]))
        await to_review(h)
        out = await h.press(FIX_LABEL)
        assert isinstance(out[-1], Document)
        [rendered] = h.renderer.rendered
        assert [m.finding_id for m in rendered.marks] == ["f0"]

    run(go())


def test_marked_findings_still_go_to_review_while_attempts_left() -> None:
    async def go() -> None:
        from dnd_creator.domain.fixtures import contradiction_adventure

        h = make(FakeGenerator(produced=replace(contradiction_adventure(), master_attempts_left=1)))
        out = await to_review(h)
        assert run_sync_get(h).stage is Stage.REVIEW and FIX_LABEL in buttons(out)

    run(go())


def test_generated_with_zero_attempts_is_marked_without_review() -> None:
    async def go() -> None:
        h = make(FakeGenerator(produced=with_findings(attempts=0)))
        out = await to_review(h)
        assert isinstance(out[-1], Document)
        assert [m.finding_id for m in h.renderer.rendered[0].marks] == ["f0"]

    run(go())


def test_deliver_as_is_marks_every_finding() -> None:
    async def go() -> None:
        h = make(FakeGenerator(produced=with_findings(attempts=3, findings=2)))
        await to_review(h)
        out = await h.press(texts.BTN_DELIVER_AS_IS)
        assert isinstance(out[-1], Document)
        assert [m.finding_id for m in h.renderer.rendered[0].marks] == ["f0", "f1"]
        assert h.generator.regenerated == []
        assert await h.flow.delivered(CHAT, out[-1].doc_id) == Ok(None)

    run(go())


def test_frozen_target_refusal_consumes_no_attempt() -> None:
    async def go() -> None:
        produced = with_findings(attempts=2)
        refusal = Err(GenerationError("frozen_target", PartId("town"), "frozen"))
        h = make(FakeGenerator(produced=produced, corrections=[refusal]))
        await to_review(h)
        out = await h.press(FIX_LABEL)
        assert texts.CORRECTION_FROZEN in last_text(out).text
        assert "Осталось попыток на поправку: 2" in last_text(out).text
        session = run_sync_get(h)
        assert session.stage is Stage.REVIEW and session.adventure == produced

    run(go())


def test_failure_after_work_started_consumes_one_attempt() -> None:
    async def go() -> None:
        produced = with_findings(attempts=2)
        h = make(FakeGenerator(produced=produced, corrections=[Err(GenerationError("model", None, "down"))]))
        await to_review(h)
        out = await h.press(FIX_LABEL)
        assert texts.CORRECTION_FAILED in last_text(out).text
        assert "Осталось попыток на поправку: 1" in last_text(out).text
        assert run_sync_get(h).adventure == replace(produced, master_attempts_left=1)

    run(go())


def test_stale_fix_button_from_previous_review_rejected() -> None:
    async def go() -> None:
        produced = with_findings(attempts=3, findings=2)
        h = make(FakeGenerator(produced=produced, corrections=[Err(GenerationError("model", None, "down"))]))
        first = await to_review(h)
        await h.press(FIX_LABEL)
        out = await h.send(button=buttons(first)[FIX_LABEL])
        assert texts.STALE_BUTTON in last_text(out).text
        out = await h.send(button=buttons(first)[texts.BTN_DELIVER_AS_IS])
        assert texts.STALE_BUTTON in last_text(out).text
        assert len(h.generator.regenerated) == 1 and h.renderer.rendered == []
        assert run_sync_get(h).stage is Stage.REVIEW

    run(go())


def test_restart_during_correction_returns_to_review_consuming_attempt() -> None:
    async def go() -> None:
        produced = with_findings(attempts=2)
        h = make(FakeGenerator(produced=produced))
        review = await to_review(h)
        h.update += 1
        await h.flow.handle(CHAT, Incoming(h.update, button=buttons(review)[FIX_LABEL]))
        restarted = make()
        restarted.store.data, restarted.store.stages = dict(h.store.data), dict(h.store.stages)
        restarted.update = h.update
        [(key, notice)] = await restarted.flow.recover()
        assert key == CHAT and texts.CORRECTION_RECOVERED in last_text(notice).text
        assert "Осталось попыток на поправку: 1" in last_text(notice).text
        assert restarted.generator.regenerated == []
        session = run_sync_get(restarted)
        assert session.stage is Stage.REVIEW and session.adventure == replace(produced, master_attempts_left=1)

    run(go())


def test_review_survives_restart_and_buttons_still_work() -> None:
    async def go() -> None:
        h = make(FakeGenerator(produced=with_findings(attempts=2)))
        review = await to_review(h)
        restarted = make(FakeGenerator(corrections=[Ok(resolved(with_findings(attempts=2)))]))
        restarted.store.data, restarted.store.stages = dict(h.store.data), dict(h.store.stages)
        restarted.update = h.update
        assert await restarted.flow.recover() == ()
        out = await restarted.send(button=buttons(review)[FIX_LABEL])
        assert isinstance(out[-1], Document)

    run(go())


def test_render_failure_offers_render_retry_only() -> None:
    async def go() -> None:
        h = make(FakeGenerator(produced=with_findings(attempts=3)), renderer=FakeRenderer(failures=1))
        await to_review(h)
        out = await h.press(texts.BTN_DELIVER_AS_IS)
        assert last_text(out).text == texts.RENDER_FAILED
        assert [b.label for b in last_text(out).buttons] == [texts.BTN_RETRY_RENDER]
        session = run_sync_get(h)
        assert session.stage is Stage.RENDER_FAILED and [m.finding_id for m in session.adventure.marks] == ["f0"]
        out = await h.send(text="ну что там")
        assert last_text(out).text == texts.RENDER_FAILED
        out = await h.press(texts.BTN_RETRY_RENDER)
        assert isinstance(out[-1], Document)
        assert h.renderer.rendered[0] == h.renderer.rendered[1]
        assert len(h.generator.specs) == 1 and h.generator.regenerated == []

    run(go())


def test_review_message_fits_telegram_limits() -> None:
    async def go() -> None:
        long_name = replace(base_adventure(), parts=tuple(
            replace(p, name="Н" * 5000) if p.id == quality_finding_adventure().reviews[0].part else p
            for p in base_adventure().parts
        ))
        produced = replace(with_findings(attempts=3, findings=40, text="Ж" * 5000), parts=long_name.parts)
        h = make(FakeGenerator(produced=produced, corrections=[Err(GenerationError("model", None, "down"))]))
        out = await to_review(h)
        message = last_text(out)
        assert len(message.text) <= 4096
        failed = await h.press(FIX_LABEL)
        assert texts.CORRECTION_FAILED in last_text(failed).text and len(last_text(failed).text) <= 4096
        assert all(len(b.data.encode()) <= 64 for b in message.buttons)
        fixes = [b for b in message.buttons if b.label.startswith("Исправить")]
        assert len(fixes) == 10 and fixes[-1].data.endswith(":9")
        assert texts.BTN_NEXT_PAGE in buttons(out) and "Страница 1 из 4" in message.text

    run(go())


def test_middle_review_page_offers_back_before_next() -> None:
    async def go() -> None:
        h = make(FakeGenerator(produced=with_findings(attempts=3, findings=25)))
        await to_review(h)
        middle = last_text(await h.press(texts.BTN_NEXT_PAGE))
        assert [b.label for b in middle.buttons][-3:] == [
            texts.BTN_PREV_PAGE, texts.BTN_NEXT_PAGE, texts.BTN_DELIVER_AS_IS,
        ]

    run(go())


def test_world_rules_question_and_canon_warning_say_a_kept_wish_wins() -> None:
    assert "не будет ему противоречить" not in texts.WORLD_RULES_QUESTION
    assert "сильнее" in texts.WORLD_RULES_QUESTION
    assert "сильнее правил мира" in texts.canon_warning("Регион 1", "Драконы", "без драконов")


def test_review_pages_reach_every_finding_with_absolute_numbers() -> None:
    async def go() -> None:
        produced = with_findings(attempts=3, findings=12)
        h = make(FakeGenerator(produced=produced, corrections=[Ok(resolved(produced))]))
        first = await to_review(h)
        assert texts.fix_label(10) in buttons(first) and texts.fix_label(11) not in buttons(first)
        assert texts.BTN_PREV_PAGE not in buttons(first)
        second = await h.press(texts.BTN_NEXT_PAGE)
        page = last_text(second)
        assert "11. [противоречие]" in page.text and "12. [противоречие]" in page.text and "\n1. [" not in page.text
        assert [b.label for b in page.buttons] == [
            texts.fix_label(11), texts.fix_label(12), texts.BTN_PREV_PAGE, texts.BTN_DELIVER_AS_IS,
        ]
        assert all(len(b.data.encode()) <= 64 for b in page.buttons)
        back = await h.press(texts.BTN_PREV_PAGE)
        assert texts.fix_label(1) in buttons(back)
        await h.send(button=buttons(second)[texts.fix_label(12)])
        [(_, _, instructions)] = h.generator.regenerated
        assert instructions == (produced.reviews[0].findings[11],)

    run(go())


def test_old_review_page_button_is_stale() -> None:
    async def go() -> None:
        produced = with_findings(attempts=3, findings=12)
        h = make(FakeGenerator(produced=produced, corrections=[Err(GenerationError("model", None, "down"))]))
        first = await to_review(h)
        await h.press(FIX_LABEL)
        out = await h.send(button=buttons(first)[texts.BTN_NEXT_PAGE])
        assert texts.STALE_BUTTON in last_text(out).text

    run(go())


def frozen_findings(attempts: int = 2) -> Adventure:
    produced = with_findings(attempts=attempts)
    frozen = (NodeInput(produced.reviews[0].part, NodeMode.FROZEN, None, None),)
    return replace(produced, spec=replace(produced.spec, node_inputs=frozen))


def test_findings_on_frozen_parts_are_listed_without_fix_button() -> None:
    async def go() -> None:
        h = make(FakeGenerator(produced=frozen_findings()))
        out = await to_review(h)
        message = last_text(out)
        assert "Город одновременно пуст и полон. #0" in message.text and texts.FROZEN_FINDING in message.text
        assert [b.label for b in message.buttons] == [texts.BTN_DELIVER_AS_IS]
        forged = await h.send(button=f"fix:{run_sync_get(h).review_id}:0")
        assert texts.STALE_BUTTON in last_text(forged).text
        assert h.generator.regenerated == [] and run_sync_get(h).stage is Stage.REVIEW

    run(go())


def test_frozen_conflict_names_the_frozen_place_and_consumes_the_attempt() -> None:
    async def go() -> None:
        produced = with_findings(attempts=2)
        tavern = next(p for p in produced.parts if p.id == PartId("loc-town-tavern"))
        refusal = Err(GenerationError("frozen_conflict", tavern.id, "weight 1 -> 3"))
        h = make(FakeGenerator(produced=produced, corrections=[refusal]))
        await to_review(h)
        out = await h.press(FIX_LABEL)
        text = last_text(out).text
        assert texts.correction_frozen_conflict(tavern.name) in text
        assert "Попытка потрачена" in text and "разморозить" in text
        assert "Осталось попыток на поправку: 1" in text
        session = run_sync_get(h)
        assert session.stage is Stage.REVIEW and session.adventure == replace(produced, master_attempts_left=1)

    run(go())


def test_every_pipeline_refusal_consumes_no_attempt() -> None:
    from dnd_creator.domain.generator import REFUSALS

    async def go(code: str) -> None:
        produced = with_findings(attempts=2)
        h = make(FakeGenerator(produced=produced, corrections=[Err(GenerationError(code, None, "refused"))]))
        await to_review(h)
        out = await h.press(FIX_LABEL)
        assert "Осталось попыток на поправку: 2" in last_text(out).text
        assert run_sync_get(h).adventure == produced

    for code in REFUSALS:
        run(go(code))


def test_frozen_review_page_with_refusal_prefix_fits_telegram_limit() -> None:
    async def go() -> None:
        long_name = replace(base_adventure(), parts=tuple(
            replace(p, name="Н" * 5000) if p.id == quality_finding_adventure().reviews[0].part else p
            for p in base_adventure().parts
        ))
        produced = replace(with_findings(attempts=3, findings=11, text="Ж" * 5000), parts=long_name.parts)
        frozen = (NodeInput(produced.reviews[0].part, NodeMode.FROZEN, None, None),)
        produced = replace(produced, spec=replace(produced.spec, node_inputs=frozen))
        refusal = Err(GenerationError("frozen_conflict", produced.reviews[0].part, "x"))
        h = make(FakeGenerator(produced=produced, corrections=[refusal]))
        out = await to_review(h)
        assert len(last_text(out).text) <= 4096 and texts.FROZEN_FINDINGS_NOTE in last_text(out).text
        session = run_sync_get(h)
        correcting = replace(session, stage=Stage.CORRECTING, correcting=0, attempts_after=2)
        failed = h.flow._correction_failed(correcting, produced, refusal.error)[1]  # type: ignore[attr-defined]
        assert texts.correction_frozen_conflict("Н" * 5000) in last_text(failed).text
        assert len(last_text(failed).text) <= 4096

    run(go())
