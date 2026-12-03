from collections.abc import Iterable
from dataclasses import dataclass
from enum import StrEnum
from html import escape

from dnd_creator.domain.model import (
    Adventure,
    Audience,
    BestiaryEntry,
    Character,
    Combat,
    Description,
    Event,
    Finding,
    FindingAxis,
    ImageSlot,
    Item,
    Location,
    Part,
    PartId,
    Quest,
    Region,
    Register,
    Road,
    Slot,
    WorldMap,
)
from dnd_creator.domain.result import Err, Ok, Result
from dnd_creator.domain.skeleton import RoadGeometry, Topology, canonical, effective_topology
from dnd_creator.domain.truth import TruthCluster, TruthException, TruthItem, committed_locations
from dnd_creator.domain.validate import Violation, top_location_parents, validate
from dnd_creator.render.labels import Labels, labels_for


class RenderErrorCode(StrEnum):
    INVALID_ADVENTURE = "invalid_adventure"
    UNSUPPORTED_LANGUAGE = "unsupported_language"


@dataclass(frozen=True, slots=True)
class RenderError:
    code: RenderErrorCode
    message: str
    violations: tuple[Violation, ...] = ()


_ANCHOR_SAFE = frozenset("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-")

_PIECE_ORDER: tuple[Slot, ...] = (
    (Register.LYRICAL, Audience.PLAYERS),
    (Register.FUNCTIONAL, Audience.PLAYERS),
    (Register.LYRICAL, Audience.MASTER),
    (Register.FUNCTIONAL, Audience.MASTER),
)

_SECTIONS: tuple[tuple[str, type], ...] = (
    ("quests", Quest),
    ("characters", Character),
    ("combats", Combat),
    ("bestiary", BestiaryEntry),
    ("items", Item),
    ("events", Event),
)

_TOC_OPEN_DEPTH = 2

_STYLE = """
body{font-family:Georgia,serif;max-width:60rem;margin:0 auto;padding:1rem;line-height:1.5;color:#222;background:#fdfbf7}
nav.toc ul{list-style:none;padding-left:1.2rem}
nav.toc summary{cursor:pointer}
article.part{border-top:1px solid #ccc;margin-top:1.5rem;padding-top:.5rem}
dl.fields dt{font-weight:bold;margin-top:.4rem}
dl.fields dd{margin-left:1rem}
section.piece{padding:.5rem;margin:.5rem 0;border-left:4px solid}
section.piece.players{border-color:#4a7;background:#f1f9f3}
section.piece.master{border-color:#a43;background:#fbefec}
.piece-label{font-variant:small-caps;font-weight:bold}
.mark{padding:.3rem .5rem;margin:.3rem 0;border:1px dashed #c60;background:#fff4e0}
.mark.consistency{border-color:#c00;background:#ffe8e8}
.warning{color:#b00;font-weight:bold}
.image-placeholder{border:1px dashed #999;padding:1rem;color:#666;text-align:center}
.image img{max-width:100%}
"""


def anchor(part: PartId) -> str:
    return "p-" + "".join(char if char in _ANCHOR_SAFE else f"_{ord(char):x}_" for char in part)


def render_html(adventure: Adventure) -> Result[str, RenderError]:
    violations = validate(adventure)
    if violations:
        return Err(RenderError(RenderErrorCode.INVALID_ADVENTURE, f"{len(violations)} contract violations", violations))
    labels = labels_for(adventure.spec.language)
    if labels is None:
        return Err(
            RenderError(RenderErrorCode.UNSUPPORTED_LANGUAGE, f"no labels for language {adventure.spec.language!r}")
        )
    worlds = [part.id for part in adventure.parts if isinstance(part, WorldMap)]
    world_exceptions = [exception for exception in adventure.exceptions if exception.level in worlds]
    match effective_topology(adventure.skeleton, world_exceptions, committed_locations(adventure)):
        case Err(error=errors):
            return Err(RenderError(RenderErrorCode.INVALID_ADVENTURE, "; ".join(errors)))
        case Ok(value=topology):
            return Ok(_Renderer(adventure, labels, topology).document())


def _e(text: str) -> str:
    return escape(text, quote=True)


