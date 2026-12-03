from dataclasses import replace

from dnd_creator.domain.truth import committed_locations
from dnd_creator.domain import (
    Adventure,
    CascadeErrorCode,
    Err,
    ExceptionSource,
    LevelId,
    Ok,
    PartId,
    ResolvedTruth,
    TruthCluster,
    TruthException,
    TruthItem,
    TruthResolver,
    base_adventure,
    divergent_quest_locations_adventure,
    effective_truth,
    quest_truth,
    wish_canon_conflict_adventure,
)

WORLD = LevelId("world")
REGION = LevelId("region-vale")
TOWN = LevelId("loc-town")
RUINS = LevelId("loc-ruins")
TAVERN = LevelId("loc-town-tavern")
QUEST = PartId("quest-star-cult")


def _resolved(adventure: Adventure, level: LevelId) -> dict[str, tuple[str, LevelId, bool]]:
    result = effective_truth(adventure, level)
    assert isinstance(result, Ok), result
    return {item.key: (item.value, item.set_by, item.via_exception is not None) for item in result.value}


def _by_key(truth: ResolvedTruth) -> dict[str, str]:
    return {item.key: item.value for item in truth}


MAP_FACTS = {
    "map.cell.region-vale": ("0,0", WORLD, False),
    "map.road.loc-ruins~loc-town": ("dir=SW;days=1", WORLD, False),
}


def test_world_has_its_own_package_and_the_skeleton_facts() -> None:
    assert _resolved(base_adventure(), WORLD) == {"magic": ("common", WORLD, False), **MAP_FACTS}


def test_location_inherits_whole_chain_and_own_kind_weight() -> None:
    assert _resolved(base_adventure(), TOWN) == {
        "magic": ("common", WORLD, False),
        **MAP_FACTS,
        "climate": ("cold and misty", REGION, False),
        "language": ("elvish", REGION, False),
        "kind": ("settlement", TOWN, False),
        "weight": ("2", TOWN, False),
        "population": ("elves only", TOWN, False),
        "rule": ("magocracy", TOWN, False),
    }


def test_owner_example_sub_location_exception_replaces_one_item_only() -> None:
    resolved = _resolved(base_adventure(), TAVERN)
    assert resolved["population"] == ("elves and one gnome", TAVERN, True)
    assert resolved["weight"] == ("1", TAVERN, True)
    assert resolved["rule"] == ("magocracy", TOWN, False)
    assert resolved["kind"] == ("settlement", TOWN, False)
    assert resolved["climate"] == ("cold and misty", REGION, False)
    assert resolved["magic"] == ("common", WORLD, False)
    assert len(resolved) == 7 + len(MAP_FACTS)


def test_exception_keeps_its_source_record() -> None:
    result = effective_truth(base_adventure(), TAVERN)
    assert isinstance(result, Ok)
    population = next(item for item in result.value if item.key == "population")
    assert population.via_exception is not None
    assert population.via_exception.source is ExceptionSource.MASTER_DECLARED
    assert population.via_exception.canon_conflict is False


def test_wish_exception_with_canon_conflict() -> None:
    result = effective_truth(wish_canon_conflict_adventure(), TAVERN)
    assert isinstance(result, Ok)
    rule = next(item for item in result.value if item.key == "rule")
    assert rule.value == "ruled by the gnome elders"
    assert rule.set_by == TAVERN
    assert rule.via_exception is not None
    assert rule.via_exception.source is ExceptionSource.WISH
    assert rule.via_exception.canon_conflict is True


def test_quest_keeps_each_location_scope_and_own_facts() -> None:
    result = quest_truth(divergent_quest_locations_adventure(), QUEST)
    assert isinstance(result, Ok), result
    per_location = dict(result.value.per_location)
    assert tuple(per_location) == (PartId("loc-town"), PartId("loc-ruins"))
    assert _by_key(per_location[PartId("loc-town")])["rule"] == "magocracy"
    assert _by_key(per_location[PartId("loc-ruins")])["rule"] == "anarchy"
    assert result.value.own_facts == (TruthItem("cult_leader", "the archmage"),)


def _with_cluster(level: LevelId, **changes: object) -> Adventure:
    adventure = base_adventure()
    truth = tuple(replace(c, **changes) if c.level == level else c for c in adventure.truth)
    return replace(adventure, truth=truth)


def test_unexcepted_override_is_an_error() -> None:
    adventure = _with_cluster(TOWN, items=(TruthItem("climate", "hot"),))
    result = effective_truth(adventure, TOWN)
    assert isinstance(result, Err)
    assert result.error.code is CascadeErrorCode.UNEXCEPTED_OVERRIDE
    assert result.error.level == TOWN


def test_equal_value_restated_is_harmless() -> None:
    adventure = _with_cluster(TOWN, items=(TruthItem("climate", "cold and misty"),))
    assert _resolved(adventure, TOWN)["climate"] == ("cold and misty", REGION, False)


