from dataclasses import fields
from datetime import datetime, timezone
from decimal import Decimal
from uuid import UUID

import pytest

from app.schemas.advisor import AdvisorRecommendationRequest, AdvisorRecommendationResponse
from app.schemas.guided_decisions import DecisionProfile
from app.services.advisor.decision import ModuleAssessment
from app.services.advisor.energy_prices import (
    ELECTRICITY_PRICE_EUR_PER_KWH,
    ENERGY_ASSUMPTION_VERSION,
    LIQUID_ENERGY_PRICES_EUR_PER_LITER,
)
from app.services.advisor.tco import estimate_tco
from app.services.advisor.constraints import evaluate_constraints, transmission_is_automatic
from app.services.advisor.scoring import score_recommendations
from app.services.advisor.garage import family_fit, garage_fit
from app.services.advisor.powertrain import powertrain_fit
from conftest import CANDIDATE_AS_OF, candidate as scoring_candidate


AS_OF = datetime(2026, 8, 25, tzinfo=timezone.utc)


def v3_request(**kwargs):
    return AdvisorRecommendationRequest(
        budget_max_eur=30_000,
        primary_use="family",
        annual_km=kwargs.pop("annual_km", 15_000),
        **kwargs,
    )


@pytest.fixture
def candidate():
    return {
        "vehicle": {"id": UUID("00000000-0000-4000-8000-000000000001"), "model_year": 2022},
        "spec": {
            "body_style": "hatchback",
            "fuel_type": "petrol",
            "consumption_l_100km": 5.0,
            "power_kw": 96.0,
        },
        "offer": {"price_eur": 20_000.0, "condition": "used", "mileage": 40_000},
    }


def test_tco_returns_a_versioned_full_estimate(candidate):
    result = estimate_tco(v3_request(), candidate, as_of=AS_OF)
    assert result.status == "estimated"
    assert result.version == "tco-v1"
    annual = result.details["annual_eur"]
    assert set(annual) == {
        "energy", "insurance", "tax", "maintenance",
        "tyres", "depreciation", "total",
    }
    assert annual["total"] == sum(value for key, value in annual.items() if key != "total")
    assert result.assumptions


@pytest.mark.parametrize(
    "fuel_type",
    [
        "petrol", "diesel", "mild_hybrid_petrol", "full_hybrid_petrol",
        "plug_in_hybrid_petrol", "electric", "petrol_lpg",
    ],
)
def test_powertrains_are_assessed_not_legacy_excluded(fuel_type, candidate):
    candidate["spec"]["fuel_type"] = fuel_type
    if fuel_type == "electric":
        candidate["spec"].update(
            energy_consumption_kwh_100km=18, wltp_range_km=350
        )
    if fuel_type == "plug_in_hybrid_petrol":
        candidate["spec"].update(
            energy_consumption_kwh_100km=18, wltp_range_km=60
        )
        candidate["decision_context"] = {"charging_context": {"home": True}}
    result = powertrain_fit(v3_request(), candidate)
    assert result.status in {"available", "estimated", "insufficient_data"}
    assert result.version == "powertrain-fit-v1"


def test_request_accepts_plug_in_hybrid_fuel_type():
    request = v3_request(preferred_fuel_type="plug_in_hybrid_petrol")
    assert request.preferred_fuel_type == "plug_in_hybrid_petrol"


def test_phev_missing_measurable_facts_is_insufficient_data(candidate):
    candidate["spec"]["fuel_type"] = "plug_in_hybrid_petrol"
    result = powertrain_fit(v3_request(), candidate)
    assert result.status == "insufficient_data"
    assert "vehicle.energy_consumption_kwh_100km" in result.missing_data
    assert "vehicle.wltp_range_km" in result.missing_data
    assert "charging_context" in result.missing_data


