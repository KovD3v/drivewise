"""Operator-owned scope and agent proposals for the catalog collector."""

from datetime import date
from decimal import Decimal
import math
import re
from urllib.parse import urlsplit, urlunsplit
from uuid import UUID

from pydantic import Field, model_validator

from app.catalog.contract import (
    METRIC_UNITS,
    SUPPORTED_MARKET,
    ContractModel,
    Key,
    Market,
    Metric,
    SourceRecord,
    Text,
)
from app.ingestion.catalog_v2 import (
    DecisionProposal,
    ObservationClaim,
    VariantIdentity,
    VehicleIdentity,
)


def public_url(value: str) -> str:
    """Only exact, operator-approved HTTPS hosts; never credentials or local IPs."""
    parsed = urlsplit(value)
    host = parsed.hostname or ""
    if (
        parsed.scheme != "https"
        or parsed.username is not None
        or parsed.password is not None
        or parsed.port not in {None, 443}
        or not host.isascii()
        or "." not in host
        or host.endswith((".local", ".localhost", ".internal", ".test"))
        or host.replace(".", "").isdigit()
        or ":" in host
        or "\\" in value
        or any(ord(c) < 33 for c in value)
    ):
        raise ValueError("a public HTTPS URL without credentials is required")
    return urlunsplit(("https", host, parsed.path or "/", parsed.query, ""))


class TrustedSource(ContractModel):
    record: SourceRecord
    allowed_hosts: list[str] = Field(min_length=1, max_length=10)
    seed_urls: list[str] = Field(min_length=1, max_length=20)

    @model_validator(mode="after")
    def trusted_seeds(self):
        for host in self.allowed_hosts:
            if public_url(f"https://{host}/") != f"https://{host}/":
                raise ValueError("allowed_hosts must contain exact lowercase hosts")
        for url in [self.record.url, *self.seed_urls]:
            if urlsplit(public_url(url)).hostname not in self.allowed_hosts:
                raise ValueError("source and seed URLs must use allowed_hosts")
        return self


class CollectionTarget(ContractModel):
    model_family_key: Key
    make: Text
    model: Text
    market: Market = SUPPORTED_MARKET
    sold_from: date = date(2010, 1, 1)
    instructions: str = Field(default="", max_length=2000)
    metrics: list[Metric] = Field(min_length=1)


class RunLimits(ContractModel):
    max_model_calls: int = Field(default=24, ge=2, le=200)
    max_browser_calls: int = Field(default=12, ge=1, le=100)
    max_output_tokens: int = Field(default=8000, ge=256, le=32000)
    max_context_bytes: int = Field(default=240000, ge=20000, le=1000000)
    max_document_chars: int = Field(default=200000, ge=1000, le=1000000)


class ScrapingConfig(ContractModel):
    target: CollectionTarget
    sources: list[TrustedSource] = Field(min_length=1, max_length=20)
    limits: RunLimits = Field(default_factory=RunLimits)

    @model_validator(mode="after")
    def distinct_sources(self):
        keys = [s.record.source_key for s in self.sources]
        hosts = [host for s in self.sources for host in s.allowed_hosts]
        if len(set(keys)) != len(keys) or len(set(hosts)) != len(hosts):
            raise ValueError("source keys and allowed hosts must not overlap")
        return self

    def source_for(self, url: str) -> TrustedSource:
        host = urlsplit(public_url(url)).hostname
        for source in self.sources:
            if host in source.allowed_hosts:
                return source
        raise ValueError("URL is outside the configured trusted hosts")


class Browse(ContractModel):
    url: str = Field(max_length=2000)


class Discover(Browse):
    search: str = Field(min_length=1, max_length=200)


class Navigate(Browse):
    goal: str = Field(min_length=1, max_length=2000)


class ReadEvidence(ContractModel):
    snapshot_id: UUID
    start_line: int = Field(default=1, ge=1)


