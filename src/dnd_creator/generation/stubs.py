from dnd_creator.domain.model import (
    BestiaryEntry,
    Character,
    CharacterScope,
    Combat,
    ContentPiece,
    Description,
    Event,
    Item,
    Location,
    LocationCharacteristic,
    LocationKind,
    OrderType,
    Origin,
    Part,
    Quest,
    Region,
    Road,
    WorldMap,
)
from dnd_creator.domain.result import Err, Ok, Result
from dnd_creator.domain.truth import TruthItem
from dnd_creator.generation.ports import Candidate, ModelError, PartRequest

DEFAULT_WEIGHT = 1


def _mark(request: PartRequest) -> str:
    ids = ",".join(i.id for i in request.instructions)
    return f" [regenerated: {ids}]" if ids else ""


def _description(name: str, mark: str) -> Description:
    return Description(
        lyrical_players=ContentPiece(f"{name}: what the players see.{mark}"),
        lyrical_master=ContentPiece(f"{name}: the mood the master conveys.{mark}"),
        functional_players=ContentPiece(f"{name}: what the players can do.{mark}"),
        functional_master=ContentPiece(f"{name}: what the master must know.{mark}"),
    )


def _part(request: PartRequest) -> Result[Part, ModelError]:
    slot = request.slot
    pid = slot.part_id
    mark = _mark(request)
    weight = slot.weight if slot.weight is not None else DEFAULT_WEIGHT
    match slot.part_type:
        case OrderType.WORLD_MAP:
            return Ok(WorldMap(
                id=pid,
                layout=f"Layout of {pid}.{mark}",
                places=slot.places,
                roads=tuple(Road(a, b, f"Road {a}-{b}") for a, b in zip(slot.places, slot.places[1:])),
                geography=f"Geography of {pid}.{mark}",
            ))
        case OrderType.REGION:
            return Ok(Region(
                id=pid,
                name=f"Region {pid}",
                map_position="center",
                locations=slot.locations,
                description=_description(pid, mark),
            ))
        case OrderType.LOCATION | OrderType.SUB_LOCATION:
            sub = slot.part_type is OrderType.SUB_LOCATION
            return Ok(Location(
                id=pid,
                name=f"Location {pid}",
                kind=LocationKind.SETTLEMENT,
                weight=weight,
                description=_description(pid, mark),
                characteristics=(LocationCharacteristic("size", "small"),),
                origin=Origin.GENERATED,
                parent_location=slot.parent_location if sub else None,
                mode=slot.mode,
            ))
        case OrderType.QUEST:
            return Ok(Quest(
                id=pid,
                through=len(slot.locations) > 1,
                main_line=True,
                weight=weight,
                description=_description(pid, mark),
                locations=slot.locations,
                characters=(),
                hooks=(f"Hook of {pid}.{mark}",),
                paths_and_endings=(f"Ending of {pid}.{mark}",),
                own_facts=(TruthItem(f"{pid}.goal", f"Goal of {pid}"),),
            ))
        case OrderType.CHARACTER:
            return Ok(Character(
                id=pid,
                scope=CharacterScope.LOCAL,
                appearance=f"Appearance of {pid}.{mark}",
                location=slot.location,
                occupation="innkeeper",
                behaviour=f"Behaviour of {pid}.{mark}",
                quest_roles=(),
                description=_description(pid, mark),
            ))
        case OrderType.COMBAT:
            if slot.location is None:
                return Err(ModelError("missing_placement", f"{slot.part_type} slot {pid} has no location"))
            return Ok(Combat(
                id=pid,
                location=slot.location,
                place=f"Place of {pid}",
                enemies=(),
                setup=f"Setup of {pid}.{mark}",
                quest=None,
                description=_description(pid, mark),
            ))
        case OrderType.BESTIARY:
            return Ok(BestiaryEntry(
                id=pid,
                name=f"Beast {pid}",
                appearance=f"Appearance of {pid}.{mark}",
                behaviour=f"Behaviour of {pid}.{mark}",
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
                description=_description(pid, mark),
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
                description=_description(pid, mark),
            ))


_LEVEL_TYPES = (OrderType.WORLD_MAP, OrderType.REGION, OrderType.LOCATION, OrderType.SUB_LOCATION)


class StubPartModel:
    async def produce(self, request: PartRequest) -> Result[Candidate, ModelError]:
        slot = request.slot
        own_facts = (
            (TruthItem(f"{slot.part_id}.fact", f"Fact of {slot.part_id}"),)
            if slot.part_type in _LEVEL_TYPES
            else ()
        )
        match _part(request):
            case Ok(part):
                return Ok(Candidate(part=part, own_facts=own_facts))
            case Err() as err:
                return err


class StubImageModel:
    async def draw(self, part: Part) -> Result[str, ModelError]:
        return Ok(f"stub://image/{part.id}")
