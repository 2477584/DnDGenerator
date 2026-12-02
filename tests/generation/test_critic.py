import asyncio
import dataclasses
from decimal import Decimal

from dnd_creator.domain import (
    Adventure,
    BestiaryEntry,
    ContentPiece,
    Err,
    Finding,
    FindingAxis,
    Location,
    MarkTarget,
    Ok,
    PartId,
    Wish,
    WorldMap,
    validate,
)
from dnd_creator.generation import (
    DEFAULT_MAX_REPEATS,
    AcceptAll,
    Candidate,
    Checked,
    CriticGate,
    CriticModel,
    ExecutionPolicy,
    ModelError,
    PartModel,
    PartRequest,
    PipelineGenerator,
    PriceTable,
    StubCritic,
    StubImageModel,
    StubPartModel,
    estimate,
    gate_for,
)
from dnd_creator.domain.result import Result
from tests.generation.test_pipeline import LOCATION, RecordingImages, generation_spec

MARKER = "CONTRADICTION"
CRITIC = ExecutionPolicy(critic_enabled=True, max_repeats=DEFAULT_MAX_REPEATS, master_attempts=2)


def _with_marker(candidate: Candidate) -> Candidate:
    part = candidate.part
    if isinstance(part, WorldMap | BestiaryEntry):
        return candidate
    master = part.description.functional_master
    description = dataclasses.replace(part.description, functional_master=ContentPiece(f"{master.text} {MARKER}"))
    return dataclasses.replace(candidate, part=dataclasses.replace(part, description=description))


class MarkerModel:
    """Writes the marker into the functional master piece; a fixing model drops it once it receives findings."""

    def __init__(self, fixes: bool, only: PartId | None = None) -> None:
        self.fixes = fixes
        self.only = only
        self.requests: list[PartRequest] = []

    async def produce(self, request: PartRequest) -> Result[Candidate, ModelError]:
        self.requests.append(request)
        produced = await StubPartModel().produce(request)
        assert isinstance(produced, Ok)
        if self.only is not None and request.slot.part_id != self.only:
            return produced
        if self.fixes and any(isinstance(i, Finding) for i in request.instructions):
            return produced
        return Ok(_with_marker(produced.value))


class RecordingCritic:
    def __init__(self, inner: StubCritic) -> None:
        self.inner = inner
        self.seen: list[Candidate] = []

    async def review(self, candidate: Candidate, request: PartRequest) -> Result[tuple[Finding, ...], ModelError]:
        self.seen.append(candidate)
        return await self.inner.review(candidate, request)


class NumberingCritic:
    """Flags every candidate with a finding numbered by review, so stale findings are told apart."""

    def __init__(self) -> None:
        self.issued: list[Finding] = []

    async def review(self, candidate: Candidate, request: PartRequest) -> Result[tuple[Finding, ...], ModelError]:
        flagged = await StubCritic(MARKER).review(candidate, request)
        assert isinstance(flagged, Ok) and flagged.value
        finding = dataclasses.replace(flagged.value[0], id=f"review-{len(self.issued)}")
        self.issued.append(finding)
        return Ok((finding,))


class FailingCritic:
    async def review(self, candidate: Candidate, request: PartRequest) -> Result[tuple[Finding, ...], ModelError]:
        return Err(ModelError("critic_down", "no critic"))


class FailOnRepeat(MarkerModel):
    async def produce(self, request: PartRequest) -> Result[Candidate, ModelError]:
        if any(isinstance(i, Finding) for i in request.instructions):
            return Err(ModelError("boom", "model down"))
        return await super().produce(request)


def _request(model: MarkerModel) -> tuple[Candidate, PartRequest]:
    """A first candidate and its request, taken from a real generation of the location."""
    asyncio.run(PipelineGenerator(model, StubImageModel(), AcceptAll(), CRITIC, id_factory=lambda: "a").generate(
        generation_spec()))
    request = next(r for r in model.requests if r.slot.part_id == LOCATION)
    model.requests.clear()
    first = asyncio.run(model.produce(request))
    model.requests.clear()
    assert isinstance(first, Ok)
    return first.value, request


def _check(gate: CriticGate, model: MarkerModel, candidate: Candidate, request: PartRequest) -> Result[Checked, ModelError]:
    return asyncio.run(gate.check(candidate, request, model))


def test_default_max_repeats_is_two() -> None:
    assert DEFAULT_MAX_REPEATS == 2


