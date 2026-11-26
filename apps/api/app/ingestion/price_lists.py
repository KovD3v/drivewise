"""A private collection of manufacturer price lists: documents, and the rows read
from them. Every row cites lines of the document's text, so a check can prove that
each printed amount is in the document it names.

`price_bundle` joins the rows to the variants of an open-data bundle and writes a
catalog v2 bundle that adds one list price per variant, under one source per
manufacturer. Each source can be permitted, refused or removed alone."""

import hashlib
import json
import re
from dataclasses import dataclass
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path
from typing import Annotated, Literal, Self
from uuid import NAMESPACE_URL, uuid5

from pydantic import AwareDatetime, Field, HttpUrl, ValidationError, model_validator

from app.ingestion.catalog_v2 import CatalogV2, ContractModel, ListPriceTerms

Text = Annotated[str, Field(min_length=1, max_length=600)]
Excerpts = Annotated[list[Text], Field(min_length=1, max_length=6)]
Slug = Annotated[str, Field(pattern=r"^[a-z0-9][a-z0-9-]*$")]
Fuel = Literal[
    "petrol", "diesel", "electricity", "petrol_lpg", "petrol_cng", "hydrogen"
]
Powertrain = Literal["ICE", "MHEV", "HEV", "PHEV", "BEV"]
ROWS, FACTS, MANIFEST, MODELS = (
    "rows.jsonl",
    "facts.jsonl",
    "manifest.json",
    "models.json",
)
# A number as a data file writes it: "19713.11". Italian grouping never leaves one
# or two digits after a point, so the two notations cannot be confused.
MACHINE = re.compile(r"^\d+\.\d{1,2}$")
# English grouping: "40,900" or "35,803.28". Italian notation never leaves three
# digits after a comma, so the form of an amount tells its notation.
ENGLISH = re.compile(r"^\d{1,3}(?:,\d{3})+(?:\.\d{1,2})?$")
# A printed euro amount: "25.013,70", "25.013", "25013" or "25 013,70", a machine
# number, or an English one.
PRINTED = re.compile(
    r"^(?:\d{1,3}(?:[. \u00a0\u202f]?\d{3})*(?:,\d{1,2})?|\d+\.\d{1,2}"
    r"|\d{1,3}(?:,\d{3})+(?:\.\d{1,2})?)$"
)
# Italian grouping with a point: "25.013". In English it would read as 25 euro.
POINT_GROUPED = re.compile(r"^\d{1,3}(?:\.\d{3})+(?:,\d{1,2})?$")


class PriceListError(ValueError):
    pass


class Document(ContractModel):
    """One page or file as retrieved, stored as `<id>.<extension>` and `<id>.txt`."""

    id: Slug
    url: HttpUrl
    final_url: HttpUrl
    retrieved_at: AwareDatetime
    status: Literal[200]
    content_type: Text
    extension: Literal["pdf", "html", "json"]
    bytes: Annotated[int, Field(gt=0)]
    sha256: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    title: Text
    # How the bytes were obtained, and whether the site's robots file allows the path.
    access: Literal["http", "browser"]
    robots_allowed: bool
    # The validity date the document prints, with the line that states it.
    valid_from: date | None = None
    valid_from_excerpt: Text | None = None

    @model_validator(mode="after")
    def dated_by_the_document(self) -> Self:
        if (self.valid_from is None) != (self.valid_from_excerpt is None):
            raise ValueError("valid_from and valid_from_excerpt come together")
        if self.final_url.scheme != "https":
            raise ValueError("evidence must come over https")
        return self


class Cited(ContractModel):
    make: Text
    model: Text
    document_id: Slug
    page: Annotated[int, Field(ge=1)] | None
    # Lines copied from `<document_id>.txt`; spaces may differ, nothing else.
    excerpts: Excerpts


