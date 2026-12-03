import json
from collections.abc import Callable
from enum import StrEnum

from dnd_creator.domain.model import (
    Adventure,
    AdventureId,
    AdventureSpec,
    Audience,
    BestiaryEntry,
    Canon,
    Character,
    CharacterScope,
    Combat,
    ContentPiece,
    CriticReview,
    Description,
    DocumentMark,
    Event,
    Finding,
    FindingAxis,
    ImageSlot,
    Item,
    Location,
    LocationCharacteristic,
    LocationKind,
    MarkTarget,
    NodeInput,
    NodeMode,
    OrderType,
    Origin,
    Part,
    PartId,
    PartOrder,
    Quest,
    QuestRole,
    RefinementDepth,
    Region,
    Register,
    Road,
    Slot,
    Wish,
    WorldMap,
)
from dnd_creator.domain.result import Err, Ok, Result
from dnd_creator.domain.skeleton import LocationPoint, MapSkeleton, RegionCell, SkeletonRoad
from dnd_creator.domain.truth import ExceptionSource, LevelId, TruthCluster, TruthException, TruthItem

type Json = None | bool | int | str | list[Json] | dict[str, Json]


class _DecodeError(Exception):
    pass


def adventure_to_json(adventure: Adventure) -> str:
    return json.dumps(_adventure(adventure), ensure_ascii=False, separators=(",", ":"))


def adventure_from_json(text: str) -> Result[Adventure, str]:
    try:
        return Ok(_read_adventure(json.loads(text)))
    except (ValueError, RecursionError) as error:
        return Err(f"invalid json: {error}")
    except _DecodeError as error:
        return Err(str(error))


def _description(d: Description) -> Json:
    def piece(p: ContentPiece | None) -> Json:
        return None if p is None else p.text

    return {
        "lyrical_players": piece(d.lyrical_players),
        "lyrical_master": piece(d.lyrical_master),
        "functional_players": piece(d.functional_players),
        "functional_master": piece(d.functional_master),
    }


def _truth_item(t: TruthItem) -> Json:
    return {"key": t.key, "value": t.value}


def _ids(ids: tuple[PartId, ...]) -> Json:
    return list(ids)


def _part(p: Part) -> Json:
    match p:
        case WorldMap():
            return {
                "type": "world_map",
                "id": p.id,
                "layout": p.layout,
                "places": _ids(p.places),
                "roads": [{"start": r.start, "end": r.end, "text": r.text} for r in p.roads],
                "geography": p.geography,
            }
        case Region():
            return {
                "type": "region",
                "id": p.id,
                "name": p.name,
                "map_position": p.map_position,
                "locations": _ids(p.locations),
                "description": _description(p.description),
            }
        case Location():
            return {
                "type": "location",
                "id": p.id,
                "name": p.name,
                "kind": p.kind.value,
                "weight": p.weight,
                "description": _description(p.description),
                "characteristics": [{"name": c.name, "value": c.value} for c in p.characteristics],
                "origin": p.origin.value,
                "parent_location": p.parent_location,
                "characters": _ids(p.characters),
                "quests": _ids(p.quests),
                "combats": _ids(p.combats),
                "polity": p.polity,
                "events": _ids(p.events),
                "items": _ids(p.items),
                "mode": p.mode.value,
                "skirmishes": _ids(p.skirmishes),
            }
        case Quest():
            return {
                "type": "quest",
                "id": p.id,
                "through": p.through,
                "main_line": p.main_line,
                "weight": p.weight,
                "description": _description(p.description),
                "locations": _ids(p.locations),
                "characters": _ids(p.characters),
                "hooks": list(p.hooks),
                "paths_and_endings": list(p.paths_and_endings),
                "own_facts": [_truth_item(t) for t in p.own_facts],
            }
        case Character():
            return {
                "type": "character",
                "id": p.id,
                "scope": p.scope.value,
                "appearance": p.appearance,
                "location": p.location,
                "occupation": p.occupation,
                "behaviour": p.behaviour,
                "quest_roles": [{"quest": r.quest, "role": r.role} for r in p.quest_roles],
                "description": _description(p.description),
            }
        case Combat():
            return {
                "type": "combat",
                "id": p.id,
                "location": p.location,
                "place": p.place,
                "enemies": _ids(p.enemies),
                "setup": p.setup,
                "quest": p.quest,
                "description": _description(p.description),
            }
        case BestiaryEntry():
            return {
                "type": "bestiary",
                "id": p.id,
                "name": p.name,
                "appearance": p.appearance,
                "behaviour": p.behaviour,
                "encountered_in": _ids(p.encountered_in),
            }
        case Item():
            return {
                "type": "item",
                "id": p.id,
                "name": p.name,
                "appearance": p.appearance,
                "properties": p.properties,
                "holder": p.holder,
                "quest": p.quest,
                "description": _description(p.description),
            }
        case Event():
            return {
                "type": "event",
                "id": p.id,
                "name": p.name,
                "location": p.location,
                "happening": p.happening,
                "affects": _ids(p.affects),
                "trigger": p.trigger,
                "description": _description(p.description),
            }


