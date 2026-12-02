from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from typing import TYPE_CHECKING, NewType

from dnd_creator.domain.result import Result

if TYPE_CHECKING:
    from dnd_creator.domain.model import Adventure, PartId

LevelId = NewType("LevelId", str)


@dataclass(frozen=True, slots=True)
class TruthItem:
    key: str
    value: str


@dataclass(frozen=True, slots=True)
class TruthCluster:
    level: LevelId
    parent: LevelId | None
    items: tuple[TruthItem, ...]


class ExceptionSource(StrEnum):
    MASTER_DECLARED = "master_declared"
    WISH = "wish"


@dataclass(frozen=True, slots=True)
class TruthException:
    level: LevelId
    item_key: str
    value: str
    source: ExceptionSource
    canon_conflict: bool


@dataclass(frozen=True, slots=True)
class ResolvedItem:
    key: str
    value: str
    set_by: LevelId
    via_exception: TruthException | None


type ResolvedTruth = tuple[ResolvedItem, ...]


@dataclass(frozen=True, slots=True)
class QuestTruth:
    per_location: tuple[tuple[PartId, ResolvedTruth], ...]
    own_facts: tuple[TruthItem, ...]


class CascadeErrorCode(StrEnum):
    DANGLING_REF = "dangling_ref"
    CYCLE = "cycle"
    UNEXCEPTED_OVERRIDE = "unexcepted_override"


@dataclass(frozen=True, slots=True)
class CascadeError:
    code: CascadeErrorCode
    level: LevelId
    detail: str


def effective_truth(adventure: Adventure, level: LevelId) -> Result[ResolvedTruth, CascadeError]:
    raise NotImplementedError("effective_truth is implemented in WP cascade")


def quest_truth(adventure: Adventure, quest: PartId) -> Result[QuestTruth, CascadeError]:
    raise NotImplementedError("quest_truth is implemented in WP cascade")
