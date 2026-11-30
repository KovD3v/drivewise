"""The catalogue read model: the SQL columns and the row mapping every vehicle and
spec read shares, so a new spec column is one edit here."""

from typing import Any

# User text is matched literally: a "%" or "_" it contains is not a wildcard.
LIKE_ESCAPE = "ESCAPE '\\'"


def contains_pattern(text: str) -> str:
    """An ILIKE pattern matching `text` anywhere, used with LIKE_ESCAPE."""
    escaped = text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


def vehicle_summary_columns(spec: str) -> str:
    """The VehicleSummary columns of vehicle `v` after its id, with body style, fuel
    type and price taken from the `catalog_read_specs` row aliased `spec` when set."""
    return f"""
              v.canonical_key,
              v.model_family_key,
              v.make,
              v.model,
              v.model_year,
              v.vehicle_type, v.generation_key, v.phase_key, v.catalog_version,
              COALESCE({spec}.body_style, v.body_style) AS body_style,
              COALESCE({spec}.fuel_type, v.fuel_type) AS fuel_type,
              v.market,
              COALESCE({spec}.list_price_eur, v.base_price_eur) AS base_price_eur"""


def spec_columns(spec: str) -> str:
    """The VehicleSpec columns of the spec row aliased `spec` after its id, as
    `spec_from_row` reads them."""
    return f"""
              {spec}.variant_key,
              {spec}.catalog_version AS spec_catalog_version,
              {spec}.powertrain_type,
              {spec}.fuel,
              {spec}.engine_code,
              {spec}.valid_from,
              {spec}.valid_to,
              {spec}.external_references,
              {spec}.is_default,
              {spec}.trim,
              {spec}.body_style AS spec_body_style,
              {spec}.fuel_type AS spec_fuel_type,
              {spec}.list_price_eur,
              {spec}.drivetrain,
              {spec}.transmission,
              {spec}.engine,
              {spec}.horsepower,
              {spec}.battery_kwh,
              {spec}.energy_consumption_kwh_100km,
              {spec}.consumption_l_100km,
              {spec}.consumption_l_100km_basis,
              {spec}.energy_consumption_kwh_100km_basis,
              {spec}.wltp_range_km,
              {spec}.co2_g_km,
              {spec}.euro_emission_standard,
              {spec}.seats,
              {spec}.cargo_volume_liters"""


def spec_from_row(row: dict[str, Any], *, id_key: str = "spec_id") -> dict[str, Any]:
    """The VehicleSpec fields of a row selected with `spec_columns`."""
    return {
        "id": row[id_key],
        "variant_key": row.get("variant_key"),
        "catalog_version": row.get("spec_catalog_version", 1),
        "powertrain_type": row.get("powertrain_type"),
        "fuel": row.get("fuel"),
        "engine_code": row.get("engine_code"),
        "valid_from": row.get("valid_from"),
        "valid_to": row.get("valid_to"),
        "external_references": row.get("external_references") or [],
        "is_default": row.get("is_default", False),
        "trim": row["trim"],
        "body_style": row.get("spec_body_style"),
        "fuel_type": row.get("spec_fuel_type"),
        "list_price_eur": row.get("list_price_eur"),
        "drivetrain": row["drivetrain"],
        "transmission": row["transmission"],
        "engine": row["engine"],
        "horsepower": row["horsepower"],
        "battery_kwh": row["battery_kwh"],
        "energy_consumption_kwh_100km": row.get("energy_consumption_kwh_100km"),
        "consumption_l_100km": row["consumption_l_100km"],
        "consumption_l_100km_basis": row.get("consumption_l_100km_basis"),
        "energy_consumption_kwh_100km_basis": row.get(
            "energy_consumption_kwh_100km_basis"
        ),
        "wltp_range_km": row["wltp_range_km"],
        "co2_g_km": row["co2_g_km"],
        "euro_emission_standard": row["euro_emission_standard"],
        "seats": row["seats"],
        "cargo_volume_liters": row["cargo_volume_liters"],
    }
