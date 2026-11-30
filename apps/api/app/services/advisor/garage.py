from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from app.schemas.advisor import AdvisorGarageDimensions
from app.services.advisor.decision import ModuleAssessment, parse_nonnegative_number


FAMILY_FIT_VERSION = "family-fit-v1"
GARAGE_FIT_VERSION = "garage-fit-v1"

GARAGE_DIMENSIONS = tuple(AdvisorGarageDimensions.model_fields)
# margin -> (garage dimension, vehicle dimension it bounds)
GARAGE_MARGINS = {
    "length_mm": ("useful_length_mm", "length_mm"),
    "width_mm": ("useful_width_mm", "body_width_mm"),
    "height_mm": ("useful_height_mm", "height_mm"),
    "door_width_mm": ("door_width_mm", "width_mirrors_folded_mm"),
    "door_height_mm": ("door_height_mm", "height_mm"),
}
VEHICLE_DIMENSIONS = tuple(dict.fromkeys(name for _, name in GARAGE_MARGINS.values()))
MEASURE_KEYS = (
    *(f"garage.{name}" for name in GARAGE_DIMENSIONS),
    *(f"vehicle.{name}" for name in VEHICLE_DIMENSIONS),
)
# The Advisor reports every garage measure, then every vehicle measure.
_ADVISOR_MISSING_DATA_KEYS = {key: key for key in MEASURE_KEYS}


def family_fit(
    *, children_count: int | None,
    passengers_usual: int | None,
    candidate: dict[str, Any],
) -> ModuleAssessment:
    children = children_count or 0
    target = min(550, 250 + 75 * children)
    spec = candidate.get("spec") or {}
    seats = parse_nonnegative_number(spec.get("seats"))
    cargo = parse_nonnegative_number(spec.get("cargo_volume_liters"))
    missing: list[str] = []
    if passengers_usual is not None and seats is None:
        missing.append("vehicle.seats")
    if cargo is None:
        missing.append("vehicle.cargo_volume_liters")
    if missing:
        return ModuleAssessment(
            status="insufficient_data",
            version=FAMILY_FIT_VERSION,
            details={"cargo_target_liters": target},
            missing_data=tuple(missing),
        )
    return ModuleAssessment(
        status="available",
        version=FAMILY_FIT_VERSION,
        value=min(100.0, cargo / target * 100),
        details={
            "cargo_target_liters": target,
            "cargo_volume_liters": cargo,
            "seats": seats,
            "passengers_usual": passengers_usual,
        },
    )


def vehicle_dimensions(candidate: Mapping[str, Any]) -> dict[str, Any]:
    """The candidate measures a garage bounds, None where the catalogue has none.

    repositories/advisor.py always sends ``width_mirrors_folded_mm`` as None, so
    no real candidate can complete a garage fit yet.
    """
    dimensions = (candidate.get("decision_context") or {}).get("dimensions") or {}
    return {name: dimensions.get(name) for name in VEHICLE_DIMENSIONS}


@dataclass(frozen=True)
class GarageMarginCheck:
    margins: dict[str, Any]
    missing_data: tuple[str, ...]

    @property
    def misfit(self) -> bool:
        # A single negative margin proves the vehicle does not fit, even when
        # another dimension is unknown; a fit needs every dimension.
        return any(margin < 0 for margin in self.margins.values())


def measure_garage_margins(
    garage: Mapping[str, Any],
    vehicle: Mapping[str, Any],
    missing_data_keys: Mapping[str, str],
) -> GarageMarginCheck:
    """Margins between garage and vehicle measures.

    ``missing_data_keys`` maps every entry of MEASURE_KEYS to the name the caller
    reports it under when unknown; its order is the report order.
    """
    measures = {
        **{f"garage.{name}": garage.get(name) for name in GARAGE_DIMENSIONS},
        **{f"vehicle.{name}": vehicle.get(name) for name in VEHICLE_DIMENSIONS},
    }
    known = {
        key: value
        for key, value in measures.items()
        if parse_nonnegative_number(value) is not None
    }
    # Subtract the raw values so integer inputs keep integer margins.
    margins = {
        name: known[f"garage.{garage_name}"] - known[f"vehicle.{vehicle_name}"]
        for name, (garage_name, vehicle_name) in GARAGE_MARGINS.items()
        if f"garage.{garage_name}" in known and f"vehicle.{vehicle_name}" in known
    }
    missing = tuple(
        reported for key, reported in missing_data_keys.items() if key not in known
    )
    return GarageMarginCheck(margins=margins, missing_data=missing)


def garage_fit(
    garage: Mapping[str, Any], candidate: Mapping[str, Any]
) -> ModuleAssessment:
    check = measure_garage_margins(
        garage, vehicle_dimensions(candidate), _ADVISOR_MISSING_DATA_KEYS
    )
    if check.misfit:
        return ModuleAssessment(
            status="available",
            version=GARAGE_FIT_VERSION,
            value=0.0,
            details={"margins": check.margins},
            missing_data=check.missing_data,
        )
    if check.missing_data:
        return ModuleAssessment(
            status="insufficient_data",
            version=GARAGE_FIT_VERSION,
            missing_data=check.missing_data,
        )
    return ModuleAssessment(
        status="available",
        version=GARAGE_FIT_VERSION,
        value=100.0,
        details={"margins": check.margins},
    )
