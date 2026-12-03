import uuid
from dataclasses import dataclass

from dnd_creator.bot.ports import PriceQuote
from dnd_creator.domain.model import Adventure, AdventureSpec
from dnd_creator.domain.result import Err, Ok, Result
from dnd_creator.generation import ExecutionPolicy, PriceTable, estimate
from dnd_creator.render.html import render_html


@dataclass(frozen=True, slots=True)
class PipelineEstimator:
    prices: PriceTable
    policy: ExecutionPolicy
    demo: bool

    def estimate(self, spec: AdventureSpec) -> Result[PriceQuote, str]:
        match estimate(spec, self.prices, self.policy):
            case Err(errors):
                return Err("; ".join(errors))
            case Ok(found):
                return Ok(PriceQuote(uuid.uuid4().hex, f"{found.price.normalize():f}", demo=self.demo))


class HtmlRenderer:
    def render(self, adventure: Adventure) -> Result[str, str]:
        match render_html(adventure):
            case Err(error):
                return Err(f"{error.code}: {error.message}")
            case Ok(html):
                return Ok(html)
