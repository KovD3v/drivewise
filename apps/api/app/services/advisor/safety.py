"""Source-backed safety assessment."""

from typing import Any

from app.services.advisor.decision import ModuleAssessment, get_field

SAFETY_VERSION = "safety-v1"
_PERCENT_FIELDS = (
    "adult_occupant_percent",
    "child_occupant_percent",
    "vulnerable_road_users_percent",
    "safety_assist_percent",
)


def assess_safety(candidate: dict[str, Any]) -> ModuleAssessment:
    ratings = ((candidate.get("decision_context") or {}).get("safety") or {}).get(
        "ratings", []
    )
    invalid = any(
        not _valid(get_field(rating, field), 0, 100)
        for rating in ratings for field in _PERCENT_FIELDS
        if get_field(rating, field) is not None
    ) or any(
        not _valid(get_field(rating, "overall_stars"), 0, 5)
        for rating in ratings if get_field(rating, "overall_stars") is not None
    )
    if invalid:
        return ModuleAssessment(status="insufficient_data", version=SAFETY_VERSION, missing_data=("invalid_safety_rating",))
    values = [float(value) for rating in ratings for field in _PERCENT_FIELDS if (value := get_field(rating, field)) is not None]
    if values:
        return ModuleAssessment(
            status="available", version=SAFETY_VERSION, value=sum(values) / len(values),
            details={"method": "available_rating_percentages"},
            evidence=tuple(dict(rating) for rating in ratings),
        )
    stars = [float(get_field(rating, "overall_stars")) for rating in ratings if get_field(rating, "overall_stars") is not None]
    if stars:
        return ModuleAssessment(
            status="available", version=SAFETY_VERSION,
            value=sum(stars) / len(stars) / 5 * 100,
            details={"method": "overall_stars"},
            evidence=tuple(dict(rating) for rating in ratings),
        )
    return ModuleAssessment(status="insufficient_data", version=SAFETY_VERSION, missing_data=("safety_ratings",))


def _valid(value: Any, low: float, high: float) -> bool:
    try:
        return low <= float(value) <= high
    except (TypeError, ValueError):
        return False