class _Renderer:
    def __init__(self, adventure: Adventure, labels: Labels, topology: Topology) -> None:
        self.adventure = adventure
        self.labels = labels
        self.topology = topology
        self.parts: dict[str, Part] = {part.id: part for part in adventure.parts}
        self.clusters: dict[str, TruthCluster] = {cluster.level: cluster for cluster in adventure.truth}
        self.exceptions: dict[str, list[TruthException]] = {}
        for exception in adventure.exceptions:
            self.exceptions.setdefault(exception.level, []).append(exception)
        self.images: dict[str, ImageSlot] = {slot.part: slot for slot in adventure.images}
        findings = {finding.id: finding for review in adventure.reviews for finding in review.findings}
        self.marks: dict[str, list[Finding]] = {}
        for mark in adventure.marks:
            finding = findings[mark.finding_id]
            self.marks.setdefault(finding.target.part, []).append(finding)
        self.by_type: dict[type, list[Part]] = {}
        for part in adventure.parts:
            self.by_type.setdefault(type(part), []).append(part)
        self.geography = self._geography_index()

    def _geography_index(self) -> dict[PartId | None, list[Part]]:
        top_parent = top_location_parents(self.adventure.parts)
        worlds = self.by_type.get(WorldMap, [])
        region_holder = worlds[0].id if len(worlds) == 1 else None
        index: dict[PartId | None, list[Part]] = {None: list(worlds)}
        index.setdefault(region_holder, []).extend(self.by_type.get(Region, []))
        for location in self.by_type.get(Location, []):
            assert isinstance(location, Location)
            holder = location.parent_location if location.parent_location is not None else top_parent(location.id)
            index.setdefault(holder, []).append(location)
        return index

    def document(self) -> str:
        language = self.adventure.spec.language
        return (
            "<!DOCTYPE html>\n"
            f'<html lang="{_e(language)}">\n<head>\n<meta charset="utf-8">\n'
            f"<title>{_e(self.adventure.id)}</title>\n<style>{_STYLE}</style>\n</head>\n<body>\n"
            f"<h1>{_e(self.adventure.id)}</h1>\n{self._toc()}\n{self._body()}\n</body>\n</html>\n"
        )

    def _label(self, key: str) -> str:
        return _e(self.labels[key])

    def _title(self, part: Part) -> str:
        type_label = self.labels[f"type.{_type_key(part)}"]
        name = getattr(part, "name", None)
        return f"{type_label}: {name}" if name else f"{type_label}: {part.id}"

    def _link(self, part: PartId) -> str:
        return f'<a href="#{anchor(part)}">{_e(self._title(self.parts[part]))}</a>'

    def _toc(self) -> str:
        geography = self._toc_list(None, 0)
        sections = "".join(
            f'<li><details open><summary>{self._label(f"section.{key}")}</summary><ul>'
            + "".join(f"<li>{self._link(part.id)}</li>" for part in self._parts_of(kind))
            + "</ul></details></li>"
            for key, kind in _SECTIONS
        )
        return (
            f'<nav class="toc"><h2>{self._label("document.toc")}</h2><ul>'
            f'<li><details open><summary>{self._label("section.geography")}</summary>{geography}</details></li>'
            f"{sections}</ul></nav>"
        )

    def _toc_list(self, holder: PartId | None, depth: int) -> str:
        items = []
        for part in self.geography.get(holder, ()):
            if self.geography.get(part.id):
                opened = " open" if depth < _TOC_OPEN_DEPTH else ""
                items.append(
                    f"<li><details{opened}><summary>{self._link(part.id)}</summary>"
                    f"{self._toc_list(part.id, depth + 1)}</details></li>"
                )
            else:
                items.append(f"<li>{self._link(part.id)}</li>")
        return f"<ul>{''.join(items)}</ul>"

    def _parts_of(self, kind: type) -> list[Part]:
        return self.by_type.get(kind, [])

    def _body(self) -> str:
        geography: list[str] = []

        def walk(holder: PartId | None) -> None:
            for part in self.geography.get(holder, ()):
                geography.append(self._part(part))
                walk(part.id)

        walk(None)
        blocks = [f'<section class="section"><h2>{self._label("section.geography")}</h2>{"".join(geography)}</section>']
        for key, kind in _SECTIONS:
            rendered = "".join(self._part(part) for part in self._parts_of(kind))
            blocks.append(f'<section class="section"><h2>{self._label(f"section.{key}")}</h2>{rendered}</section>')
        return "\n".join(blocks)

    def _part(self, part: Part) -> str:
        fields = "".join(
            f'<dt>{self._label(f"field.{name}")}</dt><dd>{value}</dd>' for name, value in self._fields(part)
        )
        description = getattr(part, "description", None)
        return (
            f'<article id="{anchor(part.id)}" class="part {_type_key(part)}">'
            f"<h3>{_e(self._title(part))}</h3>{self._part_marks(part, description)}{self._image(part.id)}"
            f'<dl class="fields">{fields}</dl>'
            f"{self._description(part.id, description) if description is not None else ''}"
            f"{self._truth(part.id)}</article>"
        )

    def _fields(self, part: Part) -> list[tuple[str, str]]:
        match part:
            case WorldMap():
                return [
                    ("layout", _e(part.layout)),
                    ("places", self._links(part.places)),
                    ("roads", self._list(self._road(road) for road in part.roads)),
                    ("geography", _e(part.geography)),
                ]
            case Region():
                return [("map_position", _e(part.map_position)), ("locations", self._links(part.locations))]
            case Location():
                return [
                    ("kind", self._value(f"kind.{part.kind.value}")),
                    ("weight", _e(str(part.weight))),
                    ("origin", self._value(f"origin.{part.origin.value}")),
                    ("mode", self._value(f"mode.{part.mode.value}")),
                    ("polity", self._optional_text(part.polity)),
                    ("parent_location", self._optional_link(part.parent_location)),
                    ("sub_locations", self._links(tuple(child.id for child in self.geography.get(part.id, ())))),
                    ("characteristics", self._list(f"{_e(entry.name)}: {_e(entry.value)}" for entry in part.characteristics)),
                    ("characters", self._links(part.characters)),
                    ("quests", self._links(part.quests)),
                    ("combats", self._links(part.combats)),
                    ("skirmishes", self._links(part.skirmishes)),
                    ("events", self._links(part.events)),
                    ("items", self._links(part.items)),
                ]
            case Quest():
                return [
                    ("through", self._bool(part.through)),
                    ("main_line", self._bool(part.main_line)),
                    ("weight", _e(str(part.weight))),
                    ("locations", self._links(part.locations)),
                    ("characters", self._links(part.characters)),
                    ("hooks", self._list(_e(hook) for hook in part.hooks)),
                    ("paths_and_endings", self._list(_e(path) for path in part.paths_and_endings)),
                    ("own_facts", self._items(part.own_facts)),
                ]
            case Character():
                return [
                    ("scope", self._value(f"scope.{part.scope.value}")),
                    ("appearance", _e(part.appearance)),
                    ("location", self._optional_link(part.location)),
                    ("occupation", _e(part.occupation)),
                    ("behaviour", _e(part.behaviour)),
                    ("quest_roles", self._list(f"{self._link(role.quest)}: {_e(role.role)}" for role in part.quest_roles)),
                ]
            case Combat():
                return [
                    ("location", self._link(part.location)),
                    ("place", _e(part.place)),
                    ("enemies", self._links(part.enemies)),
                    ("setup", _e(part.setup)),
                    ("quest", self._optional_link(part.quest)),
                ]
            case BestiaryEntry():
                return [
                    ("appearance", _e(part.appearance)),
                    ("behaviour", _e(part.behaviour)),
                    ("encountered_in", self._links(part.encountered_in)),
                ]
            case Item():
                return [
                    ("appearance", _e(part.appearance)),
                    ("properties", _e(part.properties)),
                    ("holder", self._optional_link(part.holder)),
                    ("quest", self._optional_link(part.quest)),
                ]
            case Event():
                return [
                    ("location", self._link(part.location)),
                    ("happening", _e(part.happening)),
                    ("affects", self._links(part.affects)),
                    ("trigger", _e(part.trigger)),
                ]

    def _road(self, road: Road) -> str:
        origin, destination = canonical(road.start, road.end)
        geometry = self.topology.roads[(origin, destination)]
        return (
            f"{self._link(origin)} → {self._link(destination)}: {_e(road.text)} "
            f"({self._road_geometry(geometry)})"
        )

    def _road_geometry(self, road: RoadGeometry) -> str:
        return (
            f'{self._label("road.direction")}: {self._label(f"compass.{road.direction.value}")}; '
            f'{self._label("road.days")}: {road.days}'
        )

    def _value(self, key: str) -> str:
        return self._label(f"value.{key}")

    def _bool(self, flag: bool | None) -> str:
        return self._value("unset" if flag is None else "yes" if flag else "no")

    def _optional_text(self, text: str | None) -> str:
        return self._value("unset") if text is None else _e(text)

    def _optional_link(self, part: PartId | None) -> str:
        return self._value("unset") if part is None else self._link(part)

    def _links(self, parts: tuple[PartId, ...]) -> str:
        return self._list(self._link(part) for part in parts)

    def _list(self, rendered: Iterable[str]) -> str:
        items = "".join(f"<li>{entry}</li>" for entry in rendered)
        return f"<ul>{items}</ul>" if items else self._value("unset")

    def _items(self, items: tuple[TruthItem, ...]) -> str:
        return self._list(f"{_e(item.key)}: {_e(item.value)}" for item in items)

    def _mark(self, finding: Finding) -> str:
        axis = "consistency" if finding.axis is FindingAxis.CONSISTENCY else "quality"
        return f'<div class="mark {axis}"><strong>{self._label(f"mark.{axis}")}</strong>: {_e(finding.text)}</div>'

    def _part_marks(self, part: Part, description: Description | None) -> str:
        def at_part(finding: Finding) -> bool:
            slot = finding.target.slot
            return slot is None or description is None or description.piece(*slot) is None

        return "".join(self._mark(finding) for finding in self.marks.get(part.id, ()) if at_part(finding))

    def _description(self, part: PartId, description: Description) -> str:
        pieces = []
        for register, audience in _PIECE_ORDER:
            piece = description.piece(register, audience)
            if piece is None:
                continue
            marks = "".join(
                self._mark(finding)
                for finding in self.marks.get(part, ())
                if finding.target.slot == (register, audience)
            )
            pieces.append(
                f'<section class="piece {audience.value} {register.value}">'
                f'<div class="piece-label">{self._label(f"piece.{audience.value}.{register.value}")}</div>'
                f"{marks}<p>{_e(piece.text)}</p></section>"
            )
        return f'<div class="description"><h4>{self._label("field.description")}</h4>{"".join(pieces)}</div>'

    def _truth(self, part: PartId) -> str:
        cluster = self.clusters.get(part)
        exceptions = self.exceptions.get(part, ())
        blocks = []
        if cluster is not None and cluster.parent is not None:
            blocks.append(f'<p>{self._label("truth.inherited_from")}: {self._link(PartId(cluster.parent))}</p>')
        if cluster is not None and cluster.items:
            blocks.append(f'<h4>{self._label("truth.own")}</h4>{self._items(cluster.items)}')
        if exceptions:
            rendered = []
            for exception in exceptions:
                warning = (
                    f' <span class="warning">{self._label("truth.canon_conflict")}</span>' if exception.canon_conflict else ""
                )
                rendered.append(
                    f"{_e(exception.item_key)}: {_e(exception.value)} "
                    f'({self._label(f"truth.source.{exception.source.value}")}){warning}'
                )
            blocks.append(f'<h4>{self._label("truth.exceptions")}</h4>{self._list(rendered)}')
        return f'<div class="truth">{"".join(blocks)}</div>' if blocks else ""

    def _image(self, part: PartId) -> str:
        slot = self.images.get(part)
        if slot is None:
            return ""
        alt = self._label("image.label")
        if slot.image_ref is not None and slot.image_ref.startswith("data:image/"):
            return f'<figure class="image"><img src="{_e(slot.image_ref)}" alt="{alt}"></figure>'
        return f'<div class="image image-placeholder">{alt}: {self._label("image.placeholder")}</div>'


_TYPE_KEYS: dict[type, str] = {
    WorldMap: "world_map",
    Region: "region",
    Location: "location",
    Quest: "quest",
    Character: "character",
    Combat: "combat",
    BestiaryEntry: "bestiary",
    Item: "item",
    Event: "event",
}


def _type_key(part: Part) -> str:
    return _TYPE_KEYS[type(part)]
