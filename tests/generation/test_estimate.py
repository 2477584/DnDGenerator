import dataclasses
from decimal import Decimal

from dnd_creator.domain import AdventureSpec, Err, NodeMode, Ok, OrderType, PartId, PartOrder
from dnd_creator.generation import ExecutionPolicy
from dnd_creator.generation.estimate import Calls, Estimate, PriceTable, _child_map, estimate
from dnd_creator.generation.ports import PartSlot, image_set, policy_errors
from dnd_creator.generation.planner import plan_parts

PRICES = PriceTable(
    part_call=Decimal("1"),
    image_call=Decimal("10"),
    check_call=Decimal("0.5"),
    rounding_step=Decimal("5"),
    markup=Decimal("0.2"),
)
CRITIC = ExecutionPolicy(critic_enabled=True, max_repeats=2, master_attempts=1)


def _spec(image_requests: tuple[PartId, ...] = (PartId("character-1"), PartId("location-1"))) -> AdventureSpec:
    counts = {
        OrderType.REGION: 1,
        OrderType.LOCATION: 2,
        OrderType.SUB_LOCATION: 0,
        OrderType.QUEST: 1,
        OrderType.CHARACTER: 1,
        OrderType.COMBAT: 0,
        OrderType.BESTIARY: 0,
        OrderType.ITEM: 0,
        OrderType.EVENT: 0,
    }
    return AdventureSpec(
        language="ru",
        order=tuple(PartOrder(t, n) for t, n in counts.items()),
        image_requests=image_requests,
    )


def _estimate(spec: AdventureSpec, policy: ExecutionPolicy, prices: PriceTable = PRICES) -> Estimate:
    result = estimate(spec, prices, policy)
    assert isinstance(result, Ok), result
    return result.value


def test_worst_case_with_repeats_and_master_correction() -> None:
    # 6 parts x (1+2) part and check calls; images: 2 locations + character (location-1 deduplicated).
    # Largest correction = world map: target 3 part calls, 5 dependents x 2 repeats; 6 x 3 checks; 3 images.
    result = _estimate(_spec(), CRITIC)
    assert result.calls == Calls(part=18 + 13, check=18 + 18, image=3 + 3)
    assert result.cost == Decimal("109")
    assert result.rounded_up == Decimal("110")
    assert result.price == Decimal("132")


def test_master_attempts_multiply_the_largest_correction() -> None:
    none = _estimate(_spec(), ExecutionPolicy(True, 2, 0))
    three = _estimate(_spec(), ExecutionPolicy(True, 2, 3))
    assert none.calls == Calls(part=18, check=18, image=3)
    assert three.calls == Calls(part=18 + 3 * 13, check=18 + 3 * 18, image=3 + 3 * 3)


def test_critic_disabled_has_no_checks() -> None:
    result = _estimate(_spec(), ExecutionPolicy(critic_enabled=False, max_repeats=2, master_attempts=1))
    # Without repeats dependents are only re-checked, never changed: only the target's image is redrawn;
    # the most expensive target is then an imaged location.
    assert result.calls == Calls(part=6 + 1, check=0, image=3 + 1)
    assert result.rounded_up == Decimal("50")


def test_no_repeat_means_one_check_per_part() -> None:
    result = _estimate(_spec(), ExecutionPolicy(critic_enabled=True, max_repeats=0, master_attempts=1))
    assert result.calls == Calls(part=6 + 1, check=6 + 3, image=3 + 1)  # location-1: itself, quest-1, character-1


def test_rounding_up_and_markup() -> None:
    exact = PriceTable(Decimal("1"), Decimal("0"), Decimal("0"), Decimal("1"), Decimal("0"))
    result = _estimate(_spec(()), ExecutionPolicy(False, 0, 0), exact)
    assert (result.cost, result.rounded_up, result.price) == (Decimal("6"), Decimal("6"), Decimal("6"))
    step = PriceTable(Decimal("1"), Decimal("0"), Decimal("0"), Decimal("4"), Decimal("0.5"))
    result = _estimate(_spec(()), ExecutionPolicy(False, 0, 0), step)
    assert (result.rounded_up, result.price) == (Decimal("8"), Decimal("12"))


def test_sub_locations_get_default_images() -> None:
    spec = AdventureSpec(language="ru", order=(PartOrder(OrderType.SUB_LOCATION, 2),))
    result = _estimate(spec, ExecutionPolicy(False, 0, 0))
    assert result.calls.image == 2 + 2