class PriceRow(Cited):
    """One line of a price list: one engine in one trim."""

    trim_label: Text
    engine_label: Text | None
    trim: Text | None
    body: Text | None
    fuel: Fuel | None
    powertrain: Powertrain | None
    power_kw: Annotated[Decimal, Field(gt=0, lt=2000)] | None
    power_cv: Annotated[Decimal, Field(gt=0, lt=3000)] | None
    displacement_cc: Annotated[int, Field(gt=0, lt=10000)] | None
    transmission: Literal["manual", "automatic"] | None
    gearbox_label: Text | None
    drivetrain: Literal["FWD", "RWD", "AWD"] | None
    # "list": a line of a price list. "from": a "da" or "a partire da" page price.
    price_kind: Literal["list", "from"]
    printed_raw: Annotated[str, Field(pattern=PRINTED.pattern)]
    printed_amount_eur: Decimal
    printed_basis: Literal["incl_vat", "excl_vat", "turnkey"]
    vat_rate_percent: Decimal | None = None
    on_road_charge_eur: Decimal | None = None
    on_road_charge_includes_vat: bool | None = None

    @model_validator(mode="after")
    def amount_as_printed(self) -> Self:
        if printed_amount(self.printed_raw) != self.printed_amount_eur:
            raise ValueError("printed_amount_eur differs from printed_raw")
        if not any(self.printed_raw in _spaces(e) for e in self.excerpts):
            raise ValueError("printed_raw is in none of the excerpts")
        # The catalogue's own rules for a list price, with a placeholder date.
        self.terms(date(2000, 1, 1))
        return self

    def terms(self, valid_from: date) -> ListPriceTerms:
        return ListPriceTerms(
            printed_amount_eur=self.printed_amount_eur,
            printed_basis=self.printed_basis,
            vat_rate_percent=self.vat_rate_percent,
            on_road_charge_eur=self.on_road_charge_eur,
            on_road_charge_includes_vat=self.on_road_charge_includes_vat,
            trim_label=self.trim_label,
            price_list_valid_from=valid_from,
        )


class FactRow(Cited):
    """A measure a technical sheet prints. `method` is set only when it is printed."""

    metric: Literal["cargo_volume_liters", "width_with_mirrors_mm"]
    value: Annotated[Decimal, Field(gt=0)]
    printed_raw: Text
    raw_unit: Text
    method: Text | None
    seating_configuration: Literal["all_seats_up", "seats_folded"] | None
    applies_to: Text

    @model_validator(mode="after")
    def value_as_printed(self) -> Self:
        if not any(self.printed_raw in _spaces(e) for e in self.excerpts):
            raise ValueError("printed_raw is in none of the excerpts")
        return self


def printed_amount(raw: str) -> Decimal:
    if MACHINE.fullmatch(raw):
        return Decimal(raw)
    if ENGLISH.fullmatch(raw):
        return Decimal(raw.replace(",", ""))
    whole, _, cents = raw.partition(",")
    return Decimal(re.sub(r"\D", "", whole) + ("." + cents if cents else ""))


def _spaces(text: str) -> str:
    return " ".join(text.replace("\u00a0", " ").replace("\u202f", " ").split())


def _lines(path: Path) -> list[tuple[int, dict]]:
    if not path.exists():
        return []
    return [
        (number, json.loads(line))
        for number, line in enumerate(path.read_text().splitlines(), 1)
        if line.strip()
    ]


