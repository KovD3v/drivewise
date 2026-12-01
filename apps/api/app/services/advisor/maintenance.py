"""The maintenance estimate shared by ranking TCO and Model Analysis."""

MAINTENANCE_ASSUMPTION = (
    "maintenance-v1 formula: EUR 420 city car or EUR 520 other body + EUR 70 per age year"
    " + EUR 2.50 per 1,000 km; electric base EUR 340."
)


def estimate_annual_maintenance(
    *,
    model_year: int,
    current_km: int | None,
    body_style: str | None,
    fuel_type: str | None,
    analysis_year: int,
) -> float:
    age = max(1, analysis_year - model_year)
    km_factor = (current_km or 0) / 1000 * 2.5
    base_cost = 420 if body_style == "city_car" else 520
    if fuel_type == "electric":
        base_cost = 340
    return round(base_cost + age * 70 + km_factor, 2)
