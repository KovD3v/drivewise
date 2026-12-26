"""Manufacturer price lists: the check of a collection, and its join to variants.

Every test builds a small collection on disk next to the fake open-data run."""

import hashlib
import importlib.util
import json
from decimal import Decimal
from pathlib import Path

import pytest
from test_open_data import NAMES, run  # noqa: F401
from test_open_data_registries import fetched

from app.ingestion import open_data, price_lists
from app.ingestion.catalog_v2 import CatalogV2
from app.ingestion.catalog_v2_writer import verify_artifacts

PANDA_TEXT = """\
Listino Panda - valido dal 03.11.2026
Versione kW Prezzo IVA esclusa Chiavi in mano
1.0 Hybrid Pop 52 12.704,92 16.300,00
1.0 Hybrid Icon 52 13.934,43 17.800,00
1.2 GPL Pop 55 13.114,75 16.800,00
Messa su strada 800,00 IVA inclusa
"""
X1_TEXT = """\
BMW X1
xDrive25e da 52.000 € IVA inclusa
xDrive25e MSport 100 kW 55.900 € IVA inclusa
iX1 eDrive20 150 kW 48.900 € IVA inclusa
iX1 xDrive30 230 kW 57.900 € IVA inclusa
"""
MODELS = [
    {"make": "Fiat", "model": "Panda"},
    {"make": "BMW", "model": "X1"},
]


def document(folder: Path, name: str, text: str, **fields) -> dict:
    data = text.encode()
    (folder / f"{name}.html").write_bytes(data)
    (folder / f"{name}.txt").write_text(text)
    return {
        "id": name,
        "url": f"https://www.example.it/{folder.name}/listino.html",
        "final_url": f"https://www.example.it/{folder.name}/listino.html",
        "retrieved_at": "2026-11-25T21:00:00Z",
        "status": 200,
        "content_type": "text/html",
        "extension": "html",
        "bytes": len(data),
        "sha256": hashlib.sha256(data).hexdigest(),
        "title": name,
        "access": "http",
        "robots_allowed": True,
    } | fields


def row(make, model, name, excerpt, raw, amount, basis="incl_vat", **fields) -> dict:
    blank = dict.fromkeys(
        [
            "page",
            "engine_label",
            "trim",
            "body",
            "fuel",
            "powertrain",
            "power_kw",
            "power_cv",
            "displacement_cc",
            "transmission",
            "gearbox_label",
            "drivetrain",
        ]
    )
    return (
        blank
        | {
            "make": make,
            "model": model,
            "document_id": name,
            "excerpts": [excerpt],
            "trim_label": excerpt.split(" 5")[0].split(" 1")[0],
            "price_kind": "list",
            "printed_raw": raw,
            "printed_amount_eur": amount,
            "printed_basis": basis,
        }
        | fields
    )


def panda_rows() -> list[dict]:
    hybrid = {"fuel": "petrol", "powertrain": "MHEV", "power_kw": "52"}
    excl = {"basis": "excl_vat", "vat_rate_percent": "22"}
    return [
        row(
            "Fiat",
            "Panda",
            "panda",
            "1.0 Hybrid Icon 52 13.934,43 17.800,00",
            "13.934,43",
            "13934.43",
            **excl,
            **hybrid,
        ),
        row(
            "Fiat",
            "Panda",
            "panda",
            "1.0 Hybrid Pop 52 12.704,92 16.300,00",
            "16.300,00",
            "16300.00",
            basis="turnkey",
            on_road_charge_eur="800.00",
            on_road_charge_includes_vat=True,
            **hybrid,
        ),
        row(
            "Fiat",
            "Panda",
            "panda",
            "1.2 GPL Pop 55 13.114,75 16.800,00",
            "13.114,75",
            "13114.75",
            **excl,
            fuel="petrol_lpg",
            powertrain="ICE",
            power_kw="55",
        ),
    ]


def x1_rows() -> list[dict]:
    plug_in = {"powertrain": "PHEV", "power_kw": "100"}
    return [
        row(
            "BMW",
            "X1",
            "x1",
            "xDrive25e da 52.000 € IVA inclusa",
            "52.000",
            "52000",
            price_kind="from",
            **plug_in,
        ),
        row(
            "BMW",
            "X1",
            "x1",
            "xDrive25e MSport 100 kW 55.900 € IVA inclusa",
            "55.900",
            "55900",
            **plug_in,
        ),
    ]


