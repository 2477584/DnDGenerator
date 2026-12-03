from dataclasses import replace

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
    OrderType,
    Origin,
    PartId,
    PartOrder,
    Quest,
    QuestRole,
    Region,
    Register,
    Road,
    WorldMap,
    Wish,
)
from dnd_creator.domain.result import Ok
from dnd_creator.domain.skeleton import MapSkeleton, build_skeleton, skeleton_seed
from dnd_creator.domain.truth import (
    ExceptionSource,
    LevelId,
    TruthCluster,
    TruthException,
    TruthItem,
)

WORLD = PartId("world")
REGION = PartId("region-vale")
TOWN = PartId("loc-town")
RUINS = PartId("loc-ruins")
TAVERN = PartId("loc-town-tavern")
QUEST = PartId("quest-star-cult")
CHARACTER = PartId("char-archmage")
COMBAT = PartId("combat-ruins-gate")
BEAST = PartId("beast-star-wraith")
ITEM = PartId("item-star-lens")
EVENT = PartId("event-eclipse")


def _two_sided(players: str, master: str) -> Description:
    return Description(
        lyrical_players=ContentPiece(players),
        functional_master=ContentPiece(master),
    )


def fixture_skeleton(adventure_id: str, locations_by_region: dict[PartId, tuple[PartId, ...]]) -> MapSkeleton:
    built = build_skeleton(skeleton_seed(adventure_id), locations_by_region)
    assert isinstance(built, Ok), built
    return built.value


def base_spec() -> AdventureSpec:
    return AdventureSpec(
        language="ru",
        order=(
            PartOrder(OrderType.LOCATION, 2),
            PartOrder(OrderType.SUB_LOCATION, 1),
            PartOrder(OrderType.QUEST, 1),
        ),
        image_requests=(CHARACTER,),
    )


def base_adventure() -> Adventure:
    parts = (
        WorldMap(
            id=WORLD,
            layout="The vale lies in the west; the town at its mouth, the ruins upstream.",
            places=(REGION, TOWN, RUINS),
            roads=(Road(TOWN, RUINS, "River path, one day on foot"),),
            geography="River valley between two mountain ridges",
        ),
        Region(
            id=REGION,
            name="Star Vale",
            map_position="west",
            locations=(TOWN, RUINS),
            description=_two_sided("Cold mists and quiet elven folk.", "A star cult spreads through the vale."),
        ),
        Location(
            id=TOWN,
            name="Lumen",
            kind=LocationKind.SETTLEMENT,
            weight=2,
            description=_two_sided("White towers over the river.", "The council is ruled by mages."),
            characteristics=(LocationCharacteristic("size", "small town"),),
            origin=Origin.GENERATED,
            characters=(CHARACTER,),
            quests=(QUEST,),
            events=(EVENT,),
        ),
        Location(
            id=RUINS,
            name="Fallen Observatory",
            kind=LocationKind.ADVENTURE,
            weight=3,
            description=_two_sided("Broken domes under the stars.", "A hidden entrance below the dais."),
            characteristics=(LocationCharacteristic("danger", "high"),),
            origin=Origin.GENERATED,
            quests=(QUEST,),
            combats=(COMBAT,),
            items=(ITEM,),
            skirmishes=(BEAST,),
        ),
        Location(
            id=TAVERN,
            name="The Gnome's Kettle",
            kind=LocationKind.SETTLEMENT,
            weight=1,
            description=_two_sided("A warm, low-ceilinged tavern.", "Run by the only gnome in town."),
            characteristics=(LocationCharacteristic("size", "one room"),),
            origin=Origin.POOL,
            parent_location=TOWN,
        ),
        Quest(
            id=QUEST,
            through=True,
            main_line=True,
            weight=3,
            description=_two_sided("Lights in the ruins at night.", "The archmage leads the cult."),
            locations=(TOWN, RUINS),
            characters=(CHARACTER,),
            hooks=("Townsfolk speak of lights over the ruins.",),
            paths_and_endings=(
                "Expose the archmage before the council: the cult is broken.",
                "Fail to reach the dais by the eclipse: the archmage completes the ritual.",
            ),
            own_facts=(TruthItem("cult_leader", "the archmage"),),
        ),
        Character(
            id=CHARACTER,
            scope=CharacterScope.KEY,
            appearance="Tall elf in a silver robe",
            location=TOWN,
            occupation="Head of the council",
            behaviour="Courteous, evasive",
            quest_roles=(QuestRole(QUEST, "main villain"),),
            description=_two_sided("A soft-spoken elder.", "Secret leader of the star cult."),
        ),
        Combat(
            id=COMBAT,
            location=RUINS,
            place="Observatory gate",
            enemies=(BEAST,),
            setup="Wraiths drift out of the dome at dusk.",
            quest=QUEST,
            description=_two_sided("Pale shapes in the dusk.", "The wraiths flee from lens light."),
        ),
        BestiaryEntry(
            id=BEAST,
            name="Star wraith",
            appearance="Pale glimmering shade",
            behaviour="Circles its prey, flees bright light",
            encountered_in=(COMBAT, RUINS),
        ),
        Item(
            id=ITEM,
            name="Star lens",
            appearance="Cracked crystal disc",
            properties="Focuses starlight into a burning beam",
            holder=RUINS,
            quest=QUEST,
            description=_two_sided("A disc that hums at night.", "Key to the ritual."),
        ),
        Event(
            id=EVENT,
            name="Eclipse",
            location=TOWN,
            happening="The sky darkens and the cult gathers openly.",
            affects=(CHARACTER, QUEST),
            trigger="When the party first visits the ruins",
            description=_two_sided("The sun turns black.", "The cult reveals itself."),
        ),
    )
    truth = (
        TruthCluster(LevelId(WORLD), None, (TruthItem("magic", "common"),)),
        TruthCluster(
            LevelId(REGION),
            LevelId(WORLD),
            (TruthItem("climate", "cold and misty"), TruthItem("language", "elvish")),
        ),
        TruthCluster(
            LevelId(TOWN),
            LevelId(REGION),
            (TruthItem("population", "elves only"), TruthItem("rule", "magocracy")),
        ),
        TruthCluster(LevelId(RUINS), LevelId(REGION), (TruthItem("haunted", "yes"),)),
        TruthCluster(LevelId(TAVERN), LevelId(TOWN), ()),
    )
    exceptions = (
        TruthException(
            level=LevelId(TAVERN),
            item_key="population",
            value="elves and one gnome",
            source=ExceptionSource.MASTER_DECLARED,
            canon_conflict=False,
        ),
        TruthException(
            level=LevelId(TAVERN),
            item_key="weight",
            value="1",
            source=ExceptionSource.MASTER_DECLARED,
            canon_conflict=False,
        ),
    )
    return Adventure(
        id=AdventureId("adv-base"),
        spec=base_spec(),
        parts=parts,
        truth=truth,
        exceptions=exceptions,
        reviews=(),
        marks=(),
        master_attempts_left=3,
        images=tuple(ImageSlot(part, None) for part in (TOWN, RUINS, TAVERN, CHARACTER)),
        skeleton=fixture_skeleton("adv-base", {REGION: (TOWN, RUINS)}),
    )


