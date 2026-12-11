"""ACI running cost per km (costi chilometrici) as a catalog v2 overlay bundle.

ACI publishes one national table a year, as open data under CC BY 4.0: the total
running cost in EUR per km at 15,000 km a year, one row per representative
version. This module reads the ODS files inside ACI's zip with the standard
library, matches rows to the variants of an open-data car bundle by name, fuel
and printed power, and builds a bundle that adds one fact per matched variant.

Pure functions only: the script under scripts/ does the network and file I/O.
"""

import json
import re
import unicodedata
import uuid
import zipfile
from collections import Counter, defaultdict
from dataclasses import dataclass
from decimal import Decimal
from io import BytesIO
from pathlib import Path
from xml.etree import ElementTree

from app.ingestion.catalog_v2 import CatalogV2

SOURCE_KEY = "aci-costi-chilometrici"
TABLE_YEAR = 2026
ZIP_URL = "https://aci.gov.it//app/uploads/2026/09/FringeBenefit_2026_Ods.zip"
LISTING_URL = "https://aci.gov.it/attivita-e-progetti/studi-e-ricerche/open-data/"
METRIC = "running_cost_eur_km"
UNIT = "EUR/km"
EXTRACTOR_VERSION = "aci-costs-v1"
POLICY_VERSION = "aci-costs-v1"
ACTOR_ID = "aci-costs-builder"
COST_HEADER = "COSTO KM 15.000 KM"
HEADER = ("ID Modello", "Marca", "Modello", COST_HEADER)
NAMESPACE = uuid.UUID("0b8f3c1e-6a43-4d55-9f2e-5c1d7a9e4b60")

# The zip is untrusted input: every size is capped before it is read.
MAX_ZIP_BYTES = 20 * 1024 * 1024
MAX_MEMBERS = 64
MAX_ODS_BYTES = 10 * 1024 * 1024
MAX_XML_BYTES = 40 * 1024 * 1024
MAX_COLUMNS = 16
MAX_DATA_ROWS = 20_000
MAX_EXCERPT_CHARS = 4000

# One CV (metric horsepower) is 0.73549875 kW. Printed CV are whole numbers and
# registered kW are whole numbers, so two rounding steps sit between them.
CV_TO_KW = Decimal("0.73549875")
POWER_TOLERANCE_KW = Decimal("2")
# Printed power over registered engine power, as (lowest, highest) ratio. Each
# bound was measured on the 2026 table against the 2026-11-24 car bundle.
# - Combustion: the same power.
# - Petrol-LPG: ACI may print the power on either fuel, up to 10% apart.
# - Mild hybrid: ACI may print the system power. Stellantis's 1.2 prints 110 CV
#   (80.9 kW) on a 74 kW engine, which must fit; a 175 CV (128.7 kW) Tonale on a
#   117 kW engine is another tune, which must not. With the 2 kW tolerance, 1.075
#   separates them.
# - Full and plug-in hybrid: the register gives the engine, ACI the system,
#   which can be twice the engine. Displacement and the spread rule below keep
#   these honest.
POWER_RATIOS = {
    "ICE": (Decimal(1), Decimal(1)),
    "LPG": (Decimal("0.9"), Decimal("1.12")),
    "MHEV": (Decimal(1), Decimal("1.075")),
    "HEV": (Decimal(1), Decimal("2.5")),
    "PHEV": (Decimal(1), Decimal("2.5")),
    "BEV": (Decimal(1), Decimal(1)),
}
# Rows that fit one variant may differ in body or drivetrain, never in tune: when
# their printed powers lie further apart than this, the variant is ambiguous.
MAX_POWER_SPREAD_KW = Decimal("6")
DISPLACEMENT_TOLERANCE_L = Decimal("0.08")

ICE = frozenset({"ICE", None})
HYBRID = frozenset({"MHEV", "HEV", None})
PLUG_IN = frozenset({"PHEV"})
ELECTRIC = frozenset({"BEV"})


class AciError(ValueError):
    """The file does not have the shape this reader was written for."""


