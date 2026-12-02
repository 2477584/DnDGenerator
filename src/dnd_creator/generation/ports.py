from dataclasses import dataclass
from typing import Protocol

from dnd_creator.domain.model import (
    AdventureId,
    Finding,
    NodeMode,
    OrderType,
    Part,
    PartId,
    RefinementDepth,
    Wish,
)
from dnd_creator.domain.result import Ok, Result
from dnd_creator.domain.truth import LevelId, ResolvedTruth, TruthException, TruthItem


@dataclass(frozen=True, slots=True)
class PartSlot:
    part_type: OrderType
    part_id: PartId
    weight: int | None
    mode: NodeMode
    refinement: RefinementDepth | None
    region: PartId | None = None
    parent_location: PartId | None = None
    locations: tuple[PartId, ...] = ()
    location: PartId | None = None
    holder: PartId | None = None
    encountered_in: tuple[PartId, ...] = ()
    places: tuple[PartId, ...] = ()
    enemies: tuple[PartId, ...] = ()
    skirmishes: tuple[PartId, ...] = ()


@dataclass(frozen=True, slots=True)
class PartRequest:
    adventure_id: AdventureId
    language: str
    slot: PartSlot
    nearest_truth: tuple[tuple[LevelId, ResolvedTruth], ...]
    wishes: tuple[Wish, ...]
    instructions: tuple[Finding | Wish, ...]


@dataclass(frozen=True, slots=True)
class Candidate:
    part: Part
    own_facts: tuple[TruthItem, ...]
    exceptions: tuple[TruthException, ...] = ()


@dataclass(frozen=True, slots=True)
class ModelError:
    code: str
    detail: str


@dataclass(frozen=True, slots=True)
class Checked:
    candidate: Candidate
    findings: tuple[Finding, ...]


@dataclass(frozen=True, slots=True)
class ExecutionPolicy:
    critic_enabled: bool
    max_repeats: int
    master_attempts: int


class PartModel(Protocol):
    async def produce(self, request: PartRequest) -> Result[Candidate, ModelError]: ...


class ImageModel(Protocol):
    async def draw(self, part: Part) -> Result[str, ModelError]: ...


class CheckGate(Protocol):
    async def check(
        self, candidate: Candidate, request: PartRequest, model: PartModel
    ) -> Result[Checked, ModelError]: ...


class AcceptAll:
    async def check(
        self, candidate: Candidate, request: PartRequest, model: PartModel
    ) -> Result[Checked, ModelError]:
        return Ok(Checked(candidate=candidate, findings=()))
