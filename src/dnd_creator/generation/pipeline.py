from collections.abc import Callable
from dataclasses import dataclass, field, replace
from uuid import uuid4

from dnd_creator.domain.generator import GenerationError
from dnd_creator.domain.model import (
    Adventure,
    AdventureId,
    AdventureSpec,
    BestiaryEntry,
    Character,
    Canon,
    Combat,
    CriticReview,
    Event,
    Item,
    Location,
    LocationKind,
    NodeInput,
    NodeMode,
    Quest,
    Region,
    WorldMap,
    Finding,
    ImageSlot,
    OrderType,
    Part,
    PartId,
    Wish,
)
from dnd_creator.domain.result import Err, Ok, Result
from dnd_creator.domain.skeleton import (
    MAP_PREFIX,
    Topology,
    build_skeleton,
    apply_map_exceptions,
    checked_baseline,
    skeleton_seed,
    topology_facts,
    topology_keys,
)
from dnd_creator.domain.truth import (
    CascadeErrorCode,
    LevelId,
    ResolvedItem,
    ResolvedTruth,
    TruthCluster,
    TruthItem,
    TruthResolver,
)
from dnd_creator.domain.validate import top_location_parents, validate
from dnd_creator.generation.planner import plan_parts
from dnd_creator.generation.ports import (
    LEVEL_TYPES,
    Candidate,
    CheckGate,
    Checked,
    ExecutionPolicy,
    ImageModel,
    ModelError,
    PartModel,
    PartRequest,
    PartSlot,
    image_set,
    policy_errors,
    unplanned_image_requests,
)

type Slots = dict[PartId, PartSlot]

def _plan(spec: AdventureSpec) -> Result[Slots, GenerationError]:
    match plan_parts(spec):
        case Err(errors):
            return Err(GenerationError("plan", None, "; ".join(errors)))
        case Ok(slots):
            pass
    by_id = {s.part_id: s for s in slots}
    unplanned = unplanned_image_requests(spec, slots)
    if unplanned:
        return Err(GenerationError("plan", unplanned[0], f"image requests match no planned part: {unplanned}"))
    return Ok(by_id)


def _world(slots: Slots) -> PartId | None:
    return next((pid for pid, s in slots.items() if s.part_type is OrderType.WORLD_MAP), None)


def _structural_parent(slot: PartSlot, slots: Slots) -> PartId | None:
    match slot.part_type:
        case OrderType.WORLD_MAP:
            return None
        case OrderType.REGION:
            return _world(slots)
        case OrderType.LOCATION:
            return slot.region
        case _:
            return slot.parent_location


def _truth_parents(slot: PartSlot, slots: Slots) -> tuple[PartId, ...]:
    match slot.part_type:
        case OrderType.WORLD_MAP:
            parents: tuple[PartId | None, ...] = ()
        case OrderType.REGION | OrderType.LOCATION | OrderType.SUB_LOCATION:
            parents = (_structural_parent(slot, slots),)
        case OrderType.QUEST:
            parents = slot.locations
        case OrderType.COMBAT | OrderType.EVENT:
            parents = (slot.location,)
        case OrderType.CHARACTER:
            parents = (slot.location if slot.location is not None else _world(slots),)
        case OrderType.ITEM:
            parents = (slot.holder if slot.holder is not None else _world(slots),)
        case OrderType.BESTIARY:
            parents = slot.encountered_in or (_world(slots),)
    parents = tuple(_level_of(p, slots) for p in parents)
    return tuple(dict.fromkeys(p for p in parents if p is not None))


def _level_of(host: PartId | None, slots: Slots) -> PartId | None:
    """A host without its own truth level (combat, character) stands at its location, a key character at the world.
    A host missing from the slots is returned as is, so the truth lookup reports it as a dangling reference."""
    slot = slots.get(host) if host is not None else None
    if slot is None or slot.part_type in LEVEL_TYPES:
        return host
    return slot.location if slot.location is not None else _world(slots)


def _top_location(pid: PartId, slots: Slots) -> PartId | None:
    seen: set[PartId] = set()
    current: PartId | None = pid
    while current is not None and current not in seen:
        seen.add(current)
        slot = slots.get(current)
        if slot is None or slot.part_type not in (OrderType.LOCATION, OrderType.SUB_LOCATION):
            return None
        if slot.part_type is OrderType.LOCATION:
            return current
        current = slot.parent_location
    return None