def _slot(s: Slot | None) -> Json:
    return None if s is None else [s[0].value, s[1].value]


def _spec(s: AdventureSpec) -> Json:
    return {
        "language": s.language,
        "order": [{"part_type": o.part_type.value, "count": o.count} for o in s.order],
        "wishes": [{"id": w.id, "target": w.target, "text": w.text} for w in s.wishes],
        "node_inputs": [
            {
                "node": n.node,
                "mode": n.mode.value,
                "refinement": None if n.refinement is None else n.refinement.value,
                "weight": n.weight,
            }
            for n in s.node_inputs
        ],
        "image_requests": _ids(s.image_requests),
        "canon": [{"id": c.id, "target": c.target, "text": c.text} for c in s.canon],
        "location_images": s.location_images,
    }


def _adventure(a: Adventure) -> Json:
    return {
        "id": a.id,
        "spec": _spec(a.spec),
        "parts": [_part(p) for p in a.parts],
        "truth": [
            {"level": c.level, "parent": c.parent, "items": [_truth_item(t) for t in c.items]} for c in a.truth
        ],
        "exceptions": [
            {
                "level": e.level,
                "item_key": e.item_key,
                "value": e.value,
                "source": e.source.value,
                "canon_conflict": e.canon_conflict,
            }
            for e in a.exceptions
        ],
        "reviews": [
            {
                "part": r.part,
                "findings": [
                    {
                        "id": f.id,
                        "target": {"part": f.target.part, "slot": _slot(f.target.slot)},
                        "axis": f.axis.value,
                        "code": f.code,
                        "text": f.text,
                    }
                    for f in r.findings
                ],
            }
            for r in a.reviews
        ],
        "marks": [{"finding_id": m.finding_id} for m in a.marks],
        "master_attempts_left": a.master_attempts_left,
        "images": [{"part": i.part, "image_ref": i.image_ref} for i in a.images],
        "skeleton": _skeleton(a.skeleton),
    }


def _skeleton(s: MapSkeleton) -> Json:
    return {
        "block_side": s.block_side,
        "cells": [{"region": c.region, "x": c.x, "y": c.y} for c in s.cells],
        "points": [{"location": p.location, "x": p.x, "y": p.y} for p in s.points],
        "roads": [{"a": r.a, "b": r.b} for r in s.roads],
    }