def collection(tmp_path, fiat=None, bmw=None) -> Path:
    root = tmp_path / "prices"
    root.mkdir(parents=True)
    (root / "models.json").write_text(json.dumps(MODELS))
    for brand, text, rows, dated in (
        ("fiat", PANDA_TEXT, panda_rows() if fiat is None else fiat, True),
        ("bmw", X1_TEXT, x1_rows() if bmw is None else bmw, False),
    ):
        folder = root / brand
        folder.mkdir()
        name = "panda" if brand == "fiat" else "x1"
        stamp = (
            {
                "valid_from": "2026-11-03",
                "valid_from_excerpt": "Listino Panda - valido dal 03.11.2026",
            }
            if dated
            else {}
        )
        listed = [document(folder, name, text, **stamp)]
        (folder / "manifest.json").write_text(json.dumps(listed))
        (folder / "rows.jsonl").write_text("\n".join(json.dumps(r) for r in rows))
    return root


def joined(tmp_path, cars_run, **rows) -> tuple[dict, dict]:
    cars, _ = open_data.build_cars(cars_run, NAMES)
    brands, errors = price_lists.check_collection(collection(tmp_path, **rows))
    assert errors == []
    return price_lists.price_bundle(cars, brands, "prices")


def prices(bundle: dict) -> dict:
    return {o["variant_key"].split(".")[1]: o for o in bundle["observations"]}


def test_a_collection_is_checked_against_its_documents(tmp_path):
    root = collection(tmp_path)
    brands, errors = price_lists.check_collection(root)
    assert errors == []
    assert len(brands["fiat"]["rows"]) == 3 and len(brands["bmw"]["rows"]) == 2
    rows = panda_rows()
    rows[0]["excerpts"] = ["1.0 Hybrid Icon 52 13.934,43 17.900,00"]  # not printed
    rows[1]["printed_amount_eur"] = "16300.01"  # not the printed amount
    rows[2]["model"] = "Punto"  # not a wanted model
    (root / "fiat/rows.jsonl").write_text("\n".join(json.dumps(r) for r in rows))
    (root / "bmw/x1.html").write_text(X1_TEXT + "edited")
    _, errors = price_lists.check_collection(root)
    assert sorted({e.split(":")[0] for e in errors}) == ["bmw/x1", "fiat/rows.jsonl"]
    assert len(errors) == 5  # the file's hash and size, and one error per bad row
    text = "\n".join(errors)
    assert "does not match its sha256" in text
    assert "excerpt not in the text" in text
    assert "printed_amount_eur differs from printed_raw" in text
    assert "Fiat Punto is not a wanted model" in text


@pytest.mark.parametrize(
    ("raw", "amount"),
    [
        ("25.013,70", "25013.70"),
        ("25.013", "25013"),
        ("25013", "25013"),
        ("25 013,7", "25013.7"),
        # A data file writes a machine number. A point before three digits groups.
        ("19713.11", "19713.11"),
        ("19713.1", "19713.1"),
        ("40,900", "40900"),
        ("35,803.28", "35803.28"),
        ("1,035,803.2", "1035803.2"),
    ],
)
def test_a_printed_amount_reads_as_italian_machine_or_english_notation(raw, amount):
    assert price_lists.PRINTED.fullmatch(raw)
    assert price_lists.printed_amount(raw) == Decimal(amount)


@pytest.mark.parametrize(
    "raw", ["29,500,00", "25.013,705", "25.0135", "29,50.00", "2,9500", "29.500.00"]
)
def test_an_amount_in_another_notation_is_refused(raw):
    assert not price_lists.PRINTED.fullmatch(raw)


def test_a_document_whose_rows_mix_two_notations_is_refused(tmp_path):
    root = collection(tmp_path)
    line = "1.0 Hybrid Export 52 14,500.00"
    with (root / "fiat/panda.txt").open("a") as text:
        text.write(line + "\n")
    english = row("Fiat", "Panda", "panda", line, "14,500.00", "14500.00")
    rows = panda_rows()
    (root / "fiat/rows.jsonl").write_text(
        "\n".join(json.dumps(r) for r in [*rows, english])
    )
    _, errors = price_lists.check_collection(root)
    assert errors == [
        "fiat/panda: its rows print amounts in both the Italian and the English "
        "notation"
    ]
    # A document printed in English notation throughout is accepted.
    (root / "fiat/rows.jsonl").write_text(json.dumps(english))
    assert price_lists.check_collection(root)[1] == []


