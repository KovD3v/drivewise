"""The catalogue contract vocabulary: one definition of every catalogue term.

Ingestion, API schemas, repositories and the Advisor import it; it imports nothing
from `app`.
"""

import json
import re
from datetime import date
from typing import Annotated, Any, Literal, Self
from urllib.parse import urlparse

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
    model_validator,
)

SUPPORTED_MARKET = "IT"
KEY_PATTERN = re.compile(r"^[a-z0-9][a-z0-9._-]*$")

VehicleType = Literal["car", "motorcycle", "scooter"]
FuelType = Literal[
    "diesel",
    "electric",
    "full_hybrid_petrol",
    "hybrid_petrol",
    "mild_hybrid_petrol",
    "petrol",
    "petrol_lpg",
    "plug_in_hybrid_petrol",
]
BodyStyle = Literal[
    "city_car",
    "crossover",
    "hatchback",
    "mpv",
    "sedan",
    "small_hatchback",
    "suv",
    "van",
    "wagon",
]
OfferCondition = Literal["new", "used", "certified"]
FactStatus = Literal["verified", "unknown", "not_applicable", "conflicted"]
PrintedBasis = Literal["incl_vat", "excl_vat", "turnkey"]
ListPriceDerivation = Literal["printed", "computed_from_excl_vat", "computed_from_turnkey"]
LIST_PRICE_DERIVATIONS: dict[PrintedBasis, ListPriceDerivation] = {
    "incl_vat": "printed",
    "excl_vat": "computed_from_excl_vat",
    "turnkey": "computed_from_turnkey",
}
DocumentType = Literal[
    "vehicle_profile",
    "listing_snapshot",
    "review_excerpt",
    "spec_sheet",
    "seed_note",
]
SourceType = Literal["manual_seed", "public_dataset", "curated_internal"]
RankingPermission = Literal[
    "permitted",
    "not_permitted",
    "manual_validation_only",
]
Metric = Literal[
    "engine_power_kw",
    "system_power_kw",
    "continuous_power_kw",
    "engine_displacement_cc",
    "cylinders",
    "battery_gross_kwh",
    "battery_usable_kwh",
    "liquid_consumption_l_100km",
    "electric_consumption_kwh_100km",
    "electric_range_km",
    "co2_g_km",
    "length_mm",
    "body_width_mm",
    "width_with_mirrors_mm",
    "height_mm",
    "seats",
    "cargo_volume_liters",
    "mass_kg",
    "ac_charge_power_kw",
    "dc_peak_charge_power_kw",
    # Two-wheel registry (motorcycle, scooter); wet weight is mass_kg, method "wet".
    "seat_height_mm",
    "fuel_tank_capacity_liters",
    "underseat_storage_liters",
    # Public list price including VAT (ADR-015); terms ride on the observation.
    "list_price_eur",
]
# The unit is part of the metric definition, never guessed from a source label.
METRIC_UNITS = {
    "engine_power_kw": "kW",
    "system_power_kw": "kW",
    "continuous_power_kw": "kW",
    "engine_displacement_cc": "cm3",
    "cylinders": "count",
    "battery_gross_kwh": "kWh",
    "battery_usable_kwh": "kWh",
    "liquid_consumption_l_100km": "l/100km",
    "electric_consumption_kwh_100km": "kWh/100km",
    "electric_range_km": "km",
    "co2_g_km": "g/km",
    "length_mm": "mm",
    "body_width_mm": "mm",
    "width_with_mirrors_mm": "mm",
    "height_mm": "mm",
    "seats": "count",
    "cargo_volume_liters": "l",
    "mass_kg": "kg",
    "ac_charge_power_kw": "kW",
    "dc_peak_charge_power_kw": "kW",
    "seat_height_mm": "mm",
    "fuel_tank_capacity_liters": "l",
    "underseat_storage_liters": "l",
    "list_price_eur": "EUR",
}


class CatalogValidationError(ValueError):
    pass


def validate_key(value: str, field_name: str) -> str:
    if not KEY_PATTERN.fullmatch(value):
        raise ValueError(
            f"{field_name} must contain only lowercase letters, digits, '.', '_', or '-'"
        )
    return value


def validate_url(value: str) -> str:
    normalized = value.strip()
    parsed = urlparse(normalized)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise ValueError("URL must be an absolute http(s) URL")
    return normalized


# The Advisor URL rule: a source the product cites must be served over HTTPS.
def is_https_url(value: Any) -> bool:
    return isinstance(value, str) and value.strip().startswith("https://")


def _require_https(value: str) -> str:
    if not is_https_url(value):
        raise ValueError("source_url must use https")
    return value


HttpsUrl = Annotated[str, AfterValidator(_require_https)]


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class SourceRecord(StrictModel):
    source_key: str = Field(min_length=1, max_length=120)
    name: str = Field(min_length=1, max_length=200)
    source_type: SourceType
    market: str = Field(default=SUPPORTED_MARKET, min_length=2, max_length=8)
    ranking_permission: RankingPermission
    url: str
    license: str = Field(min_length=1, max_length=500)
    notes: str | None = Field(default=None, max_length=2000)

    @field_validator("source_key")
    @classmethod
    def validate_source_key(cls, value: str) -> str:
        return validate_key(value, "source_key")

    @field_validator("market")
    @classmethod
    def normalize_market(cls, value: str) -> str:
        return value.strip().upper()

    @field_validator("url")
    @classmethod
    def validate_url(cls, value: str) -> str:
        return validate_url(value)


Key = Annotated[str, Field(pattern=KEY_PATTERN.pattern, max_length=240)]
Text = Annotated[str, Field(min_length=1, max_length=500)]


def _country(value: str) -> str:
    if value in {"EU", "ZZ", "XX"}:
        raise ValueError("a national market is required, not a regional/unknown code")
    return value


Market = Annotated[str, Field(pattern=r"^[A-Z]{2}$"), AfterValidator(_country)]


class ContractModel(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
        allow_inf_nan=False,
    )


class Applicability(ContractModel):
    valid_from: date | None = None
    valid_to: date | None = None

    @model_validator(mode="after")
    def ordered_dates(self) -> Self:
        if self.valid_from and self.valid_to and self.valid_from > self.valid_to:
            raise ValueError("valid_to precedes valid_from")
        return self

    def overlaps(self, other: "Applicability") -> bool:
        return not (
            self.valid_from and other.valid_to and other.valid_to < self.valid_from
        ) and not (
            self.valid_to and other.valid_from and other.valid_from > self.valid_to
        )


class ExternalReference(ContractModel):
    namespace: Key
    value: Text
    # References are evidence identifiers, not globally unique commercial keys.


class MeasurementContext(Applicability):
    market: Market
    procedure: Literal["WLTP", "NEDC", "declared", "measured", "unknown"] | None = None
    cycle: (
        Literal["combined", "urban", "highway", "weighted_combined", "unknown"] | None
    ) = None
    configuration_key: Key | None = None
    method: Text | None = None
    seating_configuration: Text | None = None
    battery_condition: (
        Literal["charge_depleting", "charge_sustaining", "weighted", "unknown"] | None
    ) = None

    @model_validator(mode="after")
    def fits_storage_key(self) -> Self:
        # Keep the complete context in composite FKs, within PostgreSQL's B-tree limit.
        encoded = json.dumps(self.model_dump(mode="json"), ensure_ascii=False)
        if len(encoded.encode("utf-8")) > 1800:
            raise ValueError("measurement context exceeds 1800 UTF-8 bytes")
        return self
