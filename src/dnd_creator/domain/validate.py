from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from dnd_creator.domain.model import Adventure, PartId


@dataclass(frozen=True, slots=True)
class Violation:
    code: str
    part: PartId | None
    detail: str


def validate(adventure: Adventure) -> tuple[Violation, ...]:
    raise NotImplementedError("validate is implemented in WP validate")
