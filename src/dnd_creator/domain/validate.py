from __future__ import annotations

from collections import Counter
from collections.abc import Callable, Iterator, Mapping
from dataclasses import dataclass
from enum import StrEnum

from dnd_creator.domain.model import (
    Adventure,
    Audience,
    BestiaryEntry,
    Character,
    CharacterScope,
    Combat,
    Description,
    Event,
    Item,
    Location,
    OrderType,
    Part,
    PartId,
    Quest,
    Region,
    Register,
    WorldMap,
)
from dnd_creator.domain.result import Err, Ok
from dnd_creator.domain.skeleton import MAP_PREFIX, canonical, effective_topology, skeleton_errors
from dnd_creator.domain.truth import (
    CascadeErrorCode,
    ExceptionSource,
    LevelId,
    TruthException,
    TruthResolver,
    committed_locations,
)

WEIGHT_RANGE = range(1, 6)
MIN_PATHS_AT_HEAVY_WEIGHT = 2
HEAVY_QUEST_WEIGHT = 3

type PartType = type[WorldMap] | type[Region] | type[Location] | type[Quest] | type[Character] | type[
    Combat
] | type[BestiaryEntry] | type[Item] | type[Event]

_ANY_PART: tuple[PartType, ...] = (WorldMap, Region, Location, Quest, Character, Combat, BestiaryEntry, Item, Event)
_TWO_SIDED = (Location, Character, Region)


class ViolationCode(StrEnum):
    DUPLICATE_ID = "duplicate_id"
    DANGLING_REF = "dangling_ref"
    WRONG_REF_TYPE = "wrong_ref_type"
    CLUSTER_PARENT_MISMATCH = "cluster_parent_mismatch"
    LOCATION_FIELD_DRIFT = "location_field_drift"
    PARENT_CYCLE = "parent_cycle"
    ORDER_COUNT_MISMATCH = "order_count_mismatch"
    NEGATIVE_COUNT = "negative_count"
    MISSING_SIDE = "missing_side"
    MISSING_MASTER_TRUTH = "missing_master_truth"
    MISSING_FIELD = "missing_field"
    WEIGHT_OUT_OF_RANGE = "weight_out_of_range"
    TOO_FEW_PATHS = "too_few_paths"
    MAIN_LINE_FLAG = "main_line_flag"
    IMAGE_SLOTS_MISMATCH = "image_slots_mismatch"
    CYCLE = "cycle"
    UNEXCEPTED_OVERRIDE = "unexcepted_override"
    DUPLICATE_EXCEPTION = "duplicate_exception"
    QUEST_CONTRADICTS_LOCATION = "quest_contradicts_location"
    LOCATION_IN_MANY_REGIONS = "location_in_many_regions"
    CANON_CONFLICT_SOURCE = "canon_conflict_source"
    BESTIARY_BACKLINK_MISMATCH = "bestiary_backlink_mismatch"
    SKELETON_INVALID = "skeleton_invalid"
    MAP_EXCEPTION_INVALID = "map_exception_invalid"
    MAP_KEY_IN_OWN_FACTS = "map_key_in_own_facts"
    ROADS_MISMATCH = "roads_mismatch"
    MAP_TOPOLOGY_INVALID = "map_topology_invalid"


@dataclass(frozen=True, slots=True)
class Violation:
    code: ViolationCode
    part: PartId | None
    message: str


def validate(adventure: Adventure) -> tuple[Violation, ...]:
    return tuple(_Validator(adventure).run())


def top_location_parents(parts: tuple[Part, ...]) -> Callable[[PartId], PartId | None]:
    """A top-level location hangs under the first region listing it, else under the single world map."""
    first_region: dict[PartId, PartId] = {}
    for part in parts:
        if isinstance(part, Region):
            for location in part.locations:
                first_region.setdefault(location, part.id)
    worlds = [part.id for part in parts if isinstance(part, WorldMap)]
    world = worlds[0] if len(worlds) == 1 else None
    return lambda location: first_region.get(location, world)