class _Obj:
    def __init__(self, value: object, keys: frozenset[str], where: str) -> None:
        if not isinstance(value, dict):
            raise _DecodeError(f"{where}: expected object")
        if value.keys() != keys:
            missing, unknown = keys - value.keys(), value.keys() - keys
            raise _DecodeError(f"{where}: missing fields {sorted(missing)}, unknown fields {sorted(unknown)}")
        self._value = value
        self._where = where

    def raw(self, key: str) -> object:
        return self._value[key]

    def at(self, key: str) -> str:
        return f"{self._where}.{key}"

    def text(self, key: str) -> str:
        value = self._value[key]
        if not isinstance(value, str):
            raise _DecodeError(f"{self.at(key)}: expected string")
        return value

    def opt_str(self, key: str) -> str | None:
        return None if self._value[key] is None else self.text(key)

    def integer(self, key: str) -> int:
        value = self._value[key]
        if not isinstance(value, int) or isinstance(value, bool):
            raise _DecodeError(f"{self.at(key)}: expected integer")
        return value

    def opt_int(self, key: str) -> int | None:
        return None if self._value[key] is None else self.integer(key)

    def flag(self, key: str) -> bool:
        value = self._value[key]
        if not isinstance(value, bool):
            raise _DecodeError(f"{self.at(key)}: expected boolean")
        return value

    def opt_bool(self, key: str) -> bool | None:
        return None if self._value[key] is None else self.flag(key)

    def enum[E: StrEnum](self, key: str, kind: type[E]) -> E:
        value = self.text(key)
        try:
            return kind(value)
        except ValueError:
            raise _DecodeError(f"{self.at(key)}: unknown {kind.__name__} {value!r}") from None

    def opt_enum[E: StrEnum](self, key: str, kind: type[E]) -> E | None:
        return None if self._value[key] is None else self.enum(key, kind)

    def part_id(self, key: str) -> PartId:
        return PartId(self.text(key))

    def opt_part_id(self, key: str) -> PartId | None:
        value = self.opt_str(key)
        return None if value is None else PartId(value)

    def many[T](self, key: str, read: Callable[[object, str], T]) -> tuple[T, ...]:
        value = self._value[key]
        if not isinstance(value, list):
            raise _DecodeError(f"{self.at(key)}: expected list")
        return tuple(read(entry, f"{self.at(key)}[{index}]") for index, entry in enumerate(value))

    def strs(self, key: str) -> tuple[str, ...]:
        return self.many(key, _read_str)

    def part_ids(self, key: str) -> tuple[PartId, ...]:
        return tuple(PartId(v) for v in self.strs(key))


def _obj(value: object, where: str, *keys: str) -> _Obj:
    return _Obj(value, frozenset(keys), where)


def _read_str(value: object, where: str) -> str:
    if not isinstance(value, str):
        raise _DecodeError(f"{where}: expected string")
    return value


_DESCRIPTION_KEYS = ("lyrical_players", "lyrical_master", "functional_players", "functional_master")


def _read_description(value: object, where: str) -> Description:
    o = _obj(value, where, *_DESCRIPTION_KEYS)

    def piece(key: str) -> ContentPiece | None:
        text = o.opt_str(key)
        return None if text is None else ContentPiece(text)

    return Description(*(piece(key) for key in _DESCRIPTION_KEYS))


def _read_truth_item(value: object, where: str) -> TruthItem:
    o = _obj(value, where, "key", "value")
    return TruthItem(o.text("key"), o.text("value"))


def _read_road(value: object, where: str) -> Road:
    o = _obj(value, where, "start", "end", "text")
    return Road(o.part_id("start"), o.part_id("end"), o.text("text"))


def _read_characteristic(value: object, where: str) -> LocationCharacteristic:
    o = _obj(value, where, "name", "value")
    return LocationCharacteristic(o.text("name"), o.text("value"))


def _read_quest_role(value: object, where: str) -> QuestRole:
    o = _obj(value, where, "quest", "role")
    return QuestRole(o.part_id("quest"), o.text("role"))


def _description_of(o: _Obj) -> Description:
    return _read_description(o.raw("description"), o.at("description"))


