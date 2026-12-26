import hashlib
import importlib.util
import json
import zipfile
from decimal import Decimal
from io import BytesIO
from pathlib import Path
from xml.sax.saxutils import escape

import pytest

from app.ingestion import aci_costs
from app.ingestion.aci_costs import AciError, AciRow, NameRules, VariantFacts
from app.ingestion.catalog_v2 import CatalogV2
from app.ingestion.catalog_v2_writer import verify_artifacts

ROOT = Path(__file__).resolve().parents[3]
NAMES = ROOT / "data/open-data/aci-names.it.json"
HEADER = ["ID Modello", "Marca", "Modello", "COSTO KM 15.000 KM", "FRINGE (25% CK)"]
NS = (
    'xmlns:office="urn:oasis:names:tc:opendocument:xmlns:office:1.0" '
    'xmlns:table="urn:oasis:names:tc:opendocument:xmlns:table:1.0" '
    'xmlns:text="urn:oasis:names:tc:opendocument:xmlns:text:1.0"'
)


def _cell(value) -> str:
    if value is None:
        return '<table:table-cell table:number-columns-repeated="16000"/>'
    if isinstance(value, tuple):  # (printed text, stored float)
        text, number = value
        return (
            f'<table:table-cell office:value-type="float" office:value="{number}">'
            f"<text:p>{escape(text)}</text:p></table:table-cell>"
        )
    return (
        '<table:table-cell office:value-type="string">'
        f"<text:p>{escape(value)}</text:p></table:table-cell>"
    )


def ods(tables: dict[str, list[list]], prolog: str = "") -> bytes:
    body = "".join(
        f'<table:table table:name="{name}">'
        + "".join(
            "<table:table-row>"
            + "".join(map(_cell, [*row, None]))
            + "</table:table-row>"
            for row in rows
        )
        + '<table:table-row table:number-rows-repeated="1048000">'
        "<table:table-cell/></table:table-row></table:table>"
        for name, rows in tables.items()
    )
    content = (
        f'<?xml version="1.0" encoding="UTF-8"?>{prolog}<office:document-content {NS}>'
        f"<office:body><office:spreadsheet>{body}</office:spreadsheet></office:body>"
        "</office:document-content>"
    )
    buffer = BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("mimetype", "application/vnd.oasis.opendocument.spreadsheet")
        archive.writestr("content.xml", content)
    return buffer.getvalue()


def row(aci_id, make, model, cost):
    return [aci_id, make, model, (cost, cost.replace(",", ".") + "000000001"), "1"]


def all_sheets(**rows_by_sheet) -> dict[str, list[list]]:
    """Every in-production sheet with its header (and sub-headers), plus rows."""
    tables = {}
    for sheet, section in aci_costs.SECTIONS:
        rows = tables.setdefault(sheet, [HEADER])
        if section:
            rows.append([section])
        rows += rows_by_sheet.get(f"{sheet}/{section}" if section else sheet, [])
    return tables


def zip_of(files: dict[str, bytes]) -> bytes:
    buffer = BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        for name, data in files.items():
            archive.writestr(name, data)
    return buffer.getvalue()


def table_zip(**rows_by_sheet) -> bytes:
    return zip_of(
        {
            "FB 2026 OD/Autoveicoli IN 2026.ods": ods(all_sheets(**rows_by_sheet)),
            "FB 2026 OD/Autoveicoli BZ OUT 2026.ods": ods(
                {"Benzina_OUT": [HEADER, row("1", "FIAT", "PUNTO 1.2 69CV", "0,4000")]}
            ),
        }
    )


# --- Reader -----------------------------------------------------------------


def test_reader_keeps_printed_figures_sections_and_row_numbers():
    rows, skipped = aci_costs.read_rows(
        table_zip(
            Benzina_IN=[row("23383", "ALFA ROMEO", "GIULIA 2.0 280CV", "0,9011")],
            **{
                "Plug-in_IN/PLUG-IN GASOLIO": [
                    row("", "MERCEDES", "GLC 300DE 2.0 330CV", "0,8686")
                ]
            },
        )
    )
    assert skipped == ["Benzina_OUT"]
    giulia = next(r for r in rows if r.sheet == "Benzina_IN")
    assert (giulia.aci_id, giulia.make, giulia.model) == (
        "23383",
        "ALFA ROMEO",
        "GIULIA 2.0 280CV",
    )
    assert giulia.cost_text == "0,9011" and giulia.cost == Decimal("0.9011")
    assert giulia.row == 2
    glc = next(r for r in rows if r.sheet == "Plug-in_IN")
    assert glc.aci_id is None
    assert glc.section == "PLUG-IN GASOLIO"
    assert glc.family.fuel == "diesel" and glc.family.powertrains == {"PHEV"}
    assert glc.row == 4  # header, PLUG-IN BENZINA, PLUG-IN GASOLIO, then the row