def _relevant_topology(topology: Topology, slot: PartSlot, slots: Slots) -> Topology:
    """World map: the whole map. Region: its cell, its neighbour pairs, roads touching its locations. Location: its
    own roads. Every other part: the roads of the top locations it is hosted in."""
    cells: dict[PartId, tuple[int, int]] = {}
    neighbours: frozenset[tuple[PartId, PartId]] = frozenset()
    match slot.part_type:
        case OrderType.WORLD_MAP:
            return topology
        case OrderType.REGION:
            anchors = set(slot.locations)
            cells = {region: cell for region, cell in topology.cells.items() if region == slot.part_id}
            neighbours = frozenset(pair for pair in topology.neighbours if slot.part_id in pair)
        case OrderType.LOCATION:
            anchors = {slot.part_id}
        case _:
            anchors = {top for p in _truth_parents(slot, slots) if (top := _top_location(p, slots)) is not None}
    roads = {pair: road for pair, road in topology.roads.items() if anchors.intersection(pair)}
    return Topology(cells, roads, neighbours)


def _map_ids(slots: Slots) -> frozenset[str]:
    """Ids a world-map road exception may name: every planned or committed location, sub-locations included."""
    return frozenset(pid for pid, s in slots.items() if s.part_type in (OrderType.LOCATION, OrderType.SUB_LOCATION))


def _baseline(adventure: Adventure) -> Result[Topology, GenerationError]:
    match checked_baseline(adventure.skeleton):
        case Err(error=errors):
            return Err(GenerationError("skeleton", None, "; ".join(errors)))
        case Ok(value=baseline):
            return Ok(baseline)


def _world_topology(adventure: Adventure, slots: Slots, baseline: Topology) -> Result[Topology, GenerationError]:
    world = _world(slots)
    exceptions = tuple(e for e in adventure.exceptions if e.level == world)
    match apply_map_exceptions(baseline, exceptions, _map_ids(slots)):
        case Err(error=errors):
            return Err(GenerationError("truth", world, f"{CascadeErrorCode.MAP_TOPOLOGY_INVALID}: {'; '.join(errors)}"))
        case Ok(value=topology):
            return Ok(topology)


def _world_truth(adventure: Adventure, world: PartId, facts: tuple[TruthItem, ...]) -> ResolvedTruth:
    level = LevelId(world)
    declared = {e.item_key: e for e in adventure.exceptions if e.level == level}
    return tuple(ResolvedItem(f.key, f.value, level, declared.get(f.key)) for f in facts)


def _nearest_truth(
    adventure: Adventure, slot: PartSlot, slots: Slots, baseline: Topology
) -> Result[tuple[tuple[LevelId, ResolvedTruth], ...], GenerationError]:
    """Non-map truth of every truth parent as resolved; map facts filtered to the slot and given once. The world map
    has no truth parent: its map facts come straight from the skeleton under its overrides."""
    match _world_topology(adventure, slots, baseline):
        case Err() as err:
            return err
        case Ok(value=topology):
            relevant = _relevant_topology(topology, slot, slots)
    if slot.part_type is OrderType.WORLD_MAP:
        return Ok(((LevelId(slot.part_id), _world_truth(adventure, slot.part_id, topology_facts(relevant))),))
    pending = set(topology_keys(relevant))
    resolver = TruthResolver(adventure, _map_ids(slots))
    labelled: list[tuple[LevelId, ResolvedTruth]] = []
    for parent in _truth_parents(slot, slots):
        match resolver.effective_truth(LevelId(parent)):
            case Err(error) if error.code is CascadeErrorCode.DANGLING_REF:
                return Err(GenerationError("truth", slot.part_id, f"{error.code} {error.level}: {error.detail}"))
            case Err(error):
                return Err(GenerationError("truth", PartId(error.level), f"{error.code}: {error.detail}"))
            case Ok(resolved):
                kept = tuple(i for i in resolved if not i.key.startswith(MAP_PREFIX) or i.key in pending)
                pending -= {i.key for i in kept}
                labelled.append((LevelId(parent), kept))
    return Ok(tuple(labelled))