def _read_part(value: object, where: str) -> Part:
    if not isinstance(value, dict):
        raise _DecodeError(f"{where}: expected object")
    match value.get("type"):
        case "world_map":
            o = _obj(value, where, "type", "id", "layout", "places", "roads", "geography")
            return WorldMap(
                o.part_id("id"), o.text("layout"), o.part_ids("places"), o.many("roads", _read_road), o.text("geography")
            )
        case "region":
            o = _obj(value, where, "type", "id", "name", "map_position", "locations", "description")
            return Region(
                o.part_id("id"), o.text("name"), o.text("map_position"), o.part_ids("locations"), _description_of(o)
            )
        case "location":
            o = _obj(
                value, where, "type", "id", "name", "kind", "weight", "description", "characteristics", "origin",
                "parent_location", "characters", "quests", "combats", "polity", "events", "items", "mode",
                "skirmishes",
            )  # fmt: skip
            return Location(
                id=o.part_id("id"),
                name=o.text("name"),
                kind=o.enum("kind", LocationKind),
                weight=o.integer("weight"),
                description=_description_of(o),
                characteristics=o.many("characteristics", _read_characteristic),
                origin=o.enum("origin", Origin),
                parent_location=o.opt_part_id("parent_location"),
                characters=o.part_ids("characters"),
                quests=o.part_ids("quests"),
                combats=o.part_ids("combats"),
                polity=o.opt_str("polity"),
                events=o.part_ids("events"),
                items=o.part_ids("items"),
                mode=o.enum("mode", NodeMode),
                skirmishes=o.part_ids("skirmishes"),
            )
        case "quest":
            o = _obj(
                value, where, "type", "id", "through", "main_line", "weight", "description", "locations",
                "characters", "hooks", "paths_and_endings", "own_facts",
            )  # fmt: skip
            return Quest(
                id=o.part_id("id"),
                through=o.flag("through"),
                main_line=o.opt_bool("main_line"),
                weight=o.integer("weight"),
                description=_description_of(o),
                locations=o.part_ids("locations"),
                characters=o.part_ids("characters"),
                hooks=o.strs("hooks"),
                paths_and_endings=o.strs("paths_and_endings"),
                own_facts=o.many("own_facts", _read_truth_item),
            )
        case "character":
            o = _obj(
                value, where, "type", "id", "scope", "appearance", "location", "occupation", "behaviour",
                "quest_roles", "description",
            )  # fmt: skip
            return Character(
                id=o.part_id("id"),
                scope=o.enum("scope", CharacterScope),
                appearance=o.text("appearance"),
                location=o.opt_part_id("location"),
                occupation=o.text("occupation"),
                behaviour=o.text("behaviour"),
                quest_roles=o.many("quest_roles", _read_quest_role),
                description=_description_of(o),
            )
        case "combat":
            o = _obj(value, where, "type", "id", "location", "place", "enemies", "setup", "quest", "description")
            return Combat(
                id=o.part_id("id"),
                location=o.part_id("location"),
                place=o.text("place"),
                enemies=o.part_ids("enemies"),
                setup=o.text("setup"),
                quest=o.opt_part_id("quest"),
                description=_description_of(o),
            )
        case "bestiary":
            o = _obj(value, where, "type", "id", "name", "appearance", "behaviour", "encountered_in")
            return BestiaryEntry(
                o.part_id("id"), o.text("name"), o.text("appearance"), o.text("behaviour"), o.part_ids("encountered_in")
            )
        case "item":
            o = _obj(value, where, "type", "id", "name", "appearance", "properties", "holder", "quest", "description")
            return Item(
                id=o.part_id("id"),
                name=o.text("name"),
                appearance=o.text("appearance"),
                properties=o.text("properties"),
                holder=o.opt_part_id("holder"),
                quest=o.opt_part_id("quest"),
                description=_description_of(o),
            )
        case "event":
            o = _obj(value, where, "type", "id", "name", "location", "happening", "affects", "trigger", "description")
            return Event(
                id=o.part_id("id"),
                name=o.text("name"),
                location=o.part_id("location"),
                happening=o.text("happening"),
                affects=o.part_ids("affects"),
                trigger=o.text("trigger"),
                description=_description_of(o),
            )
        case other:
            raise _DecodeError(f"{where}.type: unknown part type {other!r}")


def _read_order(value: object, where: str) -> PartOrder:
    o = _obj(value, where, "part_type", "count")
    return PartOrder(o.enum("part_type", OrderType), o.opt_int("count"))


def _read_wish(value: object, where: str) -> Wish:
    o = _obj(value, where, "id", "target", "text")
    return Wish(o.text("id"), o.opt_part_id("target"), o.text("text"))


def _read_canon(value: object, where: str) -> Canon:
    o = _obj(value, where, "id", "target", "text")
    return Canon(o.text("id"), o.opt_part_id("target"), o.text("text"))


def _read_node_input(value: object, where: str) -> NodeInput:
    o = _obj(value, where, "node", "mode", "refinement", "weight")
    return NodeInput(
        o.part_id("node"), o.enum("mode", NodeMode), o.opt_enum("refinement", RefinementDepth), o.opt_int("weight")
    )