@pytest.mark.parametrize(
    "build, message",
    [
        (lambda: b"<html>not a zip</html>", "not a zip"),
        (
            lambda: zip_of({"a.ods": ods({"Nuovo_IN": [HEADER]})}),
            "unknown in-production sheet",
        ),
        (
            lambda: zip_of({"a.ods": ods({"Benzina_IN": [HEADER]})}),
            "missing sheets",
        ),
        (
            lambda: zip_of(
                {"a.ods": ods(all_sheets(), prolog='<!DOCTYPE x [<!ENTITY a "b">]>')}
            ),
            "DTD",
        ),
        (
            lambda: zip_of(
                {
                    "a.ods": ods(
                        all_sheets(
                            Benzina_IN=[
                                ["1", "FIAT", "PANDINA", ("0,3915", "0.5"), "1"]
                            ]
                        )
                    )
                }
            ),
            "printed cost differs",
        ),
        (
            lambda: zip_of(
                {"a.ods": ods(all_sheets(Benzina_IN=[["1", "FIAT", "PANDINA", "n/d"]]))}
            ),
            "not a data row",
        ),
    ],
)
def test_reader_refuses_a_changed_or_hostile_file(build, message):
    with pytest.raises(AciError, match=message):
        aci_costs.read_rows(build())


def test_reader_caps_sizes(monkeypatch):
    data = table_zip()
    monkeypatch.setattr(aci_costs, "MAX_ODS_BYTES", 100)
    with pytest.raises(AciError, match="declares"):
        aci_costs.read_rows(data)
    monkeypatch.setattr(aci_costs, "MAX_ZIP_BYTES", 100)
    with pytest.raises(AciError, match="the zip exceeds"):
        aci_costs.read_rows(data)


# --- Matching ---------------------------------------------------------------


def aci(model, make="TOYOTA", sheet="Ibr-benzina_IN", section=None, cost="0,5000"):
    return AciRow("a.ods", sheet, section, 2, "1", make, model, cost)


def vehicle(make, model):
    key = aci_costs.fold(f"it-{make}-{model}").lower().replace(" ", "-")
    return {"canonical_key": key, "make": make, "model": model}


def test_rows_go_to_the_longest_model_name_on_a_word_boundary():
    names = NameRules.load(NAMES)
    vehicles = [
        vehicle("Citroën", "C3"),
        vehicle("Citroën", "C3 Aircross"),
        vehicle("Fiat", "500"),
        vehicle("Fiat", "500X"),
        vehicle("Fiat", "Panda"),
        vehicle("Toyota", "Corolla"),
        vehicle("Mercedes-Benz", "GLA"),
    ]
    rows = {
        "c3": aci("C3 1.2 100 CV", make="CITROEN", sheet="Benzina_IN"),
        "c3x": aci("C3 AIRCROSS 1.2 130CV", make="CITROEN", sheet="Benzina_IN"),
        "500": aci("500 1.0 MHYBRID 65CV", make="FIAT"),
        "500x": aci("500X 1.5 130CV", make="FIAT"),
        "pandina": aci("PANDINA 1.0 MHYBRID 65CV", make="FIAT"),
        "grande": aci("GRANDE PANDA 1.2 100CV", make="FIAT"),
        "corolla": aci("COROLLA BERLINA 1.8 140CV"),
        "cross": aci("COROLLA CROSS 1.8H 140CV"),
        "gla": aci("GLA 180 AUT 1.3 136CV", make="MERCEDES"),
    }
    assigned = aci_costs.assign_models(list(rows.values()), vehicles, names)
    got = {key: [r.model for r in found] for key, found in assigned.items()}
    assert got == {
        "it-citroen-c3": ["C3 1.2 100 CV"],
        "it-citroen-c3-aircross": ["C3 AIRCROSS 1.2 130CV"],
        "it-fiat-500": ["500 1.0 MHYBRID 65CV"],
        "it-fiat-500x": ["500X 1.5 130CV"],
        "it-fiat-panda": ["PANDINA 1.0 MHYBRID 65CV"],
        "it-toyota-corolla": ["COROLLA BERLINA 1.8 140CV"],
        "it-mercedes-benz-gla": ["GLA 180 AUT 1.3 136CV"],
    }


