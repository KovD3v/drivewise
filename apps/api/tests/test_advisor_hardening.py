"""F-16 bounds, legacy safety ratings and Model Analysis parity."""

from datetime import datetime, timezone
from pathlib import Path
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.api.dependencies import get_advisor_repository, get_vehicles_repository
from app.ingestion.catalog import import_catalog, load_catalog
from app.main import app
from app.repositories.advisor import AdvisorRepository
from app.schemas.advisor import AdvisorRecommendationRequest, ModelAnalysisRequest
from app.schemas.vehicles import VehicleResolveResponse
from app.services.advisor.model_analysis import build_model_analysis


VEHICLE_ID = UUID("00000000-0000-4000-8000-000000000101")
OTHER_VEHICLE_ID = UUID("00000000-0000-4000-8000-000000000102")
DEFAULT_SPEC_ID = UUID("20000000-0000-4000-8000-000000000101")
SECOND_SPEC_ID = UUID("20000000-0000-4000-8000-000000000102")
OTHER_SPEC_ID = UUID("20000000-0000-4000-8000-000000000103")
HUGE = "1" + "0" * 400
V1_CATALOG = Path(__file__).resolve().parents[3] / "data/fixtures/catalog/catalog-v1.synthetic.json"
V1_OFFERS_SEEN = datetime(2026, 7, 16, 12, tzinfo=timezone.utc)


def test_v1_safety_ratings_reach_only_their_spec_and_only_from_permitted_sources(conn):
    payload = load_catalog(V1_CATALOG)
    rated = next(variant for variant in payload.variants if variant.safety_ratings)
    rated.safety_ratings[0].source_key = "drivewise-synthetic-review-only"
    import_catalog(conn, payload, file_name="pytest-catalog-safety.json")

    def ratings():
        candidates = AdvisorRepository(conn).list_candidates(as_of=V1_OFFERS_SEEN)
        return {
            candidate["spec"]["variant_key"]: [
                rating["assessment_system"]
                for rating in candidate["decision_context"]["safety"]["ratings"]
            ]
            for candidate in candidates
        }

    assert not any(ratings().values())
    conn.execute(
        "UPDATE sources SET ranking_permission = 'permitted' "
        "WHERE source_key = 'drivewise-synthetic-review-only'"
    )
    shown = ratings()
    assert shown.pop(rated.variant_key) == ["Synthetic Euro NCAP"]
    assert shown and all(not r for r in shown.values())


def _vehicle(vehicle_id=VEHICLE_ID):
    return {
        "id": vehicle_id,
        "make": "Fiat",
        "model": "Panda",
        "model_year": 2024,
        "body_style": "city_car",
        "fuel_type": "petrol",
        "market": "IT",
        "base_price_eur": 15_000,
    }


def _spec(spec_id, *, is_default, list_price):
    return {
        "id": spec_id,
        "variant_key": f"variant-{spec_id}",
        "is_default": is_default,
        "trim": "Trim",
        "body_style": "city_car",
        "fuel_type": "petrol",
        "list_price_eur": list_price,
        "consumption_l_100km": 5.0,
        "seats": 5,
        "cargo_volume_liters": 300,
    }


def _candidate(listings=()):
    return {
        "vehicle": _vehicle(),
        "specs": [
            _spec(DEFAULT_SPEC_ID, is_default=True, list_price=18_000),
            _spec(SECOND_SPEC_ID, is_default=False, list_price=24_000),
        ],
        "listings": list(listings),
    }


def _resolved_default_spec():
    return VehicleResolveResponse.model_validate(
        {
            "query": "fiat panda",
            "normalized_query": "fiat panda",
            "status": "matched",
            "matches": [
                {
                    "confidence": 0.95,
                    "match_level": "spec",
                    "vehicle": _vehicle(),
                    "spec": _spec(DEFAULT_SPEC_ID, is_default=True, list_price=18_000),
                    "matched_fields": ["make", "model"],
                    "warnings": [],
                }
            ],
        }
    )


def _analyse(spec_id, candidate=None):
    return build_model_analysis(
        ModelAnalysisRequest(
            query="fiat panda",
            spec_id=spec_id,
            asking_price_eur=20_000,
            current_km=10_000,
            analysis_scope=["price"],
        ),
        [candidate or _candidate()],
        _resolved_default_spec(), as_of=datetime.now(timezone.utc),
    )