@dataclass(frozen=True)
class Family:
    fuel: str
    powertrains: frozenset


# In-production sheets only, keyed by (sheet name, sub-header). Out-of-production
# sheets, camper vans and motorcycles are skipped by name.
SECTIONS: dict[tuple[str, str | None], Family] = {
    ("Benzina_IN", None): Family("petrol", ICE),
    ("Gasolio_IN", None): Family("diesel", ICE),
    ("Ibr-benzina_IN", None): Family("petrol", HYBRID),
    ("Ibr-gasolio_IN", None): Family("diesel", HYBRID),
    ("bz-Gpl_Ibr-bz-gpl_IN", "BENZINA-GPL"): Family("petrol_lpg", ICE),
    ("bz-Gpl_Ibr-bz-gpl_IN", "IBRIDO BENZINA-GPL"): Family("petrol_lpg", HYBRID),
    ("Plug-in_IN", "PLUG-IN BENZINA"): Family("petrol", PLUG_IN),
    ("Plug-in_IN", "PLUG-IN GASOLIO"): Family("diesel", PLUG_IN),
    ("Elettrico_IN", None): Family("electricity", ELECTRIC),
}
_SHEETS = {sheet for sheet, _ in SECTIONS}
_SUBHEADERS = {sheet: {s for k, s in SECTIONS if k == sheet and s} for sheet in _SHEETS}

_ODS = {
    "table": "urn:oasis:names:tc:opendocument:xmlns:table:1.0",
    "text": "urn:oasis:names:tc:opendocument:xmlns:text:1.0",
    "office": "urn:oasis:names:tc:opendocument:xmlns:office:1.0",
}
_T = "{%s}" % _ODS["table"]
_P = "{%s}p" % _ODS["text"]
_VALUE = "{%s}value" % _ODS["office"]
_COST = re.compile(r"^\d{1,2},\d{1,6}$")
_POWER = re.compile(r"(?<![\w.])(\d{2,4}) ?(CV|KW)\b")
_LITRES = re.compile(r"(?<![\w.])(\d)\.(\d)[A-Z]{0,4}(?![\w.])")


@dataclass(frozen=True)
class AciRow:
    """One row as printed. Every figure keeps its printed text."""

    member: str
    sheet: str
    section: str | None
    row: int
    aci_id: str | None
    make: str
    model: str
    cost_text: str

    @property
    def cost(self) -> Decimal:
        return Decimal(self.cost_text.replace(",", "."))

    @property
    def family(self) -> Family:
        return SECTIONS[(self.sheet, self.section)]

    def excerpt(self) -> str:
        return " | ".join(
            [
                f"{self.sheet}{f' / {self.section}' if self.section else ''}",
                f"row {self.row}",
                self.aci_id or "(no ID)",
                self.make,
                self.model,
                self.cost_text,
            ]
        )


def _read_capped(archive: zipfile.ZipFile, info: zipfile.ZipInfo, limit: int) -> bytes:
    if info.file_size > limit:
        raise AciError(f"{info.filename} declares {info.file_size} bytes")
    with archive.open(info) as stream:
        data = stream.read(limit + 1)
    if len(data) > limit:
        raise AciError(f"{info.filename} exceeds {limit} bytes")
    return data


def _cells(row: ElementTree.Element) -> list[tuple[str, str | None]]:
    """(text, office:value) per cell, repeats expanded up to MAX_COLUMNS."""
    cells: list[tuple[str, str | None]] = []
    for cell in row:
        if len(cells) >= MAX_COLUMNS:
            break
        text = "\n".join("".join(p.itertext()) for p in cell.iter(_P)).strip()
        repeat = int(cell.get(_T + "number-columns-repeated", "1"))
        cells += [(text, cell.get(_VALUE))] * min(repeat, MAX_COLUMNS - len(cells))
    while cells and not cells[-1][0]:
        cells.pop()
    return cells