def test_a_variant_gets_the_cheapest_row_of_its_registered_engine(run, tmp_path):  # noqa: F811
    bundle, report = joined(tmp_path, run)
    verify_artifacts(CatalogV2.model_validate(bundle), run.artifact_root)
    found = prices(bundle)
    hybrid = found["petrol-h"]
    # Turnkey 16,300.00 less the 800.00 the list states beats 13,934.43 plus VAT.
    assert hybrid["value_min"] == hybrid["value_max"] == "15500.00"
    assert hybrid["list_price"]["printed_basis"] == "turnkey"
    assert hybrid["list_price"]["price_list_valid_from"] == "2026-11-03"
    assert not hybrid["list_price"].get("substitute_note")
    assert hybrid["evidence_excerpt"] in PANDA_TEXT
    # A list row is preferred to a cheaper "from" price of the same engine.
    plug_in = found["petrol-electric-p"]
    assert plug_in["value_min"] == "55900"
    # The page prints no date: the retrieval day stands in, and the decision says so.
    assert plug_in["list_price"]["price_list_valid_from"] == "2026-11-25"
    reasons = {d["variant_key"].split(".")[1]: d["reason"] for d in bundle["decisions"]}
    assert "retrieval day" in reasons["petrol-electric-p"]
    assert "retrieval day" not in reasons["petrol-h"]
    sources = {s["source_key"]: s for s in bundle["sources"]}
    assert {"fiat-it-documents", "bmw-it-documents"} <= sources.keys()
    assert (
        sources["fiat-it-documents"]["ranking_permission"] == "manual_validation_only"
    )
    by_key = {e["variant_key"].split(".")[1]: e for e in report["variants"]}
    assert by_key["petrol-h"]["match"] == "registered_power"
    # No row states an electric X1: no price, and the report says why.
    assert "electric-e" not in found
    assert by_key["electric-e"]["reason"] == "no_row_for_this_engine"
    assert report["summary"]["priced"] == 3


def test_a_version_no_longer_listed_takes_the_nearest_current_one(run, tmp_path):  # noqa: F811
    bundle, report = joined(tmp_path, run)
    lpg = prices(bundle)["lpg-b"]
    # The register has a 51 kW LPG Panda; the list has only the 55 kW one.
    assert lpg["value_min"] == "16000.00"
    note = lpg["list_price"]["substitute_note"]
    assert "51 kW" in note and "55 kW" in note
    entry = next(e for e in report["variants"] if ".lpg-b." in e["variant_key"])
    assert entry["match"] == "substitute"
    assert report["summary"]["substitutes"] == 1
    # A row that states another fuel never stands in.
    petrol_only = [r for r in panda_rows() if r["fuel"] == "petrol"]
    bundle, report = joined(tmp_path / "second", run, fiat=petrol_only)
    assert "lpg-b" not in prices(bundle)


def target(powertrain: str, kw: str) -> price_lists.Target:
    power = (Decimal(kw), Decimal(kw))
    return price_lists.Target(
        "key", "Fiat", "Panda", "petrol", powertrain, None, None, power
    )


@pytest.mark.parametrize(
    ("powertrain", "registered", "printed", "gap"),
    [
        # A retune of the same engine stands in.
        ("ICE", "81", "85", Decimal(4)),
        ("MHEV", "96", "85", Decimal(11)),
        # A row this far is another engine.
        ("ICE", "55", "73.5", None),
        ("ICE", "206", "382", None),
        ("MHEV", "74", "107", None),
        # A list prints a hybrid's system power, far above the engine's.
        ("HEV", "68", "96", Decimal(28)),
        ("PHEV", "136", "227", Decimal(91)),
    ],
)
def test_only_a_near_tune_stands_in_for_an_engine_without_a_traction_motor(
    powertrain, registered, printed, gap
):
    listed = price_lists.PriceRow.model_validate(
        row(
            "Fiat",
            "Panda",
            "panda",
            "1.0 Pop 16.300,00",
            "16.300,00",
            "16300.00",
            fuel="petrol",
            powertrain=powertrain,
            power_kw=printed,
        )
    )
    assert price_lists.power_gap(listed, target(powertrain, registered)) == gap


