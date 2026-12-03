from __future__ import annotations

from collections.abc import Collection, Mapping
from dataclasses import dataclass
from enum import StrEnum
from types import MappingProxyType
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
    DUPLICATE_EXCEPTION = "duplicate_exception"
    MAP_TOPOLOGY_INVALID = "map_topology_invalid"


@dataclass(frozen=True, slots=True)
class CascadeError:
    code: CascadeErrorCode
    level: LevelId
    detail: str


def committed_locations(adventure: Adventure) -> frozenset[str]:
    """Ids a world-map road exception may name in a committed adventure: its locations, sub-locations included."""
    from dnd_creator.domain.model import Location

    return frozenset(part.id for part in adventure.parts if isinstance(part, Location))


def effective_truth(adventure: Adventure, level: LevelId) -> Result[ResolvedTruth, CascadeError]:
    return TruthResolver(adventure, committed_locations(adventure)).effective_truth(level)


def quest_truth(adventure: Adventure, quest: PartId) -> Result[QuestTruth, CascadeError]:
    return TruthResolver(adventure, committed_locations(adventure)).quest_truth(quest)


@dataclass(frozen=True, slots=True, init=False)
class TruthResolver:
    _parts: Mapping[str, Part]
    _clusters: Mapping[LevelId, TruthCluster]
    _exceptions: Mapping[LevelId, tuple[TruthException, ...]]
    _map_facts: Result[tuple[TruthItem, ...], CascadeError]

    def __init__(self, adventure: Adventure, allowed: Collection[str]) -> None:
        grouped: dict[LevelId, list[TruthException]] = {}
        for exception in adventure.exceptions:
            grouped.setdefault(exception.level, []).append(exception)
        self._set(
            MappingProxyType({part.id: part for part in adventure.parts}),
            MappingProxyType({cluster.level: cluster for cluster in adventure.truth}),
            MappingProxyType({level: tuple(found) for level, found in grouped.items()}),
            _map_result(adventure, grouped, allowed),
        )

    def _set(
        self,
        parts: Mapping[str, Part],
        clusters: Mapping[LevelId, TruthCluster],
        exceptions: Mapping[LevelId, tuple[TruthException, ...]],
        map_facts: Result[tuple[TruthItem, ...], CascadeError],
    ) -> None:
        object.__setattr__(self, "_parts", parts)
        object.__setattr__(self, "_clusters", clusters)
        object.__setattr__(self, "_exceptions", exceptions)
        object.__setattr__(self, "_map_facts", map_facts)

    def with_cluster(self, cluster: TruthCluster) -> TruthResolver:
        updated = object.__new__(TruthResolver)
        updated._set(
            self._parts,
            MappingProxyType({**self._clusters, cluster.level: cluster}),
            self._exceptions,
            self._map_facts,
        )
        return updated

    def effective_truth(self, level: LevelId) -> Result[ResolvedTruth, CascadeError]:
        match self._chain(level):
            case Err() as failure:
                return failure
            case Ok(value=chain):
                pass
        resolved: dict[str, ResolvedItem] = {}
        for current in reversed(chain):
            excepted: dict[str, TruthException] = {}
            for exception in self._exceptions.get(current, ()):
                if exception.item_key in excepted:
                    return Err(
                        CascadeError(
                            CascadeErrorCode.DUPLICATE_EXCEPTION,
                            current,
                            f"two exceptions on {exception.item_key!r}",
                        )
                    )
                excepted[exception.item_key] = exception
            match self._own_items(current):
                case Err() as failure:
                    return failure
                case Ok(value=own):
                    pass
            for item in own:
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
                resolved[key] = ResolvedItem(key, exception.value, current, exception)
        return Ok(tuple(resolved.values()))

    def quest_truth(self, quest: PartId) -> Result[QuestTruth, CascadeError]:
        from dnd_creator.domain.model import Location, Quest

        part = self._parts.get(quest)
        if not isinstance(part, Quest):
            return Err(CascadeError(CascadeErrorCode.DANGLING_REF, LevelId(quest), f"no quest {quest!r}"))
        per_location: list[tuple[PartId, ResolvedTruth]] = []
        for location in part.locations:
            if not isinstance(self._parts.get(location), Location):
                return Err(CascadeError(CascadeErrorCode.DANGLING_REF, LevelId(location), f"no location {location!r}"))
            match self.effective_truth(LevelId(location)):
                case Ok(value=resolved):
                    per_location.append((location, resolved))
                case Err() as failure:
                    return failure
        return Ok(QuestTruth(per_location=tuple(per_location), own_facts=part.own_facts))

    def _chain(self, level: LevelId) -> Result[tuple[LevelId, ...], CascadeError]:
        chain: list[LevelId] = []
        seen: set[LevelId] = set()
        current: LevelId | None = level
        while current is not None:
            if current in seen:
                return Err(CascadeError(CascadeErrorCode.CYCLE, level, f"parent loop through {current!r}"))
            cluster = self._clusters.get(current)
            if cluster is None or current not in self._parts:
                return Err(CascadeError(CascadeErrorCode.DANGLING_REF, current, f"no truth cluster or part {current!r}"))
            seen.add(current)
            chain.append(current)
            current = cluster.parent
        return Ok(tuple(chain))

    def _own_items(self, level: LevelId) -> Result[tuple[TruthItem, ...], CascadeError]:
        from dnd_creator.domain.model import Location, WorldMap

        items = self._clusters[level].items
        part = self._parts.get(level)
        if isinstance(part, Location):
            return Ok((TruthItem("kind", part.kind.value), TruthItem("weight", str(part.weight)), *items))
        if isinstance(part, WorldMap):
            match self._map_facts:
                case Err() as failure:
                    return failure
                case Ok(value=facts):
                    return Ok((*items, *facts))
        return Ok(items)


def _map_result(
    adventure: Adventure, exceptions: Mapping[LevelId, list[TruthException]], allowed: Collection[str]
) -> Result[tuple[TruthItem, ...], CascadeError]:
    from dnd_creator.domain.model import WorldMap
    from dnd_creator.domain.skeleton import map_facts

    worlds = [LevelId(part.id) for part in adventure.parts if isinstance(part, WorldMap)]
    world = worlds[0] if len(worlds) == 1 else LevelId("")
    match map_facts(adventure.skeleton, exceptions.get(world, ()), allowed):
        case Err(error=errors):
            return Err(CascadeError(CascadeErrorCode.MAP_TOPOLOGY_INVALID, world, "; ".join(errors)))
        case Ok(value=facts):
            return Ok(facts)