def _sheet_rows(member: str, table: ElementTree.Element) -> list[AciRow]:
    sheet = table.get(_T + "name")
    rows: list[AciRow] = []
    header_seen, section, number = False, None, 0
    for element in table.iter(_T + "table-row"):
        repeat = int(element.get(_T + "number-rows-repeated", "1"))
        start, number = number + 1, number + repeat
        cells = _cells(element)
        if not cells:
            continue
        if repeat > 1:
            raise AciError(f"{sheet} row {start} repeats a non-empty row")
        texts = [text for text, _ in cells]
        if tuple(texts[:4]) == HEADER:
            header_seen = True
            continue
        if len(texts) == 1 and texts[0] in _SUBHEADERS[sheet]:
            section = texts[0]
            continue
        if not header_seen:
            raise AciError(f"{sheet} row {start} precedes the header")
        if (sheet, section) not in SECTIONS:
            raise AciError(f"{sheet} row {start} sits under no known sub-header")
        texts += [""] * (4 - len(texts))
        aci_id, make, model, cost_text = texts[:4]
        value = cells[3][1] if len(cells) > 3 else None
        if not make or not model or not _COST.match(cost_text) or value is None:
            raise AciError(f"{sheet} row {start} is not a data row: {texts[:4]}")
        # The printed text is what ACI publishes; the stored float must agree.
        cost = Decimal(cost_text.replace(",", "."))
        if abs(Decimal(value) - cost) >= Decimal("0.00005"):
            raise AciError(f"{sheet} row {start}: printed cost differs from cell value")
        rows.append(
            AciRow(
                member, sheet, section, start, aci_id or None, make, model, cost_text
            )
        )
    if not header_seen:
        raise AciError(f"{sheet} has no header row")
    return rows


def _parse_xml(data: bytes) -> ElementTree.Element:
    # ODS content never declares a DTD; refusing one rules out entity expansion.
    if b"<!DOCTYPE" in data or b"<!ENTITY" in data:
        raise AciError("content.xml declares a DTD")
    try:
        return ElementTree.fromstring(data)
    except ElementTree.ParseError as error:
        raise AciError("content.xml is not well-formed") from error


def read_rows(zip_bytes: bytes) -> tuple[list[AciRow], list[str]]:
    """In-production car rows from ACI's zip, and the names of skipped sheets."""
    if len(zip_bytes) > MAX_ZIP_BYTES:
        raise AciError(f"the zip exceeds {MAX_ZIP_BYTES} bytes")
    try:
        outer = zipfile.ZipFile(BytesIO(zip_bytes))
    except zipfile.BadZipFile as error:
        raise AciError("not a zip file") from error
    members = outer.infolist()
    if len(members) > MAX_MEMBERS:
        raise AciError(f"the zip holds more than {MAX_MEMBERS} files")
    rows: list[AciRow] = []
    skipped: list[str] = []
    seen_sheets: set[str] = set()
    for info in sorted(members, key=lambda i: i.filename):
        if info.is_dir() or not info.filename.lower().endswith(".ods"):
            continue
        try:
            ods = zipfile.ZipFile(BytesIO(_read_capped(outer, info, MAX_ODS_BYTES)))
            content = ods.getinfo("content.xml")
        except (zipfile.BadZipFile, KeyError) as error:
            raise AciError(f"{info.filename} is not an ODS file") from error
        root = _parse_xml(_read_capped(ods, content, MAX_XML_BYTES))
        for table in root.iter(_T + "table"):
            sheet = table.get(_T + "name") or ""
            if sheet not in _SHEETS:
                if sheet.endswith("_IN"):
                    raise AciError(f"unknown in-production sheet {sheet!r}")
                skipped.append(sheet)
                continue
            if sheet in seen_sheets:
                raise AciError(f"sheet {sheet!r} appears twice")
            seen_sheets.add(sheet)
            rows += _sheet_rows(info.filename, table)
            if len(rows) > MAX_DATA_ROWS:
                raise AciError(f"more than {MAX_DATA_ROWS} rows")
    if seen_sheets != _SHEETS:
        raise AciError(f"missing sheets: {sorted(_SHEETS - seen_sheets)}")
    return rows, sorted(skipped)


