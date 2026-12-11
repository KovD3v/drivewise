from __future__ import annotations

from collections.abc import Mapping
from typing import Any
from uuid import UUID

from app.schemas.guided_decisions import (
    DecisionProfile,
    GarageCompatibility,
    GarageMargins,
)
from app.services.advisor.garage import (
    GARAGE_DIMENSIONS,
    GARAGE_FIT_VERSION,
    GARAGE_MARGINS,
    measure_garage_margins,
)


# These are conservative product thresholds, not claims about door-opening
# ergonomics. They remain versioned so they can be calibrated independently.
COMFORTABLE_TOTAL_WIDTH_MARGIN_MM = 600
COMFORTABLE_LENGTH_MARGIN_MM = 500
COMFORTABLE_HEIGHT_MARGIN_MM = 150
COMFORTABLE_DOOR_WIDTH_MARGIN_MM = 200
COMFORTABLE_DOOR_HEIGHT_MARGIN_MM = 100

# The guided API lists each garage measure next to the vehicle measure it
# bounds, and names the folded-mirror width the vehicle's entry width.
_MISSING_DATA_KEYS = {
    key: "vehicle.entry_width_mm" if key == "vehicle.width_mirrors_folded_mm" else key
    for garage_name, vehicle_name in GARAGE_MARGINS.values()
    for key in (f"garage.{garage_name}", f"vehicle.{vehicle_name}")
}


def parks_in_garage(profile: DecisionProfile) -> bool:
    return profile.parking is not None and profile.parking.value == "garage"


def garage_values(profile: DecisionProfile) -> dict[str, int]:
    return {
        name: getattr(profile.garage, name).value
        for name in GARAGE_DIMENSIONS
        if getattr(profile.garage, name) is not None
    }


def evaluate_garage_compatibility(
    profile: DecisionProfile,
    *,
    vehicle_id: UUID,
    spec_id: UUID,
    vehicle: Mapping[str, Any],
) -> GarageCompatibility:
    check = measure_garage_margins(garage_values(profile), vehicle, _MISSING_DATA_KEYS)
    measured = check.margins
    missing_data = list(check.missing_data)

    if check.misfit:
        return GarageCompatibility(
            vehicle_id=vehicle_id,
            spec_id=spec_id,
            status="incompatible",
            message="Il veicolo non è geometricamente compatibile con il garage.",
            margins=GarageMargins(**measured),
            missing_data=missing_data,
            evaluation_version=GARAGE_FIT_VERSION,
        )

    if missing_data:
        return GarageCompatibility(
            vehicle_id=vehicle_id,
            spec_id=spec_id,
            status="insufficient_data",
            message=(
                "Non ci sono ancora misure sufficienti per verificare la "
                "compatibilità con il garage."
            ),
            missing_data=missing_data,
            evaluation_version=GARAGE_FIT_VERSION,
        )

    comfortable = (
        measured["length_mm"] >= COMFORTABLE_LENGTH_MARGIN_MM
        and measured["width_mm"] >= COMFORTABLE_TOTAL_WIDTH_MARGIN_MM
        and measured["height_mm"] >= COMFORTABLE_HEIGHT_MARGIN_MM
        and measured["door_width_mm"] >= COMFORTABLE_DOOR_WIDTH_MARGIN_MM
        and measured["door_height_mm"] >= COMFORTABLE_DOOR_HEIGHT_MARGIN_MM
    )
    if comfortable:
        status = "comfortable"
        message = "Il veicolo entra nel garage con margini geometrici confortevoli."
    else:
        status = "tight"
        message = (
            "Il veicolo entra geometricamente, ma almeno uno dei margini è ridotto."
        )

    return GarageCompatibility(
        vehicle_id=vehicle_id,
        spec_id=spec_id,
        status=status,
        message=message,
        margins=GarageMargins(**measured),
        evaluation_version=GARAGE_FIT_VERSION,
    )

