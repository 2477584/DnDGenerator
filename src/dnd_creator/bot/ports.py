import uuid
from contextlib import AbstractAsyncContextManager
from dataclasses import dataclass
from typing import TYPE_CHECKING, Protocol

from dnd_creator.bot.survey import SurveyState
from dnd_creator.domain.generator import Generator
from dnd_creator.domain.model import Adventure, AdventureSpec
from dnd_creator.domain.result import Ok, Result

if TYPE_CHECKING:
    from dnd_creator.bot.flow import Session

__all__ = [
    "DemoEstimator", "Estimator", "Generator", "PassthroughRefiner", "PassthroughReviewer",
    "PriceQuote", "Refiner", "Renderer", "Reviewer", "SessionStore",
]


@dataclass(frozen=True, slots=True)
class PriceQuote:
    quote_id: str
    amount_text: str
    demo: bool


class Estimator(Protocol):
    def estimate(self, spec: AdventureSpec) -> Result[PriceQuote, str]: ...


class Renderer(Protocol):
    def render(self, adventure: Adventure) -> Result[str, str]: ...


class Refiner(Protocol):
    async def refine(self, state: SurveyState) -> SurveyState: ...


class Reviewer(Protocol):
    async def review(self, adventure: Adventure) -> Adventure: ...


class SessionStore(Protocol):
    async def get(self, chat_key: str) -> Result["Session | None", str]: ...

    async def save(self, chat_key: str, session: "Session") -> Result[None, str]: ...

    async def delete(self, chat_key: str) -> Result[None, str]: ...

    async def keys(self) -> Result[tuple[str, ...], str]: ...

    def locked(self, chat_key: str) -> AbstractAsyncContextManager[None]: ...


class DemoEstimator:
    def estimate(self, spec: AdventureSpec) -> Result[PriceQuote, str]:
        return Ok(PriceQuote(quote_id=uuid.uuid4().hex, amount_text="0 ₽", demo=True))


class PassthroughRefiner:
    async def refine(self, state: SurveyState) -> SurveyState:
        return state


class PassthroughReviewer:
    async def review(self, adventure: Adventure) -> Adventure:
        return adventure