def facts(fuel="petrol", powertrain="ICE", kw="85", cc="1498"):
    return VariantFacts(
        "it-x.v",
        "it-x",
        fuel,
        powertrain,
        (Decimal(kw), Decimal(kw)) if kw else None,
        (Decimal(cc), Decimal(cc)) if cc else None,
    )


def match(variant, *rows):
    found, reason = aci_costs.match_variant(variant, list(rows), {r: 0 for r in rows})
    return [r.model for r in found], reason


def test_fuel_family_must_agree():
    diesel = facts(fuel="diesel", kw="110", cc="1968")
    petrol_row = aci("GOLF 1.5 TSI 150CV", sheet="Benzina_IN")
    assert match(diesel, petrol_row) == ([], "no_row_for_fuel_and_powertrain")
    mhev = facts(powertrain="MHEV", kw="110")
    assert match(mhev, petrol_row) == ([], "no_row_for_fuel_and_powertrain")
    assert match(mhev) == ([], "model_not_in_table")


def test_combustion_power_is_converted_from_cv_within_two_kw():
    golf = facts(kw="85")  # 115.6 CV
    assert match(golf, aci("GOLF 1.5 TSI 115CV", sheet="Benzina_IN"))[1] == "matched"
    assert match(golf, aci("GOLF 1.5 TSI 116 CV", sheet="Benzina_IN"))[1] == "matched"
    assert match(golf, aci("GOLF 1.5 TSI 110CV", sheet="Benzina_IN")) == (
        [],
        "no_row_with_registered_power",
    )
    assert match(golf, aci("GOLF 1.5 TSI", sheet="Benzina_IN")) == (
        [],
        "no_row_with_registered_power",
    )


def test_mild_hybrid_may_print_its_system_power_but_not_another_tune():
    # Stellantis 1.2 Hybrid 110: a 74 kW engine, printed as 110 CV.
    assert (
        match(
            facts(powertrain="MHEV", kw="74", cc="1199"), aci("208 1.2 MHYBRID 110 CV")
        )[1]
        == "matched"
    )
    # A Puma registered at 92 kW is not the 155 CV version.
    assert match(
        facts(powertrain="MHEV", kw="92", cc="999"),
        aci("PUMA 1.0 ECOBOOST 155CV HYBRID"),
    ) == ([], "no_row_with_registered_power")
    # A 117 kW Tonale is not the 175 CV one.
    assert match(
        facts(powertrain="MHEV", kw="117", cc="1469"), aci("TONALE 1.5 MHEV 175CV")
    ) == ([], "no_row_with_registered_power")


def test_full_hybrid_power_may_exceed_the_engine_but_displacement_must_agree():
    yaris = facts(powertrain="HEV", kw="68", cc="1490")
    assert match(yaris, aci("YARIS 1.5 FHYBRID 116CV"))[1] == "matched"
    assert match(yaris, aci("YARIS 1.5 60CV")) == ([], "no_row_with_registered_power")
    captur = facts(powertrain="HEV", kw="51", cc="1598")
    assert match(captur, aci("CAPTUR 1.8 FHYBRID 160 CV")) == (
        [],
        "no_row_with_registered_displacement",
    )


def test_lpg_power_may_be_printed_on_either_fuel():
    lpg = facts(fuel="petrol_lpg", kw="67", cc="999")
    section = "BENZINA-GPL"
    sheet = "bz-Gpl_Ibr-bz-gpl_IN"
    assert (
        match(lpg, aci("SANDERO 1.0 ECO-G 100CV", sheet=sheet, section=section))[1]
        == "matched"
    )
    assert (
        match(lpg, aci("SANDERO 1.0 ECO-G 125CV", sheet=sheet, section=section))[0]
        == []
    )