def fold(text: str) -> str:
    """Upper case without accents or repeated spaces: CITROËN -> CITROEN."""
    decomposed = unicodedata.normalize("NFKD", text)
    plain = "".join(c for c in decomposed if not unicodedata.combining(c))
    return " ".join(plain.upper().split())


@dataclass(frozen=True)
class NameRules:
    """Hand-written spellings: data/open-data/aci-names.it.json."""

    makes: dict[str, str]
    models: dict[tuple[str, str], tuple[str, ...]]
    not_catalogued: dict[str, tuple[str, ...]]

    @classmethod
    def load(cls, path: Path) -> "NameRules":
        raw = json.loads(Path(path).read_text())
        if raw.get("schema_version") != 1:
            raise AciError("unsupported ACI name rules")
        return cls(
            makes={m["make"]: fold(m["aci"]) for m in raw["makes"]},
            models={
                (m["make"], m["model"]): tuple(fold(a) for a in m["aci"])
                for m in raw["models"]
            },
            not_catalogued={
                fold(m["aci_make"]): tuple(fold(a) for a in m["aci"])
                for m in raw["not_catalogued"]
            },
        )

    def aci_make(self, make: str) -> str:
        return self.makes.get(make, fold(make))

    def prefixes(self, make: str, model: str) -> tuple[str, ...]:
        return self.models.get((make, model), (fold(model),))


def _starts_with(name: str, prefix: str) -> bool:
    return name == prefix or name.startswith(prefix + " ")


def assign_models(
    rows: list[AciRow], vehicles: list[dict], names: NameRules
) -> dict[str, list[AciRow]]:
    """Rows per vehicle key. A row goes to the catalogue model whose name it
    starts with, on a token boundary; when several fit, the longest name wins,
    and a longer name that is not in the catalogue takes the row away."""
    owners: dict[str, list[tuple[str, str | None]]] = defaultdict(list)
    for vehicle in vehicles:
        aci_make = names.aci_make(vehicle["make"])
        for prefix in names.prefixes(vehicle["make"], vehicle["model"]):
            owners[aci_make].append((prefix, vehicle["canonical_key"]))
    for aci_make, prefixes in names.not_catalogued.items():
        owners[aci_make] += [(prefix, None) for prefix in prefixes]
    assigned: dict[str, list[AciRow]] = defaultdict(list)
    for row in rows:
        name = fold(row.model)
        fits = [o for o in owners.get(fold(row.make), []) if _starts_with(name, o[0])]
        if not fits:
            continue
        longest = max(len(prefix) for prefix, _ in fits)
        keys = {key for prefix, key in fits if len(prefix) == longest}
        if len(keys) > 1:
            raise AciError(f"two catalogue models share the ACI name {row.model!r}")
        key = keys.pop()
        if key is not None:
            assigned[key].append(row)
    return assigned


def printed_power_kw(row: AciRow, prefix_len: int) -> list[Decimal]:
    """Every power the model string prints, in kW (CV converted)."""
    tail = fold(row.model)[prefix_len:]
    return [
        Decimal(number) * CV_TO_KW if unit == "CV" else Decimal(number)
        for number, unit in _POWER.findall(tail)
    ]


def printed_litres(row: AciRow, prefix_len: int) -> list[Decimal]:
    """Engine sizes printed after the model name, such as 1.2 or 1.5T."""
    tail = fold(row.model)[prefix_len:]
    return [Decimal(f"{a}.{b}") for a, b in _LITRES.findall(tail)]


@dataclass(frozen=True)
class VariantFacts:
    variant_key: str
    vehicle_key: str
    fuel: str | None
    powertrain: str | None
    power_kw: tuple[Decimal, Decimal] | None
    displacement_cc: tuple[Decimal, Decimal] | None