def check_brand(folder: Path, wanted: set[tuple[str, str]]) -> tuple[dict, list[str]]:
    """Every document, price row and fact row of one brand folder, with what fails."""
    errors: list[str] = []
    documents: dict[str, Document] = {}
    texts: dict[str, str] = {}
    try:
        listed = json.loads((folder / MANIFEST).read_text())
    except (OSError, ValueError) as error:
        return {}, [f"{folder.name}/{MANIFEST}: {error}"]
    for item in listed:
        label = f"{folder.name}/{item.get('id')}"
        try:
            document = Document.model_validate(item)
            data = (folder / f"{document.id}.{document.extension}").read_bytes()
            text = _spaces((folder / f"{document.id}.txt").read_text())
        except (ValidationError, OSError) as error:
            errors.append(f"{label}: {error}")
            continue
        if hashlib.sha256(data).hexdigest() != document.sha256:
            errors.append(f"{label}: the stored file does not match its sha256")
        if len(data) != document.bytes:
            errors.append(f"{label}: the stored file does not match its size")
        if document.valid_from_excerpt and (
            _spaces(document.valid_from_excerpt) not in text
        ):
            errors.append(f"{label}: valid_from_excerpt is not in the text")
        documents[document.id], texts[document.id] = document, text
    rows = {ROWS: [], FACTS: []}
    for name, model in ((ROWS, PriceRow), (FACTS, FactRow)):
        for number, item in _lines(folder / name):
            label = f"{folder.name}/{name}:{number}"
            try:
                row = model.model_validate(item)
            except ValidationError as error:
                errors.append(f"{label}: {error}")
                continue
            if (row.make, row.model) not in wanted:
                errors.append(f"{label}: {row.make} {row.model} is not a wanted model")
            text = texts.get(row.document_id)
            if text is None:
                errors.append(f"{label}: document {row.document_id} is not usable")
                continue
            missing = [e for e in row.excerpts if _spaces(e) not in text]
            if missing:
                errors.append(f"{label}: excerpt not in the text: {missing[0]!r}")
                continue
            rows[name].append(row)
    for name in sorted({r.document_id for r in rows[ROWS]}):
        printed = [r.printed_raw for r in rows[ROWS] if r.document_id == name]
        if any(map(ENGLISH.fullmatch, printed)) and any(
            map(POINT_GROUPED.fullmatch, printed)
        ):
            # One of the two readings is off by a factor of a thousand.
            errors.append(
                f"{folder.name}/{name}: its rows print amounts in both the "
                "Italian and the English notation"
            )
    return {"documents": documents, "rows": rows[ROWS], "facts": rows[FACTS]}, errors


def check_collection(root: Path) -> tuple[dict[str, dict], list[str]]:
    """Every brand folder of a collection; `models.json` lists the wanted models."""
    try:
        wanted = {
            (m["make"], m["model"]) for m in json.loads((root / MODELS).read_text())
        }
    except (OSError, ValueError, KeyError) as error:
        raise PriceListError(f"{root / MODELS}: {error}") from error
    brands, errors = {}, []
    for folder in sorted(p for p in root.iterdir() if (p / MANIFEST).exists()):
        brands[folder.name], failed = check_brand(folder, wanted)
        errors += failed
    return brands, errors


# --- From price rows to a catalog v2 bundle -----------------------------------------

VERSION = "manufacturer-prices-v1"
CV_PER_KW = Decimal("1.35962")
HALF = Decimal("0.5")
# How far a substitute row's power may be from the registered one, as a share of
# it. A list prints the same power as the register for these powertrains, so a
# larger difference is another engine. A full or plug-in hybrid has no limit: the
# list prints its system power.
NEAREST_TUNE = {
    "ICE": Decimal("0.15"),
    "MHEV": Decimal("0.15"),
    "BEV": Decimal("0.15"),
}
MEDIA_TYPES = {
    "pdf": "application/pdf",
    "html": "text/html",
    "json": "application/json",
}
BASIS_LABELS = {
    "incl_vat": "EUR, VAT included",
    "excl_vat": "EUR, VAT excluded",
    "turnkey": "EUR, turnkey",
}
# Why a variant gets no price. An empty price beats a guessed one.
NO_PRICE = {
    "no_document": "No price row was collected for this model.",
    "robots_disallowed": "The model's only price rows come from a path that the "
    "site's robots file disallows. They are kept, and not used.",
    "no_row_for_this_engine": "The model has price rows, but none at this "
    "variant's registered power and none that may stand in for it.",
}


@dataclass(frozen=True)
class Target:
    """A catalogue variant, as a price row is compared with it."""

    variant_key: str
    make: str
    model: str
    fuel: str | None
    powertrain: str | None
    transmission: str | None
    drivetrain: str | None
    power_kw: tuple[Decimal, Decimal] | None


