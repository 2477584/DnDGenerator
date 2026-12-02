from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from typing import TYPE_CHECKING, NewType

from dnd_creator.domain.result import Err, Ok, Result

if TYPE_CHECKING:
    from dnd_creator.domain.model import Adventure, Part, PartId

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
    return _CascadeIndex(adventure).resolve(level)


def quest_truth(adventure: Adventure, quest: PartId) -> Result[QuestTruth, CascadeError]:
    from dnd_creator.domain.model import Quest

    index = _CascadeIndex(adventure)
    part = index.parts.get(quest)
    if not isinstance(part, Quest):
        return Err(CascadeError(CascadeErrorCode.DANGLING_REF, LevelId(quest), f"no quest {quest!r}"))
    per_location: list[tuple[PartId, ResolvedTruth]] = []
    for location in part.locations:
        if not isinstance(index.parts.get(location), index.location_type):
            return Err(CascadeError(CascadeErrorCode.DANGLING_REF, LevelId(location), f"no location {location!r}"))
        match index.resolve(LevelId(location)):
            case Ok(value=resolved):
                per_location.append((location, resolved))
            case Err() as failure:
                return failure
    return Ok(QuestTruth(per_location=tuple(per_location), own_facts=part.own_facts))


_LOCATION_FIELD_KEYS = frozenset({"kind", "weight"})


class _CascadeIndex:
    def __init__(self, adventure: Adventure) -> None:
        from dnd_creator.domain.model import Location

        self.location_type = Location
        self.parts: dict[str, Part] = {part.id: part for part in adventure.parts}
        self.clusters = {cluster.level: cluster for cluster in adventure.truth}
        self.exceptions: dict[LevelId, list[TruthException]] = {}
        for exception in adventure.exceptions:
            self.exceptions.setdefault(exception.level, []).append(exception)

    def resolve(self, level: LevelId) -> Result[ResolvedTruth, CascadeError]:
        match self._chain(level):
            case Err() as failure:
                return failure
            case Ok(value=chain):
                pass
        resolved: dict[str, ResolvedItem] = {}
        for current in reversed(chain):
            excepted = {exception.item_key: exception for exception in self.exceptions.get(current, ())}
            for item in self._own_items(current):
                inherited = resolved.get(item.key)
                if inherited is None:
                    resolved[item.key] = ResolvedItem(item.key, item.value, current, None)
                elif inherited.value != item.value and item.key not in excepted:
                    return Err(
                        CascadeError(
                            CascadeErrorCode.UNEXCEPTED_OVERRIDE,
                            current,
                            f"{item.key!r}={item.value!r} overrides {inherited.value!r} from {inherited.set_by!r}",
                        )
                    )
            for key, exception in excepted.items():
                if not self._authorizes(exception, key):
                    return Err(
                        CascadeError(
                            CascadeErrorCode.UNEXCEPTED_OVERRIDE,
                            current,
                            f"{key!r} is a location field; only a master_declared exception may change it",
                        )
                    )
                resolved[key] = ResolvedItem(key, exception.value, current, exception)
        return Ok(tuple(resolved.values()))

    def _chain(self, level: LevelId) -> Result[tuple[LevelId, ...], CascadeError]:
        chain: list[LevelId] = []
        seen: set[LevelId] = set()
        current: LevelId | None = level
        while current is not None:
            if current in seen:
                return Err(CascadeError(CascadeErrorCode.CYCLE, level, f"parent loop through {current!r}"))
            cluster = self.clusters.get(current)
            if cluster is None or current not in self.parts:
                return Err(CascadeError(CascadeErrorCode.DANGLING_REF, current, f"no truth cluster or part {current!r}"))
            seen.add(current)
            chain.append(current)
            current = cluster.parent
        return Ok(tuple(chain))

    @staticmethod
    def _authorizes(exception: TruthException | None, key: str) -> bool:
        if exception is None:
            return False
        return key not in _LOCATION_FIELD_KEYS or exception.source is ExceptionSource.MASTER_DECLARED

    def _own_items(self, level: LevelId) -> tuple[TruthItem, ...]:
        items = self.clusters[level].items
        part = self.parts.get(level)
        if isinstance(part, self.location_type):
            return (TruthItem("kind", part.kind.value), TruthItem("weight", str(part.weight)), *items)
        return items
