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
    Combat,
    CriticReview,
    Event,
    Item,
    Location,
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
from dnd_creator.domain.truth import LevelId, ResolvedTruth, TruthCluster, TruthResolver
from dnd_creator.domain.validate import validate
from dnd_creator.generation.estimate import image_set
from dnd_creator.generation.planner import plan_parts
from dnd_creator.generation.ports import (
    Candidate,
    CheckGate,
    Checked,
    ExecutionPolicy,
    ImageModel,
    ModelError,
    PartModel,
    PartRequest,
    PartSlot,
)

_LEVEL_TYPES = (OrderType.WORLD_MAP, OrderType.REGION, OrderType.LOCATION, OrderType.SUB_LOCATION)

type Slots = dict[PartId, PartSlot]


def _plan(spec: AdventureSpec) -> Result[Slots, GenerationError]:
    match plan_parts(spec):
        case Err(errors):
            return Err(GenerationError("plan", None, "; ".join(errors)))
        case Ok(slots):
            pass
    by_id = {s.part_id: s for s in slots}
    unplanned = [pid for pid in spec.image_requests if pid not in by_id]
    if unplanned:
        return Err(GenerationError("plan", unplanned[0], f"image requests match no planned part: {unplanned}"))
    return Ok(by_id)


def _world(slots: Slots) -> PartId:
    return next(pid for pid, s in slots.items() if s.part_type is OrderType.WORLD_MAP)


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
        case OrderType.CHARACTER | OrderType.COMBAT | OrderType.EVENT:
            parents = (slot.location,)
        case OrderType.ITEM:
            parents = (slot.holder,)
        case OrderType.BESTIARY:
            parents = slot.encountered_in
    parents = tuple(_level_of(p, slots) for p in parents)
    return tuple(dict.fromkeys(p for p in parents if p is not None))


def _level_of(host: PartId | None, slots: Slots) -> PartId | None:
    """A host without its own truth level (combat, character) stands at its location."""
    if host is None or slots[host].part_type in _LEVEL_TYPES:
        return host
    return slots[host].location


def _nearest_truth(
    adventure: Adventure, slot: PartSlot, slots: Slots
) -> Result[tuple[tuple[LevelId, ResolvedTruth], ...], GenerationError]:
    resolver = TruthResolver(adventure)
    labelled: list[tuple[LevelId, ResolvedTruth]] = []
    for parent in _truth_parents(slot, slots):
        match resolver.effective_truth(LevelId(parent)):
            case Err(error):
                return Err(GenerationError("truth", slot.part_id, f"{error.code}: {error.detail}"))
            case Ok(resolved):
                labelled.append((LevelId(parent), resolved))
    return Ok(tuple(labelled))


