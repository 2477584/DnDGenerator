from dataclasses import dataclass
from typing import Protocol

from dnd_creator.domain.fixtures import base_adventure
from dnd_creator.domain.model import Adventure, AdventureSpec, Finding, PartId, Wish
from dnd_creator.domain.result import Ok, Result


@dataclass(frozen=True, slots=True)
class GenerationError:
    code: str
    part: PartId | None
    detail: str


REFUSALS = frozenset({
    "targets", "policy", "no_attempts_left", "unknown_target", "frozen_target", "no_world_map", "target_truth",
})
"""Codes of regenerate errors returned before any model work: the adventure is left as given, no attempt is used."""


class Generator(Protocol):
    async def generate(self, spec: AdventureSpec) -> Result[Adventure, GenerationError]: ...

    async def regenerate(
        self,
        adventure: Adventure,
        targets: tuple[PartId, ...],
        instructions: tuple[Finding | Wish, ...],
    ) -> Result[Adventure, GenerationError]: ...


class StubGenerator:
    async def generate(self, spec: AdventureSpec) -> Result[Adventure, GenerationError]:
        return Ok(base_adventure())

    async def regenerate(
        self,
        adventure: Adventure,
        targets: tuple[PartId, ...],
        instructions: tuple[Finding | Wish, ...],
    ) -> Result[Adventure, GenerationError]:
        return Ok(adventure)