def _plain_truth(
    adventure: Adventure, slots: Slots, level: PartId
) -> Result[frozenset[tuple[str, str]], GenerationError]:
    match TruthResolver(adventure, _map_ids(slots)).effective_truth(LevelId(level)):
        case Err(error):
            return Err(GenerationError("truth", PartId(error.level), f"{error.code}: {error.detail}"))
        case Ok(resolved):
            return Ok(frozenset((i.key, i.value) for i in resolved if not i.key.startswith(MAP_PREFIX)))


def _own_truth(adventure: Adventure, pid: PartId) -> tuple[object, ...]:
    """What a part hands down to its dependents: its own facts, its exceptions, and a location's kind and weight."""
    part = next(p for p in adventure.parts if p.id == pid)
    return (
        next((c.items for c in adventure.truth if c.level == pid), ()),
        tuple(e for e in adventure.exceptions if e.level == pid),
        (part.kind, part.weight) if isinstance(part, Location) else (),
    )


def _world_rechecks(
    before: Adventure, after: Adventure, world: PartId, below: tuple[PartId, ...], baseline: Topology
) -> Result[tuple[PartId, ...], GenerationError]:
    """A world-map correction that leaves its non-map truth as it was reaches only the parts whose map facts moved."""
    before_slots, after_slots = _committed_slots(before), _committed_slots(after)
    match _plain_truth(before, before_slots, world), _plain_truth(after, after_slots, world):
        case Err() as err, _:
            return err
        case _, Err() as err:
            return err
        case Ok(value=old), Ok(value=new) if old != new:
            return Ok(below)
        case _:
            pass
    match _world_topology(before, before_slots, baseline), _world_topology(after, after_slots, baseline):
        case Err() as err, _:
            return err
        case _, Err() as err:
            return err
        case Ok(value=old_map), Ok(value=new_map):
            pass
    affected = [
        pid
        for pid in below
        if pid not in before_slots
        or _relevant_topology(old_map, before_slots[pid], before_slots)
        != _relevant_topology(new_map, after_slots[pid], after_slots)
    ]
    return Ok(tuple(affected))


def _committed_slot(
    part: Part,
    top_parent: Callable[[PartId], PartId | None],
    inputs: dict[PartId, NodeInput],
    top_locations: set[PartId],
) -> PartSlot:
    node = inputs.get(part.id)
    slot = PartSlot(
        OrderType.WORLD_MAP,
        part.id,
        weight=node.weight if node else None,
        mode=node.mode if node else NodeMode.AUTO,
        refinement=node.refinement if node else None,
    )
    match part:
        case WorldMap():
            return replace(slot, places=part.places, locations=tuple(p for p in part.places if p in top_locations))
        case Region():
            return replace(slot, part_type=OrderType.REGION, locations=part.locations)
        case Location(parent_location=None):
            return replace(slot, part_type=OrderType.LOCATION, region=top_parent(part.id), skirmishes=part.skirmishes)
        case Location():
            return replace(
                slot, part_type=OrderType.SUB_LOCATION, parent_location=part.parent_location, skirmishes=part.skirmishes
            )
        case Quest():
            return replace(slot, part_type=OrderType.QUEST, locations=part.locations)
        case Character():
            return replace(slot, part_type=OrderType.CHARACTER, location=part.location)
        case Combat():
            return replace(slot, part_type=OrderType.COMBAT, location=part.location, enemies=part.enemies)
        case BestiaryEntry():
            return replace(slot, part_type=OrderType.BESTIARY, encountered_in=part.encountered_in)
        case Item():
            return replace(slot, part_type=OrderType.ITEM, holder=part.holder)
        case Event():
            return replace(slot, part_type=OrderType.EVENT, location=part.location)


def _committed_slots(adventure: Adventure) -> Slots:
    inputs = {n.node: n for n in adventure.spec.node_inputs}
    top_locations = {p.id for p in adventure.parts if isinstance(p, Location) and p.parent_location is None}
    top_parent = top_location_parents(adventure.parts)
    return {part.id: _committed_slot(part, top_parent, inputs, top_locations) for part in adventure.parts}