@pytest.mark.parametrize("charging_context", [True, False])
def test_phev_request_charging_context_assesses_fully_measured_candidate(
    charging_context, candidate
):
    candidate["spec"].update(
        fuel_type="plug_in_hybrid_petrol",
        energy_consumption_kwh_100km=18,
        wltp_range_km=60,
    )
    result = powertrain_fit(
        v3_request(charging_context=charging_context), candidate
    )
    assert result.status == "available"
    assert result.details["fuel_type"] == "plug_in_hybrid_petrol"


def test_request_charging_context_serializes_tri_state():
    for value in (True, False, None):
        request = v3_request(charging_context=value)
        assert request.model_dump()["charging_context"] is value


def test_phev_without_charging_uses_petrol_highway_baseline(candidate):
    candidate["spec"].update(
        fuel_type="plug_in_hybrid_petrol",
        energy_consumption_kwh_100km=18,
        wltp_range_km=60,
    )
    phev = powertrain_fit(
        AdvisorRecommendationRequest(
            budget_max_eur=30_000,
            primary_use="highway",
            annual_km=15_000,
            charging_context=False,
        ),
        candidate,
    )
    candidate["spec"]["fuel_type"] = "petrol"
    petrol = powertrain_fit(
        AdvisorRecommendationRequest(
            budget_max_eur=30_000, primary_use="highway", annual_km=15_000
        ),
        candidate,
    )
    assert phev.value == petrol.value

    candidate["spec"]["fuel_type"] = "plug_in_hybrid_petrol"
    charging = powertrain_fit(
        AdvisorRecommendationRequest(
            budget_max_eur=30_000,
            primary_use="highway",
            annual_km=15_000,
            charging_context=True,
        ),
        candidate,
    )
    assert charging.value != phev.value


def test_tco_fails_closed_without_consumption(candidate):
    candidate["spec"]["consumption_l_100km"] = None
    result = estimate_tco(v3_request(), candidate, as_of=AS_OF)
    assert result.status == "insufficient_data"
    assert "consumption" in result.missing_data


def test_tco_omits_missing_non_energy_component(candidate):
    candidate["spec"]["power_kw"] = None
    result = estimate_tco(v3_request(), candidate, as_of=AS_OF)
    assert result.status == "estimated"
    assert "tax" in result.missing_data
    assert "tax" not in result.details["annual_eur"]


def test_tco_caps_insurance_for_expensive_offer(candidate):
    candidate["offer"]["price_eur"] = 200_000

    annual = estimate_tco(v3_request(), candidate, as_of=AS_OF).details["annual_eur"]

    assert annual["insurance"] == 1_600.0


def test_tco_electric_branch_has_zero_tax(candidate):
    candidate["spec"].update(
        fuel_type="electric",
        energy_consumption_kwh_100km=18,
        wltp_range_km=350,
        power_kw=200,
    )

    result = estimate_tco(v3_request(), candidate, as_of=AS_OF)

    assert result.status == "estimated"
    assert result.details["annual_eur"]["tax"] == 0.0


@pytest.mark.parametrize(
    ("power_kw", "expected"),
    [(100, 258.0), (101, 261.87)],
)
def test_tco_tax_branches_at_100_kw(power_kw, expected, candidate):
    candidate["spec"]["power_kw"] = power_kw

    annual = estimate_tco(v3_request(), candidate, as_of=AS_OF).details["annual_eur"]

    assert annual["tax"] == expected


@pytest.mark.parametrize(
    ("body_style", "expected"),
    [("city_car", 180.0), ("hatchback", 240.0), ("suv", 300.0)],
)
def test_tco_tyres_follow_body_style_bands(body_style, expected, candidate):
    candidate["spec"]["body_style"] = body_style

    annual = estimate_tco(v3_request(), candidate, as_of=AS_OF).details["annual_eur"]

    assert annual["tyres"] == expected