def test_sub_location_weight_differing_without_exception_is_an_error() -> None:
    adventure = base_adventure()
    adventure = replace(adventure, exceptions=tuple(e for e in adventure.exceptions if e.item_key != "weight"))
    result = effective_truth(adventure, TAVERN)
    assert isinstance(result, Err)
    assert result.error.code is CascadeErrorCode.UNEXCEPTED_OVERRIDE


def test_wish_exception_may_set_location_weight() -> None:
    adventure = base_adventure()
    exceptions = tuple(
        replace(e, source=ExceptionSource.WISH) if e.item_key == "weight" else e for e in adventure.exceptions
    )
    result = effective_truth(replace(adventure, exceptions=exceptions), TAVERN)
    assert isinstance(result, Ok)
    weight = next(item for item in result.value if item.key == "weight")
    assert weight.via_exception is not None and weight.via_exception.source is ExceptionSource.WISH


def test_two_exceptions_on_one_key_at_one_level_is_an_error() -> None:
    adventure = base_adventure()
    population = next(e for e in adventure.exceptions if e.item_key == "population")
    twice = replace(adventure, exceptions=(*adventure.exceptions, replace(population, value="gnomes only")))
    result = effective_truth(twice, TAVERN)
    assert isinstance(result, Err)
    assert result.error.code is CascadeErrorCode.DUPLICATE_EXCEPTION
    assert result.error.level == TAVERN


def test_cluster_item_and_exception_on_one_key_at_one_level_exception_wins() -> None:
    adventure = _with_cluster(TAVERN, items=(TruthItem("population", "dwarves"),))
    assert _resolved(adventure, TAVERN)["population"] == ("elves and one gnome", TAVERN, True)


def test_location_cluster_kind_differing_from_field_is_an_error() -> None:
    result = effective_truth(_with_cluster(TOWN, items=(TruthItem("kind", "adventure"),)), TOWN)
    assert isinstance(result, Err)
    assert result.error.code is CascadeErrorCode.UNEXCEPTED_OVERRIDE


def test_dangling_parent_and_unknown_level() -> None:
    dangling = effective_truth(_with_cluster(REGION, parent=LevelId("nowhere")), TOWN)
    assert isinstance(dangling, Err)
    assert dangling.error.code is CascadeErrorCode.DANGLING_REF
    unknown = effective_truth(base_adventure(), LevelId("nowhere"))
    assert isinstance(unknown, Err)
    assert unknown.error.code is CascadeErrorCode.DANGLING_REF


def test_dangling_quest_and_quest_location() -> None:
    missing = quest_truth(base_adventure(), PartId("quest-none"))
    assert isinstance(missing, Err)
    assert missing.error.code is CascadeErrorCode.DANGLING_REF
    adventure = base_adventure()
    adventure = replace(adventure, truth=tuple(c for c in adventure.truth if c.level != RUINS))
    broken = quest_truth(adventure, QUEST)
    assert isinstance(broken, Err)
    assert broken.error.code is CascadeErrorCode.DANGLING_REF
    base = base_adventure()
    no_part = replace(base, parts=tuple(p for p in base.parts if p.id != RUINS))
    assert isinstance(quest_truth(no_part, QUEST), Err)
    quests = tuple(replace(p, locations=(REGION,)) if p.id == QUEST else p for p in base.parts)
    region_as_location = quest_truth(replace(base, parts=quests), QUEST)
    assert isinstance(region_as_location, Err)
    assert region_as_location.error.code is CascadeErrorCode.DANGLING_REF


def test_parent_loop_is_a_cycle() -> None:
    result = effective_truth(_with_cluster(WORLD, parent=TOWN), TAVERN)
    assert isinstance(result, Err)
    assert result.error.code is CascadeErrorCode.CYCLE
    self_loop = replace(base_adventure(), truth=(TruthCluster(WORLD, WORLD, ()),))
    assert isinstance(effective_truth(self_loop, WORLD), Err)


def test_resolver_answers_like_module_functions() -> None:
    adventure = divergent_quest_locations_adventure()
    resolver = TruthResolver(adventure, committed_locations(adventure))
    for level in (WORLD, REGION, TOWN, TAVERN):
        assert resolver.effective_truth(level) == effective_truth(adventure, level)
    assert resolver.quest_truth(QUEST) == quest_truth(adventure, QUEST)


def test_resolver_with_replaced_cluster_matches_full_rebuild_and_leaves_original() -> None:
    adventure = base_adventure()
    resolver = TruthResolver(adventure, committed_locations(adventure))
    region = next(cluster for cluster in adventure.truth if cluster.level == REGION)
    changed = replace(region, items=(*region.items, TruthItem("currency", "silver")))
    rebuilt = replace(adventure, truth=tuple(changed if c.level == REGION else c for c in adventure.truth))
    updated = resolver.with_cluster(changed)
    assert updated.effective_truth(TAVERN) == effective_truth(rebuilt, TAVERN)
    updated_tavern = updated.effective_truth(TAVERN)
    assert isinstance(updated_tavern, Ok) and _by_key(updated_tavern.value)["currency"] == "silver"
    assert resolver.effective_truth(TAVERN) == effective_truth(adventure, TAVERN)