def test_several_rows_are_a_range_only_when_they_print_one_tune():
    golf = facts(kw="85")
    hatch = aci("GOLF VIII 1.5 TSI 115CV", sheet="Benzina_IN", cost="0,5568")
    estate = aci("GOLF VARIANT VIII 1.5 TSI 115CV", sheet="Benzina_IN", cost="0,5680")
    assert match(golf, hatch, estate) == (
        ["GOLF VIII 1.5 TSI 115CV", "GOLF VARIANT VIII 1.5 TSI 115CV"],
        "matched",
    )
    x1 = facts(powertrain="PHEV", kw="100", cc="1499")
    plug_in = {"sheet": "Plug-in_IN", "section": "PLUG-IN BENZINA"}
    assert match(
        x1,
        aci("X1 XDRIVE 25E 1.5 245CV", **plug_in),
        aci("X1 XDRIVE 30E 1.5 326CV", **plug_in),
    ) == ([], "ambiguous_several_versions")


def test_electric_cars_without_registered_power_take_only_a_single_row():
    bev = facts(fuel="electricity", powertrain="BEV", kw=None, cc=None)
    one = aci("AVENGER ELETTRICA", sheet="Elettrico_IN")
    assert match(bev, one) == (["AVENGER ELETTRICA"], "matched")
    other = aci("AVENGER 4XE ELETTRICA", sheet="Elettrico_IN")
    assert match(bev, one, other) == ([], "ambiguous_several_versions")
    assert match(facts(kw=None), aci("X 1.0 70CV", sheet="Benzina_IN")) == (
        [],
        "no_registered_power",
    )


def test_electric_cars_with_system_power_reject_contradicting_printed_power():
    bev_150 = facts(fuel="electricity", powertrain="BEV", kw="150", cc=None)
    assert match(bev_150, aci("MODEL X 230KW ELETTRICA", sheet="Elettrico_IN")) == (
        [],
        "no_row_with_registered_power",
    )
    assert match(
        bev_150,
        aci("MODEL X 150KW ELETTRICA", sheet="Elettrico_IN"),
        aci("MODEL X 230KW ELETTRICA", sheet="Elettrico_IN"),
    ) == (["MODEL X 150KW ELETTRICA"], "matched")
    bev_115 = facts(fuel="electricity", powertrain="BEV", kw="115", cc=None)
    assert match(bev_115, aci("600E 54KWH 156CV MOD 2025", sheet="Elettrico_IN")) == (
        ["600E 54KWH 156CV MOD 2025"],
        "matched",
    )
    assert match(bev_115, aci("AVENGER ELETTRICA", sheet="Elettrico_IN")) == (
        ["AVENGER ELETTRICA"],
        "matched",
    )
    # Unpowered rows must not win by elimination when another row prints a mismatch.
    bev_160 = facts(fuel="electricity", powertrain="BEV", kw="160", cc=None)
    assert match(
        bev_160,
        aci("COOPER E ELETTRICA", sheet="Elettrico_IN"),
        aci("COOPER EJCW 260CV ELETTRICA", sheet="Elettrico_IN"),
    ) == ([], "ambiguous_several_versions")


def test_variant_facts_reads_system_power_kw_for_bevs():
    variant = "it-fiat-600.electric-e.1"
    bundle = {
        "variants": [
            {
                "variant_key": variant,
                "vehicle_key": "it-fiat-600",
                "fuel": "electricity",
                "powertrain_type": "BEV",
            }
        ],
        "observations": [
            {
                "id": "obs-1",
                "value_min": "115",
                "value_max": "115",
            }
        ],
        "decisions": [
            {
                "variant_key": variant,
                "metric": "system_power_kw",
                "status": "verified",
                "selected_observation_id": "obs-1",
            }
        ],
    }
    vf = aci_costs.variant_facts(bundle)
    assert vf[0].power_kw == (Decimal("115"), Decimal("115"))


# --- Bundle -----------------------------------------------------------------

RETRIEVED = "2026-11-25T10:00:00Z"
IDENTITY = "00000000-0000-4000-8000-000000000001"


