from datetime import datetime, timezone
from uuid import UUID

import pytest
from fastapi.testclient import TestClient

from app.api.dependencies import get_advisor_repository, get_vehicles_repository
from app.main import app
from app.repositories.catalog_read import spec_from_row
from app.schemas.advisor import ModelAnalysisRequest
from app.services.advisor import messages_it
from app.services.advisor.energy_prices import energy_rate
from app.services.advisor.model_analysis import build_model_analysis
from app.services.advisor.policy import DEFAULT_ANNUAL_KM


FIAT_ID = UUID("00000000-0000-4000-8000-000000000001")
FIAT_SPEC_ID = UUID("20000000-0000-4000-8000-000000000001")
FIAT_LISTING_ID = UUID("30000000-0000-4000-8000-000000000001")
GOLF_2024_ID = UUID("00000000-0000-4000-8000-000000000003")
GOLF_2023_ID = UUID("00000000-0000-4000-8000-000000000013")
GOLF_2024_SPEC_ID = UUID("20000000-0000-4000-8000-000000000003")
GOLF_2023_SPEC_ID = UUID("20000000-0000-4000-8000-000000000013")


def vehicle_row(
    *,
    vehicle_id: UUID,
    make: str,
    model: str,
    model_year: int,
    body_style: str,
    fuel_type: str,
    market: str,
    base_price_eur: float,
    spec_id: UUID,
    trim: str,
    consumption_l_100km: float | None,
    wltp_range_km: int | None = None,
    co2_g_km: int | None = None,
) -> dict:
    return {
        "id": vehicle_id,
        "make": make,
        "model": model,
        "model_year": model_year,
        "body_style": body_style,
        "fuel_type": fuel_type,
        "market": market,
        "base_price_eur": base_price_eur,
        "spec_id": spec_id,
        "trim": trim,
        "drivetrain": "fwd",
        "transmission": "6-speed manual",
        "engine": trim,
        "horsepower": 100,
        "battery_kwh": None,
        "consumption_l_100km": consumption_l_100km,
        "wltp_range_km": wltp_range_km,
        "co2_g_km": co2_g_km,
        "euro_emission_standard": "Euro 6e",
        "seats": 5,
        "cargo_volume_liters": 300.00,
    }


def candidate_from_row(row: dict, *, listing_price: float, mileage: int) -> dict:
    vehicle = {
        "id": row["id"],
        "make": row["make"],
        "model": row["model"],
        "model_year": row["model_year"],
        "body_style": row["body_style"],
        "fuel_type": row["fuel_type"],
        "market": row["market"],
        "base_price_eur": row["base_price_eur"],
    }
    spec = {
        "id": row["spec_id"],
        "trim": row["trim"],
        "drivetrain": row["drivetrain"],
        "transmission": row["transmission"],
        "engine": row["engine"],
        "horsepower": row["horsepower"],
        "battery_kwh": row["battery_kwh"],
        "consumption_l_100km": row["consumption_l_100km"],
        "wltp_range_km": row["wltp_range_km"],
        "co2_g_km": row["co2_g_km"],
        "euro_emission_standard": row["euro_emission_standard"],
        "seats": row["seats"],
        "cargo_volume_liters": row["cargo_volume_liters"],
    }
    return {
        "vehicle": vehicle,
        "specs": [spec],
        "listings": [
            {
                "id": FIAT_LISTING_ID,
                "vehicle_id": row["id"],
                "source_id": UUID("10000000-0000-4000-8000-000000000001"),
                "listing_ref": f"seed-{row['make']}-{row['model']}",
                "title": f"{row['make']} {row['model']} {row['trim']}",
                "price_eur": listing_price,
                "mileage": mileage,
                "condition": "used",
                "location_region": "Piemonte",
                "listed_at": "2026-01-15",
            }
        ],
    }


FIAT_ROW = vehicle_row(
    vehicle_id=FIAT_ID,
    make="Fiat",
    model="Panda",
    model_year=2024,
    body_style="city_car",
    fuel_type="mild_hybrid_petrol",
    market="IT",
    base_price_eur=15500.00,
    spec_id=FIAT_SPEC_ID,
    trim="1.0 FireFly Hybrid",
    consumption_l_100km=5.00,
    co2_g_km=113,
)

GOLF_2024_ROW = vehicle_row(
    vehicle_id=GOLF_2024_ID,
    make="Volkswagen",
    model="Golf",
    model_year=2024,
    body_style="hatchback",
    fuel_type="petrol",
    market="EU",
    base_price_eur=30250.00,
    spec_id=GOLF_2024_SPEC_ID,
    trim="1.5 TSI",
    consumption_l_100km=5.40,
    co2_g_km=123,
)