def test_query_with_explicit_spec_keeps_the_callers_spec():
    response = _analyse(SECOND_SPEC_ID)

    assert response.resolved_spec is not None
    assert response.resolved_spec.id == SECOND_SPEC_ID
    assert response.estimated_costs.market_reference_price_eur == 24_000


def test_query_without_spec_uses_the_resolvers_spec():
    response = _analyse(None)

    assert response.resolved_spec is not None
    assert response.resolved_spec.id == DEFAULT_SPEC_ID


def test_explicit_spec_of_another_vehicle_is_reported_not_replaced():
    response = _analyse(OTHER_SPEC_ID)

    assert response.resolved_spec is None
    assert "requested_spec_not_found" in response.warnings
    assert "resolved_spec" in response.missing_data



def _listing(price, *, condition, mileage, spec_id=DEFAULT_SPEC_ID):
    return {
        "id": UUID(int=price),
        "vehicle_id": VEHICLE_ID,
        "spec_id": spec_id,
        "price_eur": price,
        "condition": condition,
        "mileage": mileage,
    }


def test_used_offer_without_mileage_never_sets_the_reference_price():
    candidate = _candidate(
        [
            _listing(50_000, condition="used", mileage=None),
            _listing(19_000, condition="new", mileage=None),
            _listing(17_000, condition="used", mileage=30_000),
        ]
    )

    response = _analyse(None, candidate)

    assert response.estimated_costs.market_reference_price_eur == 18_000


def test_only_unknown_mileage_offers_fall_back_to_the_list_price():
    candidate = _candidate(
        [
            _listing(50_000, condition="used", mileage=None),
            _listing(40_000, condition="certified", mileage=None),
        ]
    )

    response = _analyse(None, candidate)

    assert response.estimated_costs.market_reference_price_eur == 18_000
    assert any("prezzo di listino" in sentence for sentence in response.assumptions)



@pytest.mark.parametrize(
    ("field", "limit"),
    [
        ("budget_max_eur", 10_000_000),
        ("budget_min_eur", 10_000_000),
        ("annual_km", 500_000),
        ("max_mileage", 5_000_000),
        ("passengers_usual", 20),
        ("children_count", 20),
    ],
)
def test_advisor_request_accepts_the_limit_and_rejects_one_more(field, limit):
    base = {"budget_max_eur": 10_000_000, "primary_use": "city"}
    AdvisorRecommendationRequest.model_validate({**base, field: limit})
    with pytest.raises(ValidationError):
        AdvisorRecommendationRequest.model_validate({**base, field: limit + 1})


@pytest.mark.parametrize(
    ("field", "limit"),
    [("asking_price_eur", 10_000_000), ("current_km", 5_000_000)],
)
def test_model_analysis_request_accepts_the_limit_and_rejects_one_more(field, limit):
    base = {"vehicle_id": str(VEHICLE_ID)}
    ModelAnalysisRequest.model_validate({**base, field: limit})
    with pytest.raises(ValidationError):
        ModelAnalysisRequest.model_validate({**base, field: limit + 1})


@pytest.fixture
def unreachable_repositories():
    class Unreachable:
        def __getattr__(self, name):
            raise AssertionError(f"validation must fail before {name} is used")

    app.dependency_overrides[get_advisor_repository] = Unreachable
    app.dependency_overrides[get_vehicles_repository] = Unreachable
    yield
    app.dependency_overrides.clear()


@pytest.mark.parametrize(
    ("path", "body"),
    [
        (
            "/advisor/recommendations",
            '{"budget_max_eur": 20000, "primary_use": "city", "annual_km": %s}',
        ),
        (
            "/advisor/recommendations",
            '{"budget_max_eur": %s, "primary_use": "city"}',
        ),
        (
            "/advisor/recommendations",
            '{"budget_max_eur": 20000, "primary_use": "city", "max_mileage": %s}',
        ),
        ("/advisor/model-analysis", '{"vehicle_id": "%s", "current_km": %%s}' % VEHICLE_ID),
        (
            "/advisor/model-analysis",
            '{"vehicle_id": "%s", "asking_price_eur": %%s}' % VEHICLE_ID,
        ),
    ],
)
def test_four_hundred_digit_numbers_are_a_clean_422(
    unreachable_repositories, path, body
):
    response = TestClient(app).post(
        path,
        content=body % HUGE,
        headers={"Content-Type": "application/json"},
    )

    assert response.status_code == 422
    assert response.json()["detail"]
