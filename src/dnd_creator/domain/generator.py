from typing import Protocol

from dnd_creator.domain.fixtures import base_adventure
from dnd_creator.domain.model import Adventure, AdventureSpec, Finding, PartId, Wish


class Generator(Protocol):
    async def generate(self, spec: AdventureSpec) -> Adventure: ...

    async def regenerate(
        self,
        adventure: Adventure,
        targets: tuple[PartId, ...],
        instructions: tuple[Finding | Wish, ...],
    ) -> Adventure: ...


class StubGenerator:
    async def generate(self, spec: AdventureSpec) -> Adventure:
        return base_adventure()

    async def regenerate(
        self,
        adventure: Adventure,
        targets: tuple[PartId, ...],
        instructions: tuple[Finding | Wish, ...],
    ) -> Adventure:
        return adventure
