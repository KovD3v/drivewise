from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any, Literal


ModuleStatus = Literal["available", "estimated", "insufficient_data"]


@dataclass(frozen=True)
class ModuleAssessment:
    status: ModuleStatus
    version: str
    value: float | None = None
    details: dict[str, Any] = field(default_factory=dict)
    assumptions: tuple[str, ...] = ()
    evidence: tuple[dict[str, Any], ...] = ()
    missing_data: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if self.status == "insufficient_data" and self.value is not None:
            raise ValueError("insufficient_data cannot carry a value")
        if self.status == "estimated" and (
            not self.version.strip() or not self.assumptions
        ):
            raise ValueError("estimated assessments require version and assumptions")


def get_field(obj: Any, name: str) -> Any:
    """Read `name` from a mapping or an object; None when it is absent."""
    return obj.get(name) if isinstance(obj, Mapping) else getattr(obj, name, None)


def clamp_score(value: float) -> float:
    return max(0.0, min(100.0, float(value)))


def parse_nonnegative_number(value: Any) -> float | None:
    """A number, numeric strings included; None when missing, unparsable or negative."""
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if number >= 0 else None