def variant_facts(cars: dict) -> list[VariantFacts]:
    """Fuel, powertrain and the decided engine power and size of each variant."""
    observations = {o["id"]: o for o in cars["observations"]}
    heads: dict[tuple[str, str], dict] = {}
    for decision in cars["decisions"]:  # Chains are ordered; the last one wins.
        heads[(decision["variant_key"], decision["metric"])] = decision

    def interval(key: str, metric: str) -> tuple[Decimal, Decimal] | None:
        decision = heads.get((key, metric))
        if not decision or decision["status"] != "verified":
            return None
        observation = observations[decision["selected_observation_id"]]
        return Decimal(observation["value_min"]), Decimal(observation["value_max"])

    return [
        VariantFacts(
            variant_key=v["variant_key"],
            vehicle_key=v["vehicle_key"],
            fuel=v["fuel"],
            powertrain=v["powertrain_type"],
            power_kw=(
                interval(v["variant_key"], "system_power_kw")
                or interval(v["variant_key"], "engine_power_kw")
                if v["powertrain_type"] == "BEV"
                else interval(v["variant_key"], "engine_power_kw")
            ),
            displacement_cc=interval(v["variant_key"], "engine_displacement_cc"),
        )
        for v in cars["variants"]
    ]


def power_window(variant: VariantFacts) -> tuple[Decimal, Decimal]:
    """The printed powers, in kW, that agree with the registered engine power."""
    kind = variant.powertrain or "ICE"
    if kind == "ICE" and variant.fuel == "petrol_lpg":
        kind = "LPG"
    low_ratio, high_ratio = POWER_RATIOS[kind]
    low, high = variant.power_kw
    return (
        low * low_ratio - POWER_TOLERANCE_KW,
        high * high_ratio + POWER_TOLERANCE_KW,
    )


def power_fits(variant: VariantFacts, printed: list[Decimal]) -> bool:
    low, high = power_window(variant)
    return any(low <= kw <= high for kw in printed)


def one_tune(rows: list[AciRow], prefix_len: dict[AciRow, int]) -> bool:
    """Several rows name one car only if they share a sheet section (so one fuel
    and powertrain family) and each prints a power, all close together."""
    if len(rows) == 1:
        return True
    if len({(r.sheet, r.section) for r in rows}) > 1:
        return False
    powers = [printed_power_kw(r, prefix_len[r]) for r in rows]
    if not all(powers):
        return False
    flat = [kw for row_powers in powers for kw in row_powers]
    return max(flat) - min(flat) <= MAX_POWER_SPREAD_KW


def displacement_fits(variant: VariantFacts, litres: list[Decimal]) -> bool:
    if not litres or variant.displacement_cc is None:
        return True
    low, high = (cc / 1000 for cc in variant.displacement_cc)
    return all(
        low - DISPLACEMENT_TOLERANCE_L <= value <= high + DISPLACEMENT_TOLERANCE_L
        for value in litres
    )


def match_variant(
    variant: VariantFacts, rows: list[AciRow], prefix_len: dict[AciRow, int]
) -> tuple[list[AciRow], str]:
    """The rows that fit one variant, or none and the reason."""
    if not rows:
        return [], "model_not_in_table"
    family = [
        r
        for r in rows
        if r.family.fuel == variant.fuel and variant.powertrain in r.family.powertrains
    ]
    if not family:
        return [], "no_row_for_fuel_and_powertrain"
    if variant.power_kw is None:
        if variant.powertrain != "BEV":
            return [], "no_registered_power"
        # The register gives no motor power for electric cars: every row of the
        # model in the electric sheet fits, so only a single row is one car.
        candidates = family
    elif variant.powertrain == "BEV":
        if all(printed_power_kw(r, prefix_len[r]) for r in family):
            candidates = [
                r
                for r in family
                if power_fits(variant, printed_power_kw(r, prefix_len[r]))
            ]
            if not candidates:
                return [], "no_row_with_registered_power"
        elif len(family) == 1:
            # A sole electric row that prints no power (e.g. AVENGER ELETTRICA)
            # stays eligible; when multiple rows exist and any omits power, we
            # cannot rule out an unpowered row by elimination.
            candidates = family
        else:
            return [], "ambiguous_several_versions"
    else:
        candidates = [
            r
            for r in family
            if displacement_fits(variant, printed_litres(r, prefix_len[r]))
        ]
        if not candidates:
            return [], "no_row_with_registered_displacement"
        candidates = [
            r
            for r in candidates
            if power_fits(variant, printed_power_kw(r, prefix_len[r]))
        ]
        if not candidates:
            return [], "no_row_with_registered_power"
    if not one_tune(candidates, prefix_len):
        return [], "ambiguous_several_versions"
    return candidates, "matched"


