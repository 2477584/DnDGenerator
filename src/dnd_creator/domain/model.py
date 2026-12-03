from dataclasses import dataclass, replace
from enum import StrEnum
from typing import NewType

from dnd_creator.domain.skeleton import MapSkeleton
from dnd_creator.domain.truth import TruthCluster, TruthException, TruthItem

PartId = NewType("PartId", str)
AdventureId = NewType("AdventureId", str)


class Register(StrEnum):
    LYRICAL = "lyrical"
    FUNCTIONAL = "functional"


class Audience(StrEnum):
    PLAYERS = "players"
    MASTER = "master"


type Slot = tuple[Register, Audience]


@dataclass(frozen=True, slots=True)
class ContentPiece:
    text: str


@dataclass(frozen=True, slots=True)
class Description:
    lyrical_players: ContentPiece | None = None
    lyrical_master: ContentPiece | None = None
    functional_players: ContentPiece | None = None
    functional_master: ContentPiece | None = None

    def piece(self, register: Register, audience: Audience) -> ContentPiece | None:
        match register, audience:
            case Register.LYRICAL, Audience.PLAYERS:
                return self.lyrical_players
            case Register.LYRICAL, Audience.MASTER:
                return self.lyrical_master
            case Register.FUNCTIONAL, Audience.PLAYERS:
                return self.functional_players
            case Register.FUNCTIONAL, Audience.MASTER:
                return self.functional_master


class LocationKind(StrEnum):
    SETTLEMENT = "settlement"
    ADVENTURE = "adventure"


class Origin(StrEnum):
    GENERATED = "generated"
    LIBRARY = "library"
    POOL = "pool"


class NodeMode(StrEnum):
    AUTO = "auto"
    COAUTHOR = "coauthor"
    FROZEN = "frozen"


class RefinementDepth(StrEnum):
    ALL = "all"
    MAIN_LINES = "main_lines"
    NOTHING = "nothing"


class CharacterScope(StrEnum):
    KEY = "key"
    LOCAL = "local"


@dataclass(frozen=True, slots=True)
class Road:
    start: PartId
    end: PartId
    text: str


@dataclass(frozen=True, slots=True)
class WorldMap:
    id: PartId
    layout: str
    places: tuple[PartId, ...]
    roads: tuple[Road, ...]
    geography: str


@dataclass(frozen=True, slots=True)
class Region:
    id: PartId
    name: str
    map_position: str
    locations: tuple[PartId, ...]
    description: Description


@dataclass(frozen=True, slots=True)
class LocationCharacteristic:
    name: str
    value: str


@dataclass(frozen=True, slots=True)
class Location:
    id: PartId
    name: str
    kind: LocationKind
    weight: int
    description: Description
    characteristics: tuple[LocationCharacteristic, ...]
    origin: Origin
    parent_location: PartId | None = None
    characters: tuple[PartId, ...] = ()
    quests: tuple[PartId, ...] = ()
    combats: tuple[PartId, ...] = ()
    polity: str | None = None
    events: tuple[PartId, ...] = ()
    items: tuple[PartId, ...] = ()
    mode: NodeMode = NodeMode.AUTO
    skirmishes: tuple[PartId, ...] = ()


@dataclass(frozen=True, slots=True)
class Quest:
    id: PartId
    through: bool
    main_line: bool | None
    weight: int
    description: Description
    locations: tuple[PartId, ...]
    characters: tuple[PartId, ...]
    hooks: tuple[str, ...]
    paths_and_endings: tuple[str, ...]
    own_facts: tuple[TruthItem, ...]


@dataclass(frozen=True, slots=True)
class QuestRole:
    quest: PartId
    role: str


@dataclass(frozen=True, slots=True)
class Character:
    id: PartId
    scope: CharacterScope
    appearance: str
    location: PartId | None
    occupation: str
    behaviour: str
    quest_roles: tuple[QuestRole, ...]
    description: Description


@dataclass(frozen=True, slots=True)
class Combat:
    id: PartId
    location: PartId
    place: str
    enemies: tuple[PartId, ...]
    setup: str
    quest: PartId | None
    description: Description


@dataclass(frozen=True, slots=True)
class BestiaryEntry:
    id: PartId
    name: str
    appearance: str
    behaviour: str
    encountered_in: tuple[PartId, ...]


@dataclass(frozen=True, slots=True)
class Item:
    id: PartId
    name: str
    appearance: str
    properties: str
    holder: PartId | None
    quest: PartId | None
    description: Description


@dataclass(frozen=True, slots=True)
class Event:
    id: PartId
    name: str
    location: PartId
    happening: str
    affects: tuple[PartId, ...]
    trigger: str
    description: Description


type Part = WorldMap | Region | Location | Quest | Character | Combat | BestiaryEntry | Item | Event


class OrderType(StrEnum):
    WORLD_MAP = "world_map"
    REGION = "region"
    LOCATION = "location"
    SUB_LOCATION = "sub_location"
    QUEST = "quest"
    CHARACTER = "character"
    COMBAT = "combat"
    BESTIARY = "bestiary"
    ITEM = "item"
    EVENT = "event"


@dataclass(frozen=True, slots=True)
class PartOrder:
    part_type: OrderType
    count: int | None


@dataclass(frozen=True, slots=True)
class Wish:
    id: str
    target: PartId | None
    text: str


@dataclass(frozen=True, slots=True)
class Canon:
    id: str
    target: PartId | None
    text: str


@dataclass(frozen=True, slots=True)
class NodeInput:
    node: PartId
    mode: NodeMode
    refinement: RefinementDepth | None
    weight: int | None


@dataclass(frozen=True, slots=True)
class AdventureSpec:
    language: str
    order: tuple[PartOrder, ...]
    wishes: tuple[Wish, ...] = ()
    node_inputs: tuple[NodeInput, ...] = ()
    image_requests: tuple[PartId, ...] = ()
    canon: tuple[Canon, ...] = ()
    location_images: bool = True


class FindingAxis(StrEnum):
    CONSISTENCY = "consistency"
    QUALITY = "quality"


@dataclass(frozen=True, slots=True)
class MarkTarget:
    part: PartId
    slot: Slot | None


@dataclass(frozen=True, slots=True)
class Finding:
    id: str
    target: MarkTarget
    axis: FindingAxis
    code: str
    text: str


@dataclass(frozen=True, slots=True)
class CriticReview:
    part: PartId
    findings: tuple[Finding, ...]


@dataclass(frozen=True, slots=True)
class DocumentMark:
    finding_id: str


@dataclass(frozen=True, slots=True)
class ImageSlot:
    part: PartId
    image_ref: str | None


@dataclass(frozen=True, slots=True)
class Adventure:
    id: AdventureId
    spec: AdventureSpec
    parts: tuple[Part, ...]
    truth: tuple[TruthCluster, ...]
    exceptions: tuple[TruthException, ...]
    reviews: tuple[CriticReview, ...]
    marks: tuple[DocumentMark, ...]
    master_attempts_left: int
    images: tuple[ImageSlot, ...]
    skeleton: MapSkeleton


def mark_unresolved(adventure: Adventure) -> Adventure:
    """Every finding still in the reviews is unresolved; each gets one document mark."""
    marked = {m.finding_id for m in adventure.marks}
    unmarked = dict.fromkeys(f.id for r in adventure.reviews for f in r.findings if f.id not in marked)
    if not unmarked:
        return adventure
    return replace(adventure, marks=(*adventure.marks, *(DocumentMark(fid) for fid in unmarked)))