def contradiction_adventure() -> Adventure:
    finding = Finding(
        id="finding-contradiction",
        target=MarkTarget(RUINS, (Register.FUNCTIONAL, Audience.MASTER)),
        axis=FindingAxis.CONSISTENCY,
        code="contradiction",
        text="The ruins claim to be uninhabited, yet the cult meets there nightly.",
    )
    return replace(
        base_adventure(),
        id=AdventureId("adv-contradiction"),
        reviews=(CriticReview(RUINS, (finding,)),),
        marks=(DocumentMark(finding.id),),
        master_attempts_left=0,
    )


def quality_finding_adventure() -> Adventure:
    finding = Finding(
        id="finding-quality",
        target=MarkTarget(TOWN, (Register.LYRICAL, Audience.PLAYERS)),
        axis=FindingAxis.QUALITY,
        code="flat_prose",
        text="The town description is too short to read aloud.",
    )
    return replace(
        base_adventure(),
        id=AdventureId("adv-quality"),
        reviews=(CriticReview(TOWN, (finding,)),),
    )


def explicit_zero_order_adventure() -> Adventure:
    base = base_adventure()
    spec = replace(base.spec, order=(*base.spec.order, PartOrder(OrderType.EVENT, 0)))
    town = next(part for part in base.parts if part.id == TOWN)
    assert isinstance(town, Location)
    parts = tuple(
        replace(town, events=()) if part.id == TOWN else part
        for part in base.parts
        if not isinstance(part, Event)
    )
    return replace(base, id=AdventureId("adv-zero-events"), spec=spec, parts=parts)


def wish_canon_conflict_adventure() -> Adventure:
    base = base_adventure()
    wish = Wish(id="wish-gnome-quarter", target=TAVERN, text="The tavern is a whole gnome quarter.")
    canon = Canon(id="canon-town-magocracy", target=TOWN, text="The town and everything in it is ruled by mages.")
    exception = TruthException(
        level=LevelId(TAVERN),
        item_key="rule",
        value="ruled by the gnome elders",
        source=ExceptionSource.WISH,
        canon_conflict=True,
    )
    return replace(
        base,
        id=AdventureId("adv-wish-conflict"),
        spec=replace(base.spec, wishes=(wish,), canon=(canon,)),
        exceptions=(*base.exceptions, exception),
    )


def divergent_quest_locations_adventure() -> Adventure:
    base = base_adventure()
    truth = tuple(
        replace(cluster, items=(*cluster.items, TruthItem("rule", "anarchy")))
        if cluster.level == RUINS
        else cluster
        for cluster in base.truth
    )
    return replace(base, id=AdventureId("adv-divergent-quest"), truth=truth)


def no_location_images_adventure() -> Adventure:
    base = base_adventure()
    return replace(
        base,
        id=AdventureId("adv-no-location-images"),
        spec=replace(base.spec, location_images=False),
        images=tuple(ImageSlot(part, None) for part in base.spec.image_requests),
    )