def stable_id(*parts: str) -> str:
    return str(uuid.uuid5(NAMESPACE, ":".join(parts)))


SOURCE = {
    "source_key": SOURCE_KEY,
    "name": "ACI: tabelle nazionali dei costi chilometrici (open data)",
    "source_type": "public_dataset",
    "market": "IT",
    "ranking_permission": "manual_validation_only",
    "url": LISTING_URL,
    "license": (
        "CC BY 4.0. Attribution: 'Fonte: ACI - Automobile Club d'Italia, tabelle "
        f"nazionali dei costi chilometrici {TABLE_YEAR} (open data, CC BY 4.0)', "
        "with a link to the open-data page. Figures are shown unaltered."
    ),
    "notes": (
        "Total running cost per km at 15,000 km a year, in-production cars only. "
        "Matched by name, fuel and printed power, not by type approval. "
        "Source review: docs/source-reviews/aci-costi-chilometrici.md."
    ),
}


def context() -> dict:
    return {
        "valid_from": f"{TABLE_YEAR}-01-01",
        "valid_to": f"{TABLE_YEAR}-12-31",
        "market": "IT",
        "procedure": None,
        "cycle": None,
        "configuration_key": None,
        "method": "ACI costi chilometrici, total running cost at 15000 km/year",
        "seating_configuration": None,
        "battery_condition": None,
    }