# A decimal or Italian dot-grouped number; citations and conversions read the same.
DOTTED_NUMBER = r"\d{1,3}(?:\.\d{3})+(?:,\d+)?"
NUMBER = rf"(?:{DOTTED_NUMBER}|\d+(?:[.,]\d+)?)"
# (raw unit casefolded, canonical unit): factor. km/l to l/100km is 100/x.
CONVERSIONS = {
    ("cv", "kW"): 0.73549875,
    ("ps", "kW"): 0.73549875,
    ("cc", "cm3"): 1,
    ("l", "cm3"): 1000,
    ("wh", "kWh"): 0.001,
    ("wh/km", "kWh/100km"): 0.1,
    ("m", "mm"): 1000,
    ("cm", "mm"): 10,
    ("dm3", "l"): 1,
    ("litri", "l"): 1,
}


class ObservationProposal(ObservationClaim):
    @model_validator(mode="after")
    def checked_conversion(self):
        raw_unit = (
            (self.raw_unit or "count").replace(" ", "").replace("³", "3").casefold()
        )
        match = re.fullmatch(rf"({NUMBER})(?:\s*[-–]\s*({NUMBER}))?", self.raw_value)
        if not match:
            raise ValueError("raw_value must be a numeric scalar or ascending range")

        def parse_decimal(value: str) -> Decimal:
            if re.fullmatch(r"\d{1,3},\d{3}", value):
                raise ValueError("ambiguous comma-grouped number; retain a gap")
            if re.fullmatch(DOTTED_NUMBER, value):
                if (
                    value.count(".") == 1
                    and "," not in value
                    and raw_unit not in {"cc", "cm3", "mm", "kg", "eur", "€"}
                ):
                    raise ValueError("ambiguous dotted number; retain a gap")
                return Decimal(value.replace(".", "").replace(",", "."))
            return Decimal(value.replace(",", "."))

        lower_raw, upper_raw = [
            parse_decimal(v) for v in (match[1], match[2] or match[1])
        ]
        lower, upper = float(lower_raw), float(upper_raw)
        if lower > upper:
            raise ValueError("raw range is inverted; investigate the source")
        target = METRIC_UNITS[self.metric]
        if self.list_price is not None:
            # The raw value is the printed amount; the value is VAT-inclusive.
            if raw_unit not in {"eur", "€"}:
                raise ValueError("a list price must be printed in EUR")
            if match[2] or lower_raw != self.list_price.printed_amount_eur:
                raise ValueError("raw value must be the printed list price amount")
            return self
        if raw_unit == "km/l" and target == "l/100km":
            if lower == 0:
                raise ValueError("cannot convert zero km/l")
            lower, upper = 100 / upper, 100 / lower
        else:
            factor = (
                1
                if raw_unit == target.casefold()
                else CONVERSIONS.get((raw_unit, target))
            )
            if factor is None:
                raise ValueError("unsupported unit conversion; retain a gap")
            lower, upper = lower * factor, upper * factor
        if not math.isclose(
            self.value_min, lower, rel_tol=1e-5, abs_tol=1e-5
        ) or not math.isclose(self.value_max, upper, rel_tol=1e-5, abs_tol=1e-5):
            raise ValueError("normalized values differ from deterministic conversion")
        return self


class Extraction(ContractModel):
    vehicles: list[VehicleIdentity] = Field(min_length=1, max_length=30)
    variants: list[VariantIdentity] = Field(min_length=1, max_length=100)
    observations: list[ObservationProposal] = Field(max_length=1000)
    gaps: list[Text] = Field(default_factory=list, max_length=100)


class ObservationBatch(ContractModel):
    observations: list[ObservationProposal] = Field(min_length=1, max_length=1000)


class Investigation(ContractModel):
    decisions: list[DecisionProposal] = Field(max_length=1000)
    gaps: list[Text] = Field(default_factory=list, max_length=100)


class NoEvidence(ContractModel):
    reason: Text
