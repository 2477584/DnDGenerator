from dataclasses import dataclass
from decimal import ROUND_CEILING, Decimal

from dnd_creator.domain.model import AdventureSpec, OrderType, PartId
from dnd_creator.domain.result import Err, Ok, Result
from dnd_creator.generation.planner import plan_parts
from dnd_creator.generation.ports import (
    ExecutionPolicy,
    PartSlot,
    image_set,
    policy_errors,
    unplanned_image_requests,
)


@dataclass(frozen=True, slots=True)
class PriceTable:
    part_call: Decimal
    image_call: Decimal
    check_call: Decimal
    rounding_step: Decimal
    markup: Decimal


@dataclass(frozen=True, slots=True)
class Calls:
    part: int
    check: int
    image: int

    def __add__(self, other: "Calls") -> "Calls":
        return Calls(self.part + other.part, self.check + other.check, self.image + other.image)

    def times(self, n: int) -> "Calls":
        return Calls(self.part * n, self.check * n, self.image * n)

    def cost(self, prices: PriceTable) -> Decimal:
        return self.part * prices.part_call + self.check * prices.check_call + self.image * prices.image_call


@dataclass(frozen=True, slots=True)
class Estimate:
    calls: Calls
    cost: Decimal
    rounded_up: Decimal
    price: Decimal


def _input_errors(prices: PriceTable, policy: ExecutionPolicy) -> list[str]:
    errors = [
        f"{name} price {value} is negative"
        for name, value in (
            ("part_call", prices.part_call),
            ("image_call", prices.image_call),
            ("check_call", prices.check_call),
            ("markup", prices.markup),
        )
        if value.is_finite() and value < 0
    ]
    errors += [
        f"{name} {value} is not a finite number"
        for name, value in (
            ("part_call", prices.part_call),
            ("image_call", prices.image_call),
            ("check_call", prices.check_call),
            ("rounding_step", prices.rounding_step),
            ("markup", prices.markup),
        )
        if not value.is_finite()
    ]
    if prices.rounding_step.is_finite() and prices.rounding_step <= 0:
        errors.append(f"rounding_step {prices.rounding_step} must be positive")
    return errors + policy_errors(policy)


def _child_map(slots: tuple[PartSlot, ...]) -> dict[PartId, tuple[PartId, ...]]:
    world_maps = tuple(w.part_id for w in slots if w.part_type is OrderType.WORLD_MAP)
    children: dict[PartId, list[PartId]] = {s.part_id: [] for s in slots}
    for s in slots:
        match s.part_type:
            case OrderType.WORLD_MAP:
                parents: tuple[PartId | None, ...] = ()
            case OrderType.REGION:
                parents = world_maps
            case OrderType.LOCATION:
                parents = (s.region,)
            case OrderType.QUEST:
                parents = s.locations
            case OrderType.CHARACTER if s.location is None:
                parents = world_maps
            case OrderType.ITEM if s.holder is None:
                parents = world_maps
            case OrderType.BESTIARY if not s.encountered_in:
                parents = world_maps
            case _:
                parents = (s.parent_location, s.location, s.holder, *s.encountered_in)
        for parent in parents:
            if parent is not None:
                children[parent].append(s.part_id)
    return {pid: tuple(kids) for pid, kids in children.items()}


def _dependents(target: PartId, children: dict[PartId, tuple[PartId, ...]]) -> frozenset[PartId]:
    found: set[PartId] = set()
    frontier = [target]
    while frontier:
        for child in children[frontier.pop()]:
            if child not in found:
                found.add(child)
                frontier.append(child)
    return frozenset(found)


def estimate(
    spec: AdventureSpec, prices: PriceTable, policy: ExecutionPolicy
) -> Result[Estimate, list[str]]:
    errors = _input_errors(prices, policy)
    match plan_parts(spec):
        case Err(plan_errors):
            return Err(errors + plan_errors)
        case Ok(slots):
            pass
    errors += [f"image request {pid} matches no planned part" for pid in unplanned_image_requests(spec, slots)]
    if errors:
        return Err(errors)

    repeats = policy.max_repeats if policy.critic_enabled else 0
    checks = 1 + repeats if policy.critic_enabled else 0
    imaged = image_set(spec, slots)

    generation = Calls(part=len(slots) * (1 + repeats), check=len(slots) * checks, image=len(imaged))

    calls = generation
    if policy.master_attempts > 0:
        children = _child_map(slots)
        locations = (OrderType.LOCATION, OrderType.SUB_LOCATION)
        sub_locations = frozenset(s.part_id for s in slots if s.part_type is OrderType.SUB_LOCATION)
        types = {s.part_id: s.part_type for s in slots}

        def correction(target: PartId) -> Calls:
            dependents = _dependents(target, children)
            inheriting = dependents & sub_locations if types[target] in locations else frozenset()
            redrawn = (dependents if repeats else inheriting) | {target}
            return Calls(
                part=1 + repeats + len(dependents) * repeats,
                check=(1 + len(dependents)) * checks,
                image=len(redrawn & imaged),
            )

        largest = max((correction(s.part_id) for s in slots), key=lambda c: c.cost(prices))
        calls = generation + largest.times(policy.master_attempts)
    cost = calls.cost(prices)
    rounded_up = (cost / prices.rounding_step).to_integral_value(rounding=ROUND_CEILING) * prices.rounding_step
    return Ok(Estimate(calls=calls, cost=cost, rounded_up=rounded_up, price=rounded_up * (1 + prices.markup)))