def targets(bundle: dict) -> list[Target]:
    """The variants of an open-data car bundle with their decided power.

    A list prints the power of the whole car, so the system power comes first.
    The registers give it for electric cars only; the others have the engine's."""
    vehicles = {v["canonical_key"]: v for v in bundle["vehicles"]}
    heads = {d["id"]: d for d in bundle["decisions"]}
    for decision in bundle["decisions"]:
        heads.pop(decision.get("supersedes_id"), None)
    observations = {o["id"]: o for o in bundle["observations"]}
    power: dict[str, dict] = {}
    for metric in ("engine_power_kw", "system_power_kw"):
        power |= {
            d["variant_key"]: observations[d["selected_observation_id"]]
            for d in heads.values()
            if d["metric"] == metric and d["status"] == "verified"
        }
    found = []
    for variant in bundle["variants"]:
        vehicle = vehicles[variant["vehicle_key"]]
        observed = power.get(variant["variant_key"])
        found.append(
            Target(
                variant_key=variant["variant_key"],
                make=vehicle["make"],
                model=vehicle["model"],
                fuel=variant["fuel"],
                powertrain=variant["powertrain_type"],
                transmission=variant["transmission"],
                drivetrain=variant["drivetrain"],
                power_kw=(
                    (Decimal(observed["value_min"]), Decimal(observed["value_max"]))
                    if observed
                    else None
                ),
            )
        )
    return found


def _cv(kw: Decimal) -> Decimal:
    return (kw * CV_PER_KW).quantize(Decimal(1), rounding=ROUND_HALF_UP)


def _contradicts(row: PriceRow, target: Target) -> bool:
    stated = (
        (row.fuel, target.fuel),
        (row.powertrain, target.powertrain),
        (row.transmission, target.transmission),
        (row.drivetrain, target.drivetrain),
    )
    return any(a and b and a != b for a, b in stated)


def same_engine(row: PriceRow, target: Target) -> bool:
    """True when nothing the row states contradicts the variant, and the power is its.

    Price lists print whole kilowatts, so half a kilowatt either way is the same
    engine. A row that prints only CV may differ by one, the rounding of the
    conversion. A row without a power matches nothing."""
    if _contradicts(row, target) or target.power_kw is None:
        return False
    low, high = target.power_kw
    if row.power_kw is not None:
        return low - HALF <= row.power_kw <= high + HALF
    if row.power_cv is not None:
        return _cv(low) - 1 <= row.power_cv <= _cv(high) + 1
    return False


def power_gap(row: PriceRow, target: Target) -> Decimal | None:
    """How far the row's power is from the registered one, for a substitute row.

    None when the row cannot stand in: it must state the variant's own fuel and
    powertrain, contradict nothing else, and print a power within the
    `NEAREST_TUNE` share for that powertrain. A register gives a hybrid's engine
    power and a price list its system power, so the nearest row of a hybrid is the
    least powerful one. A hybrid row without a power is the farthest."""
    if (
        _contradicts(row, target)
        or target.power_kw is None
        or row.fuel is None
        or row.powertrain is None
        or (row.fuel, row.powertrain) != (target.fuel, target.powertrain)
    ):
        return None
    low, high = target.power_kw
    printed = row.power_kw
    if printed is None and row.power_cv is not None:
        printed = row.power_cv / CV_PER_KW
    gap = (
        Decimal("Infinity")
        if printed is None
        else max(low - printed, printed - high, Decimal(0))
    )
    share = NEAREST_TUNE.get(target.powertrain)
    if share is not None and gap > share * low:
        return None
    return gap


def _uuid(*parts: str) -> str:
    return str(uuid5(NAMESPACE_URL, "|".join((VERSION, *parts))))


def _source(brand: str, make: str) -> dict:
    return {
        "source_key": f"{brand}-it-documents",
        "name": f"{make} Italia: public price lists",
        "source_type": "curated_internal",
        "market": "IT",
        # Not "permitted" until a person signs the manufacturer price-list review.
        "ranking_permission": "manual_validation_only",
        "url": None,
        "license": "No licence for reuse is granted. Most manufacturers' terms of use forbid "
        "commercial reuse without written consent. Source review pending "
        "(docs/first-cars-curation.md, section 2).",
        "notes": "Public documents of the manufacturer's Italian site, kept privately with the "
        "terms read on the collection day. Not reviewed; not permitted for ranking.",
    }