def build_bundle(
    cars: dict, rows: list[AciRow], names: NameRules, snapshot: dict
) -> tuple[CatalogV2, dict]:
    """The overlay bundle and a report of every variant with or without a value.

    The bundle repeats the identity records it adds facts to, with the snapshots
    and sources those cite, as the manufacturer overlays do.
    """
    assigned = assign_models(rows, cars["vehicles"], names)
    prefix_len = {}
    for vehicle in cars["vehicles"]:
        prefixes = names.prefixes(vehicle["make"], vehicle["model"])
        for row in assigned.get(vehicle["canonical_key"], []):
            name = fold(row.model)
            prefix_len[row] = max(len(p) for p in prefixes if _starts_with(name, p))
    ctx = context()
    observations, decisions, outcomes = [], [], []
    for variant in variant_facts(cars):
        matched, reason = match_variant(
            variant, assigned.get(variant.vehicle_key, []), prefix_len
        )
        excerpt = "\n".join(r.excerpt() for r in matched)
        if matched and len(excerpt) > MAX_EXCERPT_CHARS:
            matched, reason = [], "too_many_rows"
        outcomes.append((variant, matched, reason))
        if not matched:
            continue
        costs = [r.cost for r in matched]
        observation_id = stable_id(
            "observation", variant.variant_key, METRIC, snapshot["id"]
        )
        members = sorted({r.member for r in matched})
        observations.append(
            {
                "id": observation_id,
                "snapshot_id": snapshot["id"],
                "variant_key": variant.variant_key,
                "candidate_variant_keys": [],
                "metric": METRIC,
                "raw_value": "; ".join(r.cost_text for r in matched),
                "raw_unit": f"EUR/km, column '{COST_HEADER}'",
                "value_min": str(min(costs)),
                "value_max": str(max(costs)),
                "unit": UNIT,
                "context": ctx,
                "evidence_excerpt": excerpt,
                "evidence_locator": (
                    f"{'; '.join(members)}: rows "
                    f"{', '.join(f'{r.sheet}:{r.row}' for r in matched)}, "
                    f"column '{COST_HEADER}'"
                )[:500],
                "extractor_version": EXTRACTOR_VERSION,
            }
        )
        note = (
            "The register gives no motor power for this electric car; the model "
            "has one in-production electric row."
            if variant.power_kw is None
            else "Printed power agrees with the registered engine power."
        )
        decisions.append(
            {
                "id": stable_id(
                    "decision", variant.variant_key, METRIC, snapshot["id"]
                ),
                "variant_key": variant.variant_key,
                "metric": METRIC,
                "context": ctx,
                "status": "verified",
                "selected_observation_id": observation_id,
                "evidence_ids": [observation_id],
                "supersedes_id": None,
                "reason": (
                    f"{len(matched)} in-production ACI {TABLE_YEAR} row(s) match by "
                    f"make, model name and fuel family. {note}"
                    + (
                        " Several rows fit: the value is their range."
                        if len(matched) > 1
                        else ""
                    )
                ),
                "actor_kind": "rule",
                "actor_id": ACTOR_ID,
                "policy_version": POLICY_VERSION,
                "decided_at": snapshot["retrieved_at"],
            }
        )
    matched_keys = {o["variant_key"] for o in observations}
    variants = [v for v in cars["variants"] if v["variant_key"] in matched_keys]
    vehicle_keys = {v["vehicle_key"] for v in variants}
    vehicles = [v for v in cars["vehicles"] if v["canonical_key"] in vehicle_keys]
    cited = {
        i for record in vehicles + variants for i in record["evidence_snapshot_ids"]
    }
    identity_snapshots = [s for s in cars["snapshots"] if s["id"] in cited]
    source_keys = {s["source_key"] for s in identity_snapshots}
    bundle = CatalogV2.model_validate(
        {
            "schema_version": 2,
            "sources": [s for s in cars["sources"] if s["source_key"] in source_keys]
            + [SOURCE],
            "vehicles": vehicles,
            "variants": variants,
            "snapshots": identity_snapshots + [snapshot],
            "observations": observations,
            "decisions": decisions,
        }
    )
    return bundle, report(cars, rows, assigned, outcomes)


def report(cars: dict, rows: list[AciRow], assigned: dict, outcomes: list) -> dict:
    vehicles = {v["canonical_key"]: v for v in cars["vehicles"]}
    used = {row for _, matched, _ in outcomes for row in matched}
    matched_models = {v.vehicle_key for v, m, _ in outcomes if m}
    return {
        "table_year": TABLE_YEAR,
        "rows_read": len(rows),
        "rows_by_sheet": dict(sorted(Counter(r.sheet for r in rows).items())),
        "rows_assigned_to_a_catalogue_model": sum(len(v) for v in assigned.values()),
        "rows_used": len(used),
        "variants": len(outcomes),
        "variants_with_value": sum(1 for _, m, _ in outcomes if m),
        "variants_with_range": sum(1 for _, m, _ in outcomes if len(m) > 1),
        "variants_with_spread": sum(
            1 for _, m, _ in outcomes if len({r.cost for r in m}) > 1
        ),
        "models": len(vehicles),
        "models_with_value": len(matched_models),
        "reasons": dict(sorted(Counter(r for _, _, r in outcomes).items())),
        "variants_detail": [
            {
                "variant_key": v.variant_key,
                "model": f"{vehicles[v.vehicle_key]['make']} {vehicles[v.vehicle_key]['model']}",
                "fuel": v.fuel,
                "powertrain": v.powertrain,
                "engine_power_kw": str(v.power_kw[0]) if v.power_kw else None,
                "engine_displacement_cc": (
                    str(v.displacement_cc[0]) if v.displacement_cc else None
                ),
                "reason": reason,
                "rows": [r.excerpt() for r in matched],
                "model_rows": [r.excerpt() for r in assigned.get(v.vehicle_key, [])],
            }
            for v, matched, reason in outcomes
        ],
    }