def test_errors_are_values() -> None:
    unknown = estimate(_spec((PartId("item-9"),)), PRICES, CRITIC)
    assert isinstance(unknown, Err) and any("item-9" in e for e in unknown.error)
    conflict = estimate(
        AdventureSpec(language="ru", order=(PartOrder(OrderType.LOCATION, 0), PartOrder(OrderType.SUB_LOCATION, 1))),
        PRICES,
        CRITIC,
    )
    assert isinstance(conflict, Err) and any("sub_location needs location" in e for e in conflict.error)
    bad_step = PriceTable(Decimal("1"), Decimal("1"), Decimal("1"), Decimal("0"), Decimal("0"))
    result = estimate(_spec(), bad_step, CRITIC)
    assert isinstance(result, Err) and any("rounding_step" in e for e in result.error)
    for field in ("part_call", "image_call", "check_call", "rounding_step", "markup"):
        for bad in (Decimal("NaN"), Decimal("Infinity")):
            result = estimate(_spec(), dataclasses.replace(PRICES, **{field: bad}), CRITIC)
            assert isinstance(result, Err) and any(field in e and "finite" in e for e in result.error)
    negative = ExecutionPolicy(critic_enabled=True, max_repeats=-1, master_attempts=-2)
    result = estimate(_spec(), PRICES, negative)
    assert isinstance(result, Err) and result.error == policy_errors(negative) and len(result.error) == 2


def test_location_images_off_draws_only_requested() -> None:
    spec = dataclasses.replace(_spec(), location_images=False)
    result = _estimate(spec, CRITIC)
    # Only character-1 and the explicitly requested location-1 are drawn; the world map correction redraws both.
    assert result.calls == Calls(part=18 + 13, check=18 + 18, image=2 + 2)


def test_image_set_helper() -> None:
    planned = plan_parts(_spec())
    assert isinstance(planned, Ok)
    slots = planned.value
    assert image_set(_spec(), slots) == {"location-1", "location-2", "character-1"}
    assert image_set(dataclasses.replace(_spec(), location_images=False), slots) == {"location-1", "character-1"}
    assert image_set(dataclasses.replace(_spec((), ), location_images=False), slots) == frozenset()


def test_relocation_can_exceed_raw_estimate_and_pricing_margin_covers_it() -> None:
    import asyncio

    from dnd_creator.domain import Wish
    from dnd_creator.generation import Checked, PipelineGenerator, StubImageModel, StubPartModel

    from .test_pipeline import generation_spec

    calls = {"part": 0, "check": 0, "image": 0}

    class Counting(StubPartModel):
        async def produce(self, request):  # type: ignore[no-untyped-def]
            calls["part"] += 1
            return await super().produce(request)

    class Images(StubImageModel):
        async def draw(self, part):  # type: ignore[no-untyped-def]
            calls["image"] += 1
            return await super().draw(part)

    class MovesCharacter2IntoLocation1:
        async def check(self, candidate, request, model):  # type: ignore[no-untyped-def]
            calls["check"] += 1
            if candidate.part.id == "character-2":
                part = dataclasses.replace(candidate.part, location=PartId("location-1"))
                candidate = dataclasses.replace(candidate, part=part)
            return Ok(Checked(candidate, ()))

    spec = generation_spec(
        order=(PartOrder(OrderType.LOCATION, 2), PartOrder(OrderType.SUB_LOCATION, 0), PartOrder(OrderType.QUEST, 1))
    )
    prices = PriceTable(Decimal("10"), Decimal("100"), Decimal("1"), Decimal("1"), Decimal("0.1"))
    policy = ExecutionPolicy(critic_enabled=True, max_repeats=0, master_attempts=1)
    planned = _estimate(spec, policy, prices)
    assert (planned.cost, planned.price) == (Decimal("538"), Decimal("591.8"))

    gen = PipelineGenerator(Counting(), Images(), MovesCharacter2IntoLocation1(), policy, id_factory=lambda: "adv")
    adventure = asyncio.run(gen.generate(spec))
    assert isinstance(adventure, Ok)
    corrected = asyncio.run(gen.regenerate(adventure.value, (PartId("location-1"),), (Wish("w-1", None, "Fog"),)))
    assert isinstance(corrected, Ok)
    actual = Calls(**calls).cost(prices)
    assert actual == Decimal("539") > planned.cost
    assert actual <= planned.price


def test_correction_redraws_inheriting_sub_locations_without_repeats() -> None:
    spec = dataclasses.replace(
        _spec(image_requests=()),
        order=(PartOrder(OrderType.LOCATION, 2), PartOrder(OrderType.SUB_LOCATION, 3), PartOrder(OrderType.QUEST, 1)),
    )
    # 5 location images at generation; correcting location-1 redraws it and its 2 inheriting sub-locations.
    assert _estimate(spec, ExecutionPolicy(False, 0, 1)).calls.image == 8


def test_world_hung_parts_are_children_of_the_world_map() -> None:
    world = PartSlot(OrderType.WORLD_MAP, PartId("world_map-1"), weight=None, mode=NodeMode.AUTO, refinement=None)
    hung = (
        dataclasses.replace(world, part_type=OrderType.BESTIARY, part_id=PartId("bestiary-1")),
        dataclasses.replace(world, part_type=OrderType.CHARACTER, part_id=PartId("character-1")),
        dataclasses.replace(world, part_type=OrderType.ITEM, part_id=PartId("item-1")),
    )
    assert set(_child_map((world, *hung))[PartId("world_map-1")]) == {s.part_id for s in hung}
