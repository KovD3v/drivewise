"""Fixtures and fakes shared by more than one test module."""

from __future__ import annotations

import hashlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import psycopg
import pytest
from fastapi.testclient import TestClient
from psycopg import sql
from psycopg.rows import dict_row

from app.api.dependencies import (
    get_advisor_repository,
    get_clock,
    get_guided_decisions_repository,
)
from app.db.migrations import MIGRATIONS_PATH, run_migrations
from app.ingestion.catalog_v2 import CatalogV2
from app.ingestion.catalog_v2_writer import publish_catalog_v2, stage_catalog_v2
from app.main import app
from app.repositories.catalog_read import spec_columns
from app.repositories.guided_decisions import (
    GuidedDecisionNotFoundError,
    GuidedDecisionVersionConflictError,
)
from app.schemas.guided_decisions import (
    DecisionFact,
    DecisionProfile,
    GuidedDecisionRecord,
)

ROOT = Path(__file__).resolve().parents[3]

# The offers `candidate` builds were last seen on this day.
CANDIDATE_AS_OF = datetime(2026, 7, 16, 12, tzinfo=timezone.utc)
GUIDED_AS_OF = datetime(2026, 8, 12, 10, tzinfo=timezone.utc)


@pytest.fixture
def conn():
    url = os.getenv("TEST_DATABASE_URL")
    if not url:
        pytest.skip("TEST_DATABASE_URL is not configured")
    run_migrations(url)
    with psycopg.connect(url, row_factory=dict_row, autocommit=True) as connection:
        with connection.transaction(force_rollback=True):
            schema = f"v2_publication_{uuid4().hex}"
            connection.execute(
                sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema))
            )
            connection.execute(
                sql.SQL("SET LOCAL search_path TO {}, public").format(
                    sql.Identifier(schema)
                )
            )
            for migration in sorted(MIGRATIONS_PATH.glob("*.sql")):
                if not migration.name.startswith("0001"):
                    connection.execute(migration.read_text())
            yield connection


def bundle(tmp_path):
    data = json.loads(
        (ROOT / "data/fixtures/catalog/catalog-v2.synthetic.json").read_text()
    )
    for snapshot in data["snapshots"]:
        content = f"Synthetic test evidence {snapshot['id']}".encode()
        path = tmp_path / snapshot["artifact_path"]
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
        snapshot["content_sha256"] = hashlib.sha256(content).hexdigest()
    return data


def publish(conn, data, root, **kwargs):
    batch_id = stage_catalog_v2(
        conn, CatalogV2.model_validate(data), artifact_root=root
    )
    status = publish_catalog_v2(
        conn, batch_id, artifact_root=root, allow_synthetic=True, **kwargs
    )
    assert status == "published"
    return batch_id


def add_fact(data, metric, value, context=None, variant="metro-g1-ice"):
    observation = {
        "id": str(uuid4()),
        "snapshot_id": data["snapshots"][0]["id"],
        "variant_key": variant,
        "metric": metric,
        "raw_value": str(value),
        "raw_unit": "count",
        "value_min": value,
        "value_max": value,
        "unit": "count",
        "context": context or {"market": "IT"},
        "evidence_excerpt": "Synthetic test fact",
        "evidence_locator": "test",
        "extractor_version": "test-1",
    }
    units = {
        "cargo_volume_liters": "l",
        "liquid_consumption_l_100km": "l/100km",
        "mass_kg": "kg",
        "length_mm": "mm",
        "body_width_mm": "mm",
        "height_mm": "mm",
        "engine_power_kw": "kW",
        "system_power_kw": "kW",
    }
    observation["unit"] = observation["raw_unit"] = units.get(metric, "count")
    decision = {
        "id": str(uuid4()),
        "variant_key": variant,
        "metric": metric,
        "context": observation["context"],
        "status": "verified",
        "selected_observation_id": observation["id"],
        "evidence_ids": [observation["id"]],
        "reason": "Synthetic publication test",
        "actor_kind": "human",
        "actor_id": "test",
        "policy_version": "test-1",
        "decided_at": "2026-09-15T12:00:00Z",
    }
    data["observations"].append(observation)
    data["decisions"].append(decision)
    return decision


