from collections.abc import Callable

from dnd_creator.domain.model import (
    BestiaryEntry,
    Character,
    CharacterScope,
    Combat,
    ContentPiece,
    Description,
    Event,
    Finding,
    FindingAxis,
    Item,
    Location,
    LocationCharacteristic,
    LocationKind,
    MarkTarget,
    OrderType,
    Origin,
    Part,
    PartId,
    Quest,
    Region,
    Road,
    WorldMap,
)
from dnd_creator.domain.result import Err, Ok, Result
from dnd_creator.domain.skeleton import CellKey, RoadKey, parse_map_key
from dnd_creator.domain.truth import ExceptionSource, LevelId, TruthException, TruthItem
from dnd_creator.generation.ports import LEVEL_TYPES, Candidate, ModelError, PartRequest, PartSlot

DEFAULT_WEIGHT = 1
HEAVY_QUEST_WEIGHT = 3


def _mark(request: PartRequest) -> str:
    ids = ",".join(i.id for i in request.instructions)
    canon = ",".join(c.id for c in request.canon)
    return (f" [regenerated: {ids}]" if ids else "") + (f" [canon: {canon}]" if canon else "")


def _wish_text(request: PartRequest) -> str:
    """The wishes for this place, dropped once a critic finding on it comes back as an instruction."""
    corrected = any(isinstance(i, Finding) and i.target.part == request.slot.part_id for i in request.instructions)
    return "" if corrected else "".join(f" {w.text}" for w in request.wishes if w.target == request.slot.part_id)


def _description(name: str, mark: str, wish: str) -> Description:
    return Description(
        lyrical_players=ContentPiece(f"{name}: what the players see.{mark}"),
        lyrical_master=ContentPiece(f"{name}: the mood the master conveys.{mark}"),
        functional_players=ContentPiece(f"{name}: what the players can do.{mark}"),
        functional_master=ContentPiece(f"{name}: what the master must know.{mark}{wish}"),
    )


def _parent_item[T](request: PartRequest, key: str, parse: Callable[[str], T]) -> Result[T, ModelError]:
    parent = request.slot.parent_location
    values = [item.value for level, truth in request.nearest_truth if level == parent for item in truth if item.key == key]
    missing = Err(ModelError(f"missing_parent_{key}", f"no single valid {key} of {parent} in the nearest truth"))
    if len(values) != 1:
        return missing
    try:
        return Ok(parse(values[0]))
    except ValueError:
        return missing


def _road_ends(request: PartRequest) -> tuple[tuple[PartId, PartId], ...]:
    keys = (parse_map_key(item.key) for _, truth in request.nearest_truth for item in truth)
    return tuple(sorted((key.a, key.b) for key in keys if isinstance(key, RoadKey)))


def _cell(request: PartRequest) -> Result[str, ModelError]:
    own = CellKey(request.slot.part_id)
    values = {item.value for _, truth in request.nearest_truth for item in truth if parse_map_key(item.key) == own}
    if len(values) != 1:
        return Err(ModelError("missing_map_cell", f"no single cell of {own.region} in the nearest truth"))
    return Ok(values.pop())


type Traits = tuple[LocationKind, int, tuple[TruthException, ...]]


def _traits(request: PartRequest) -> Result[Traits, ModelError]:
    """A regenerated location keeps its kind, and its weight unless the slot sets one; the declared exceptions
    behind kept values stay committed. An explicit weight revises the target's weight exception, if any; on a
    sub-location it is declared when it differs from the inherited weight."""
    if request.existing is None or not isinstance(request.existing.part, Location):
        return _fresh_traits(request)
    existing = request.existing.part
    weight = request.slot.weight
    if weight is None:
        return Ok((existing.kind, existing.weight, ()))
    if any(e.item_key == "weight" for e in request.existing.exceptions):
        return Ok((existing.kind, weight, (_declared_weight(request.slot),)))
    if request.slot.part_type is not OrderType.SUB_LOCATION:
        return Ok((existing.kind, weight, ()))
    match _parent_item(request, "weight", int):
        case Err() as err:
            return err
        case Ok(inherited):
            return Ok((existing.kind, weight, () if weight == inherited else (_declared_weight(request.slot),)))


def _declared_weight(slot: PartSlot) -> TruthException:
    return TruthException(
        level=LevelId(slot.part_id),
        item_key="weight",
        value=str(slot.weight),
        source=ExceptionSource.MASTER_DECLARED,
        canon_conflict=False,
    )


def _fresh_traits(request: PartRequest) -> Result[Traits, ModelError]:
    slot = request.slot
    if slot.part_type is not OrderType.SUB_LOCATION:
        return Ok((LocationKind.SETTLEMENT, slot.weight if slot.weight is not None else DEFAULT_WEIGHT, ()))
    match _parent_item(request, "kind", LocationKind), _parent_item(request, "weight", int):
        case Err() as err, _:
            return err
        case _, Err() as err:
            return err
        case Ok(kind), Ok(inherited):
            pass
    if slot.weight is None or slot.weight == inherited:
        return Ok((kind, inherited, ()))
    return Ok((kind, slot.weight, (_declared_weight(slot),)))