def cars_bundle() -> dict:
    """Two Golfs and a Panda, as the open-data builder would write them."""
    context = {"market": "IT"}
    variants, observations, decisions = [], [], []
    for n, (key, fuel, powertrain, kw, cc) in enumerate(
        [
            ("it-volkswagen-golf.petrol-m.1", "petrol", "ICE", 85, 1498),
            ("it-volkswagen-golf.diesel-m.2", "diesel", "ICE", 110, 1968),
            ("it-fiat-panda.petrol-h.3", "petrol", "MHEV", 52, 999),
        ]
    ):
        variants.append(
            {
                "variant_key": key,
                "vehicle_key": key.split(".")[0],
                "trim": None,
                "powertrain_type": powertrain,
                "fuel": fuel,
                "transmission": None,
                "drivetrain": None,
                "evidence_snapshot_ids": [IDENTITY],
            }
        )
        for m, (metric, unit, value) in enumerate(
            [("engine_power_kw", "kW", kw), ("engine_displacement_cc", "cm3", cc)]
        ):
            obs = f"00000000-0000-4000-8000-0000000001{n}{m}"
            observations.append(
                {
                    "id": obs,
                    "snapshot_id": IDENTITY,
                    "variant_key": key,
                    "metric": metric,
                    "raw_value": str(value),
                    "raw_unit": unit,
                    "value_min": value,
                    "value_max": value,
                    "unit": unit,
                    "context": context,
                    "evidence_excerpt": "{}",
                    "evidence_locator": "x",
                    "extractor_version": "open-data-v1",
                }
            )
            decisions.append(
                {
                    "id": f"00000000-0000-4000-8000-0000000002{n}{m}",
                    "variant_key": key,
                    "metric": metric,
                    "context": context,
                    "status": "verified",
                    "selected_observation_id": obs,
                    "evidence_ids": [obs],
                    "reason": "rule",
                    "actor_kind": "rule",
                    "actor_id": "open-data-builder",
                    "policy_version": "open-data-v1",
                    "decided_at": RETRIEVED,
                }
            )
    return {
        "schema_version": 2,
        "sources": [
            {
                "source_key": "eea-co2-cars",
                "name": "EEA",
                "source_type": "public_dataset",
                "market": "EU",
                "ranking_permission": "manual_validation_only",
                "url": "https://co2cars.apps.eea.europa.eu/",
                "license": "EEA",
            }
        ],
        "vehicles": [
            {
                "canonical_key": key,
                "model_family_key": key[3:],
                "make": make,
                "model": model,
                "vehicle_type": "car",
                "generation_key": None,
                "phase_key": None,
                "body_style": None,
                "model_year": None,
                "market": "IT",
                "evidence_snapshot_ids": [IDENTITY],
            }
            for key, make, model in [
                ("it-volkswagen-golf", "Volkswagen", "Golf"),
                ("it-fiat-panda", "Fiat", "Panda"),
            ]
        ],
        "variants": variants,
        "snapshots": [
            {
                "id": IDENTITY,
                "source_key": "eea-co2-cars",
                "url": "https://co2cars.apps.eea.europa.eu/",
                "retrieved_at": RETRIEVED,
                "content_sha256": hashlib.sha256(b"eea").hexdigest(),
                "artifact_path": "open-data/eea.json",
                "media_type": "application/json",
                "evidence_kind": "sourced",
            }
        ],
        "observations": observations,
        "decisions": decisions,
    }


GOLF_ROWS = {
    "Benzina_IN": [
        row("30778", "VOLKSWAGEN", "GOLF VIII 1.5 TSI 115CV", "0,5568"),
        row("30788", "VOLKSWAGEN", "GOLF VARIANT VIII 1.5 TSI 115CV", "0,5680"),
        row("30779", "VOLKSWAGEN", "GOLF VIII 1.5 TSI 150CV", "0,6000"),
    ],
    "Gasolio_IN": [row("30783", "VOLKSWAGEN", "GOLF VIII 2.0 TDI 150CV", "0,5365")],
    "Ibr-benzina_IN": [row("31", "FIAT", "PANDINA 1.0 MHYBRID 65CV", "0,3915")],
}


