import re
from dataclasses import replace
from html.parser import HTMLParser

import pytest

from dnd_creator.domain import (
    Adventure,
    Audience,
    ContentPiece,
    CriticReview,
    Description,
    DocumentMark,
    Err,
    Finding,
    FindingAxis,
    ImageSlot,
    Location,
    LocationCharacteristic,
    LocationKind,
    MarkTarget,
    Ok,
    OrderType,
    Origin,
    PartId,
    PartOrder,
    Register,
    TruthCluster,
    ViolationCode,
    base_adventure,
    contradiction_adventure,
    no_location_images_adventure,
    quality_finding_adventure,
    wish_canon_conflict_adventure,
)
from dnd_creator.domain.skeleton import Compass, effective_topology
from dnd_creator.domain.truth import ExceptionSource, LevelId, TruthException
from dnd_creator.render import RenderError, RenderErrorCode, anchor, render_html
from dnd_creator.render.labels import LABELS

TOWN = PartId("loc-town")
RUINS = PartId("loc-ruins")
TAVERN = PartId("loc-town-tavern")
BEAST = PartId("beast-star-wraith")
COMBAT = PartId("combat-ruins-gate")
CHARACTER = PartId("char-archmage")


class _Collector(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.ids: list[str] = []
        self.hrefs: list[str] = []
        self.srcs: list[str] = []
        self.tags: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.tags.append(tag)
        for name, value in attrs:
            if name == "id" and value is not None:
                self.ids.append(value)
            if name == "href" and value is not None:
                self.hrefs.append(value)
            if name == "src" and value is not None:
                self.srcs.append(value)


def _ok(adventure: Adventure) -> str:
    match render_html(adventure):
        case Ok(value=document):
            return document
        case Err(error=error):
            pytest.fail(f"render failed: {error}")


def _parse(document: str) -> _Collector:
    collector = _Collector()
    collector.feed(document)
    return collector


def _section(document: str, part: PartId) -> str:
    start = document.index(f'<article id="{anchor(part)}"')
    return document[start : document.index("</article>", start)]


def _toc(document: str) -> str:
    return document[document.index('<nav class="toc">') : document.index("</nav>")]


def _with_location_part(adventure: Adventure, location: Location) -> Adventure:
    return replace(
        adventure,
        parts=(*adventure.parts, location),
        truth=(*adventure.truth, TruthCluster(LevelId(location.id), LevelId(location.parent_location), ())),
        images=(*adventure.images, ImageSlot(location.id, None)),
    )


def _sub(location_id: str, parent: PartId, name: str) -> Location:
    return Location(
        id=PartId(location_id),
        name=name,
        kind=LocationKind.SETTLEMENT,
        weight=1,
        description=Description(
            lyrical_players=ContentPiece(f"{name} for players"),
            functional_master=ContentPiece(f"{name} for master"),
        ),
        characteristics=(LocationCharacteristic("size", "tiny"),),
        origin=Origin.GENERATED,
        parent_location=parent,
    )


def _deep_adventure() -> Adventure:
    base = base_adventure()
    cellar = _sub("loc-tavern-cellar", TAVERN, "Cellar")
    vault = _sub("loc-cellar-vault", cellar.id, "Vault")
    adventure = _with_location_part(_with_location_part(base, cellar), vault)
    order = tuple(
        PartOrder(OrderType.SUB_LOCATION, 3) if entry.part_type == OrderType.SUB_LOCATION else entry
        for entry in base.spec.order
    )
    return replace(adventure, spec=replace(base.spec, order=order))


def test_document_is_self_contained_html5() -> None:
    document = _ok(base_adventure())
    assert document.startswith("<!DOCTYPE html>")
    assert '<html lang="ru">' in document
    assert "<style>" in document
    collector = _parse(document)
    assert "script" not in collector.tags
    assert "link" not in collector.tags
    assert not re.search(r"https?://", document)


def test_every_part_has_anchor_and_toc_entry() -> None:
    adventure = base_adventure()
    document = _ok(adventure)
    ids = _parse(document).ids
    toc = _toc(document)
    for part in adventure.parts:
        assert ids.count(anchor(part.id)) == 1
        assert f'href="#{anchor(part.id)}"' in toc


def test_anchor_mapping_is_safe_and_deterministic() -> None:
    assert anchor(PartId("loc-town_1")) == "p-loc-town_5f_1"
    assert anchor(PartId("a b.c")) == "p-a_20_b_2e_c"
    assert anchor(PartId('x"<')) == "p-x_22__3c_"


def test_anchor_mapping_is_injective() -> None:
    assert anchor(PartId("a b")) == "p-a_20_b"
    assert anchor(PartId("a_20b")) == "p-a_5f_20b"
    assert anchor(PartId("a b")) != anchor(PartId("a_20b"))
    assert anchor(PartId("a_20_b")) == "p-a_5f_20_5f_b"
    assert anchor(PartId(" 0")) != anchor(PartId("\u0200"))


def test_all_links_resolve() -> None:
    for adventure in (_deep_adventure(), contradiction_adventure(), no_location_images_adventure()):
        collector = _parse(_ok(adventure))
        targets = set(collector.ids)
        assert collector.hrefs
        for href in collector.hrefs:
            assert href.startswith("#")
            assert href[1:] in targets


def test_toc_nests_world_region_locations_and_sub_locations_at_any_depth() -> None:
    toc = _toc(_ok(_deep_adventure()))
    order = [toc.index(f'href="#{anchor(PartId(part))}"') for part in (
        "world", "region-vale", "loc-town", "loc-town-tavern", "loc-tavern-cellar", "loc-cellar-vault", "loc-ruins",
    )]
    assert order == sorted(order)
    vault = toc.index(f'href="#{anchor(PartId("loc-cellar-vault"))}"')
    assert toc[:vault].count("<ul") - toc[:vault].count("</ul>") >= 5
    assert "<details" in toc
    sections = [toc.index(LABELS["ru"][key]) for key in (
        "section.quests", "section.characters", "section.combats", "section.bestiary", "section.items", "section.events",
    )]
    assert sections == sorted(sections)


def test_same_location_template_at_every_depth() -> None:
    document = _ok(_deep_adventure())
    town = _section(document, TOWN)
    vault = _section(document, PartId("loc-cellar-vault"))
    labels = LABELS["ru"]
    for key in ("field.kind", "field.weight", "field.origin", "field.characteristics", "field.parent_location"):
        assert labels[key] in town
        assert labels[key] in vault
    assert f'href="#{anchor(PartId("loc-tavern-cellar"))}"' in vault


def test_cross_references_are_links() -> None:
    document = _ok(base_adventure())
    combat = _section(document, COMBAT)
    assert f'href="#{anchor(BEAST)}"' in combat
    assert f'href="#{anchor(RUINS)}"' in combat
    character = _section(document, CHARACTER)
    assert f'href="#{anchor(TOWN)}"' in character


def test_skirmishes_link_to_bestiary_and_encountered_in_resolves_locations() -> None:
    document = _ok(base_adventure())
    ruins = _section(document, RUINS)
    assert LABELS["ru"]["field.skirmishes"] in ruins
    assert f'href="#{anchor(BEAST)}"' in ruins
    beast = _section(document, BEAST)
    assert f'href="#{anchor(COMBAT)}"' in beast
    assert f'href="#{anchor(RUINS)}"' in beast


def test_description_pieces_labelled_master_distinct() -> None:
    town = _section(_ok(base_adventure()), TOWN)
    labels = LABELS["ru"]
    assert 'class="piece players lyrical"' in town
    assert 'class="piece master functional"' in town
    assert labels["piece.players.lyrical"] in town
    assert labels["piece.master.functional"] in town
    assert labels["piece.master.lyrical"] not in town
    assert labels["piece.players.functional"] not in town


def test_contradiction_mark_at_its_piece() -> None:
    ruins = _section(_ok(contradiction_adventure()), RUINS)
    piece_start = ruins.index('class="piece master functional"')
    piece = ruins[piece_start : ruins.index("</section>", piece_start)]
    assert LABELS["ru"]["mark.consistency"] in piece
    assert "yet the cult meets there nightly" in piece


def test_quality_mark_label_and_part_level_when_piece_absent() -> None:
    base = quality_finding_adventure()
    assert base.marks == ()
    assert LABELS["ru"]["mark.quality"] not in _ok(base)
    finding = Finding(
        id="finding-absent-piece",
        target=MarkTarget(TOWN, (Register.LYRICAL, Audience.MASTER)),
        axis=FindingAxis.QUALITY,
        code="thin",
        text="Master mood is missing.",
    )
    whole = Finding(id="finding-whole", target=MarkTarget(TOWN, None), axis=FindingAxis.QUALITY, code="x", text="Whole part.")
    adventure = replace(
        base,
        reviews=(CriticReview(TOWN, (*base.reviews[0].findings, finding, whole)),),
        marks=(DocumentMark("finding-quality"), DocumentMark(finding.id), DocumentMark(whole.id)),
    )
    town = _section(_ok(adventure), TOWN)
    first_piece = town.index('class="piece')
    assert town.index("Master mood is missing.") < first_piece
    assert town.index("Whole part.") < first_piece
    piece = town[town.index('class="piece players lyrical"') :]
    assert "too short to read aloud" in piece[: piece.index("</section>")]
    assert town.count(LABELS["ru"]["mark.quality"]) == 3


def test_truth_at_its_level_and_canon_conflict_warning() -> None:
    document = _ok(wish_canon_conflict_adventure())
    town = _section(document, TOWN)
    assert "magocracy" in town
    assert "cold and misty" not in town
    region = _section(document, PartId("region-vale"))
    assert "cold and misty" in region
    tavern = _section(document, TAVERN)
    assert "elves and one gnome" in tavern
    assert "ruled by the gnome elders" in tavern
    assert tavern.count(LABELS["ru"]["truth.canon_conflict"]) == 1
    assert LABELS["ru"]["truth.canon_conflict"] not in _ok(base_adventure())


def test_images_placeholder_and_embedded() -> None:
    data = "data:image/png;base64,iVBORw0KGgo="
    base = base_adventure()
    adventure = replace(
        base, images=tuple(ImageSlot(slot.part, data) if slot.part == TOWN else slot for slot in base.images)
    )
    document = _ok(adventure)
    assert _parse(document).srcs == [data]
    assert LABELS["ru"]["image.placeholder"] in _section(document, RUINS)
    assert "<img" in _section(document, TOWN)


def test_no_image_block_without_slot() -> None:
    document = _ok(no_location_images_adventure())
    for location in (TOWN, RUINS, TAVERN):
        section = _section(document, location)
        assert 'class="image' not in section
    assert LABELS["ru"]["image.placeholder"] in _section(document, CHARACTER)
    assert 'class="image' not in _section(document, PartId("region-vale"))


def test_text_and_attributes_escaped() -> None:
    base = base_adventure()
    evil = '<script>alert("x")</script>&'
    parts = tuple(replace(part, name=evil) if part.id == TOWN else part for part in base.parts)
    images = tuple(ImageSlot(slot.part, 'data:image/png;base64,"><b>') if slot.part == RUINS else slot for slot in base.images)
    document = _ok(replace(base, parts=parts, images=images))
    assert "<script>" not in document
    assert "&lt;script&gt;alert(&quot;x&quot;)&lt;/script&gt;&amp;" in document
    assert '"><b>' not in document
    assert "<b>" not in document


def test_invalid_adventure_is_err_with_violations() -> None:
    base = base_adventure()
    adventure = replace(base, marks=(DocumentMark("no-such-finding"),), images=base.images[:-1])
    match render_html(adventure):
        case Err(error=RenderError(code=RenderErrorCode.INVALID_ADVENTURE, violations=violations)):
            assert ViolationCode.IMAGE_SLOTS_MISMATCH in {violation.code for violation in violations}
        case other:
            pytest.fail(f"expected invalid_adventure, got {other}")


def test_language_tag_normalised_and_english_labels() -> None:
    base = base_adventure()
    document = _ok(replace(base, spec=replace(base.spec, language="ru-RU")))
    assert '<html lang="ru-RU">' in document
    assert LABELS["ru"]["section.quests"] in document
    english = _ok(replace(base, spec=replace(base.spec, language="EN")))
    assert LABELS["en"]["section.quests"] in english


def test_unsupported_language_is_err() -> None:
    base = base_adventure()
    match render_html(replace(base, spec=replace(base.spec, language="de-DE"))):
        case Err(error=RenderError(code=RenderErrorCode.UNSUPPORTED_LANGUAGE)):
            pass
        case other:
            pytest.fail(f"expected unsupported_language, got {other}")


def test_label_sets_have_same_keys() -> None:
    assert set(LABELS) == {"ru", "en"}
    assert set(LABELS["ru"]) == set(LABELS["en"])


def test_deterministic() -> None:
    for adventure in (base_adventure(), contradiction_adventure(), _deep_adventure()):
        assert _ok(adventure) == _ok(adventure)


def test_inherited_truth_reachable_via_parent_link() -> None:
    document = _ok(base_adventure())
    label = LABELS["ru"]["truth.inherited_from"]
    town_truth = _section(document, TOWN).split('class="truth"', 1)[1]
    assert label in town_truth
    assert f'href="#{anchor(PartId("region-vale"))}"' in town_truth
    region_truth = _section(document, PartId("region-vale")).split('class="truth"', 1)[1]
    assert f'href="#{anchor(PartId("world"))}"' in region_truth
    assert label not in _section(document, PartId("world"))


WORLD = PartId("world")
ROAD_KEY = "map.road.loc-ruins~loc-town"


def _road_line(document: str, language: str) -> str:
    world = _section(document, WORLD)
    start = world.index(LABELS[language]["field.roads"])
    return world[start : world.index("</dd>", start)]


def test_roads_show_direction_and_days_from_effective_topology() -> None:
    base = base_adventure()
    match effective_topology(base.skeleton, (), ()):
        case Ok(value=topology):
            geometry = topology.roads[(RUINS, TOWN)]
        case other:
            pytest.fail(f"topology failed: {other}")
    for language in ("ru", "en"):
        roads = _road_line(_ok(replace(base, spec=replace(base.spec, language=language))), language)
        labels = LABELS[language]
        assert f"{labels['road.direction']}: {labels[f'compass.{geometry.direction.value}']}" in roads
        assert f"{labels['road.days']}: {geometry.days}" in roads
        assert f'href="#{anchor(RUINS)}"' in roads.split("→")[0]
        assert f'href="#{anchor(TOWN)}"' in roads.split("→")[1]


def test_overridden_road_rendered_with_exception_geometry() -> None:
    base = base_adventure()
    override = TruthException(LevelId(WORLD), ROAD_KEY, "dir=NW;days=40", ExceptionSource.MASTER_DECLARED, False)
    for language in ("ru", "en"):
        adventure = replace(base, exceptions=(*base.exceptions, override), spec=replace(base.spec, language=language))
        roads = _road_line(_ok(adventure), language)
        labels = LABELS[language]
        assert f"{labels['road.direction']}: {labels['compass.NW']}" in roads
        assert f"{labels['road.days']}: 40" in roads


def test_every_compass_point_has_labels() -> None:
    for language in ("ru", "en"):
        assert all(LABELS[language][f"compass.{point.value}"] for point in Compass)
