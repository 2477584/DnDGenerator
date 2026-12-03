import asyncio
from dataclasses import replace
from decimal import Decimal

import pytest

from dnd_creator.bot import texts
from dnd_creator.bot.adapters import HtmlRenderer, PipelineEstimator
from dnd_creator.bot.config import DEFAULT_POLICY, DEFAULT_PRICES
from dnd_creator.domain.fixtures import base_adventure

from tests.generation.test_pipeline import generation_spec as base_spec
from dnd_creator.domain.result import Err, Ok, Result
from dnd_creator.generation import (
    Candidate,
    ExecutionPolicy,
    ModelError,
    PartRequest,
    PipelineGenerator,
    PriceTable,
    StubCritic,
    StubImageModel,
    estimate,
    gate_for,
)


def test_default_configuration_quotes_a_free_demo() -> None:
    match PipelineEstimator(DEFAULT_PRICES, DEFAULT_POLICY, demo=True).estimate(base_spec()):
        case Ok(quote):
            assert (quote.amount_text, quote.demo) == ("0", True)
            assert texts.DEMO_LABEL in texts.quote(quote.amount_text, quote.demo)
        case other:
            raise AssertionError(other)


def test_estimator_uses_configured_prices_and_policy() -> None:
    prices = PriceTable(Decimal("0.3"), Decimal("1"), Decimal("0.1"), Decimal("5"), Decimal("0.2"))
    policy = ExecutionPolicy(critic_enabled=True, max_repeats=1, master_attempts=2)
    match estimate(base_spec(), prices, policy):
        case Ok(expected):
            pass
        case other:
            raise AssertionError(other)
    match PipelineEstimator(prices, policy, demo=False).estimate(base_spec()):
        case Ok(quote):
            assert Decimal(quote.amount_text) == expected.price and not quote.demo
        case other:
            raise AssertionError(other)
    first = PipelineEstimator(prices, policy, demo=False).estimate(base_spec())
    second = PipelineEstimator(prices, policy, demo=False).estimate(base_spec())
    assert isinstance(first, Ok) and isinstance(second, Ok) and first.value.quote_id != second.value.quote_id


def test_estimator_errors_are_text() -> None:
    broken = replace(DEFAULT_POLICY, max_repeats=-1)
    match PipelineEstimator(DEFAULT_PRICES, broken, demo=True).estimate(base_spec()):
        case Err(error):
            assert "max_repeats" in error
        case other:
            raise AssertionError(other)


def test_html_renderer_renders_and_reports_errors_as_text() -> None:
    match HtmlRenderer().render(base_adventure()):
        case Ok(html):
            assert html.startswith("<!DOCTYPE html>") and '<nav class="toc">' in html
        case other:
            raise AssertionError(other)
    unsupported = replace(base_adventure(), spec=replace(base_adventure().spec, language="xx"))
    match HtmlRenderer().render(unsupported):
        case Err(error):
            assert "unsupported_language" in error
        case other:
            raise AssertionError(other)


class HangingPartModel:
    def __init__(self) -> None:
        self.started = asyncio.Event()

    async def produce(self, request: PartRequest) -> Result[Candidate, ModelError]:
        self.started.set()
        await asyncio.Event().wait()
        raise AssertionError("unreachable")


def test_cancelling_a_generation_task_propagates() -> None:
    async def go() -> None:
        model = HangingPartModel()
        policy = DEFAULT_POLICY
        generator = PipelineGenerator(model, StubImageModel(), gate_for(policy, StubCritic("!x")), policy)
        task = asyncio.create_task(generator.generate(base_spec()))
        await model.started.wait()
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

    asyncio.run(go())
