from dataclasses import dataclass, replace

from dnd_creator.domain.result import Err, Ok, Result
from dnd_creator.generation.ports import (
    AcceptAll,
    Candidate,
    CheckGate,
    Checked,
    CriticModel,
    ExecutionPolicy,
    ModelError,
    PartModel,
    PartRequest,
    policy_errors,
)


@dataclass(frozen=True, slots=True)
class CriticGate:
    critic: CriticModel
    policy: ExecutionPolicy

    async def check(
        self, candidate: Candidate, request: PartRequest, model: PartModel
    ) -> Result[Checked, ModelError]:
        if errors := policy_errors(self.policy):
            return Err(ModelError("policy", "; ".join(errors)))
        repeats = 0
        while True:
            match await self.critic.review(candidate, request):
                case Err() as err:
                    return err
                case Ok(findings):
                    pass
            if not findings or repeats == self.policy.max_repeats:
                return Ok(Checked(candidate=candidate, findings=findings))
            repeat = replace(request, instructions=(*request.instructions, *findings), existing=candidate)
            match await model.produce(repeat):
                case Err() as err:
                    return err
                case Ok(candidate):
                    repeats += 1


def gate_for(policy: ExecutionPolicy, critic: CriticModel) -> CheckGate:
    return CriticGate(critic, policy) if policy.critic_enabled else AcceptAll()