def test_accepted_at_once_one_review_no_produce() -> None:
    model = MarkerModel(fixes=True, only=PartId("nothing"))
    candidate, request = _request(model)
    critic = RecordingCritic(StubCritic(MARKER))
    result = _check(CriticGate(critic, CRITIC), model, candidate, request)
    assert isinstance(result, Ok) and result.value.findings == () and result.value.candidate is candidate
    assert len(critic.seen) == 1 and model.requests == []


def test_fixed_after_one_repeat_with_findings_as_instructions() -> None:
    model = MarkerModel(fixes=True)
    candidate, request = _request(model)
    critic = RecordingCritic(StubCritic(MARKER))
    result = _check(CriticGate(critic, CRITIC), model, candidate, request)
    assert isinstance(result, Ok) and result.value.findings == ()
    part = result.value.candidate.part
    assert isinstance(part, Location)
    piece = part.description.functional_master
    assert piece is not None and MARKER not in piece.text
    assert len(critic.seen) == 2 and len(model.requests) == 1
    repeat = model.requests[0]
    assert repeat.existing is candidate
    assert [i.axis for i in repeat.instructions if isinstance(i, Finding)] == [FindingAxis.CONSISTENCY]


def test_unresolved_after_n_repeats_returns_last_findings() -> None:
    model = MarkerModel(fixes=False)
    candidate, request = _request(model)
    critic = RecordingCritic(StubCritic(MARKER))
    result = _check(CriticGate(critic, CRITIC), model, candidate, request)
    assert isinstance(result, Ok) and len(result.value.findings) == 1
    assert result.value.candidate is not candidate
    assert len(critic.seen) == 3 and len(model.requests) == 2
    second = model.requests[1]
    assert second.existing is critic.seen[1]
    assert len([i for i in second.instructions if isinstance(i, Finding)]) == 1


def test_only_latest_findings_sent_and_returned() -> None:
    model = MarkerModel(fixes=False)
    candidate, request = _request(model)
    critic = NumberingCritic()
    result = _check(CriticGate(critic, CRITIC), model, candidate, request)
    assert isinstance(result, Ok) and result.value.findings == (critic.issued[2],)
    assert [r.instructions for r in model.requests] == [(critic.issued[0],), (critic.issued[1],)]


def test_negative_policy_is_err_before_any_call() -> None:
    model = MarkerModel(fixes=False)
    candidate, request = _request(model)
    critic = RecordingCritic(StubCritic(MARKER))
    result = _check(CriticGate(critic, dataclasses.replace(CRITIC, max_repeats=-1)), model, candidate, request)
    assert isinstance(result, Err) and result.error.code == "policy"
    assert critic.seen == [] and model.requests == []


def test_max_repeats_zero_reviews_once_and_returns_findings() -> None:
    model = MarkerModel(fixes=True)
    candidate, request = _request(model)
    critic = RecordingCritic(StubCritic(MARKER))
    policy = dataclasses.replace(CRITIC, max_repeats=0)
    result = _check(CriticGate(critic, policy), model, candidate, request)
    assert isinstance(result, Ok) and len(result.value.findings) == 1 and result.value.candidate is candidate
    assert len(critic.seen) == 1 and model.requests == []


def test_master_instruction_kept_alongside_findings() -> None:
    model = MarkerModel(fixes=False)
    candidate, request = _request(model)
    wish = Wish("w-1", LOCATION, "More fog")
    request = dataclasses.replace(request, instructions=(wish,))
    _check(CriticGate(StubCritic(MARKER), CRITIC), model, candidate, request)
    for repeat in model.requests:
        assert repeat.instructions[0] == wish and len(repeat.instructions) == 2


def test_critic_error_and_model_error_are_err() -> None:
    model = MarkerModel(fixes=False)
    candidate, request = _request(model)
    assert isinstance(_check(CriticGate(FailingCritic(), CRITIC), model, candidate, request), Err)
    failing = FailOnRepeat(fixes=False)
    result = _check(CriticGate(StubCritic(MARKER), CRITIC), failing, candidate, request)
    assert isinstance(result, Err) and result.error.code == "boom"


def test_gate_for_both_branches() -> None:
    critic = StubCritic(MARKER)
    assert isinstance(gate_for(CRITIC, critic), CriticGate)
    assert isinstance(gate_for(dataclasses.replace(CRITIC, critic_enabled=False), critic), AcceptAll)


def _pipeline(model: PartModel, critic: CriticModel, policy: ExecutionPolicy = CRITIC) -> PipelineGenerator:
    return PipelineGenerator(model, StubImageModel(), gate_for(policy, critic), policy, id_factory=lambda: "adv")


def _generate(gen: PipelineGenerator) -> Adventure:
    result = asyncio.run(gen.generate(generation_spec()))
    assert isinstance(result, Ok), result
    return result.value


