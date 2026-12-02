from dataclasses import dataclass
from typing import Protocol

from dnd_creator.domain.model import (
    AdventureId,
    AdventureSpec,
    Canon,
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

LEVEL_TYPES = (OrderType.WORLD_MAP, OrderType.REGION, OrderType.LOCATION, OrderType.SUB_LOCATION)
_LOCATION_TYPES = (OrderType.LOCATION, OrderType.SUB_LOCATION)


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
class Candidate:
    part: Part
    own_facts: tuple[TruthItem, ...]
    exceptions: tuple[TruthException, ...] = ()


@dataclass(frozen=True, slots=True)
class PartRequest:
    adventure_id: AdventureId
    language: str
    slot: PartSlot
    nearest_truth: tuple[tuple[LevelId, ResolvedTruth], ...]
    wishes: tuple[Wish, ...]
    instructions: tuple[Finding | Wish, ...]
    canon: tuple[Canon, ...] = ()
    existing: Candidate | None = None


@dataclass(frozen=True, slots=True)
class ModelError:
    code: str
    detail: str


@dataclass(frozen=True, slots=True)
class Checked:
    candidate: Candidate
    findings: tuple[Finding, ...]


DEFAULT_MAX_REPEATS = 2


@dataclass(frozen=True, slots=True)
class ExecutionPolicy:
    critic_enabled: bool
    max_repeats: int
    master_attempts: int


def policy_errors(policy: ExecutionPolicy) -> list[str]:
    return [
        f"{name} {value} is negative"
        for name, value in (("max_repeats", policy.max_repeats), ("master_attempts", policy.master_attempts))
        if value < 0
    ]


def image_set(spec: AdventureSpec, slots: tuple[PartSlot, ...]) -> frozenset[PartId]:
    locations = {s.part_id for s in slots if s.part_type in _LOCATION_TYPES} if spec.location_images else set()
    return frozenset(locations | set(spec.image_requests))


def unplanned_image_requests(spec: AdventureSpec, slots: tuple[PartSlot, ...]) -> list[PartId]:
    planned = {s.part_id for s in slots}
    return [pid for pid in spec.image_requests if pid not in planned]


class PartModel(Protocol):
    async def produce(self, request: PartRequest) -> Result[Candidate, ModelError]: ...


class ImageModel(Protocol):
    async def draw(self, part: Part) -> Result[str, ModelError]: ...


class CriticModel(Protocol):
    async def review(self, candidate: Candidate, request: PartRequest) -> Result[tuple[Finding, ...], ModelError]: ...


class CheckGate(Protocol):
    async def check(
        self, candidate: Candidate, request: PartRequest, model: PartModel
    ) -> Result[Checked, ModelError]: ...


class AcceptAll:
    async def check(
        self, candidate: Candidate, request: PartRequest, model: PartModel
    ) -> Result[Checked, ModelError]:
        return Ok(Checked(candidate=candidate, findings=()))