def add_list_price(data, value="12200.01", variant="metro-g1-ice", **terms):
    """Synthetic price-list row printed without VAT; the fact stores the VAT-inclusive value."""
    decision = add_fact(data, "list_price_eur", value, variant=variant)
    observation = data["observations"][-1]
    observation.update(
        unit="EUR",
        raw_unit="EUR excl. VAT",
        raw_value="10000.01",
        list_price={
            "printed_amount_eur": "10000.01",
            "printed_basis": "excl_vat",
            "vat_rate_percent": "22",
            "trim_label": "Synthetic Trim 50/68",
            "price_list_valid_from": "2026-01-01",
            **terms,
        },
    )
    return decision


# Every column `spec_columns` selects, by its name in the row.
_SPEC_COLUMN_NAMES = [item.split()[-1].removeprefix("s.") for item in spec_columns("s").split(",")]


def catalog_row(columns: dict[str, Any]) -> dict[str, Any]:
    """A hand-made catalogue read row: `columns` over every spec column and the vehicle
    catalogue columns the SQL selects, null except a v1, non-default spec and vehicle."""
    return {
        **dict.fromkeys(_SPEC_COLUMN_NAMES),
        "spec_catalog_version": 1,
        "is_default": False,
        "catalog_version": 1,
        "vehicle_type": None,
        "generation_key": None,
        "phase_key": None,
        **columns,
    }


def vehicle_id(conn, canonical_key):
    return conn.execute(
        "SELECT id FROM vehicles WHERE canonical_key = %s", (canonical_key,)
    ).fetchone()["id"]


def candidate(
    index: int,
    *,
    make: str = "Acme",
    model: str | None = None,
    model_family_key: str | None = None,
    body_style: str = "hatchback",
    fuel_type: str = "petrol",
    price_eur: float | None = 18_000,
    condition: str = "used",
    mileage: int | None = 10_000,
    seats: int | None = 5,
    cargo: float | None = 350,
    consumption: float | None = 5.0,
    electric_consumption: float | None = None,
    ev_range: int | None = None,
) -> dict[str, Any]:
    model_name = model or f"Model {index:02d}"
    family = model_family_key or f"it-acme-model-{index:02d}"
    vehicle_id = UUID(f"00000000-0000-4000-8000-{index:012d}")
    spec_id = UUID(f"20000000-0000-4000-8000-{index:012d}")
    offer_id = UUID(f"30000000-0000-4000-8000-{index:012d}")
    return {
        "vehicle": {
            "id": vehicle_id,
            "canonical_key": f"it-acme-model-{index:02d}-2026",
            "model_family_key": family,
            "make": make,
            "model": model_name,
            "model_year": 2026,
            "body_style": body_style,
            "fuel_type": fuel_type,
            "market": "IT",
            "base_price_eur": price_eur,
        },
        "spec": {
            "id": spec_id,
            "variant_key": f"it-acme-model-{index:02d}-test",
            "is_default": True,
            "trim": "Test",
            "body_style": body_style,
            "fuel_type": fuel_type,
            "list_price_eur": price_eur,
            "drivetrain": "fwd",
            "transmission": "automatic",
            "engine": "test",
            "horsepower": 100,
            "battery_kwh": 50 if fuel_type == "electric" else None,
            "energy_consumption_kwh_100km": electric_consumption,
            "consumption_l_100km": consumption,
            "wltp_range_km": ev_range,
            "co2_g_km": 0 if fuel_type == "electric" else 110,
            "euro_emission_standard": None
            if fuel_type == "electric"
            else "Euro 6e",
            "seats": seats,
            "cargo_volume_liters": cargo,
        },
        "offer": {
            "id": offer_id,
            "vehicle_id": vehicle_id,
            "spec_id": spec_id,
            "source_id": UUID("10000000-0000-4000-8000-000000000001"),
            "listing_ref": f"offer-{index:02d}",
            "title": f"{make} {model_name}",
            "price_eur": price_eur,
            "mileage": mileage,
            "condition": condition,
            "location_region": "Lazio",
            "source_url": f"https://example.test/offers/{index}",
            "listed_at": "2026-07-10",
            "last_seen_at": "2026-07-16T09:00:00Z",
            "valid_until": "2026-08-16T00:00:00Z",
            "is_active": True,
        },
        "source": {"ranking_permission": "permitted"},
        "provenance": [
            {
                "metric": metric,
                "source_name": "Reviewed catalog",
                "source_url": f"https://example.test/specs/{index}",
                "observed_at": "2026-07-15T00:00:00Z",
            }
            for metric in [
                "body_style",
                "fuel_type",
                "seats",
                "cargo_volume_liters",
                *(
                    ["energy_consumption_kwh_100km", "wltp_range_km"]
                    if fuel_type == "electric"
                    else ["consumption_l_100km"]
                ),
            ]
        ],
    }