GOLF_2023_ROW = vehicle_row(
    vehicle_id=GOLF_2023_ID,
    make="Volkswagen",
    model="Golf",
    model_year=2023,
    body_style="hatchback",
    fuel_type="petrol",
    market="EU",
    base_price_eur=28600.00,
    spec_id=GOLF_2023_SPEC_ID,
    trim="1.5 TSI",
    consumption_l_100km=5.50,
    co2_g_km=125,
)


class FakeVehiclesRepository:
    def __init__(self, rows: list[dict]) -> None:
        self.rows = rows
        self.last_resolve_market = None

    def list_resolve_candidates(self, market):
        self.last_resolve_market = market
        return [
            {**row, "spec": spec_from_row(row)}
            for row in self.rows
            if row["market"] == market
        ]


class FakeAdvisorRepository:
    def __init__(self, candidates: list[dict]) -> None:
        self.candidates = candidates

    def list_model_analysis_candidates(self, *, as_of):
        return self.candidates


@pytest.fixture
def fake_repositories():
    vehicles_repository = FakeVehiclesRepository(
        [FIAT_ROW, GOLF_2024_ROW, GOLF_2023_ROW]
    )
    advisor_repository = FakeAdvisorRepository(
        [
            candidate_from_row(FIAT_ROW, listing_price=14200.00, mileage=6400),
            candidate_from_row(GOLF_2024_ROW, listing_price=28900.00, mileage=9500),
            candidate_from_row(GOLF_2023_ROW, listing_price=26500.00, mileage=34000),
        ]
    )
    app.dependency_overrides[get_vehicles_repository] = lambda: vehicles_repository
    app.dependency_overrides[get_advisor_repository] = lambda: advisor_repository
    yield vehicles_repository, advisor_repository
    app.dependency_overrides.clear()


@pytest.fixture
def client(fake_repositories):
    return TestClient(app)