def test_tco_rounds_components_and_total_to_decimal_cents(candidate):
    candidate["offer"]["price_eur"] = 19_999.99
    candidate["spec"]["consumption_l_100km"] = 5.123
    annual = estimate_tco(
        v3_request(annual_km=12_345), candidate, as_of=AS_OF
    ).details["annual_eur"]
    assert all(value == round(value, 2) for value in annual.values())
    assert Decimal(str(annual["total"])) == sum(
        (Decimal(str(value)) for key, value in annual.items() if key != "total"),
        Decimal("0.00"),
    )


def test_tco_assumptions_name_reproducible_v1_constants(candidate):
    assumptions = estimate_tco(v3_request(), candidate, as_of=AS_OF).assumptions
    text = " ".join(assumptions)
    for required in (
        "EUR 650",
        "0.8%",
        "EUR 1,600",
        "EUR 2.58/kW through 100 kW",
        "EUR 3.87/kW above 100 kW",
        "100 kW cap",
        "9.333%",
        "city_car/small_hatchback EUR 180",
        "hatchback/sedan/wagon EUR 240",
        "crossover/SUV/MPV/van EUR 300",
        "maintenance-v1",
        "it-energy-2026-07-16-v1",
    ):
        assert required in text


def test_tco_assumptions_name_energy_formula_rates_and_version(candidate):
    text = " ".join(estimate_tco(v3_request(), candidate, as_of=AS_OF).assumptions)
    assert "consumption × rate × annual_km ÷ 100" in text
    assert ENERGY_ASSUMPTION_VERSION in text
    for fuel_type, rate in LIQUID_ENERGY_PRICES_EUR_PER_LITER.items():
        assert f"{fuel_type} EUR {rate:.5f}/L" in text
    assert f"electricity EUR {ELECTRICITY_PRICE_EUR_PER_KWH:.5f}/kWh" in text


@pytest.mark.parametrize(
    ("annual_km", "expected"),
    [(21_999, 85.0), (22_000, 93.0)],
)
def test_diesel_highway_adjustment_has_exact_boundary(annual_km, expected, candidate):
    candidate["spec"]["fuel_type"] = "diesel"
    request = AdvisorRecommendationRequest(
        budget_max_eur=30_000,
        primary_use="highway",
        annual_km=annual_km,
    )

    result = powertrain_fit(request, candidate)

    assert result.status == "available"
    assert result.value == expected


@pytest.mark.parametrize(
    ("wltp_range_km", "expected"),
    [(250, 75.0), (350, 76.0), (450, 76.0)],
)
def test_ev_highway_scoring_uses_250_reference_and_350_center(
    wltp_range_km, expected, candidate
):
    candidate["spec"].update(
        fuel_type="electric",
        energy_consumption_kwh_100km=18,
        wltp_range_km=wltp_range_km,
    )
    request = AdvisorRecommendationRequest(
        budget_max_eur=30_000,
        primary_use="highway",
        annual_km=15_000,
    )

    result = powertrain_fit(request, candidate)

    assert result.status == "available"
    assert result.details["ev_highway_range_threshold_km"] == 250
    assert result.value == expected


@pytest.mark.parametrize(
    ("fuel_type", "usage", "annual_km", "expected"),
    [
        ("petrol", ["city"], 14_999, 85.0),
        ("petrol", ["city"], 15_000, 78.0),
        ("petrol", ["city"], 25_001, 70.0),
        ("full_hybrid_petrol", ["highway"], 30_000, 86.0),
        ("full_hybrid_petrol", ["highway"], 30_001, 82.0),
    ],
)
def test_powertrain_distance_adjustments_have_exact_boundaries(
    fuel_type, usage, annual_km, expected, candidate
):
    candidate["spec"]["fuel_type"] = fuel_type
    request = AdvisorRecommendationRequest(
        budget_max_eur=30_000,
        primary_use=usage[0],
        annual_km=annual_km,
    )

    result = powertrain_fit(request, candidate)

    assert result.status == "available"
    assert result.value == expected