def _children(slots: Slots) -> dict[PartId, list[PartId]]:
    """Parts directly below each part: sub-levels, parts placed in it, quests crossing it."""
    children: dict[PartId, list[PartId]] = {pid: [] for pid in slots}
    world = _world(slots)
    for pid, slot in slots.items():
        uppers = (_structural_parent(slot, slots),)
        if slot.part_type not in (OrderType.WORLD_MAP, OrderType.REGION):
            uppers += (*slot.locations, slot.location, slot.holder, *slot.encountered_in)
        if (
            (slot.part_type is OrderType.CHARACTER and slot.location is None)
            or (slot.part_type is OrderType.ITEM and slot.holder is None)
            or (slot.part_type is OrderType.BESTIARY and not slot.encountered_in)
        ):
            uppers += (world,)
        for upper in dict.fromkeys(u for u in uppers if u in children):
            children[upper].append(pid)
    return children


def _dependents(target: PartId, slots: Slots) -> tuple[PartId, ...]:
    """Parts below target, transitive, each after its parents."""
    children = _children(slots)
    found: set[PartId] = set()
    frontier = [target]
    while frontier:
        for child in children[frontier.pop()]:
            if child not in found:
                found.add(child)
                frontier.append(child)
    return _parents_first(found, children, slots)


def _parents_first(found: set[PartId], children: dict[PartId, list[PartId]], slots: Slots) -> tuple[PartId, ...]:
    parents: dict[PartId, list[PartId]] = {pid: [] for pid in found}
    for upper, kids in children.items():
        for kid in kids:
            if kid in found and upper in found:
                parents[kid].append(upper)
    ordered: list[PartId] = []
    visited: set[PartId] = set()

    def visit(pid: PartId) -> None:
        visited.add(pid)
        for parent in parents[pid]:
            if parent not in visited:
                visit(parent)
        ordered.append(pid)

    for pid in slots:
        if pid in found and pid not in visited:
            visit(pid)
    return tuple(ordered)


def _wishes(spec: AdventureSpec, pid: PartId) -> tuple[Wish, ...]:
    return tuple(w for w in spec.wishes if w.target in (None, pid))


def _canon(adventure: Adventure, slot: PartSlot, slots: Slots) -> tuple[Canon, ...]:
    """Canon aimed at the whole adventure, at this part, or at any level above it in the truth."""
    cluster_parent = {c.level: c.parent for c in adventure.truth}
    covered: set[PartId | None] = {None, slot.part_id}
    for parent in _truth_parents(slot, slots):
        level: LevelId | None = LevelId(parent)
        while level is not None and level not in covered:
            covered.add(PartId(level))
            level = cluster_parent.get(level)
    return tuple(c for c in adventure.spec.canon if c.target in covered)


def _existing(adventure: Adventure, pid: PartId) -> Candidate:
    part = next(p for p in adventure.parts if p.id == pid)
    cluster = next((c for c in adventure.truth if c.level == pid), None)
    return Candidate(
        part=part,
        own_facts=cluster.items if cluster else (),
        exceptions=tuple(e for e in adventure.exceptions if e.level == pid),
    )


def _part_type(part: Part) -> OrderType:
    match part:
        case WorldMap():
            return OrderType.WORLD_MAP
        case Region():
            return OrderType.REGION
        case Location(parent_location=None):
            return OrderType.LOCATION
        case Location():
            return OrderType.SUB_LOCATION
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


def _model_error(pid: PartId, error: ModelError) -> GenerationError:
    return GenerationError("model", pid, f"{error.code}: {error.detail}")


def _final_parent(part: Part, parts: tuple[Part, ...]) -> PartId | None:
    match part:
        case Region():
            return next((p.id for p in parts if isinstance(p, WorldMap)), None)
        case Location(parent_location=None):
            return top_location_parents(parts)(part.id)
        case Location():
            return part.parent_location
        case _:
            return None