class _Validator:
    def __init__(self, adventure: Adventure) -> None:
        self.adventure = adventure
        self.parts: dict[str, Part] = {part.id: part for part in adventure.parts}
        self.clusters = {cluster.level: cluster for cluster in adventure.truth}
        self.regions_of: dict[str, list[PartId]] = {}
        for part in adventure.parts:
            if isinstance(part, Region):
                for location in part.locations:
                    self.regions_of.setdefault(location, []).append(part.id)
        worlds = [part.id for part in adventure.parts if isinstance(part, WorldMap)]
        self.world: PartId | None = worlds[0] if len(worlds) == 1 else None
        self.top_location_parent = top_location_parents(adventure.parts)
        self.reported: set[PartId | None] = set()

    def run(self) -> Iterator[Violation]:
        for violation in self._checks():
            self.reported.add(violation.part)
            yield violation

    def _checks(self) -> Iterator[Violation]:
        yield from self._uniqueness()
        yield from self._references()
        yield from self._location_cycles()
        yield from self._clusters()
        yield from self._location_fields()
        yield from self._order()
        yield from self._counts()
        yield from self._descriptions()
        yield from self._mandatory_fields()
        yield from self._weights_and_quests()
        yield from self._images()
        yield from self._regions()
        yield from self._exception_sources()
        yield from self._bestiary_backlinks()
        yield from self._map()
        yield from self._cascade()

    def _uniqueness(self) -> Iterator[Violation]:
        findings = (finding.id for review in self.adventure.reviews for finding in review.findings)
        for label, ids in (
            ("part", (part.id for part in self.adventure.parts)),
            ("finding", findings),
            ("mark finding", (mark.finding_id for mark in self.adventure.marks)),
            ("truth cluster", (cluster.level for cluster in self.adventure.truth)),
        ):
            for value, seen in Counter(ids).items():
                if seen > 1:
                    yield Violation(ViolationCode.DUPLICATE_ID, None, f"{label} id {value!r} used {seen} times")

    def _ref(self, owner: PartId | None, what: str, target: str, allowed: tuple[PartType, ...]) -> Iterator[Violation]:
        part = self.parts.get(target)
        if part is None:
            yield Violation(ViolationCode.DANGLING_REF, owner, f"{what} -> {target!r} does not exist")
        elif not isinstance(part, allowed):
            names = "/".join(kind.__name__ for kind in allowed)
            yield Violation(
                ViolationCode.WRONG_REF_TYPE, owner, f"{what} -> {target!r} is {type(part).__name__}, expected {names}"
            )

    def _part_refs(self, part: Part) -> Iterator[tuple[str, str, tuple[PartType, ...]]]:
        match part:
            case WorldMap():
                yield from (("place", place, (Region, Location)) for place in part.places)
                for road in part.roads:
                    yield "road start", road.start, (Location,)
                    yield "road end", road.end, (Location,)
            case Region():
                yield from (("region location", location, (Location,)) for location in part.locations)
            case Location():
                if part.parent_location is not None:
                    yield "parent location", part.parent_location, (Location,)
                yield from (("character", ref, (Character,)) for ref in part.characters)
                yield from (("quest", ref, (Quest,)) for ref in part.quests)
                yield from (("combat", ref, (Combat,)) for ref in part.combats)
                yield from (("event", ref, (Event,)) for ref in part.events)
                yield from (("item", ref, (Item,)) for ref in part.items)
                yield from (("skirmish", ref, (BestiaryEntry,)) for ref in part.skirmishes)
            case Quest():
                yield from (("quest location", ref, (Location,)) for ref in part.locations)
                yield from (("quest character", ref, (Character,)) for ref in part.characters)
            case Character():
                if part.location is not None:
                    yield "character location", part.location, (Location,)
                yield from (("quest role", role.quest, (Quest,)) for role in part.quest_roles)
            case Combat():
                yield "combat location", part.location, (Location,)
                yield from (("enemy", ref, (BestiaryEntry,)) for ref in part.enemies)
                if part.quest is not None:
                    yield "combat quest", part.quest, (Quest,)
            case BestiaryEntry():
                yield from (("encountered in", ref, (Location, Combat)) for ref in part.encountered_in)
            case Item():
                if part.holder is not None:
                    yield "holder", part.holder, (Location, Character)
                if part.quest is not None:
                    yield "item quest", part.quest, (Quest,)
            case Event():
                yield "event location", part.location, (Location,)
                yield from (("affects", ref, (Character, Quest)) for ref in part.affects)

    def _references(self) -> Iterator[Violation]:
        adventure = self.adventure
        for part in adventure.parts:
            for what, target, allowed in self._part_refs(part):
                yield from self._ref(part.id, what, target, allowed)
        for cluster in adventure.truth:
            yield from self._ref(None, "truth cluster level", cluster.level, (WorldMap, Region, Location))
            if cluster.parent is not None and cluster.parent not in self.clusters:
                yield Violation(
                    ViolationCode.DANGLING_REF, PartId(cluster.level), f"cluster parent {cluster.parent!r} has no cluster"
                )
        for exception in adventure.exceptions:
            if exception.level not in self.clusters:
                yield Violation(ViolationCode.DANGLING_REF, None, f"exception level {exception.level!r} has no cluster")
        finding_ids = set()
        for review in adventure.reviews:
            yield from self._ref(None, "review part", review.part, _ANY_PART)
            for finding in review.findings:
                finding_ids.add(finding.id)
                yield from self._ref(None, f"finding {finding.id!r} target", finding.target.part, _ANY_PART)
        for mark in adventure.marks:
            if mark.finding_id not in finding_ids:
                yield Violation(ViolationCode.DANGLING_REF, None, f"mark -> finding {mark.finding_id!r} does not exist")
        for slot in adventure.images:
            yield from self._ref(None, "image slot", slot.part, _ANY_PART)
        for wish in adventure.spec.wishes:
            if wish.target is not None:
                yield from self._ref(None, f"wish {wish.id!r} target", wish.target, _ANY_PART)
        for canon in adventure.spec.canon:
            if canon.target is not None:
                yield from self._ref(None, f"canon {canon.id!r} target", canon.target, _ANY_PART)
        for node_input in adventure.spec.node_inputs:
            yield from self._ref(None, "node input", node_input.node, _ANY_PART)
            if node_input.weight is not None and node_input.weight not in WEIGHT_RANGE:
                yield Violation(
                    ViolationCode.WEIGHT_OUT_OF_RANGE, node_input.node, f"node input weight {node_input.weight} outside 1-5"
                )
        for request in adventure.spec.image_requests:
            yield from self._ref(None, "image request", request, _ANY_PART)

    def _location_cycles(self) -> Iterator[Violation]:
        parents = {
            part.id: part.parent_location
            for part in self.adventure.parts
            if isinstance(part, Location) and part.parent_location is not None
        }
        yield from _cycles(parents, "parent location loop")

    def _structural_parent(self, part: Part) -> PartId | None:
        match part:
            case Location(parent_location=parent) if parent is not None:
                return parent
            case Location():
                return self.top_location_parent(part.id)
            case Region():
                return self.world
            case _:
                return None

    def _clusters(self) -> Iterator[Violation]:
        parents = {cluster.level: cluster.parent for cluster in self.adventure.truth if cluster.parent is not None}
        yield from _cycles(parents, "truth cluster loop")
        for cluster in self.adventure.truth:
            part = self.parts.get(cluster.level)
            if part is not None:
                expected = self._structural_parent(part)
                if cluster.parent != expected:
                    yield Violation(
                        ViolationCode.CLUSTER_PARENT_MISMATCH,
                        part.id,
                        f"cluster parent {cluster.parent!r}, structural parent {expected!r}",
                    )

    def _location_fields(self) -> Iterator[Violation]:
        for exception in self.adventure.exceptions:
            part = self.parts.get(exception.level)
            if not isinstance(part, Location):
                continue
            own = {"kind": part.kind.value, "weight": str(part.weight)}.get(exception.item_key)
            if own is not None and exception.value != own:
                yield Violation(
                    ViolationCode.LOCATION_FIELD_DRIFT,
                    part.id,
                    f"exception sets {exception.item_key} {exception.value!r}, the location's own is {own!r}",
                )

    def _order(self) -> Iterator[Violation]:
        actual = Counter(_order_type(part) for part in self.adventure.parts)
        for order in self.adventure.spec.order:
            if order.count is not None and actual[order.part_type] != order.count:
                yield Violation(
                    ViolationCode.ORDER_COUNT_MISMATCH,
                    None,
                    f"ordered {order.count} {order.part_type.value}, got {actual[order.part_type]}",
                )

    def _counts(self) -> Iterator[Violation]:
        for order in self.adventure.spec.order:
            if order.count is not None and order.count < 0:
                yield Violation(ViolationCode.NEGATIVE_COUNT, None, f"{order.part_type.value} count {order.count}")
        if self.adventure.master_attempts_left < 0:
            yield Violation(
                ViolationCode.NEGATIVE_COUNT, None, f"master_attempts_left {self.adventure.master_attempts_left}"
            )

    def _descriptions(self) -> Iterator[Violation]:
        for part in self.adventure.parts:
            description = getattr(part, "description", None)
            if not isinstance(description, Description):
                continue
            if not _filled(description, Register.FUNCTIONAL, Audience.MASTER):
                yield Violation(ViolationCode.MISSING_MASTER_TRUTH, part.id, "no functional master piece")
            if isinstance(part, _TWO_SIDED):
                for audience in Audience:
                    if not any(_filled(description, register, audience) for register in Register):
                        yield Violation(ViolationCode.MISSING_SIDE, part.id, f"no {audience.value} piece")

    def _mandatory_fields(self) -> Iterator[Violation]:
        for part in self.adventure.parts:
            for name in _blank_fields(part):
                yield Violation(ViolationCode.MISSING_FIELD, part.id, f"mandatory field {name!r} is empty")

    def _weights_and_quests(self) -> Iterator[Violation]:
        for part in self.adventure.parts:
            if isinstance(part, Location | Quest) and part.weight not in WEIGHT_RANGE:
                yield Violation(ViolationCode.WEIGHT_OUT_OF_RANGE, part.id, f"weight {part.weight} outside 1-5")
            if not isinstance(part, Quest):
                continue
            if part.weight >= HEAVY_QUEST_WEIGHT and len(part.paths_and_endings) < MIN_PATHS_AT_HEAVY_WEIGHT:
                yield Violation(
                    ViolationCode.TOO_FEW_PATHS,
                    part.id,
                    f"weight {part.weight} needs at least {MIN_PATHS_AT_HEAVY_WEIGHT} paths/endings",
                )
            if part.through != (part.main_line is not None):
                yield Violation(
                    ViolationCode.MAIN_LINE_FLAG, part.id, "main-line flag is set exactly on through quests"
                )

    def _images(self) -> Iterator[Violation]:
        slots = Counter(slot.part for slot in self.adventure.images)
        for part, seen in slots.items():
            if seen > 1:
                yield Violation(ViolationCode.IMAGE_SLOTS_MISMATCH, part, f"{seen} image slots")
        expected = (
            {part.id for part in self.adventure.parts if isinstance(part, Location)}
            if self.adventure.spec.location_images
            else set()
        )
        expected.update(self.adventure.spec.image_requests)
        for part in sorted(expected - slots.keys()):
            yield Violation(ViolationCode.IMAGE_SLOTS_MISMATCH, part, "image slot missing")
        for part in sorted(slots.keys() - expected):
            yield Violation(ViolationCode.IMAGE_SLOTS_MISMATCH, part, "image slot neither an imaged location nor requested")

    def _regions(self) -> Iterator[Violation]:
        for location, regions in self.regions_of.items():
            if len(regions) > 1:
                yield Violation(
                    ViolationCode.LOCATION_IN_MANY_REGIONS, PartId(location), f"listed in regions {', '.join(regions)}"
                )

    def _exception_sources(self) -> Iterator[Violation]:
        for exception in self.adventure.exceptions:
            if exception.canon_conflict and exception.source is ExceptionSource.MASTER_DECLARED:
                yield Violation(
                    ViolationCode.CANON_CONFLICT_SOURCE,
                    PartId(exception.level),
                    f"exception on {exception.item_key!r} is master_declared yet marked as a canon conflict",
                )

    def _bestiary_backlinks(self) -> Iterator[Violation]:
        named_by: dict[str, set[str]] = {}
        for part in self.adventure.parts:
            match part:
                case Location():
                    refs = part.skirmishes
                case Combat():
                    refs = part.enemies
                case _:
                    continue
            for entry in refs:
                named_by.setdefault(entry, set()).add(part.id)
        for part in self.adventure.parts:
            if not isinstance(part, BestiaryEntry):
                continue
            listed = {ref for ref in part.encountered_in if isinstance(self.parts.get(ref), Location | Combat)}
            naming = named_by.get(part.id, set())
            for ref in sorted(listed - naming):
                yield Violation(
                    ViolationCode.BESTIARY_BACKLINK_MISMATCH, part.id, f"lists {ref!r}, which does not name it"
                )
            for ref in sorted(naming - listed):
                yield Violation(
                    ViolationCode.BESTIARY_BACKLINK_MISMATCH, part.id, f"{ref!r} names it, but it does not list {ref!r}"
                )

    def _map(self) -> Iterator[Violation]:
        adventure = self.adventure
        candidate_facts = [
            *((part.id, fact) for part in adventure.parts if isinstance(part, Quest) for fact in part.own_facts),
            *((PartId(cluster.level), item) for cluster in adventure.truth for item in cluster.items),
        ]
        for owner, fact in candidate_facts:
            if fact.key.startswith(MAP_PREFIX):
                yield Violation(
                    ViolationCode.MAP_KEY_IN_OWN_FACTS, owner, f"{fact.key!r}: the skeleton is the only topology source"
                )
        regions = [part.id for part in adventure.parts if isinstance(part, Region)]
        locations = [part for part in adventure.parts if isinstance(part, Location)]
        top = [part.id for part in locations if part.parent_location is None]
        skipped = [part.id for part in locations if part.id in self.reported]
        for error in skeleton_errors(adventure.skeleton, regions, top, skipped):
            yield Violation(ViolationCode.SKELETON_INVALID, self.world, error)
        world_map: list[TruthException] = []
        for exception in adventure.exceptions:
            if not exception.item_key.startswith(MAP_PREFIX):
                continue
            if exception.level == self.world:
                world_map.append(exception)
            else:
                yield Violation(
                    ViolationCode.MAP_EXCEPTION_INVALID,
                    PartId(exception.level),
                    f"{exception.item_key!r}: map exceptions belong to the world-map level only",
                )
        match effective_topology(adventure.skeleton, world_map, committed_locations(adventure)):
            case Err():
                return
            case Ok(value=topology):
                pass
        for part in adventure.parts:
            if isinstance(part, WorldMap):
                pairs = [canonical(road.start, road.end) for road in part.roads]
                for pair, seen in Counter(pairs).items():
                    if seen > 1:
                        yield Violation(ViolationCode.ROADS_MISMATCH, part.id, f"road {pair} is drawn {seen} times")
                drawn = set(pairs)
                if drawn != topology.roads.keys():
                    yield Violation(
                        ViolationCode.ROADS_MISMATCH,
                        part.id,
                        f"roads {sorted(drawn)} differ from the map's {sorted(topology.roads)}",
                    )

    def _cascade(self) -> Iterator[Violation]:
        resolver = TruthResolver(self.adventure, committed_locations(self.adventure))
        levels = dict.fromkeys(
            [cluster.level for cluster in self.adventure.truth]
            + [LevelId(part.id) for part in self.adventure.parts if isinstance(part, WorldMap | Region | Location)]
        )
        resolved: dict[str, dict[str, str]] = {}
        map_reported = False
        for level in levels:
            match resolver.effective_truth(level):
                case Ok(value=truth):
                    resolved[level] = {item.key: item.value for item in truth}
                case Err(error=error) if error.code is CascadeErrorCode.MAP_TOPOLOGY_INVALID:
                    if not map_reported:
                        map_reported = True
                        yield Violation(ViolationCode.MAP_TOPOLOGY_INVALID, PartId(error.level), error.detail)
                case Err(error=error):
                    yield Violation(ViolationCode(error.code.value), PartId(level), error.detail)
        for part in self.adventure.parts:
            if not isinstance(part, Quest):
                continue
            for location in part.locations:
                facts = resolved.get(location, {})
                for fact in part.own_facts:
                    if fact.key in facts and facts[fact.key] != fact.value:
                        yield Violation(
                            ViolationCode.QUEST_CONTRADICTS_LOCATION,
                            part.id,
                            f"{fact.key!r}={fact.value!r} contradicts {facts[fact.key]!r} at {location!r}",
                        )


