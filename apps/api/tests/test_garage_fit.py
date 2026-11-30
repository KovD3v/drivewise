"""Garage fit as the Advisor scores it and as the guided preview reports it.

Both read the same candidate dimensions; each keeps its own wire vocabulary.
"""

from __future__ import annotations

from datetime import datetime, timezone
from uuid import UUID

import pytest

from app.schemas.advisor import AdvisorGarageDimensions
from app.schemas.guided_decisions import DecisionFact, DecisionProfile, GarageProfile
from app.services.advisor.decision import ModuleAssessment
from app.services.advisor.garage import garage_fit
from app.services.guided_decisions.engine import process_guided_decision_turn
from test_advisor_scoring import candidate as scoring_candidate
from test_guided_decisions import EmptyAdvisorRepository


AS_OF = datetime(2026, 8, 12, 10, tzinfo=timezone.utc)
DECISION_ID = UUID("60000000-0000-4000-8000-0000000000d6")

ROOMY_GARAGE = {
    "useful_length_mm": 5_000,
    "useful_width_mm": 2_500,
    "useful_height_mm": 2_200,
    "door_width_mm": 2_200,
    "door_height_mm": 2_000,
}
SNUG_GARAGE = {
    "useful_length_mm": 4_900,
    "useful_width_mm": 2_300,
    "useful_height_mm": 2_100,
    "door_width_mm": 2_050,
    "door_height_mm": 2_000,
}
SMALL_CAR = {
    "length_mm": 4_200,
    "body_width_mm": 1_800,
    "height_mm": 1_600,
    "width_mirrors_folded_mm": 1_700,
}
MID_CAR = {
    "length_mm": 4_400,
    "body_width_mm": 1_850,
    "height_mm": 1_700,
    "width_mirrors_folded_mm": 1_950,
}
WIDE_DOOR_CAR = {**MID_CAR, "width_mirrors_folded_mm": 2_100}
# What the repository sends today: folded-mirror width is never known.
CATALOG_CAR = {**SMALL_CAR, "width_mirrors_folded_mm": None}
LONG_CATALOG_CAR = {**CATALOG_CAR, "length_mm": 4_400}
NO_DOOR_WIDTH = {k: v for k, v in SNUG_GARAGE.items() if k != "door_width_mm"}
SHORT_PARTIAL_GARAGE = {**NO_DOOR_WIDTH, "useful_length_mm": 4_000}

def _candidate(dimensions):
    candidate = scoring_candidate(1)
    if dimensions is not None:
        candidate["decision_context"] = {"dimensions": dict(dimensions)}
    return candidate


CASES = {
    "comfortable": (ROOMY_GARAGE, SMALL_CAR),
    "tight": (SNUG_GARAGE, MID_CAR),
    "no_fit": (SNUG_GARAGE, WIDE_DOOR_CAR),
    "catalog_car_insufficient": (ROOMY_GARAGE, CATALOG_CAR),
    "partial_garage_insufficient": (NO_DOOR_WIDTH, SMALL_CAR),
    "partial_garage_no_fit": (SHORT_PARTIAL_GARAGE, LONG_CATALOG_CAR),
    "no_dimensions": (NO_DOOR_WIDTH, None),
}

ADVISOR_EXPECTED = {
    "comfortable": ModuleAssessment(
        status="available",
        version="garage-fit-v1",
        value=100.0,
        details={
            "margins": {
                "length_mm": 800,
                "width_mm": 700,
                "height_mm": 600,
                "door_width_mm": 500,
                "door_height_mm": 400,
            }
        },
    ),
    "tight": ModuleAssessment(
        status="available",
        version="garage-fit-v1",
        value=100.0,
        details={
            "margins": {
                "length_mm": 500,
                "width_mm": 450,
                "height_mm": 400,
                "door_width_mm": 100,
                "door_height_mm": 300,
            }
        },
    ),
    "no_fit": ModuleAssessment(
        status="available",
        version="garage-fit-v1",
        value=0.0,
        details={
            "margins": {
                "length_mm": 500,
                "width_mm": 450,
                "height_mm": 400,
                "door_width_mm": -50,
                "door_height_mm": 300,
            }
        },
    ),
    "catalog_car_insufficient": ModuleAssessment(
        status="insufficient_data",
        version="garage-fit-v1",
        missing_data=("vehicle.width_mirrors_folded_mm",),
    ),
    "partial_garage_insufficient": ModuleAssessment(
        status="insufficient_data",
        version="garage-fit-v1",
        missing_data=("garage.door_width_mm",),
    ),
    "partial_garage_no_fit": ModuleAssessment(
        status="available",
        version="garage-fit-v1",
        value=0.0,
        details={
            "margins": {
                "length_mm": -400,
                "width_mm": 500,
                "height_mm": 500,
                "door_height_mm": 400,
            }
        },
        missing_data=("garage.door_width_mm", "vehicle.width_mirrors_folded_mm"),
    ),
    "no_dimensions": ModuleAssessment(
        status="insufficient_data",
        version="garage-fit-v1",
        missing_data=(
            "garage.door_width_mm",
            "vehicle.length_mm",
            "vehicle.body_width_mm",
            "vehicle.height_mm",
            "vehicle.width_mirrors_folded_mm",
        ),
    ),
}