def price_bundle(
    cars: dict, brands: dict[str, dict], folder: str
) -> tuple[dict | None, dict]:
    """(catalog v2 bundle, report): the cheapest list price of each variant's engine.

    `cars` is the open-data car bundle, `brands` the checked collection, `folder`
    the collection's folder name under the artifact root. The bundle repeats the
    identity of the priced variants, as published, and adds only prices."""
    by_model: dict[tuple[str, str], list[tuple]] = {}
    disallowed = set()
    for brand, content in sorted(brands.items()):
        for number, row in enumerate(content.get("rows", [])):
            document = content["documents"][row.document_id]
            if not document.robots_allowed:
                disallowed.add((row.make, row.model))
                continue
            by_model.setdefault((row.make, row.model), []).append(
                (brand, document, number, row)
            )
    # One file can be listed once per section, each with its own validity date:
    # the snapshot is the file, under the first of its document ids.
    files: dict[tuple, str] = {}
    for brand, content in sorted(brands.items()):
        for name, document in sorted(content.get("documents", {}).items()):
            files.setdefault(
                (brand, str(document.final_url), document.sha256),
                f"{folder}/{brand}/{name}.{document.extension}",
            )
    sources, snapshots, observations, decisions = {}, {}, [], []
    priced, report = [], []
    for target in targets(cars):
        rows = by_model.get((target.make, target.model), [])
        matching = [r for r in rows if same_engine(r[3], target)]
        gap = Decimal(0)
        if not matching:
            # The registered version is not listed: the nearest current one stands in.
            gaps = [(power_gap(r[3], target), r) for r in rows]
            gaps = [(g, r) for g, r in gaps if g is not None]
            gap = min((g for g, _ in gaps), default=gap)
            matching = [r for g, r in gaps if g == gap]
        substitute = bool(matching) and gap > 0
        entry = {
            "variant_key": target.variant_key,
            "make": target.make,
            "model": target.model,
            "rows_for_model": len(rows),
            "rows_for_engine": len(matching),
        }
        report.append(entry)
        if not matching:
            entry["reason"] = (
                "no_row_for_this_engine"
                if rows
                else "robots_disallowed"
                if (target.make, target.model) in disallowed
                else "no_document"
            )
            continue
        # A list row before a "from" price, then the cheapest: the base trim.
        dated = [
            (
                row.price_kind != "list",
                row.terms(document.valid_from or document.retrieved_at.date()),
                brand,
                number,
                document,
                row,
            )
            for brand, document, number, row in matching
        ]
        _, terms, brand, _, document, row = min(
            dated, key=lambda r: (r[0], r[1].incl_vat_amount(), r[2], r[3])
        )
        if substitute:
            registered = "..".join(dict.fromkeys(str(p) for p in target.power_kw))
            printed = (
                f"{row.power_kw} kW"
                if row.power_kw is not None
                else f"{row.power_cv} CV"
                if row.power_cv is not None
                else "no power"
            )
            terms = terms.model_copy(
                update={
                    "substitute_note": f"No row prints the registered power "
                    f"of {registered} kW: the version is no longer listed, or the "
                    f"list prints a hybrid's system power. The nearest current "
                    f"{row.fuel} {row.powertrain} row ({printed}) supplies the price."
                }
            )
        source = sources.setdefault(brand, _source(brand, target.make))
        source["url"] = source["url"] or f"https://{document.final_url.host}/"
        path = files[(brand, str(document.final_url), document.sha256)]
        snapshot_id = _uuid("snapshot", path, document.sha256)
        snapshots[snapshot_id] = {
            "id": snapshot_id,
            "source_key": source["source_key"],
            "url": str(document.final_url),
            "retrieved_at": document.retrieved_at.isoformat(),
            "content_sha256": document.sha256,
            "artifact_path": path,
            "media_type": MEDIA_TYPES[document.extension],
            "evidence_kind": "sourced",
        }
        context = {
            "valid_from": None,
            "valid_to": None,
            "market": "IT",
            "procedure": None,
            "cycle": None,
            "configuration_key": None,
            "method": None,
            "seating_configuration": None,
            "battery_condition": None,
        }
        value = str(terms.incl_vat_amount())
        observation_id = _uuid("observation", target.variant_key, snapshot_id)
        undated = document.valid_from is None
        observations.append(
            {
                "id": observation_id,
                "snapshot_id": snapshot_id,
                "variant_key": target.variant_key,
                "candidate_variant_keys": [],
                "metric": "list_price_eur",
                "raw_value": row.printed_raw,
                "raw_unit": BASIS_LABELS[row.printed_basis],
                "value_min": value,
                "value_max": value,
                "unit": "EUR",
                "context": context,
                "evidence_excerpt": "\n".join(row.excerpts),
                "evidence_locator": f"{document.id}.txt"
                + (f", page {row.page}" if row.page else "")
                + f", row {row.trim_label!r}",
                "extractor_version": VERSION,
                "list_price": terms.model_dump(mode="json"),
            }
        )
        decisions.append(
            {
                "id": _uuid("decision", observation_id),
                "variant_key": target.variant_key,
                "metric": "list_price_eur",
                "context": context,
                "status": "verified",
                "selected_observation_id": observation_id,
                "evidence_ids": [observation_id],
                "supersedes_id": None,
                "reason": (
                    f"Substitute: the cheapest of {len(matching)} rows nearest in "
                    "power among those that state this variant's fuel and powertrain."
                    if substitute
                    else f"The cheapest of {len(matching)} price rows that state this "
                    "variant's registered engine power and contradict none of its "
                    "fuel, powertrain, gearbox and driven wheels."
                )
                + (
                    " The page prints no validity date; the retrieval day stands in."
                    if undated
                    else ""
                ),
                "actor_kind": "rule",
                "actor_id": "manufacturer-price-builder",
                "policy_version": VERSION,
                "decided_at": document.retrieved_at.isoformat(),
            }
        )
        priced.append(target.variant_key)
        entry |= {
            "source_key": source["source_key"],
            "document": document.id,
            "trim_label": row.trim_label,
            "list_price_eur": value,
            "price_kind": row.price_kind,
            "match": "substitute" if substitute else "registered_power",
            "valid_from": str(terms.price_list_valid_from),
            "valid_from_is_retrieval_day": undated,
        }
    summary = {
        "version": VERSION,
        "variants": len(report),
        "priced": len(priced),
        "at_registered_power": sum(
            1 for e in report if e.get("match") == "registered_power"
        ),
        "substitutes": sum(1 for e in report if e.get("match") == "substitute"),
        "by_reason": {
            reason: sum(1 for e in report if e.get("reason") == reason)
            for reason in NO_PRICE
        },
        "sources": sorted(s["source_key"] for s in sources.values()),
    }
    if not priced:
        return None, {"summary": summary, "variants": report}
    variants = [v for v in cars["variants"] if v["variant_key"] in set(priced)]
    vehicle_keys = {v["vehicle_key"] for v in variants}
    vehicles = [v for v in cars["vehicles"] if v["canonical_key"] in vehicle_keys]
    identity = {i for r in [*vehicles, *variants] for i in r["evidence_snapshot_ids"]}
    kept = [s for s in cars["snapshots"] if s["id"] in identity]
    open_sources = {s["source_key"] for s in kept}
    bundle = {
        "schema_version": 2,
        "sources": [s for s in cars["sources"] if s["source_key"] in open_sources]
        + [sources[b] for b in sorted(sources)],
        "vehicles": vehicles,
        "variants": variants,
        "snapshots": kept + [snapshots[s] for s in sorted(snapshots)],
        "observations": observations,
        "decisions": decisions,
    }
    checked = CatalogV2.model_validate(bundle).model_dump(mode="json")
    return checked, {"summary": summary, "variants": report}