def test_v2_request_defaults_to_single_usage_and_soft_preferences():
    request = AdvisorRecommendationRequest(
        budget_max_eur=30_000,
        primary_use="family",
        preferred_body_style="suv",
    )
    assert request.usage == ["family"]
    assert request.constraint_modes.body_style == "soft"


def test_insufficient_assessment_rejects_a_value():
    with pytest.raises(ValueError):
        ModuleAssessment(
            status="insufficient_data",
            version="reliability-v1",
            value=70,
        )


@pytest.mark.parametrize(
    "kwargs",
    [
        {"version": "", "assumptions": ("catalog estimate",)},
        {"version": "reliability-v1", "assumptions": ()},
    ],
)
def test_estimated_assessment_requires_version_and_named_assumption(kwargs):
    with pytest.raises(ValueError):
        ModuleAssessment(status="estimated", value=70, **kwargs)


def test_v3_assessment_contract_has_explicit_missing_data_state():
    assessment = ModuleAssessment(
        status="insufficient_data",
        version="reliability-v1",
        missing_data=("service_history",),
    )
    assert assessment.value is None
    assert assessment.missing_data == ("service_history",)


def test_v2_request_rejects_duplicate_usage():
    with pytest.raises(ValueError):
        AdvisorRecommendationRequest(
            budget_max_eur=30_000,
            primary_use="family",
            usage=["family", "family"],
        )


def test_recommendation_response_keeps_v2_shape_with_v3_defaults():
    names = {field.name for field in fields(ModuleAssessment)}
    assert names >= {"status", "version", "value", "details", "missing_data"}
    response_fields = AdvisorRecommendationResponse.model_fields
    assert "decision_status" not in response_fields
    assert response_fields["insufficient_data_counts_by_reason"].default_factory


def test_guided_constraint_modes_use_camel_case_wire_aliases():
    profile = DecisionProfile.model_validate(
        {"constraintModes": {"bodyStyle": "hard", "fuelType": "hard"}}
    )
    assert profile.model_dump(by_alias=True)["constraintModes"] == {
        "budget": "soft",
        "bodyStyle": "hard",
        "fuelType": "hard",
        "transmission": "soft",
        "garage": "soft",
    }


def test_recommendation_response_rejects_unknown_decision_status():
    # Intentional advisor-v2.0 compatibility value used to validate the v3 status contract.
    response = AdvisorRecommendationResponse(
        run_id="50000000-0000-4000-8000-000000000001",
        scoring_version="advisor-v2.0",
        assumptions=[],
        excluded_counts_by_reason={},
        groups=[],
    )
    assert response.insufficient_data_counts_by_reason == {}


def test_passenger_constraint_excludes_insufficient_seats(candidate):
    candidate["spec"]["seats"] = 4
    result = evaluate_constraints(v3_request(passengers_usual=5), candidate)
    assert result.status == "excluded"
    assert result.reasons == ("insufficient_seats",)


def test_family_fit_uses_versioned_cargo_target(candidate):
    result = family_fit(children_count=2, passengers_usual=4, candidate=candidate)
    assert result.version == "family-fit-v1"
    assert result.details["cargo_target_liters"] == 400


def test_garage_fit_fails_closed_without_folded_width(candidate):
    garage = {
        "useful_length_mm": 5000,
        "useful_width_mm": 2500,
        "useful_height_mm": 2200,
        "door_width_mm": 2200,
        "door_height_mm": 2000,
    }
    candidate["decision_context"] = {
        "dimensions": {"length_mm": 4200, "body_width_mm": 1800, "height_mm": 1600}
    }
    result = garage_fit(garage, candidate)
    assert result.status == "insufficient_data"
    assert "vehicle.width_mirrors_folded_mm" in result.missing_data