def _cycles(parents: Mapping[str, str], label: str) -> Iterator[Violation]:
    cleared: set[str] = set()
    for start in parents:
        path: list[str] = []
        on_path: set[str] = set()
        current: str | None = start
        while current is not None and current not in cleared:
            if current in on_path:
                yield Violation(ViolationCode.PARENT_CYCLE, PartId(current), f"{label}: {' -> '.join(path)}")
                break
            path.append(current)
            on_path.add(current)
            current = parents.get(current)
        cleared.update(path)


def _order_type(part: Part) -> OrderType:
    match part:
        case WorldMap():
            return OrderType.WORLD_MAP
        case Region():
            return OrderType.REGION
        case Location(parent_location=parent) if parent is not None:
            return OrderType.SUB_LOCATION
        case Location():
            return OrderType.LOCATION
        case Quest():
            return OrderType.QUEST
        case Character():
            return OrderType.CHARACTER
        case Combat():
            return OrderType.COMBAT
        case BestiaryEntry():
            return OrderType.BESTIARY
        case Item():
            return OrderType.ITEM
        case Event():
            return OrderType.EVENT


def _filled(description: Description, register: Register, audience: Audience) -> bool:
    piece = description.piece(register, audience)
    return piece is not None and bool(piece.text.strip())


def _blank_fields(part: Part) -> Iterator[str]:
    match part:
        case WorldMap():
            checks = {"layout": part.layout, "geography": part.geography}
        case Region():
            checks = {"name": part.name, "map_position": part.map_position}
        case Location():
            checks = {"name": part.name}
            if not part.characteristics:
                yield "characteristics"
            for characteristic in part.characteristics:
                if not characteristic.name.strip() or not characteristic.value.strip():
                    yield "characteristics"
        case Quest():
            checks = {}
            if not part.locations:
                yield "locations"
            if not part.hooks or any(not hook.strip() for hook in part.hooks):
                yield "hooks"
            if not part.paths_and_endings or any(not path.strip() for path in part.paths_and_endings):
                yield "paths_and_endings"
        case Character():
            checks = {"appearance": part.appearance, "occupation": part.occupation, "behaviour": part.behaviour}
            if part.scope is CharacterScope.LOCAL and part.location is None:
                yield "location"
        case Combat():
            checks = {"place": part.place, "setup": part.setup}
            if not part.enemies:
                yield "enemies"
        case BestiaryEntry():
            checks = {"name": part.name, "appearance": part.appearance, "behaviour": part.behaviour}
        case Item():
            checks = {"name": part.name, "appearance": part.appearance, "properties": part.properties}
        case Event():
            checks = {"name": part.name, "happening": part.happening, "trigger": part.trigger}
    yield from (name for name, value in checks.items() if not value.strip())
