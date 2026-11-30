from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from decimal import Decimal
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


def numeric_value(value: Any) -> float | None:
    """A real number as float; None for missing values, booleans and strings."""
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float, Decimal)):
        return float(value)
    return None


def positive_number(value: Any) -> float | None:
    number = numeric_value(value)
    return number if number is not None and number > 0 else None


def nonnegative_number(value: Any) -> float | None:
    number = numeric_value(value)
    return number if number is not None and number >= 0 else None


def nonnegative_integer(value: Any) -> int | None:
    number = nonnegative_number(value)
    if number is None or not number.is_integer():
        return None
    return int(number)


def as_aware_datetime(value: Any) -> datetime | None:
    """A UTC datetime from a datetime, a date or an ISO string; None otherwise."""
    if value is None:
        return None
    if isinstance(value, date) and not isinstance(value, datetime):
        value = datetime.combine(value, datetime.min.time(), tzinfo=timezone.utc)
    if isinstance(value, str):
        try:
            value = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            return None
    if not isinstance(value, datetime):
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)