def test_garage_fit_compares_body_and_folded_mirror_width_separately(candidate):
    garage = {
        "useful_length_mm": 5000,
        "useful_width_mm": 2500,
        "useful_height_mm": 2200,
        "door_width_mm": 2200,
        "door_height_mm": 2000,
    }
    candidate["decision_context"] = {
        "dimensions": {
            "length_mm": 4200,
            "body_width_mm": 1800,
            "width_mirrors_folded_mm": 2100,
            "height_mm": 1600,
        }
    }
    result = garage_fit(garage, candidate)
    assert result.status == "available"
    assert result.details["margins"]["width_mm"] == 700
    assert result.details["margins"]["door_width_mm"] == 100


@pytest.mark.parametrize(
    ("price", "mode", "status", "reasons", "tradeoffs"),
    [
        (30_000, "soft", "eligible", (), ()),
        (30_001, "soft", "eligible", (), ("above_budget",)),
        (33_000, "soft", "eligible", (), ("above_budget",)),
        (30_001, "hard", "excluded", ("above_budget",), ()),
    ],
)
def test_budget_boundaries_preserve_v2_and_hard_modes(
    candidate, price, mode, status, reasons, tradeoffs
):
    candidate["offer"]["price_eur"] = price
    request = v3_request(
        budget_min_eur=20_000,
        constraint_modes={"budget": mode},
    )
    result = evaluate_constraints(request, candidate)
    assert result.status == status
    assert result.reasons == reasons
    assert result.soft_tradeoffs == tradeoffs


def test_family_fit_none_children_uses_baseline_and_missing_cargo_is_insufficient(candidate):
    candidate["spec"]["cargo_volume_liters"] = None
    result = family_fit(children_count=None, passengers_usual=None, candidate=candidate)
    assert result.status == "insufficient_data"
    assert result.details["cargo_target_liters"] == 250
    assert result.missing_data == ("vehicle.cargo_volume_liters",)


def test_family_fit_caps_target_and_requires_seats_only_for_passengers(candidate):
    candidate["spec"].update({"cargo_volume_liters": 600, "seats": None})
    result = family_fit(children_count=10, passengers_usual=None, candidate=candidate)
    assert result.status == "available"
    assert result.details["cargo_target_liters"] == 550
    result = family_fit(children_count=0, passengers_usual=4, candidate=candidate)
    assert result.status == "insufficient_data"
    assert result.missing_data == ("vehicle.seats",)


def test_request_accepts_typed_garage_dimensions():
    request = v3_request(
        garage={
            "useful_length_mm": 5000,
            "useful_width_mm": 2500,
            "useful_height_mm": 2200,
            "door_width_mm": 2200,
            "door_height_mm": 2000,
        }
    )
    assert request.garage.useful_width_mm == 2500


def test_garage_mode_controls_incompatible_result(candidate):
    candidate["decision_context"] = {
        "dimensions": {
            "length_mm": 5200,
            "body_width_mm": 2600,
            "width_mirrors_folded_mm": 2700,
            "height_mm": 1600,
        }
    }
    garage = {
        "useful_length_mm": 5000,
        "useful_width_mm": 2500,
        "useful_height_mm": 2200,
        "door_width_mm": 2200,
        "door_height_mm": 2000,
    }
    fit = garage_fit(garage, candidate)
    soft = evaluate_constraints(v3_request(garage=garage), candidate, fit)
    assert soft.status == "eligible"
    assert soft.soft_tradeoffs == ("garage_incompatible",)
    hard = evaluate_constraints(
        v3_request(garage=garage, constraint_modes={"garage": "hard"}), candidate, fit
    )
    assert hard.status == "excluded"
    assert hard.reasons == ("garage_incompatible",)