def _pending_slot(slot: PartSlot, adventure: Adventure) -> PartSlot:
    """Placement that depends on parts committed before it: a planned location hangs where the committed regions
    put it, a planned bestiary entry is encountered where committed combats and locations name it."""
    match slot.part_type:
        case OrderType.LOCATION:
            return replace(slot, region=top_location_parents(adventure.parts)(slot.part_id))
        case OrderType.BESTIARY:
            hosts = tuple(
                p.id
                for p in adventure.parts
                if (isinstance(p, Combat) and slot.part_id in p.enemies)
                or (isinstance(p, Location) and slot.part_id in p.skirmishes)
            )
            return replace(slot, encountered_in=hosts)
        case _:
            return slot


def _commit(adventure: Adventure, slot: PartSlot, checked: Checked) -> Adventure:
    candidate = checked.candidate
    pid = slot.part_id
    parts = tuple(candidate.part if p.id == pid else p for p in adventure.parts)
    if candidate.part.id not in {p.id for p in parts}:
        parts += (candidate.part,)
    truth = tuple(c for c in adventure.truth if c.level != pid)
    if slot.part_type in LEVEL_TYPES:
        parent = _final_parent(candidate.part, parts)
        truth += (TruthCluster(LevelId(pid), LevelId(parent) if parent else None, candidate.own_facts),)
    reviews = tuple(r for r in adventure.reviews if r.part != pid)
    if checked.findings:
        reviews += (CriticReview(pid, checked.findings),)
    kept = {f.id for r in reviews for f in r.findings}
    removed = {f.id for r in adventure.reviews if r.part == pid for f in r.findings} - kept
    revised = {e.item_key for e in candidate.exceptions}
    exceptions = tuple(e for e in adventure.exceptions if e.level != pid or e.item_key not in revised)
    return replace(
        adventure,
        parts=parts,
        truth=truth,
        exceptions=exceptions + candidate.exceptions,
        reviews=reviews,
        marks=tuple(m for m in adventure.marks if m.finding_id not in removed),
    )


def _inheriting(
    existing: Candidate, nearest: tuple[tuple[LevelId, ResolvedTruth], ...]
) -> Result[Candidate, GenerationError]:
    """A rechecked location without its own exception on kind or weight takes the newly inherited value."""
    part = existing.part
    if not isinstance(part, Location):
        return Ok(existing)
    excepted = {e.item_key for e in existing.exceptions}
    inherited = {item.key: item.value for _, truth in nearest for item in truth}
    try:
        kind = LocationKind(inherited["kind"]) if "kind" not in excepted and "kind" in inherited else part.kind
        weight = int(inherited["weight"]) if "weight" not in excepted and "weight" in inherited else part.weight
    except ValueError as error:
        return Err(GenerationError("truth", part.id, f"inherited kind/weight is not valid: {error}"))
    return Ok(replace(existing, part=replace(part, kind=kind, weight=weight)))


def _slot_mismatch(slot: PartSlot, part: Part) -> GenerationError | None:
    if part.id == slot.part_id and _part_type(part) is slot.part_type:
        return None
    return GenerationError(
        "slot_mismatch", slot.part_id, f"slot {slot.part_type} {slot.part_id} got {_part_type(part)} {part.id}"
    )


def _invalid(adventure: Adventure) -> GenerationError | None:
    violations = validate(adventure)
    if not violations:
        return None
    first = violations[0]
    return GenerationError("invalid_adventure", first.part, "; ".join(f"{v.code}@{v.part}: {v.message}" for v in violations))


def _frozen_conflict(
    adventure: Adventure, target: PartId, slots: Slots, dependents: tuple[PartId, ...], baseline: Topology
) -> GenerationError | None:
    """A frozen part below the corrected target must keep its kind and weight: the master froze it as it is.
    Unfrozen parts between them are projected with the kind and weight they will inherit, without any model call."""
    if all(slots[pid].mode is not NodeMode.FROZEN for pid in dependents):
        return None
    projected = adventure
    for pid in dependents:
        existing = _existing(projected, pid)
        match _nearest_truth(projected, slots[pid], slots, baseline):
            case Err(error):
                return error
            case Ok(nearest):
                pass
        match _inheriting(existing, nearest):
            case Err(error):
                return error
            case Ok(candidate) if slots[pid].mode is not NodeMode.FROZEN and candidate.part != existing.part:
                parts = tuple(candidate.part if p.id == pid else p for p in projected.parts)
                projected = replace(projected, parts=parts)
            case Ok(candidate) if slots[pid].mode is NodeMode.FROZEN and candidate.part != existing.part:
                return GenerationError(
                    "frozen_conflict", pid, f"the correction of {target} changes the inherited kind or weight of {pid}"
                )
            case Ok(_):
                pass
    return None