def decision_fact(value, *, at: datetime = GUIDED_AS_OF) -> DecisionFact:
    return DecisionFact(
        value=value, confidence=1, source="user", confirmed=True, updated_at=at
    )


def complete_guided_profile() -> DecisionProfile:
    return DecisionProfile(
        vehicle_type=decision_fact("car"),
        category=decision_fact("suv"),
        budget_eur=decision_fact(35_000),
        family=decision_fact(True),
        primary_use=decision_fact("family"),
        usage=decision_fact(["family"]),
        children_count=decision_fact(2),
        passengers_usual=decision_fact(4),
        annual_km=decision_fact(15_000),
        condition=decision_fact("any"),
        preferred_fuel_type=decision_fact("petrol"),
        priorities=decision_fact(["space"]),
        automatic_required=decision_fact(True),
        parking=decision_fact("outdoor_space"),
    )


class EmptyAdvisorRepository:
    def __init__(self) -> None:
        self.calls = []

    def list_candidates(self, *, as_of):
        self.calls.append(("list", as_of))
        return []

    def count_excluded_candidates(self, *, as_of):
        self.calls.append(("excluded", as_of))
        return {}


class CandidateAdvisorRepository(EmptyAdvisorRepository):
    def list_candidates(self, *, as_of):
        self.calls.append(("list", as_of))
        return [candidate(1)]


class InMemoryGuidedDecisionsRepository:
    def __init__(self) -> None:
        self.record = None

    def create(self, *, response, locale, market, user_message):
        self.record = GuidedDecisionRecord(
            id=response.decision_id,
            locale=locale,
            market=market,
            status=response.status,
            profile_version=response.profile_version,
            decision_profile=response.decision_profile,
            last_response=response.model_dump(mode="json", by_alias=True),
            created_at=GUIDED_AS_OF,
            updated_at=GUIDED_AS_OF,
        )

    def get(self, decision_id, *, for_update=False):
        if self.record is None or self.record.id != decision_id:
            raise GuidedDecisionNotFoundError(str(decision_id))
        return self.record

    def get_at_version(self, decision_id, *, expected_profile_version):
        record = self.get(decision_id, for_update=True)
        if record.profile_version != expected_profile_version:
            raise GuidedDecisionVersionConflictError(record.profile_version)
        return record

    def update(self, *, response, previous_profile_version, user_message):
        if self.record.profile_version != previous_profile_version:
            raise GuidedDecisionVersionConflictError(self.record.profile_version)
        self.record = self.record.model_copy(
            update={
                "profile_version": response.profile_version,
                "decision_profile": response.decision_profile,
                "last_response": response.model_dump(mode="json", by_alias=True),
                "updated_at": GUIDED_AS_OF,
            }
        )


@pytest.fixture
def guided_client():
    decisions_repository = InMemoryGuidedDecisionsRepository()
    advisor_repository = EmptyAdvisorRepository()
    app.dependency_overrides[get_guided_decisions_repository] = lambda: (
        decisions_repository
    )
    app.dependency_overrides[get_advisor_repository] = lambda: advisor_repository
    app.dependency_overrides[get_clock] = lambda: GUIDED_AS_OF
    yield TestClient(app), decisions_repository
    app.dependency_overrides.clear()