@pytest.fixture
def script():
    path = ROOT / "apps/api/scripts/build_aci_costs.py"
    spec = importlib.util.spec_from_file_location("build_aci_costs", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def run_folder(tmp_path, script, data: bytes) -> tuple[Path, Path]:
    """An artifact root with the identity artifact, a fetched run, and the cars."""
    (tmp_path / "open-data").mkdir()
    (tmp_path / "open-data/eea.json").write_bytes(b"eea")
    cars = tmp_path / "open-data/cars.catalog-v2.json"
    cars.write_text(json.dumps(cars_bundle()))
    run = tmp_path / "aci-costs-2026-11-25"
    script.fetch(run, get=lambda url: data)
    return run, cars


def test_bundle_adds_one_fact_per_matched_variant_with_evidence(tmp_path, script):
    run, cars = run_folder(tmp_path, script, table_zip(**GOLF_ROWS))
    report = script.build(run, cars)
    bundle = CatalogV2.model_validate_json((run / "aci.catalog-v2.json").read_text())
    verify_artifacts(bundle, tmp_path)
    assert [v.variant_key for v in bundle.variants] == [
        "it-volkswagen-golf.petrol-m.1",
        "it-volkswagen-golf.diesel-m.2",
    ]
    assert [v.canonical_key for v in bundle.vehicles] == ["it-volkswagen-golf"]
    assert {s.source_key for s in bundle.sources} == {
        "eea-co2-cars",
        aci_costs.SOURCE_KEY,
    }
    petrol = bundle.observations[0]
    assert petrol.metric == "running_cost_eur_km" and petrol.unit == "EUR/km"
    assert (petrol.value_min, petrol.value_max) == (
        Decimal("0.5568"),
        Decimal("0.5680"),
    )
    assert petrol.raw_value == "0,5568; 0,5680"
    assert "GOLF VIII 1.5 TSI 115CV | 0,5568" in petrol.evidence_excerpt
    assert "GOLF VARIANT VIII 1.5 TSI 115CV | 0,5680" in petrol.evidence_excerpt
    assert "150CV" not in petrol.evidence_excerpt
    assert petrol.context.method.startswith("ACI costi chilometrici")
    assert str(petrol.context.valid_from) == "2026-01-01"
    assert str(petrol.context.valid_to) == "2026-12-31"
    decision = bundle.decisions[0]
    assert decision.status == "verified" and decision.actor_kind == "rule"
    assert decision.selected_observation_id == petrol.id
    snapshot = bundle.snapshots[-1]
    assert snapshot.artifact_path == "aci-costs-2026-11-25/FringeBenefit_2026_Ods.zip"
    assert report["variants_with_value"] == 2 and report["variants_with_range"] == 1
    assert report["models_with_value"] == 1
    # The Pandina prints 65 CV (48 kW); the registered Panda has 52 kW.
    assert report["reasons"] == {"matched": 2, "no_row_with_registered_power": 1}


def test_cli_fetch_is_safe_to_repeat_and_build_is_deterministic(tmp_path, script):
    data = table_zip(**GOLF_ROWS)
    run, cars = run_folder(tmp_path, script, data)
    manifest = json.loads((run / "manifest.json").read_text())
    assert manifest["sha256"] == hashlib.sha256(data).hexdigest()
    assert manifest["bytes"] == len(data)
    assert manifest["url"] == aci_costs.ZIP_URL

    def no_network(url):
        raise AssertionError("an intact fetch must not download again")

    assert script.fetch(run, get=no_network) == manifest
    assert script.main(["build", "--dir", str(run), "--cars", str(cars)]) == 0
    first = (run / "aci.catalog-v2.json").read_bytes()
    assert script.main(["build", "--dir", str(run), "--cars", str(cars)]) == 0
    assert (run / "aci.catalog-v2.json").read_bytes() == first
    # A tampered zip no longer matches its manifest.
    (run / manifest["artifact"]).write_bytes(data + b"x")
    assert script.main(["build", "--dir", str(run), "--cars", str(cars)]) == 1


def test_fetch_refuses_other_hosts_and_unreadable_files(tmp_path, script):
    with pytest.raises(script.FetchError):
        script.check_url("http://aci.gov.it/x.zip")
    with pytest.raises(script.FetchError):
        script.check_url("https://example.org/x.zip")
    with pytest.raises(AciError):
        script.fetch(tmp_path / "run", get=lambda url: b"<html>error page</html>")
    assert not (tmp_path / "run/manifest.json").exists()