def _read_spec(value: object, where: str) -> AdventureSpec:
    o = _obj(value, where, "language", "order", "wishes", "node_inputs", "image_requests", "canon", "location_images")
    return AdventureSpec(
        language=o.text("language"),
        order=o.many("order", _read_order),
        wishes=o.many("wishes", _read_wish),
        node_inputs=o.many("node_inputs", _read_node_input),
        image_requests=o.part_ids("image_requests"),
        canon=o.many("canon", _read_canon),
        location_images=o.flag("location_images"),
    )


def _read_cluster(value: object, where: str) -> TruthCluster:
    o = _obj(value, where, "level", "parent", "items")
    parent = o.opt_str("parent")
    return TruthCluster(
        LevelId(o.text("level")), None if parent is None else LevelId(parent), o.many("items", _read_truth_item)
    )


def _read_exception(value: object, where: str) -> TruthException:
    o = _obj(value, where, "level", "item_key", "value", "source", "canon_conflict")
    return TruthException(
        LevelId(o.text("level")),
        o.text("item_key"),
        o.text("value"),
        o.enum("source", ExceptionSource),
        o.flag("canon_conflict"),
    )


def _read_slot(value: object, where: str) -> Slot | None:
    if value is None:
        return None
    if not isinstance(value, list) or len(value) != 2 or not all(isinstance(v, str) for v in value):
        raise _DecodeError(f"{where}: expected [register, audience] or null")
    try:
        return (Register(value[0]), Audience(value[1]))
    except ValueError:
        raise _DecodeError(f"{where}: unknown slot {value!r}") from None


def _read_target(value: object, where: str) -> MarkTarget:
    o = _obj(value, where, "part", "slot")
    return MarkTarget(o.part_id("part"), _read_slot(o.raw("slot"), o.at("slot")))


def _read_finding(value: object, where: str) -> Finding:
    o = _obj(value, where, "id", "target", "axis", "code", "text")
    return Finding(
        o.text("id"), _read_target(o.raw("target"), o.at("target")), o.enum("axis", FindingAxis), o.text("code"),
        o.text("text"),
    )  # fmt: skip


def _read_review(value: object, where: str) -> CriticReview:
    o = _obj(value, where, "part", "findings")
    return CriticReview(o.part_id("part"), o.many("findings", _read_finding))


def _read_mark(value: object, where: str) -> DocumentMark:
    return DocumentMark(_obj(value, where, "finding_id").text("finding_id"))


def _read_image(value: object, where: str) -> ImageSlot:
    o = _obj(value, where, "part", "image_ref")
    return ImageSlot(o.part_id("part"), o.opt_str("image_ref"))


def _read_cell(value: object, where: str) -> RegionCell:
    o = _obj(value, where, "region", "x", "y")
    return RegionCell(o.part_id("region"), o.integer("x"), o.integer("y"))


def _read_point(value: object, where: str) -> LocationPoint:
    o = _obj(value, where, "location", "x", "y")
    return LocationPoint(o.part_id("location"), o.integer("x"), o.integer("y"))


def _read_skeleton_road(value: object, where: str) -> SkeletonRoad:
    o = _obj(value, where, "a", "b")
    return SkeletonRoad(o.part_id("a"), o.part_id("b"))


def _read_skeleton(value: object, where: str) -> MapSkeleton:
    o = _obj(value, where, "block_side", "cells", "points", "roads")
    return MapSkeleton(
        o.integer("block_side"),
        o.many("cells", _read_cell),
        o.many("points", _read_point),
        o.many("roads", _read_skeleton_road),
    )


def _read_adventure(value: object) -> Adventure:
    o = _obj(
        value, "adventure", "id", "spec", "parts", "truth", "exceptions", "reviews", "marks",
        "master_attempts_left", "images", "skeleton",
    )  # fmt: skip
    return Adventure(
        id=AdventureId(o.text("id")),
        spec=_read_spec(o.raw("spec"), o.at("spec")),
        parts=o.many("parts", _read_part),
        truth=o.many("truth", _read_cluster),
        exceptions=o.many("exceptions", _read_exception),
        reviews=o.many("reviews", _read_review),
        marks=o.many("marks", _read_mark),
        master_attempts_left=o.integer("master_attempts_left"),
        images=o.many("images", _read_image),
        skeleton=_read_skeleton(o.raw("skeleton"), o.at("skeleton")),
    )