GUIDED_EXPECTED = {
    "comfortable": {
        "status": "comfortable",
        "message": "Il veicolo entra nel garage con margini geometrici confortevoli.",
        "margins": {
            "lengthMm": 800,
            "widthMm": 700,
            "heightMm": 600,
            "doorWidthMm": 500,
            "doorHeightMm": 400,
        },
        "missingData": [],
        "evaluationVersion": "garage-fit-v1",
    },
    "tight": {
        "status": "tight",
        "message": (
            "Il veicolo entra geometricamente, ma almeno uno dei margini è ridotto."
        ),
        "margins": {
            "lengthMm": 500,
            "widthMm": 450,
            "heightMm": 400,
            "doorWidthMm": 100,
            "doorHeightMm": 300,
        },
        "missingData": [],
        "evaluationVersion": "garage-fit-v1",
    },
    "no_fit": {
        "status": "incompatible",
        "message": "Il veicolo non è geometricamente compatibile con il garage.",
        "margins": {
            "lengthMm": 500,
            "widthMm": 450,
            "heightMm": 400,
            "doorWidthMm": -50,
            "doorHeightMm": 300,
        },
        "missingData": [],
        "evaluationVersion": "garage-fit-v1",
    },
    "catalog_car_insufficient": {
        "status": "insufficient_data",
        "message": (
            "Non ci sono ancora misure sufficienti per verificare la "
            "compatibilità con il garage."
        ),
        "margins": None,
        "missingData": ["vehicle.entry_width_mm"],
        "evaluationVersion": "garage-fit-v1",
    },
    "partial_garage_insufficient": {
        "status": "insufficient_data",
        "message": (
            "Non ci sono ancora misure sufficienti per verificare la "
            "compatibilità con il garage."
        ),
        "margins": None,
        "missingData": ["garage.door_width_mm"],
        "evaluationVersion": "garage-fit-v1",
    },
    "partial_garage_no_fit": {
        "status": "incompatible",
        "message": "Il veicolo non è geometricamente compatibile con il garage.",
        "margins": {
            "lengthMm": -400,
            "widthMm": 500,
            "heightMm": 500,
            "doorWidthMm": None,
            "doorHeightMm": 400,
        },
        "missingData": ["garage.door_width_mm", "vehicle.entry_width_mm"],
        "evaluationVersion": "garage-fit-v1",
    },
    "no_dimensions": {
        "status": "insufficient_data",
        "message": (
            "Non ci sono ancora misure sufficienti per verificare la "
            "compatibilità con il garage."
        ),
        "margins": None,
        "missingData": [
            "vehicle.length_mm",
            "vehicle.body_width_mm",
            "vehicle.height_mm",
            "garage.door_width_mm",
            "vehicle.entry_width_mm",
        ],
        "evaluationVersion": "garage-fit-v1",
    },
}


@pytest.mark.parametrize("case", CASES)
def test_advisor_garage_fit(case):
    garage, dimensions = CASES[case]
    assert garage_fit(garage, _candidate(dimensions)) == ADVISOR_EXPECTED[case]


class _OneCarRepository(EmptyAdvisorRepository):
    def __init__(self, dimensions) -> None:
        super().__init__()
        self.dimensions = dimensions

    def list_candidates(self, *, as_of):
        self.calls.append(("list", as_of))
        return [_candidate(self.dimensions)]


def _fact(value):
    return DecisionFact(
        value=value, confidence=1, source="user", confirmed=True, updated_at=AS_OF
    )


def _garage_profile(garage, parking="garage") -> DecisionProfile:
    return DecisionProfile(
        budget_eur=_fact(30_000),
        primary_use=_fact("city"),
        annual_km=_fact(15_000),
        parking=_fact(parking),
        garage=GarageProfile(**{key: _fact(value) for key, value in garage.items()}),
    )


def _guided_garage_checks(profile, dimensions):
    response = process_guided_decision_turn(
        decision_id=DECISION_ID,
        profile_version=2,
        current_profile=profile,
        message="ok",
        advisor_repository=_OneCarRepository(dimensions),
        as_of=AS_OF,
    )
    return [
        check.model_dump(by_alias=True, mode="json", exclude={"vehicle_id", "spec_id"})
        for check in response.garage_compatibility
    ]


@pytest.mark.parametrize("case", CASES)
def test_guided_preview_garage_compatibility(case):
    garage, dimensions = CASES[case]
    checks = _guided_garage_checks(_garage_profile(garage), dimensions)
    assert checks == [GUIDED_EXPECTED[case]]


def test_guided_preview_checks_the_garage_only_while_parking_in_one():
    profile = _garage_profile(ROOMY_GARAGE, parking="outdoor_space")
    assert _guided_garage_checks(profile, SMALL_CAR) == []


def test_both_garage_schemas_name_the_same_dimensions():
    assert list(GarageProfile.model_fields) == list(
        AdvisorGarageDimensions.model_fields
    )