def test_resolver_with_cluster_reports_errors_the_update_introduces() -> None:
    adventure = base_adventure()
    region = next(cluster for cluster in adventure.truth if cluster.level == REGION)
    looped = TruthResolver(adventure, committed_locations(adventure)).with_cluster(replace(region, parent=TOWN)).effective_truth(TAVERN)
    assert isinstance(looped, Err) and looped.error.code is CascadeErrorCode.CYCLE
    added = TruthResolver(adventure, committed_locations(adventure)).with_cluster(TruthCluster(LevelId("nowhere"), WORLD, ()))
    unknown = added.effective_truth(LevelId("nowhere"))
    assert isinstance(unknown, Err) and unknown.error.code is CascadeErrorCode.DANGLING_REF


def test_resolver_with_cluster_adds_missing_cluster_for_existing_part() -> None:
    adventure = base_adventure()
    tavern = next(cluster for cluster in adventure.truth if cluster.level == TAVERN)
    without = replace(adventure, truth=tuple(c for c in adventure.truth if c.level != TAVERN))
    resolver = TruthResolver(without, committed_locations(without))
    assert isinstance(resolver.effective_truth(TAVERN), Err)
    assert resolver.with_cluster(tavern).effective_truth(TAVERN) == effective_truth(adventure, TAVERN)


def test_resolver_is_frozen() -> None:
    resolver = TruthResolver(base_adventure(), committed_locations(base_adventure()))
    try:
        resolver._clusters = {}  # type: ignore[misc]
    except AttributeError:
        return
    raise AssertionError("resolver accepted attribute assignment")


def test_resolver_rebuilt_after_growth_matches_fresh_build_of_final() -> None:
    final = base_adventure()
    partial = replace(
        final,
        parts=tuple(p for p in final.parts if p.id != TAVERN),
        truth=tuple(c for c in final.truth if c.level != TAVERN),
        exceptions=(),
    )
    early = TruthResolver(partial, committed_locations(partial))
    assert early.effective_truth(TOWN) == effective_truth(final, TOWN)
    assert isinstance(early.effective_truth(TAVERN), Err)
    grown = TruthResolver(final, committed_locations(final))
    fresh = TruthResolver(base_adventure(), committed_locations(base_adventure()))
    for level in (WORLD, REGION, TOWN, RUINS, TAVERN):
        assert grown.effective_truth(level) == fresh.effective_truth(level)
    assert grown.quest_truth(QUEST) == fresh.quest_truth(QUEST)


def test_world_level_map_exception_resolves_through_the_cascade() -> None:
    base = base_adventure()
    exception = TruthException(WORLD, "map.road.loc-ruins~loc-town", "none", ExceptionSource.WISH, False)
    adventure = replace(base, exceptions=(*base.exceptions, exception))
    assert _resolved(adventure, TOWN)["map.road.loc-ruins~loc-town"] == ("none", WORLD, True)


def test_with_cluster_keeps_the_skeleton_facts() -> None:
    resolver = TruthResolver(base_adventure(), committed_locations(base_adventure())).with_cluster(TruthCluster(WORLD, None, (TruthItem("magic", "rare"),)))
    result = resolver.effective_truth(WORLD)
    assert isinstance(result, Ok)
    assert {item.key for item in result.value} == {"magic", *MAP_FACTS}


def test_resolved_neighbours_follow_a_moved_cell() -> None:
    from dnd_creator.domain.fixtures import fixture_skeleton

    other = PartId("region-far")
    base = base_adventure()
    adventure = replace(base, skeleton=fixture_skeleton("adv-base", {PartId(REGION): (), other: ()}))
    assert _resolved(adventure, WORLD)["map.neighbour.region-far~region-vale"] == ("yes", WORLD, False)
    moved = TruthException(WORLD, "map.cell.region-far", "9,9", ExceptionSource.WISH, False)
    keys = _resolved(replace(adventure, exceptions=(*base.exceptions, moved)), WORLD)
    assert "map.neighbour.region-far~region-vale" not in keys


def test_malformed_map_exception_is_a_cascade_error_not_a_fallback() -> None:
    base = base_adventure()
    exception = TruthException(WORLD, "map.cell.region-vale", "far away", ExceptionSource.WISH, False)
    result = effective_truth(replace(base, exceptions=(*base.exceptions, exception)), TOWN)
    assert isinstance(result, Err)
    assert result.error.code is CascadeErrorCode.MAP_TOPOLOGY_INVALID
    assert result.error.level == WORLD