def _committed_slot(
    part: Part, inputs: dict[PartId, NodeInput], region_of: dict[PartId, PartId], top_locations: set[PartId]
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
            return replace(slot, part_type=OrderType.LOCATION, region=region_of.get(part.id), skirmishes=part.skirmishes)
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
    region_of = {loc: r.id for r in adventure.parts if isinstance(r, Region) for loc in r.locations}
    top_locations = {p.id for p in adventure.parts if isinstance(p, Location) and p.parent_location is None}
    return {part.id: _committed_slot(part, inputs, region_of, top_locations) for part in adventure.parts}


def _dependents(target: PartId, slots: Slots) -> tuple[PartId, ...]:
    """Parts below target: sub-levels, parts placed in it, quests crossing it; transitive, in committed order."""
    children: dict[PartId, list[PartId]] = {pid: [] for pid in slots}
    for pid, slot in slots.items():
        uppers = (_structural_parent(slot, slots),)
        if slot.part_type not in (OrderType.WORLD_MAP, OrderType.REGION):
            uppers += (*slot.locations, slot.location, slot.holder, *slot.encountered_in)
        for upper in dict.fromkeys(u for u in uppers if u in children):
            children[upper].append(pid)
    found: set[PartId] = set()
    frontier = [target]
    while frontier:
        for child in children[frontier.pop()]:
            if child not in found:
                found.add(child)
                frontier.append(child)
    return tuple(pid for pid in slots if pid in found)


def _wishes(spec: AdventureSpec, pid: PartId) -> tuple[Wish, ...]:
    return tuple(w for w in spec.wishes if w.target in (None, pid))


def _model_error(pid: PartId, error: ModelError) -> GenerationError:
    return GenerationError("model", pid, f"{error.code}: {error.detail}")


def _final_parent(part: Part, parts: tuple[Part, ...]) -> PartId | None:
    match part:
        case Region():
            return next(p.id for p in parts if isinstance(p, WorldMap))
        case Location(parent_location=None):
            return next((r.id for r in parts if isinstance(r, Region) and part.id in r.locations), None)
        case Location():
            return part.parent_location
        case _:
            return None


def _pending_slot(slot: PartSlot, adventure: Adventure) -> PartSlot:
    """A planned location belongs to the committed region that lists it (regions are committed first)."""
    if slot.part_type is not OrderType.LOCATION:
        return slot
    region = next((r.id for r in adventure.parts if isinstance(r, Region) and slot.part_id in r.locations), None)
    return replace(slot, region=region)


def _commit(adventure: Adventure, slot: PartSlot, checked: Checked) -> Adventure:
    candidate = checked.candidate
    pid = slot.part_id
    parts = tuple(candidate.part if p.id == pid else p for p in adventure.parts)
    if candidate.part.id not in {p.id for p in parts}:
        parts += (candidate.part,)
    truth = tuple(c for c in adventure.truth if c.level != pid)
    if slot.part_type in _LEVEL_TYPES:
        parent = _final_parent(candidate.part, parts)
        truth += (TruthCluster(LevelId(pid), LevelId(parent) if parent else None, candidate.own_facts),)
    reviews = tuple(r for r in adventure.reviews if r.part != pid)
    if checked.findings:
        reviews += (CriticReview(pid, checked.findings),)
    return replace(
        adventure,
        parts=parts,
        truth=truth,
        exceptions=tuple(e for e in adventure.exceptions if e.level != pid) + candidate.exceptions,
        reviews=reviews,
    )


def _invalid(adventure: Adventure) -> GenerationError | None:
    violations = validate(adventure)
    if not violations:
        return None
    first = violations[0]
    return GenerationError("invalid_adventure", first.part, "; ".join(f"{v.code}@{v.part}: {v.message}" for v in violations))


@dataclass(frozen=True, slots=True)
class PipelineGenerator:
    part_model: PartModel
    image_model: ImageModel
    gate: CheckGate
    policy: ExecutionPolicy
    id_factory: Callable[[], str] = field(default=lambda: str(uuid4()))

    def _request(
        self, adventure: Adventure, slot: PartSlot, slots: Slots, instructions: tuple[Finding | Wish, ...]
    ) -> Result[PartRequest, GenerationError]:
        match _nearest_truth(adventure, slot, slots):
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
        ))

    async def _check_and_commit(
        self, adventure: Adventure, slot: PartSlot, candidate: Candidate, request: PartRequest
    ) -> Result[Adventure, GenerationError]:
        match await self.gate.check(candidate, request, self.part_model):
            case Err(error):
                return Err(_model_error(slot.part_id, error))
            case Ok(checked):
                return Ok(_commit(adventure, slot, checked))

    async def _produce(
        self, adventure: Adventure, slot: PartSlot, slots: Slots, instructions: tuple[Finding | Wish, ...]
    ) -> Result[Adventure, GenerationError]:
        match self._request(adventure, slot, slots, instructions):
            case Err() as err:
                return err
            case Ok(request):
                pass
        match await self.part_model.produce(request):
            case Err(error):
                return Err(_model_error(slot.part_id, error))
            case Ok(candidate):
                return await self._check_and_commit(adventure, slot, candidate, request)

    async def _recheck(self, adventure: Adventure, slot: PartSlot, slots: Slots) -> Result[Adventure, GenerationError]:
        pid = slot.part_id
        part = next(p for p in adventure.parts if p.id == pid)
        cluster = next((c for c in adventure.truth if c.level == pid), None)
        existing = Candidate(
            part=part,
            own_facts=cluster.items if cluster else (),
            exceptions=tuple(e for e in adventure.exceptions if e.level == pid),
        )
        match self._request(adventure, slot, slots, ()):
            case Err() as err:
                return err
            case Ok(request):
                return await self._check_and_commit(adventure, slot, existing, request)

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
        match await self._draw(adventure):
            case Err() as err:
                return err
            case Ok(drawn):
                pass
        if (error := _invalid(drawn)) is not None:
            return Err(error)
        return Ok(drawn)

    async def generate(self, spec: AdventureSpec) -> Result[Adventure, GenerationError]:
        match _plan(spec):
            case Err() as err:
                return err
            case Ok(slots):
                pass
        adventure = Adventure(
            id=AdventureId(self.id_factory()),
            spec=spec,
            parts=(),
            truth=(),
            exceptions=(),
            reviews=(),
            marks=(),
            master_attempts_left=self.policy.master_attempts,
            images=(),
        )
        for planned in slots.values():
            slot = _pending_slot(planned, adventure)
            view = {**slots, slot.part_id: slot, **_committed_slots(adventure)}
            match await self._produce(adventure, slot, view, ()):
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
        if adventure.master_attempts_left <= 0:
            return Err(GenerationError("no_attempts_left", target, "master correction attempts are used up"))
        slots = _committed_slots(adventure)
        if target not in slots:
            return Err(GenerationError("unknown_target", target, f"{target} is not a part of the adventure"))
        before = {p.id: p for p in adventure.parts}
        match await self._produce(adventure, slots[target], slots, instructions):
            case Err() as err:
                return err
            case Ok(current):
                pass
        slots = _committed_slots(current)
        dependents = _dependents(target, slots)
        for pid in dependents:
            match await self._recheck(current, slots[pid], slots):
                case Err() as err:
                    return err
                case Ok(current):
                    slots = _committed_slots(current)
        after = {p.id: p for p in current.parts}
        redraw = {target} | {pid for pid in dependents if after[pid] != before[pid]}
        images = tuple(ImageSlot(i.part, None) if i.part in redraw else i for i in current.images)
        corrected = replace(current, images=images, master_attempts_left=adventure.master_attempts_left - 1)
        return await self._finish(corrected)
