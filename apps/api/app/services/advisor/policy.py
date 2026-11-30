"""Advisor rules that the repository, the scorer and the schemas all apply.

It imports nothing from `app` but the catalogue contract, so every layer can
depend on it without loading the scorer.
"""

from typing import Annotated, Any, Literal, get_args

from pydantic import AfterValidator

SCORING_VERSION = "advisor-v3.0"
# An offer older than this is stale, in SQL and in scoring alike.
FRESHNESS_DAYS = 30
# Above the budget by up to 10% is a soft tradeoff; beyond it, an exclusion.
BUDGET_TOLERANCE = 1.10

ConditionGroup = Literal["new", "used"]
PrimaryUse = Literal["city", "highway", "family", "work", "new_driver"]
UsageProfile = Literal["city", "mixed", "highway", "family", "work"]

HYBRID_FUEL_TYPES = frozenset({"mild_hybrid_petrol", "full_hybrid_petrol", "hybrid_petrol"})

# Default annual distance by use, when the request does not state one.
DEFAULT_ANNUAL_KM: dict[UsageProfile, int] = {
    "city": 10_000,
    "mixed": 12_000,
    "family": 14_000,
    "highway": 18_000,
    "work": 18_000,
}

# Every exclusion code, in the order the response reports counts. The codes up
# to `missing_ev_range` follow the gate order; the rest are alphabetical.
ExclusionReason = Literal[
    "non_it_market",
    "source_not_permitted",
    "inactive_offer",
    "stale_offer",
    "expired_offer",
    "unreviewed_source",
    "unresolved_spec",
    "missing_model_family_key",
    "missing_spec_provenance",
    "missing_price",
    "missing_list_price",
    "invalid_condition",
    "condition_mismatch",
    "below_budget_min",
    "above_budget_tolerance",
    "missing_mileage",
    "above_max_mileage",
    "missing_body_style",
    "missing_fuel_type",
    "unsupported_fuel_type",
    "unsupported_body_style",
    "missing_seats",
    "missing_cargo",
    "missing_liquid_consumption",
    "missing_ev_consumption",
    "missing_ev_range",
    "above_budget",
    "body_style_mismatch",
    "fuel_type_mismatch",
    "garage_incompatible",
    "insufficient_seats",
    "transmission_mismatch",
    "unsupported_vehicle_type",
]
_EXCLUSION_RANK = {reason: rank for rank, reason in enumerate(get_args(ExclusionReason))}

# Spec metrics a candidate must state and cite from a permitted source. Every car
# needs the base ones. An electric car adds its energy metrics, a plug-in hybrid
# none, any other fuel its liquid consumption; each maps to its missing-value code.
BASE_SPEC_METRICS = ("body_style", "fuel_type", "seats", "cargo_volume_liters")
ELECTRIC_METRICS: dict[str, ExclusionReason] = {
    "energy_consumption_kwh_100km": "missing_ev_consumption",
    "wltp_range_km": "missing_ev_range",
}
LIQUID_METRICS: dict[str, ExclusionReason] = {
    "consumption_l_100km": "missing_liquid_consumption",
}


def ordered_exclusion_counts(counts: dict[str, int]) -> dict[str, int]:
    """Non-zero counts in `ExclusionReason` order; unknown codes last, alphabetically."""
    return {
        reason: counts[reason]
        for reason in sorted(
            counts, key=lambda reason: (_EXCLUSION_RANK.get(reason, len(_EXCLUSION_RANK)), reason)
        )
        if counts[reason] > 0
    }


def condition_group(condition: Any) -> ConditionGroup:
    return "new" if condition == "new" else "used"


def effective_use(primary_use: PrimaryUse) -> UsageProfile:
    """A new driver is scored as a city driver."""
    return "city" if primary_use == "new_driver" else primary_use


def is_https_url(value: Any) -> bool:
    return isinstance(value, str) and value.strip().startswith("https://")


def _require_https(value: str) -> str:
    if not is_https_url(value):
        raise ValueError("source_url must use https")
    return value


HttpsUrl = Annotated[str, AfterValidator(_require_https)]
