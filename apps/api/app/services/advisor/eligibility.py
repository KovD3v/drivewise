"""The gates that keep a candidate out of the ranking: data, offer and request filters.

They change together with the SQL gates in repositories/advisor.py. Each returns
the first ExclusionReason a candidate fails, or None.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any, get_args

from app.catalog.contract import (
    SUPPORTED_MARKET,
    BodyStyle,
    FuelType,
    OfferCondition,
    is_https_url,
)
from app.schemas.advisor import AdvisorRecommendationRequest
from app.services.advisor.decision import (
    as_aware_datetime,
    nonnegative_integer,
    nonnegative_number,
    numeric_value,
    positive_number,
)
from app.services.advisor.policy import (
    BASE_SPEC_METRICS,
    BUDGET_TOLERANCE,
    ELECTRIC_METRICS,
    FRESHNESS_DAYS,
    LIQUID_METRICS,
    ExclusionReason,
    condition_group,

)
from app.services.advisor.pricing import price_basis, priced_terms


def exclusion_reason(
    request: AdvisorRecommendationRequest,
    candidate: dict[str, Any],
    as_of: datetime,
) -> ExclusionReason | None:
    vehicle = candidate.get("vehicle") or {}
    spec = candidate.get("spec") or {}

    if str(vehicle.get("market", "")).upper() != SUPPORTED_MARKET:
        return "non_it_market"
    basis_reason = (
        _list_price_reason(candidate, spec)
        if price_basis(candidate) == "list_price"
        else _offer_reason(candidate, vehicle, spec, as_of)
    )
    if basis_reason is not None:
        return basis_reason
    if not _nonblank(vehicle.get("model_family_key")):
        return "missing_model_family_key"

    offer = priced_terms(candidate)
    price = numeric_value(offer.get("price_eur"))
    if price is None:
        return (
            "missing_list_price"
            if price_basis(candidate) == "list_price"
            else "missing_price"
        )

    condition = offer.get("condition")
    if condition not in get_args(OfferCondition):
        return "invalid_condition"
    grouped_condition = condition_group(condition)
    if request.condition != "any" and grouped_condition != request.condition:
        return "condition_mismatch"

    if request.budget_min_eur is not None and price < request.budget_min_eur:
        return "below_budget_min"
    if price > request.budget_max_eur * BUDGET_TOLERANCE:
        return "above_budget_tolerance"

    mileage = nonnegative_integer(offer.get("mileage"))
    if grouped_condition == "used" and mileage is None:
        return "missing_mileage"
    if (
        grouped_condition == "used"
        and request.max_mileage is not None
        and mileage is not None
        and mileage > request.max_mileage
    ):
        return "above_max_mileage"

    body_style = spec.get("body_style")
    if not _nonblank(body_style):
        return "missing_body_style"
    fuel_type = spec.get("fuel_type")
    if not _nonblank(fuel_type):
        return "missing_fuel_type"
    if fuel_type not in get_args(FuelType):
        return "unsupported_fuel_type"
    if body_style not in get_args(BodyStyle):
        return "unsupported_body_style"
    if positive_number(spec.get("seats")) is None:
        return "missing_seats"
    if nonnegative_number(spec.get("cargo_volume_liters")) is None:
        return "missing_cargo"

    if fuel_type == "electric":
        energy_metrics = ELECTRIC_METRICS
    elif fuel_type == "plug_in_hybrid_petrol":
        energy_metrics = {}
    else:
        energy_metrics = LIQUID_METRICS
    for metric, reason in energy_metrics.items():
        if positive_number(spec.get(metric)) is None:
            return reason

    if not _has_spec_provenance(candidate, spec):
        return "missing_spec_provenance"

    return None


def _offer_reason(
    candidate: dict[str, Any],
    vehicle: dict[str, Any],
    spec: dict[str, Any],
    as_of: datetime,
) -> ExclusionReason | None:
    offer = candidate.get("offer") or {}
    if offer.get("is_active") is not True:
        return "inactive_offer"

    last_seen = as_aware_datetime(offer.get("last_seen_at"))
    if last_seen is None or last_seen < as_of - timedelta(days=FRESHNESS_DAYS):
        return "stale_offer"
    valid_until = as_aware_datetime(offer.get("valid_until"))
    if valid_until is not None and valid_until < as_of:
        return "expired_offer"

    source = candidate.get("source") or {}
    if source.get("ranking_permission") != "permitted":
        return "source_not_permitted"
    if not is_https_url(offer.get("source_url")):
        return "unreviewed_source"

    if (
        not spec
        or offer.get("spec_id") is None
        or str(offer.get("spec_id")) != str(spec.get("id"))
        or str(offer.get("vehicle_id")) != str(vehicle.get("id"))
        or not _nonblank(spec.get("variant_key"))
    ):
        return "unresolved_spec"
    return None


def _list_price_reason(
    candidate: dict[str, Any],
    spec: dict[str, Any],
) -> ExclusionReason | None:
    """A list price stands in for an offer only with its own reviewed provenance."""
    if not spec or not _nonblank(spec.get("variant_key")):
        return "unresolved_spec"
    list_price = candidate.get("list_price") or {}
    if (
        positive_number(list_price.get("price_eur")) is None
        or numeric_value(spec.get("list_price_eur")) != numeric_value(list_price.get("price_eur"))
        or not _nonblank(list_price.get("trim_label"))
        or list_price.get("decision_id") is None
        or not _nonblank(list_price.get("source_name"))
        or not is_https_url(list_price.get("source_url"))
        or list_price.get("observed_at") is None
    ):
        return "missing_list_price"
    return None


def _has_spec_provenance(
    candidate: dict[str, Any],
    spec: dict[str, Any],
) -> bool:
    required_metrics = set(BASE_SPEC_METRICS)
    if spec.get("fuel_type") == "electric":
        required_metrics.update(ELECTRIC_METRICS)
    elif spec.get("fuel_type") == "plug_in_hybrid_petrol":
        # A plug-in hybrid cites whichever energy metrics it states.
        required_metrics.update(
            metric
            for metric in (*LIQUID_METRICS, *ELECTRIC_METRICS)
            if spec.get(metric) is not None
        )
    else:
        required_metrics.update(LIQUID_METRICS)
    if price_basis(candidate) == "list_price":
        required_metrics.add("list_price_eur")

    covered_metrics = {
        entry["metric"]
        for entry in candidate.get("provenance", [])
        if isinstance(entry, dict)
        and entry.get("metric") in required_metrics
        and _nonblank(entry.get("source_name"))
        and is_https_url(entry.get("source_url"))
        and entry.get("observed_at") is not None
    }
    return required_metrics <= covered_metrics



def _nonblank(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())
