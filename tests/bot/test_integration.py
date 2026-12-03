from decimal import Decimal

from dnd_creator.bot import texts
from dnd_creator.bot.adapters import HtmlRenderer, PipelineEstimator
from dnd_creator.bot.flow import Document, Flow, Session, Stage, Text
from dnd_creator.bot.ports import MarkerWishCanonCheck
from dnd_creator.domain.result import Ok
from dnd_creator.generation import (
    ExecutionPolicy,
    PipelineGenerator,
    PriceTable,
    StubCritic,
    StubImageModel,
    StubPartModel,
    gate_for,
)
from dnd_creator.render.html import anchor

from .test_flow import Harness, MemoryStore, buttons, last_text, run, run_sync_get, to_walk

MARKER = "!противоречие"
FREE = PriceTable(Decimal(0), Decimal(0), Decimal(0), Decimal(1), Decimal(0))


def real_harness() -> Harness:
    policy = ExecutionPolicy(critic_enabled=True, max_repeats=0, master_attempts=1)
    generator = PipelineGenerator(StubPartModel(), StubImageModel(), gate_for(policy, StubCritic(MARKER)), policy)
    store = MemoryStore()
    renderer = HtmlRenderer()
    flow = Flow(generator, PipelineEstimator(FREE, policy, demo=True), renderer, MarkerWishCanonCheck(), store)
    return Harness(flow, store, generator, renderer)  # type: ignore[arg-type]


def test_survey_to_delivery_through_the_real_pipeline() -> None:
    async def go() -> None:
        h = real_harness()
        await to_walk(h)
        await h.press(texts.BTN_DEPTH_ALL)
        await h.press(texts.BTN_NO_WISH)
        await h.press(texts.BTN_DEPTH_ALL)
        await h.send(text=f"Горы {MARKER}")
        await h.press(texts.BTN_DEPTH_MAIN)
        await h.send(text=f"Город {MARKER}")
        await h.press(texts.BTN_DEPTH_ALL)
        await h.press(texts.BTN_NO_WISH)
        await h.press(texts.BTN_DEPTH_NOTHING)
        quote = await h.press(texts.BTN_NO_WISH)
        assert texts.quote("0", True) in last_text(quote).text

        review = await h.send(button=buttons(quote)[texts.BTN_GO])
        session = run_sync_get(h)
        assert session.stage is Stage.REVIEW and session.adventure is not None
        assert Session.parse(session.to_json()) == Ok(session)
        flagged = sorted(f.target.part for r in session.adventure.reviews for f in r.findings)
        assert flagged == ["location-1", "region-1"]
        assert texts.fix_label(1) in buttons(review)

        fixed = session.adventure.reviews[0].findings[0].target.part
        out = await h.press(texts.fix_label(1))
        [remaining] = [p for p in flagged if p != fixed]
        assert texts.CORRECTION_STARTED in [o.text for o in out if isinstance(o, Text)]
        document = out[-1]
        assert isinstance(document, Document)
        html = document.html
        toc = html[html.index('<nav class="toc">'):html.index("</nav>")]
        region = toc.index(f'<summary><a href="#{anchor("region-1")}">')
        assert region < toc.index(f'href="#{anchor("location-1")}"') < toc.index("</details>", region)
        assert 'class="mark consistency' in html and f"{remaining} contains {MARKER}" in html
        assert f"{fixed} contains {MARKER}" not in html

    run(go())


def test_world_map_wish_reaches_the_world_map_in_the_delivered_document() -> None:
    wish = "В центре мира — Ледяной Тракт, единственная дорога через перевал."

    async def go() -> None:
        h = real_harness()
        await to_walk(h)
        await h.press(texts.BTN_DEPTH_ALL)
        await h.send(text=wish)
        await h.press(texts.BTN_DEPTH_NOTHING)
        quote = await h.press(texts.BTN_NO_WISH)
        out = await h.send(button=buttons(quote)[texts.BTN_GO])
        document = out[-1]
        assert isinstance(document, Document)
        [world_map] = [a for a in document.html.split("<article ") if a.startswith(f'id="{anchor("world_map-1")}"')]
        assert wish in world_map
        assert document.html.count(wish) == 1

    run(go())


def test_marked_world_map_and_region_are_both_flagged_and_the_uncorrected_one_keeps_its_mark() -> None:
    async def go() -> None:
        h = real_harness()
        await to_walk(h)
        await h.press(texts.BTN_DEPTH_ALL)
        await h.send(text=f"Тракт {MARKER}")
        await h.press(texts.BTN_DEPTH_ALL)
        await h.send(text=f"Горы {MARKER}")
        await h.press(texts.BTN_DEPTH_MAIN)
        await h.press(texts.BTN_NO_WISH)
        await h.press(texts.BTN_DEPTH_ALL)
        await h.press(texts.BTN_NO_WISH)
        await h.press(texts.BTN_DEPTH_NOTHING)
        quote = await h.press(texts.BTN_NO_WISH)
        await h.send(button=buttons(quote)[texts.BTN_GO])
        session = run_sync_get(h)
        assert session.stage is Stage.REVIEW and session.adventure is not None
        findings = [f for r in session.adventure.reviews for f in r.findings]
        assert sorted(f.target.part for f in findings) == ["region-1", "world_map-1"]

        number = 1 + [f.target.part for f in findings].index("region-1")
        out = await h.press(texts.fix_label(number))
        document = out[-1]
        assert isinstance(document, Document)
        articles = document.html.split("<article ")
        [world_map] = [a for a in articles if a.startswith(f'id="{anchor("world_map-1")}"')]
        assert 'class="mark consistency' in world_map and f"world_map-1 contains {MARKER}" in world_map
        assert "region-1 contains" not in document.html

    run(go())