def test_an_electric_car_is_matched_by_the_motor_power_a_register_states(tmp_path):
    electric = {"fuel": "electricity", "powertrain": "BEV"}
    rows = [
        *x1_rows(),
        row(
            "BMW",
            "X1",
            "x1",
            "iX1 xDrive30 230 kW 57.900 € IVA inclusa",
            "57.900",
            "57900",
            power_kw="230",
            **electric,
        ),
    ]
    # The Swiss register gives the electric X1 150 kW: the 230 kW one is another car.
    cars = fetched(tmp_path / "cars")
    bundle, report = joined(tmp_path, cars, bmw=rows)
    assert "electric-e" not in prices(bundle)
    listed = row(
        "BMW",
        "X1",
        "x1",
        "iX1 eDrive20 150 kW 48.900 € IVA inclusa",
        "48.900",
        "48900",
        power_kw="150",
        **electric,
    )
    bundle, report = joined(tmp_path / "second", cars, bmw=[*rows, listed])
    found = prices(bundle)["electric-e"]
    assert found["value_min"] == "48900"
    assert not found["list_price"].get("substitute_note")


def test_a_model_without_rows_has_no_price(run, tmp_path):  # noqa: F811
    bundle, report = joined(tmp_path, run, bmw=[])
    assert {v["vehicle_key"] for v in bundle["variants"]} == {"it-fiat-panda"}
    reasons = {e["model"]: e.get("reason") for e in report["variants"]}
    assert reasons["X1"] == "no_document"
    empty, report = joined(tmp_path / "second", run, fiat=[], bmw=[])
    assert empty is None and report["summary"]["priced"] == 0


def test_rows_from_a_path_the_robots_file_disallows_are_kept_and_not_used(
    run,  # noqa: F811
    tmp_path,
):
    cars, _ = open_data.build_cars(run, NAMES)
    root = collection(tmp_path)
    listed = json.loads((root / "fiat/manifest.json").read_text())
    listed[0]["robots_allowed"] = False
    (root / "fiat/manifest.json").write_text(json.dumps(listed))
    brands, errors = price_lists.check_collection(root)
    assert errors == [] and len(brands["fiat"]["rows"]) == 3
    bundle, report = price_lists.price_bundle(cars, brands, "prices")
    assert {v["vehicle_key"] for v in bundle["variants"]} == {"it-bmw-x1"}
    assert "fiat-it-documents" not in {s["source_key"] for s in bundle["sources"]}
    reasons = {e["model"]: e.get("reason") for e in report["variants"]}
    assert reasons["Panda"] == "robots_disallowed"


def test_a_row_must_not_contradict_what_the_variant_states():
    target = price_lists.Target(
        "k", "Fiat", "Panda", "petrol", "MHEV", "manual", "FWD", (Decimal(52),) * 2
    )

    def fits(**fields) -> bool:
        base = row("Fiat", "Panda", "panda", "x 1,00", "1,00", "1.00", power_kw="52")
        return price_lists.same_engine(
            price_lists.PriceRow.model_validate(base | fields), target
        )

    assert fits()
    assert fits(power_kw="52.4") and not fits(power_kw="53")
    assert fits(power_kw=None, power_cv="71") and fits(power_kw=None, power_cv="70")
    assert not fits(power_kw=None, power_cv="75") and not fits(power_kw=None)
    assert not fits(transmission="automatic") and fits(transmission="manual")
    assert not fits(fuel="diesel") and not fits(drivetrain="AWD")
    assert not fits(powertrain="HEV")


def load_script(name: str):
    path = Path(__file__).resolve().parents[1] / "scripts" / name
    spec = importlib.util.spec_from_file_location(path.stem, path)
    script = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(script)
    return script


def test_the_cli_writes_the_bundle_only_for_a_collection_that_passes(
    run,  # noqa: F811
    tmp_path,
    capsys,
):
    cars, _ = open_data.build_cars(run, NAMES)
    cars_path = run.root / "cars.catalog-v2.json"
    cars_path.write_text(json.dumps(cars))
    root = collection(tmp_path)
    script = load_script("build_price_bundle.py")
    arguments = ["--dir", str(root), "--cars", str(cars_path)]
    assert script.main(arguments) == 0
    assert "3 of 4 variants have a list price" in capsys.readouterr().out
    CatalogV2.model_validate_json((root / "prices.catalog-v2.json").read_text())
    report = json.loads((root / "prices.report.json").read_text())
    assert report["summary"]["by_reason"] == {
        "no_document": 0,
        "robots_disallowed": 0,
        "no_row_for_this_engine": 1,
    }
    check = load_script("check_price_lists.py")
    assert check.main(["--dir", str(root), "--brand", "fiat"]) == 0
    (root / "fiat/panda.txt").write_text("another text")
    assert check.main(["--dir", str(root)]) == 1
    (root / "prices.catalog-v2.json").unlink()
    assert script.main(arguments) == 1
    assert "nothing was written" in capsys.readouterr().err
    assert not (root / "prices.catalog-v2.json").exists()