@dataclass(frozen=True, slots=True)
class PipelineGenerator:
    part_model: PartModel
    image_model: ImageModel
    gate: CheckGate
    policy: ExecutionPolicy
    id_factory: Callable[[], str] = field(default=lambda: str(uuid4()))

    def _request(
        self,
        adventure: Adventure,
        slot: PartSlot,
        slots: Slots,
        instructions: tuple[Finding | Wish, ...],
        existing: Candidate | None,
        baseline: Topology,
    ) -> Result[PartRequest, GenerationError]:
        match _nearest_truth(adventure, slot, slots, baseline):
            case Err() as err:
                return err
            case Ok(nearest):
                pass
        return Ok(PartRequest(
            adventure_id=adventure.id,
            language=adventure.spec.language,
            slot=slot,
            nearest_truth=nearest,
            wishes=_wishes(adventure.spec, slot.part_id),
            instructions=instructions,
            canon=_canon(adventure, slot, slots),
            existing=existing,
        ))

    async def _check_and_commit(
        self, adventure: Adventure, slot: PartSlot, candidate: Candidate, request: PartRequest
    ) -> Result[Adventure, GenerationError]:
        match await self.gate.check(candidate, request, self.part_model):
            case Err(error):
                return Err(_model_error(slot.part_id, error))
            case Ok(checked):
                pass
        if (error := _slot_mismatch(slot, checked.candidate.part)) is not None:
            return Err(error)
        return Ok(_commit(adventure, slot, checked))

    async def _produce(
        self, adventure: Adventure, slot: PartSlot, request: PartRequest
    ) -> Result[Adventure, GenerationError]:
        match await self.part_model.produce(request):
            case Err(error):
                return Err(_model_error(slot.part_id, error))
            case Ok(candidate):
                return await self._check_and_commit(adventure, slot, candidate, request)

    async def _recheck(
        self, adventure: Adventure, slot: PartSlot, slots: Slots, baseline: Topology
    ) -> Result[Adventure, GenerationError]:
        """A dependent is not the correction's target: its node weight is no explicit setting here."""
        existing = _existing(adventure, slot.part_id)
        match self._request(adventure, replace(slot, weight=None), slots, (), existing, baseline):
            case Err() as err:
                return err
            case Ok(request):
                pass
        match _inheriting(existing, request.nearest_truth):
            case Err() as err:
                return err
            case Ok(candidate):
                return await self._check_and_commit(adventure, slot, candidate, replace(request, existing=candidate))

    async def _draw(self, adventure: Adventure) -> Result[Adventure, GenerationError]:
        parts = {p.id: p for p in adventure.parts}
        images: list[ImageSlot] = []
        for image in adventure.images:
            if image.image_ref is not None:
                images.append(image)
                continue
            match await self.image_model.draw(parts[image.part]):
                case Err(error):
                    return Err(_model_error(image.part, error))
                case Ok(ref):
                    images.append(ImageSlot(image.part, ref))
        return Ok(replace(adventure, images=tuple(images)))

    async def _finish(self, adventure: Adventure) -> Result[Adventure, GenerationError]:
        if (error := _invalid(adventure)) is not None:
            return Err(error)
        return await self._draw(adventure)

    def _policy_error(self) -> GenerationError | None:
        errors = policy_errors(self.policy)
        return GenerationError("policy", None, "; ".join(errors)) if errors else None

    async def generate(self, spec: AdventureSpec) -> Result[Adventure, GenerationError]:
        if (error := self._policy_error()) is not None:
            return Err(error)
        match _plan(spec):
            case Err() as err:
                return err
            case Ok(slots):
                pass
        adventure_id = AdventureId(self.id_factory())
        locations_by_region = {
            slot.part_id: slot.locations for slot in slots.values() if slot.part_type is OrderType.REGION
        }
        match build_skeleton(skeleton_seed(adventure_id), locations_by_region):
            case Err(error=errors):
                return Err(GenerationError("skeleton", None, "; ".join(errors)))
            case Ok(value=skeleton):
                pass
        adventure = Adventure(
            id=adventure_id,
            spec=spec,
            parts=(),
            truth=(),
            exceptions=(),
            reviews=(),
            marks=(),
            master_attempts_left=self.policy.master_attempts,
            images=(),
            skeleton=skeleton,
        )
        match _baseline(adventure):
            case Err() as err:
                return err
            case Ok(value=baseline):
                pass
        for planned in slots.values():
            slot = _pending_slot(planned, adventure)
            view = {**slots, slot.part_id: slot, **_committed_slots(adventure)}
            match self._request(adventure, slot, view, (), None, baseline):
                case Err() as err:
                    return err
                case Ok(request):
                    pass
            match await self._produce(adventure, slot, request):
                case Err() as err:
                    return err
                case Ok(adventure):
                    pass
        empty = tuple(ImageSlot(pid, None) for pid in sorted(image_set(spec, tuple(slots.values()))))
        return await self._finish(replace(adventure, images=empty))

    async def regenerate(
        self,
        adventure: Adventure,
        targets: tuple[PartId, ...],
        instructions: tuple[Finding | Wish, ...],
    ) -> Result[Adventure, GenerationError]:
        if len(targets) != 1:
            return Err(GenerationError("targets", None, f"exactly one target per correction, got {len(targets)}"))
        target = targets[0]
        if (error := self._policy_error()) is not None:
            return Err(error)
        if adventure.master_attempts_left <= 0:
            return Err(GenerationError("no_attempts_left", target, "master correction attempts are used up"))
        slots = _committed_slots(adventure)
        if target not in slots:
            return Err(GenerationError("unknown_target", target, f"{target} is not a part of the adventure"))
        if slots[target].mode is NodeMode.FROZEN:
            return Err(GenerationError("frozen_target", target, f"{target} is frozen by the master"))
        if _world(slots) is None:
            return Err(GenerationError("no_world_map", target, "the adventure has no world map"))
        match _baseline(adventure):
            case Err(error):
                return Err(replace(error, code="target_truth", part=target))
            case Ok(value=baseline):
                pass
        before = {p.id: p for p in adventure.parts}
        match self._request(adventure, slots[target], slots, instructions, _existing(adventure, target), baseline):
            case Err(error):
                return Err(replace(error, code="target_truth"))
            case Ok(request):
                pass
        match await self._produce(adventure, slots[target], request):
            case Err() as err:
                return err
            case Ok(current):
                pass
        slots = _committed_slots(current)
        below = _dependents(target, slots)
        if (error := _frozen_conflict(current, target, slots, below, baseline)) is not None:
            return Err(error)
        if slots[target].part_type is OrderType.WORLD_MAP:
            match _world_rechecks(adventure, current, target, below, baseline):
                case Err() as err:
                    return err
                case Ok(value=reached):
                    below = reached
        scheduled = {pid for pid in below if slots[pid].mode is not NodeMode.FROZEN}
        rechecked: list[PartId] = []
        children = _children(slots)
        order = _parents_first(set(slots), children, slots)
        while pending := scheduled.difference(rechecked):
            pid = next(p for p in order if p in pending)
            handed_down = _own_truth(current, pid)
            match await self._recheck(current, slots[pid], slots, baseline):
                case Err() as err:
                    return err
                case Ok(current):
                    slots = _committed_slots(current)
            rechecked.append(pid)
            if _own_truth(current, pid) != handed_down:
                scheduled.update(p for p in _dependents(pid, slots) if slots[p].mode is not NodeMode.FROZEN)
            if (moved := _children(slots)) != children:
                children, order = moved, _parents_first(set(slots), moved, slots)
        after = {p.id: p for p in current.parts}
        redraw = {pid for pid in (target, *rechecked) if after[pid] != before[pid]}
        images = tuple(ImageSlot(i.part, None) if i.part in redraw else i for i in current.images)
        corrected = replace(current, images=images, master_attempts_left=adventure.master_attempts_left - 1)
        return await self._finish(corrected)