def test_post_model_analysis_resolves_query_and_returns_completed_contract(
    client,
    fake_repositories,
):
    vehicles_repository, _ = fake_repositories

    response = client.post(
        "/advisor/model-analysis",
        json={
            "query": "fiat panda 1.0 firefly hybrid 2024",
            "market": "IT",
            "asking_price_eur": 14500,
            "current_km": 6400,
            "usage_profile": ["city", "mixed"],
            "analysis_scope": ["price", "maintenance", "red_flags", "tco"],
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "completed"
    assert payload["resolved_vehicle"]["id"] == str(FIAT_ID)
    assert payload["resolved_spec"]["id"] == str(FIAT_SPEC_ID)
    assert not {
        "identity",
        "dimensions",
        "powertrain",
        "transmission_details",
        "performance",
        "official_efficiency",
        "maintenance_schedule",
        "safety",
        "technology_comfort",
        "media",
    }.intersection(payload["resolved_spec"])
    assert payload["verdict"] == "interesting_with_checks"
    assert payload["price_assessment"] == "in_range"
    assert payload["estimated_costs"]["market_reference_price_eur"] == 14200.00
    assert payload["estimated_costs"]["estimated_annual_maintenance_eur"] > 0
    assert payload["red_flags"] == []
    assert "verify_service_history" in payload["checklist"]
    assert payload["confidence"] >= 0.74
    assert payload["warnings"] == []
    assert payload["missing_data"] == []
    assert payload["next_actions"] == [
        "modify_parameters",
        "open_checklist",
        "compare_alternatives",
    ]
    assert vehicles_repository.last_resolve_market == "IT"


def test_post_model_analysis_returns_low_confidence_for_ambiguous_model(client):
    response = client.post(
        "/advisor/model-analysis",
        json={
            "query": "volkswagen golf 1.5 tsi",
            "market": "EU",
            "asking_price_eur": 28000,
            "current_km": 12000,
            "usage_profile": ["mixed"],
            "analysis_scope": ["price", "red_flags"],
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "low_confidence"
    assert payload["resolved_vehicle"]["make"] == "Volkswagen"
    assert payload["resolved_spec"]["trim"] == "1.5 TSI"
    assert payload["confidence"] < 0.74
    assert "vehicle_resolution_ambiguous" in payload["warnings"]
    assert payload["next_actions"][0] == "modify_parameters"


def test_post_model_analysis_flags_price_above_range(client):
    response = client.post(
        "/advisor/model-analysis",
        json={
            "query": "fiat panda 1.0 firefly hybrid 2024",
            "market": "IT",
            "asking_price_eur": 19000,
            "current_km": 6400,
            "usage_profile": ["city"],
            "analysis_scope": ["price", "red_flags"],
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "completed"
    assert payload["verdict"] == "risky_at_price"
    assert payload["price_assessment"] == "above_range"
    assert "asking_price_above_reference" in payload["red_flags"]
    assert "asking_price_above_market_reference" in payload["warnings"]


def test_model_analysis_uses_only_offers_for_the_selected_variant(
    client,
    fake_repositories,
):
    _, advisor_repository = fake_repositories
    candidate = advisor_repository.candidates[0]
    alternate_spec_id = UUID("20000000-0000-4000-8000-000000000099")
    alternate_spec = {
        **candidate["specs"][0],
        "id": alternate_spec_id,
        "trim": "Unrelated expensive trim",
        "list_price_eur": 32000,
    }
    candidate["specs"].append(alternate_spec)
    candidate["listings"][0]["spec_id"] = FIAT_SPEC_ID
    candidate["listings"].append(
        {
            **candidate["listings"][0],
            "id": UUID("30000000-0000-4000-8000-000000000099"),
            "spec_id": alternate_spec_id,
            "price_eur": 32000,
        }
    )

    response = client.post(
        "/advisor/model-analysis",
        json={
            "vehicle_id": str(FIAT_ID),
            "spec_id": str(FIAT_SPEC_ID),
            "asking_price_eur": 14200,
            "analysis_scope": ["price"],
        },
    )

    assert response.status_code == 200
    assert response.json()["estimated_costs"]["market_reference_price_eur"] == 14200


def test_post_model_analysis_honors_maintenance_only_scope(client):
    response = client.post(
        "/advisor/model-analysis",
        json={
            "vehicle_id": str(FIAT_ID),
            "market": "IT",
            "current_km": 6400,
            "usage_profile": ["city"],
            "analysis_scope": ["maintenance"],
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "completed"
    assert payload["price_assessment"] == "unknown"
    assert payload["estimated_costs"]["market_reference_price_eur"] is None
    assert payload["estimated_costs"]["estimated_annual_maintenance_eur"] > 0
    assert payload["estimated_costs"]["estimated_monthly_energy_eur"] is None
    assert payload["estimated_costs"]["estimated_depreciation_3y_eur"] is None
    assert "asking_price_eur" not in payload["missing_data"]


def test_post_model_analysis_does_not_fallback_for_unknown_spec(client):
    response = client.post(
        "/advisor/model-analysis",
        json={
            "vehicle_id": str(FIAT_ID),
            "spec_id": "20000000-0000-4000-8000-999999999999",
            "market": "IT",
            "current_km": 6400,
            "analysis_scope": ["maintenance"],
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["resolved_vehicle"]["id"] == str(FIAT_ID)
    assert payload["resolved_spec"] is None
    assert "requested_spec_not_found" in payload["warnings"]
    assert "resolved_spec" in payload["missing_data"]


def test_post_model_analysis_rejects_empty_scope(client):
    response = client.post(
        "/advisor/model-analysis",
        json={
            "vehicle_id": str(FIAT_ID),
            "analysis_scope": [],
        },
    )

    assert response.status_code == 422


def test_model_analysis_uses_exact_selected_variant_for_price_energy_and_checks():
    electric_spec_id = UUID("20000000-0000-4000-8000-000000000099")
    petrol_spec = {
        **candidate_from_row(FIAT_ROW, listing_price=18_000, mileage=1_000)[
            "specs"
        ][0],
        "variant_key": "it-fiat-panda-2024-tour-petrol",
        "is_default": True,
        "trim": "Tour",
        "body_style": "city_car",
        "fuel_type": "petrol",
        "list_price_eur": 18_000,
        "consumption_l_100km": 5.0,
        "energy_consumption_kwh_100km": None,
    }
    electric_spec = {
        **petrol_spec,
        "id": electric_spec_id,
        "variant_key": "it-fiat-panda-2024-tour-electric",
        "is_default": False,
        "body_style": "suv",
        "fuel_type": "electric",
        "list_price_eur": 30_000,
        "consumption_l_100km": None,
        "energy_consumption_kwh_100km": 20.0,
        "wltp_range_km": 350,
    }
    vehicle = {
        "id": FIAT_ID,
        "make": "Fiat",
        "model": "Panda",
        "model_year": 2024,
        "body_style": "suv",
        "fuel_type": "petrol",
        "market": "IT",
        "base_price_eur": 18_000,
    }
    candidate = {
        "vehicle": vehicle,
        "specs": [electric_spec, petrol_spec],
        "listings": [
            {"spec_id": petrol_spec["id"], "price_eur": 18_000},
            {"spec_id": electric_spec_id, "price_eur": 30_000},
        ],
    }

    electric = build_model_analysis(
        ModelAnalysisRequest(
            vehicle_id=FIAT_ID,
            spec_id=electric_spec_id,
            asking_price_eur=30_000,
            current_km=12_000,
            usage_profile=["mixed"],
            analysis_scope=["price", "maintenance", "red_flags", "tco"],
        ),
        [candidate], as_of=datetime.now(timezone.utc),
    )
    assert electric.resolved_spec is not None
    assert electric.resolved_spec.id == electric_spec_id
    assert electric.estimated_costs.market_reference_price_eur == 30_000
    assert electric.estimated_costs.estimated_monthly_energy_eur == 59.19
    assert electric.estimated_costs.estimated_annual_maintenance_eur == 510
    assert "check_battery_health_report" in electric.checklist
    assert "check_hybrid_system_diagnostics" not in electric.checklist

    default_variant = build_model_analysis(
        ModelAnalysisRequest(
            vehicle_id=FIAT_ID,
            asking_price_eur=18_000,
            current_km=12_000,
            usage_profile=["mixed"],
            analysis_scope=["price", "maintenance", "red_flags", "tco"],
        ),
        [candidate], as_of=datetime.now(timezone.utc),
    )
    assert default_variant.resolved_spec is not None
    assert default_variant.resolved_spec.id == petrol_spec["id"]
    assert default_variant.estimated_costs.market_reference_price_eur == 18_000
    assert default_variant.estimated_costs.estimated_monthly_energy_eur == 95.83
    assert default_variant.estimated_costs.estimated_annual_maintenance_eur == 590


@pytest.mark.parametrize(
    ("listings", "list_price", "base_price", "expected_price", "says"),
    [
        ([{"price_eur": 21_000, "condition": "new"}], 20_000, 19_000, 21_000, "offerte recenti"),
        ([], 20_000, 19_000, 20_000, "prezzo di listino di questa versione"),
        ([], None, 19_000, 19_000, "prezzo base del modello"),
        ([], None, None, None, "Non abbiamo un prezzo di riferimento"),
    ],
)
def test_model_analysis_says_where_its_reference_price_comes_from(
    listings, list_price, base_price, expected_price, says
):
    spec_id = UUID("20000000-0000-4000-8000-0000000000c1")
    vehicle_id = UUID("00000000-0000-4000-8000-0000000000c1")
    candidate = {
        "vehicle": {
            "id": vehicle_id, "make": "Zephra", "model": "Tavo", "model_year": 2026,
            "body_style": "hatchback", "fuel_type": "petrol", "market": "IT",
            "base_price_eur": base_price,
        },
        "specs": [
            {
                "id": spec_id, "variant_key": "zephra-tavo-petrol", "is_default": True,
                "trim": "Synthetic", "body_style": "hatchback", "fuel_type": "petrol",
                "list_price_eur": list_price, "consumption_l_100km": 5.9,
            }
        ],
        "listings": [{**listing, "spec_id": spec_id} for listing in listings],
    }
    result = build_model_analysis(
        ModelAnalysisRequest(vehicle_id=vehicle_id, analysis_scope=["price"]),
        [candidate], as_of=datetime.now(timezone.utc),
    )
    assert result.estimated_costs.market_reference_price_eur == expected_price
    reference = [line for line in result.assumptions if "prezzo di riferimento" in line.lower()]
    assert len(reference) == 1 and says in reference[0]


@pytest.mark.parametrize("fuel_type", ["diesel", "petrol_lpg"])
def test_model_analysis_prices_each_fuel_at_its_own_rate(fuel_type):
    spec_id = UUID("20000000-0000-4000-8000-0000000000c3")
    vehicle_id = UUID("00000000-0000-4000-8000-0000000000c3")
    candidate = {
        "vehicle": {
            "id": vehicle_id, "make": "Zephra", "model": "Tavo", "model_year": 2026,
            "body_style": "hatchback", "fuel_type": fuel_type, "market": "IT",
        },
        "specs": [
            {
                "id": spec_id, "variant_key": "zephra-tavo", "is_default": True,
                "trim": "Synthetic", "body_style": "hatchback", "fuel_type": fuel_type,
                "consumption_l_100km": 6.0,
            }
        ],
        "listings": [],
    }
    result = build_model_analysis(
        ModelAnalysisRequest(
            vehicle_id=vehicle_id, usage_profile=["mixed"], analysis_scope=["tco"]
        ),
        [candidate], as_of=datetime.now(timezone.utc),
    )
    annual_km = DEFAULT_ANNUAL_KM["mixed"]
    expected = round(annual_km * 6.0 / 100 * energy_rate(fuel_type).price / 12, 2)
    assert result.estimated_costs.estimated_monthly_energy_eur == expected


def test_model_analysis_quotes_the_ranking_energy_prices():
    result = build_model_analysis(
        ModelAnalysisRequest(vehicle_id=UUID("00000000-0000-4000-8000-0000000000c2")),
        [],
        as_of=datetime.now(timezone.utc),
    )
    assert set(messages_it.energy_assumptions()) <= set(result.assumptions)