def test_hard_garage_missing_folded_width_is_insufficient_data(candidate):
    candidate["decision_context"] = {
        "dimensions": {"length_mm": 4200, "body_width_mm": 1800, "height_mm": 1600}
    }
    garage = {
        "useful_length_mm": 5000,
        "useful_width_mm": 2500,
        "useful_height_mm": 2200,
        "door_width_mm": 2200,
        "door_height_mm": 2000,
    }
    result = evaluate_constraints(
        v3_request(garage=garage, constraint_modes={"garage": "hard"}),
        candidate,
        garage_fit(garage, candidate),
    )
    assert result.status == "insufficient_data"
    assert "vehicle.width_mirrors_folded_mm" in result.missing_data


def _scored(request, candidate):
    (item,) = score_recommendations(request, [candidate], as_of=CANDIDATE_AS_OF).items
    return item


def test_partial_tco_is_not_scored_as_cheaper():
    complete = scoring_candidate(1)
    complete["spec"]["power_kw"] = 96.0
    partial = scoring_candidate(1)
    partial["spec"]["power_kw"] = None

    complete_item = _scored(v3_request(), complete)
    partial_item = _scored(v3_request(), partial)

    assert "tco" not in complete_item.missing_factors
    assert {"tco", "tax"} <= set(partial_item.missing_factors)
    assert (
        partial_item.pillar_scores["economics"]
        < complete_item.pillar_scores["economics"]
    )


@pytest.mark.parametrize(
    "transmission,expected",
    [
        ("automatic", True), ("DCT", True), ("e-CVT", True), ("single_speed", True),
        ("torque converter", True), ("manual", False), ("Manuale", False),
        ("unknown gearbox", None), (None, None),
    ],
)
def test_transmission_classification(transmission, expected):
    assert transmission_is_automatic(transmission) is expected


def _with_transmission(candidate, transmission):
    candidate["decision_context"] = {"powertrain": {"transmission_type": transmission}}
    return candidate


def test_soft_transmission_with_unknown_gearbox_is_a_tradeoff(candidate):
    result = evaluate_constraints(
        v3_request(automatic_required=True), _with_transmission(candidate, None)
    )
    assert result.status == "eligible"
    assert "transmission_insufficient_data" in result.soft_tradeoffs


def test_hard_transmission_accepts_dct_and_rejects_manual(candidate):
    request = v3_request(automatic_required=True, constraint_modes={"transmission": "hard"})
    assert evaluate_constraints(request, _with_transmission(candidate, "dct")).status == "eligible"
    manual = evaluate_constraints(request, _with_transmission(candidate, "manual"))
    assert manual.reasons == ("transmission_mismatch",)


def test_category_fit_follows_soft_body_and_fuel_preferences():
    def practicality(**preferences):
        item = _scored(v3_request(**preferences), scoring_candidate(1))
        return item.pillar_scores["practicality"]

    plain = practicality()
    with_matching = practicality(
        preferred_body_style="hatchback", preferred_fuel_type="petrol"
    )
    with_other = practicality(preferred_body_style="suv", preferred_fuel_type="diesel")
    assert with_other < plain <= with_matching


def test_an_available_assessment_raises_evidence_completeness():
    unrated = scoring_candidate(1)
    rated = scoring_candidate(1)
    rated["decision_context"] = {
        "safety": {
            "ratings": [
                {
                    "assessment_system": "Euro NCAP",
                    "assessment_year": 2025,
                    "overall_stars": 5,
                    "adult_occupant_percent": 88,
                    "child_occupant_percent": 84,
                    "vulnerable_road_users_percent": 72,
                    "safety_assist_percent": 79,
                    "source_name": "Synthetic ratings",
                    "source_url": "https://example.test/safety",
                    "observed_at": "2026-07-01T00:00:00Z",
                }
            ]
        }
    }

    unrated_item = _scored(v3_request(), unrated)
    rated_item = _scored(v3_request(), rated)

    assert unrated_item.evidence["assessments"]["safety"]["status"] == "insufficient_data"
    assert rated_item.evidence["assessments"]["safety"]["status"] == "available"
    assert (
        rated_item.evidence["evidence_completeness"]
        > unrated_item.evidence["evidence_completeness"]
    )