def test_whole_adventure_with_stub_critic_validates() -> None:
    adventure = _generate(_pipeline(StubPartModel(), StubCritic(MARKER)))
    assert validate(adventure) == () and adventure.reviews == ()


def test_truth_only_after_critic_final_candidate() -> None:
    model = MarkerModel(fixes=True)
    critic = RecordingCritic(StubCritic(MARKER))
    adventure = _generate(_pipeline(model, critic))
    seen = {id(c.part) for c in critic.seen}
    for part in adventure.parts:
        assert id(part) in seen
        final = [c for c in critic.seen if c.part.id == part.id][-1]
        assert final.part is part
        if not isinstance(part, WorldMap | BestiaryEntry):
            assert MARKER not in part.description.functional_master.text
    repeats = [r for r in model.requests if any(isinstance(i, Finding) for i in r.instructions)]
    assert repeats and all(r.existing is not None for r in repeats)
    assert adventure.reviews == ()


def test_exhausted_findings_survive_on_a_valid_adventure_with_unique_ids() -> None:
    adventure = _generate(_pipeline(MarkerModel(fixes=False), StubCritic(MARKER)))
    assert validate(adventure) == ()
    assert adventure.reviews and all(len(r.findings) == 1 for r in adventure.reviews)
    ids = [f.id for r in adventure.reviews for f in r.findings]
    assert len(ids) == len(set(ids))
    assert {r.part for r in adventure.reviews} == {
        p.id for p in adventure.parts if not isinstance(p, WorldMap | BestiaryEntry)
    }


def test_regenerate_keeps_master_attempts_and_stores_only_final_findings() -> None:
    model = MarkerModel(fixes=False, only=LOCATION)
    gen = _pipeline(model, StubCritic(MARKER))
    adventure = _generate(gen)
    model.requests.clear()
    wish = Wish("w-9", LOCATION, "More fog")
    result = asyncio.run(gen.regenerate(adventure, (LOCATION,), (wish,)))
    assert isinstance(result, Ok), result
    corrected = result.value
    assert corrected.master_attempts_left == adventure.master_attempts_left - 1
    target = [r for r in model.requests if r.slot.part_id == LOCATION]
    assert len(target) == 1 + CRITIC.max_repeats
    assert all(r.instructions[0] == wish for r in target)
    reviews = [r for r in corrected.reviews if r.part == LOCATION]
    assert len(reviews) == 1 and len(reviews[0].findings) == 1


class CountingModel:
    def __init__(self, inner: PartModel) -> None:
        self.inner = inner
        self.calls = 0

    async def produce(self, request: PartRequest) -> Result[Candidate, ModelError]:
        self.calls += 1
        return await self.inner.produce(request)


class AlwaysFlags:
    """Flags every candidate, so every part spends its full repeat budget."""

    def __init__(self) -> None:
        self.calls = 0

    async def review(self, candidate: Candidate, request: PartRequest) -> Result[tuple[Finding, ...], ModelError]:
        self.calls += 1
        target = MarkTarget(candidate.part.id, None)
        return Ok((Finding(f"flag:{candidate.part.id}", target, FindingAxis.QUALITY, "flat", "Flat"),))


def test_call_counts_never_exceed_estimate() -> None:
    policy = dataclasses.replace(CRITIC, master_attempts=0)
    prices = PriceTable(Decimal("1"), Decimal("1"), Decimal("1"), Decimal("1"), Decimal("0"))
    planned = estimate(generation_spec(), prices, policy)
    assert isinstance(planned, Ok)
    model = CountingModel(StubPartModel())
    critic = AlwaysFlags()
    _generate(_pipeline(model, critic, policy))
    assert model.calls == planned.value.calls.part
    assert critic.calls == planned.value.calls.check


class DropsMasterPiece:
    async def produce(self, request: PartRequest) -> Result[Candidate, ModelError]:
        produced = await StubPartModel().produce(request)
        if isinstance(produced, Err) or isinstance(produced.value.part, WorldMap | BestiaryEntry):
            return produced
        part = produced.value.part
        description = dataclasses.replace(part.description, functional_master=None)
        return Ok(dataclasses.replace(produced.value, part=dataclasses.replace(part, description=description)))


def test_missing_master_piece_with_critic_on_is_validate_err_without_images() -> None:
    images = RecordingImages()
    gen = PipelineGenerator(
        DropsMasterPiece(), images, gate_for(CRITIC, StubCritic(MARKER)), CRITIC, id_factory=lambda: "adv"
    )
    result = asyncio.run(gen.generate(generation_spec()))
    assert isinstance(result, Err) and result.error.code == "invalid_adventure"
    assert images.drawn == []