def _part(request: PartRequest, kind: LocationKind, weight: int) -> Result[Part, ModelError]:
    slot = request.slot
    pid = slot.part_id
    mark = _mark(request)
    wish = _wish_text(request)
    match slot.part_type:
        case OrderType.WORLD_MAP:
            return Ok(WorldMap(
                id=pid,
                layout=f"Layout of {pid}.{mark}{wish}",
                places=slot.places,
                roads=tuple(Road(a, b, f"Road {a}-{b}") for a, b in _road_ends(request)),
                geography=f"Geography of {pid}.{mark}",
            ))
        case OrderType.REGION:
            match _cell(request):
                case Err() as err:
                    return err
                case Ok(cell):
                    pass
            return Ok(Region(
                id=pid,
                name=f"Region {pid}",
                map_position=cell,
                locations=slot.locations,
                description=_description(pid, mark, wish),
            ))
        case OrderType.LOCATION | OrderType.SUB_LOCATION:
            sub = slot.part_type is OrderType.SUB_LOCATION
            return Ok(Location(
                id=pid,
                name=f"Location {pid}",
                kind=kind,
                weight=weight,
                description=_description(pid, mark, wish),
                characteristics=(LocationCharacteristic("size", "small"),),
                origin=Origin.GENERATED,
                parent_location=slot.parent_location if sub else None,
                mode=slot.mode,
                skirmishes=slot.skirmishes,
            ))
        case OrderType.QUEST:
            through = len(slot.locations) > 1
            endings = 2 if weight >= HEAVY_QUEST_WEIGHT else 1
            return Ok(Quest(
                id=pid,
                through=through,
                main_line=True if through else None,
                weight=weight,
                description=_description(pid, mark, wish),
                locations=slot.locations,
                characters=(),
                hooks=(f"Hook of {pid}.{mark}",),
                paths_and_endings=tuple(f"Ending {n} of {pid}.{mark}" for n in range(1, endings + 1)),
                own_facts=(TruthItem(f"{pid}.goal", f"Goal of {pid}"),),
            ))
        case OrderType.CHARACTER:
            existing = request.existing.part if request.existing is not None else None
            return Ok(Character(
                id=pid,
                scope=existing.scope if isinstance(existing, Character) else CharacterScope.LOCAL,
                appearance=f"Appearance of {pid}.{mark}",
                location=slot.location,
                occupation="innkeeper",
                behaviour=f"Behaviour of {pid}.{mark}",
                quest_roles=(),
                description=_description(pid, mark, wish),
            ))
        case OrderType.COMBAT:
            if slot.location is None:
                return Err(ModelError("missing_placement", f"{slot.part_type} slot {pid} has no location"))
            if not slot.enemies:
                return Err(ModelError("missing_placement", f"{slot.part_type} slot {pid} has no enemies"))
            return Ok(Combat(
                id=pid,
                location=slot.location,
                place=f"Place of {pid}",
                enemies=slot.enemies,
                setup=f"Setup of {pid}.{mark}",
                quest=None,
                description=_description(pid, mark, wish),
            ))
        case OrderType.BESTIARY:
            return Ok(BestiaryEntry(
                id=pid,
                name=f"Beast {pid}",
                appearance=f"Appearance of {pid}.{mark}",
                behaviour=f"Behaviour of {pid}.{mark}{wish}",
                encountered_in=slot.encountered_in,
            ))
        case OrderType.ITEM:
            return Ok(Item(
                id=pid,
                name=f"Item {pid}",
                appearance=f"Appearance of {pid}.{mark}",
                properties=f"Properties of {pid}",
                holder=slot.holder,
                quest=None,
                description=_description(pid, mark, wish),
            ))
        case OrderType.EVENT:
            if slot.location is None:
                return Err(ModelError("missing_placement", f"{slot.part_type} slot {pid} has no location"))
            return Ok(Event(
                id=pid,
                name=f"Event {pid}",
                location=slot.location,
                happening=f"Happening of {pid}.{mark}",
                affects=(),
                trigger=f"Trigger of {pid}",
                description=_description(pid, mark, wish),
            ))


class StubPartModel:
    async def produce(self, request: PartRequest) -> Result[Candidate, ModelError]:
        slot = request.slot
        own_facts = (
            (TruthItem(f"{slot.part_id}.fact", f"Fact of {slot.part_id}"),)
            if slot.part_type in LEVEL_TYPES
            else ()
        )
        match _traits(request):
            case Err() as err:
                return err
            case Ok((kind, weight, exceptions)):
                pass
        match _part(request, kind, weight):
            case Ok(part):
                return Ok(Candidate(part=part, own_facts=own_facts, exceptions=exceptions))
            case Err() as err:
                return err


class StubImageModel:
    async def draw(self, part: Part) -> Result[str, ModelError]:
        return Ok(f"stub://image/{part.id}")


class StubCritic:
    """Flags, on the consistency axis, a candidate whose wish-carrying text contains the marker."""

    def __init__(self, marker: str) -> None:
        self.marker = marker

    async def review(self, candidate: Candidate, request: PartRequest) -> Result[tuple[Finding, ...], ModelError]:
        match candidate.part:
            case WorldMap(layout=text) | BestiaryEntry(behaviour=text):
                pass
            case other:
                piece = other.description.functional_master
                text = piece.text if piece is not None else ""
        part = candidate.part
        if self.marker not in text:
            return Ok(())
        return Ok((Finding(
            id=f"critic:{part.id}",
            target=MarkTarget(part.id, None),
            axis=FindingAxis.CONSISTENCY,
            code="contradiction",
            text=f"The master piece of {part.id} contains {self.marker}.",
        ),))
