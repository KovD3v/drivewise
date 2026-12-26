"""The bulk registers of Finland, Lithuania and Switzerland: extracts and what the
build reads from them. Every test runs offline against small CSV files."""

import io
import json
import zipfile
from datetime import UTC, datetime

import pytest
from test_open_data import NAMES, TWO_WHEELERS, FakeRegistries, facts, load_script

from app.ingestion import open_data
from app.ingestion.catalog_v2 import CatalogV2
from app.ingestion.catalog_v2_writer import verify_artifacts

NOW = datetime(2026, 11, 25, tzinfo=UTC)
PANDA_HYBRID = ("e3*2007/46*64", "PYD1B", "AA4")
PANDA_LPG = ("e3*2007/46*64", "PYL1B", "BB1")
X1_PLUG_IN = ("e1*2018/858*153", "21EF", "EAW50000")
X1_ELECTRIC = ("e1*2018/858*160", "61EF", "BEV1")

TRAFICOM = """\
tyyppihyvaksyntanro;variantti;versio;merkkiSelvakielinen;vaihteisto;ajonKokPituus;ajonLeveys;ajonKorkeus;istumapaikkojenLkm
e3*2007/46*0064*72;PYD1B;AA4;Fiat;1;3650;1640;1550;4
e3*2007/46*0064*71;PYD1B;AA4;Fiat;1;3650;1640;1550;4
e3*2007/46*0064*70;PYL1B;BB1;Fiat;1;3686;1672;1635;5
e3*2007/46*0064*70;PYL1B;BB1;Fiat;1;3686;1672;1635;5
e3*2007/46*0064*70;PYL1B;BB1;Fiat;1;3686;1672;0;
e3*2007/46*0064*70;PYL1B;BB1;Tesla;2;5000;2000;1400;5
e3*2007/46*0064*70;PYL9Z;BB1;Fiat;2;4000;1700;1500;5
e1*2018/858*00153*04;21EF;EAW50000;BMW;4;4500;1845;1642;5
e1*2018/858*00160*01;61EF;BEV1;BMW;8;4500;1845;1616;5
"""
REGITRA = """\
"MARKE","ES_TIPO_PATVIRTINIMO_NR","VARIANTAS","VERSIJA","PAVARU_DEZES_TIPAS"
"FIAT","e3*2007/46*0064*72","PYD1B","AA4","MCHNCT"
"FIAT","e3*2007/46*0064*72","PYD1B","AA4","NTST"
"BMW","e1*2018/858*00153*06","21EF","EAW50000","ATMTCT"
"BMW","e1*2018/858*00160*03","61EF","BEV1","NTST"
"""
EDATENBLATT = """\
0.1. Make;0.2. TypeApprovalNumber;0.2. Variant;0.2. Version;28. GearboxTypeCode;N2 Antri;5. Length;6. Width;7. Height;42. NrOfSeatingPositions;27.3. MaximumNetPowerElectricEngine
FIAT;e3*2007/46*0064*72;PYD1B;AA4;M;V;3653;1643;1551;4;
BMW;e1*2018/858*00153*06;21EF;EAW50000;A;V;4500;1845;1642;5;80
BMW;e1*2018/858*00160*03;61EF;BEV1;F;V;4500;1845;1616;5;150
"""
TAS = """\
makeName;typeApprovalNumber;variant;version;driveType;gearboxEmissions1.chGearboxType;gearboxEmissions2.chGearboxType;gearboxEmissions3.chGearboxType;gearboxEmissions4.chGearboxType
"FIAT";"e3*2007/46-2018/858*0064";"PYD1B";"AA3, -/AA4, PYD9/AA4, AA?";"v";"m6";"";"";""
"BMW";"e1*2018/858-2021/1445*00153";"21EF";"EAW50000";"A";"a7";"";"";""
"BMW";"e1*2018/858*00160";"61EF";"BEV1";"V";"m1a";"";"";""
"""
FILES = {
    "traficom": TRAFICOM,
    "regitra": REGITRA,
    "astra-edatenblatt": EDATENBLATT,
    "astra-tas": TAS,
}


def bulk(files: dict = FILES):
    def get(request: open_data.Request) -> bytes:
        return open_data.registry_extract(
            request,
            io.StringIO(files[request.registry]),
            {"url": request.url, "sha256": "0" * 64, "bytes": 1},
        )

    return get


def fetched(tmp_path, files: dict = FILES) -> open_data.Run:
    run = open_data.Run(tmp_path / "run")
    open_data.fetch(
        run,
        NAMES,
        TWO_WHEELERS,
        FakeRegistries(),
        now=lambda: NOW,
        bulk_get=bulk(files),
    )
    return run


def variants(bundle: dict) -> dict:
    return {v["variant_key"].split(".")[1]: v for v in bundle["variants"]}


def reported(report: dict) -> dict:
    return {
        (f["model"], v["fuel_mode"]): v
        for f in report["families"]
        for v in f["variants"]
    }


@pytest.mark.parametrize(
    ("written", "key"),
    [
        ("E3*2007/46*0064*72", "e3*2007/46*64"),
        ("e3*2007/46*0064", "e3*2007/46*64"),
        ("e3*2007/46-2018/858*0064", "e3*2007/46*64"),
        (" e1*2018/858*00153*06 ", "e1*2018/858*153"),
        ("e13*168/2013*00000", "e13*168/2013*0"),
        ("KS07/46*0064", None),
        ("", None),
        (None, None),
    ],
)
def test_an_approval_compares_without_revision_amendment_and_leading_zeros(
    written, key
):
    assert open_data.approval_key(written) == key


def test_a_swiss_version_cell_names_only_exact_versions_of_its_own_variant():
    assert open_data._listed_versions("03B, -/03D, C1A00/25, 4EAAN?115B; aa 1") == [
        "03B",
        "03D",
        "AA",
    ]
    assert open_data._listed_versions("") == []


def test_an_extract_counts_the_values_of_each_wanted_version_and_make():
    wanted = (PANDA_LPG, X1_PLUG_IN)
    extract = open_data.extract_versions(
        open_data.TRAFICOM, io.StringIO(TRAFICOM), wanted
    )
    assert extract["rows_read"] == 9
    found = {(v["version"], v["make"]): v for v in extract["versions"]}
    assert set(found) == {("BB1", "Fiat"), ("BB1", "Tesla"), ("EAW50000", "BMW")}
    lpg = found[("BB1", "Fiat")]
    assert lpg["rows"] == 3  # the other variant with the same version is left out
    assert lpg["values"]["vaihteisto"] == {"1": 3}
    assert lpg["values"]["ajonKorkeus"] == {"0": 1, "1635": 2}
    assert lpg["values"]["istumapaikkojenLkm"] == {"": 1, "5": 2}


def test_an_extract_refuses_a_file_whose_layout_changed():
    renamed = TRAFICOM.replace("vaihteisto", "vaihteisto2")
    with pytest.raises(open_data.OpenDataError, match="vaihteisto"):
        open_data.extract_versions(
            open_data.TRAFICOM, io.StringIO(renamed), (PANDA_LPG,)
        )


@pytest.mark.parametrize(
    ("counts", "expected"),
    [
        ({"1": 40, "2": 60}, (None, "registry_codes_disagree")),
        ({"1": 99, "2": 1}, ("manual", None)),  # one row in a hundred is a typo
        ({"2": 5, "3": 5, "5": 5}, ("automatic", None)),
        ({"1": 50, "4": 50}, (None, "registry_code_unexplained")),
        ({"": 7, "X": 3}, (None, "registry_field_empty")),
        ({}, (None, "registry_field_empty")),
    ],
)
def test_a_code_settles_only_when_every_kept_row_means_the_same(counts, expected):
    _, fields, read, _ = open_data.TRANSMISSIONS[0]
    assert fields == ("vaihteisto",)
    assert open_data.settle_code(counts, read, frozenset({"X"})) == expected


@pytest.mark.parametrize(
    ("code", "expected"),
    [("m6", "manual"), ("a8", "automatic"), ("M7A", "automatic"), ("s", "automatic")]
    + [("sm", None), ("", None), ("x1", None)],
)
def test_a_swiss_gearbox_code_is_manual_only_when_the_driver_shifts(code, expected):
    assert open_data._tas_gearbox(code) == expected


def test_the_registers_state_transmission_and_drivetrain(tmp_path):
    run = fetched(tmp_path)
    bundle, report = open_data.build_cars(run, NAMES)
    assert open_data.fetch(run, NAMES, TWO_WHEELERS, None, bulk_get=bulk()) == 0
    checked = CatalogV2.model_validate(bundle)
    verify_artifacts(checked, run.artifact_root)
    built = variants(bundle)
    # Four registers agree on the hybrid Panda; an amended Swiss approval still matches.
    assert built["petrol-h"]["transmission"] == "manual"
    assert built["petrol-h"]["drivetrain"] == "FWD"
    # Finland alone knows the LPG Panda. Its Tesla row under that approval is ignored.
    assert built["lpg-b"]["transmission"] == "manual"
    assert built["lpg-b"]["drivetrain"] is None
    # Finland's "manual or automatic" decides nothing; the others say automatic.
    assert built["petrol-electric-p"]["transmission"] == "automatic"
    assert built["petrol-electric-p"]["drivetrain"] is None
    by_version = reported(report)
    plug_in = by_version[("X1", "P")]
    # The two Swiss files name different driven axles.
    assert {"metric": "drivetrain", "reason": "registries_disagree"} in plug_in["gaps"]
    assert plug_in["registry_rows"] == {
        "traficom": 1,
        "regitra": 1,
        "astra-edatenblatt": 1,
        "astra-tas": 1,
    }
    electric = by_version[("X1", "E")]
    # The Swiss F is not explained, so the automated manual of the approval file decides.
    assert built["electric-e"]["transmission"] == "automatic"
    assert electric["drivetrain"] == "FWD"
    lpg = by_version[("Panda", "B")]
    assert {"metric": "drivetrain", "reason": "no_registry_version"} in lpg["gaps"]
    sources = {s["source_key"]: s for s in bundle["sources"]}
    assert {
        "traficom-open-data",
        "regitra-open-data",
        "astra-edatenblatt",
        "astra-tas",
    } <= sources.keys()
    assert {s["ranking_permission"] for s in sources.values()} == {
        "manual_validation_only"
    }
    # The identity cites the extracts that state it.
    by_id = {s["id"]: s["source_key"] for s in bundle["snapshots"]}
    cited = {by_id[i] for i in built["lpg-b"]["evidence_snapshot_ids"]}
    assert "traficom-open-data" in cited and "regitra-open-data" not in cited
    covered = open_data.coverage(bundle)
    assert (covered["transmission"], covered["drivetrain"]) == (4, 2)


def test_a_register_fills_dimensions_only_where_rdw_has_none(tmp_path):
    run = fetched(tmp_path)
    bundle, report = open_data.build_cars(run, NAMES)
    # RDW has the hybrid Panda: its centimetres stay, Finland's millimetres are unused.
    hybrid = facts(bundle, "it-fiat-panda.petrol-h.")
    assert hybrid["length_mm"]["raw_unit"] == "cm"
    # RDW has no LPG Panda under this make: Finland fills it, without the zero height.
    lpg = facts(bundle, "it-fiat-panda.lpg-b.")
    assert {m: lpg[m]["value_min"] for m in ("length_mm", "body_width_mm")} == {
        "length_mm": "3686",
        "body_width_mm": "1672",
    }
    assert lpg["height_mm"]["value_min"] == lpg["height_mm"]["value_max"] == "1635"
    assert lpg["length_mm"]["raw_unit"] == "mm"
    assert lpg["seats"]["value_min"] == "5"
    assert '"registry": "traficom"' in lpg["length_mm"]["evidence_excerpt"]
    by_id = {s["id"]: s["source_key"] for s in bundle["snapshots"]}
    assert by_id[lpg["length_mm"]["snapshot_id"]] == "traficom-open-data"
    gaps = reported(report)[("Panda", "B")]["gaps"]
    assert not [g for g in gaps if g["metric"] in {"length_mm", "seats"}]
    # RDW has the plug-in X1 without a height: Finland's version fills that one value.
    plug_in = facts(bundle, "it-bmw-x1.petrol-electric-p.")
    assert plug_in["length_mm"]["raw_unit"] == "cm"
    assert plug_in["height_mm"]["value_min"] == "1642"
    # Switzerland fills the electric X1, which Finland lists and RDW does not.
    electric = facts(bundle, "it-bmw-x1.electric-e.")
    assert electric["height_mm"]["value_min"] == "1616"


def test_a_register_s_own_spelling_of_a_make_is_read_and_any_other_is_not(tmp_path):
    names = {
        "families": [
            {
                "make": "Volkswagen",
                "model": "Panda",
                "eea": [{"mk": "FIAT", "names": ["PANDA"]}],
            }
        ]
    }
    run = open_data.Run(tmp_path / "run")
    files = FILES | {
        "traficom": TRAFICOM.replace(";Fiat;", ";Volkswagen, VW;"),
        "regitra": REGITRA.replace('"FIAT"', '"VOLKSWAGEN. VW"'),
    }
    open_data.fetch(
        run,
        names,
        TWO_WHEELERS,
        FakeRegistries(),
        now=lambda: NOW,
        bulk_get=bulk(files),
    )
    _, report = open_data.build_cars(run, names)
    hybrid = reported(report)[("Panda", "H")]
    # Finland and Lithuania are read; the Swiss rows say Fiat, another make.
    assert hybrid["registry_rows"] == {"traficom": 2, "regitra": 2}
    assert hybrid["transmission"] == "manual" and hybrid["drivetrain"] is None


def test_an_electric_car_takes_its_motor_power_from_the_swiss_register(tmp_path):
    bundle, report = open_data.build_cars(fetched(tmp_path), NAMES)
    electric = facts(bundle, "it-bmw-x1.electric-e.")
    power = electric["system_power_kw"]
    assert (power["value_min"], power["value_max"], power["raw_unit"]) == (
        "150",
        "150",
        "kW",
    )
    assert "27.3. MaximumNetPowerElectricEngine" in power["evidence_excerpt"]
    by_id = {s["id"]: s["source_key"] for s in bundle["snapshots"]}
    assert by_id[power["snapshot_id"]] == "astra-edatenblatt"
    gaps = reported(report)[("X1", "E")]["gaps"]
    assert "system_power_kw" not in {g["metric"] for g in gaps}
    # The file states a motor power for the plug-in too. That is not its system power.
    assert "system_power_kw" not in facts(bundle, "it-bmw-x1.petrol-electric-p.")
    # Without a value the gap stays.
    files = FILES | {"astra-edatenblatt": EDATENBLATT.replace("5;150", "5;")}
    _, report = open_data.build_cars(fetched(tmp_path / "second", files), NAMES)
    assert {
        "metric": "system_power_kw",
        "reason": "bev_power_definition_unknown",
    } in reported(report)[("X1", "E")]["gaps"]


def test_a_build_can_leave_one_register_out(tmp_path):
    run = fetched(tmp_path)
    bundle, _ = open_data.build_cars(
        run, NAMES, without=frozenset({"astra-edatenblatt"})
    )
    assert "astra-edatenblatt" not in {s["source_key"] for s in bundle["snapshots"]}
    # Only Switzerland's data sheet states the electric X1's motor power.
    assert "system_power_kw" not in facts(bundle, "it-bmw-x1.electric-e.")
    # The other registers still state what they state.
    assert variants(bundle)["petrol-h"]["transmission"] == "manual"
    assert facts(bundle, "it-fiat-panda.lpg-b.")["length_mm"]["value_min"] == "3686"


def test_a_run_without_the_registers_builds_and_says_so(tmp_path):
    run = open_data.Run(tmp_path / "run")
    open_data.fetch(run, NAMES, TWO_WHEELERS, FakeRegistries(), now=lambda: NOW)
    bundle, report = open_data.build_cars(run, NAMES)
    assert {v["transmission"] for v in bundle["variants"]} == {None}
    gaps = reported(report)[("Panda", "H")]["gaps"]
    assert {"metric": "transmission", "reason": "registries_not_fetched"} in gaps
    _, two_wheelers = open_data.build_two_wheelers(run, TWO_WHEELERS)
    register = open_data.gap_register(run, report, two_wheelers)
    assert {g["reason"] for g in register["gaps"]} <= open_data.GAP_REASONS.keys()


def test_two_registers_that_disagree_state_nothing(tmp_path):
    files = FILES | {"regitra": REGITRA.replace('"MCHNCT"', '"ATMTCT"')}
    bundle, report = open_data.build_cars(fetched(tmp_path, files), NAMES)
    assert variants(bundle)["petrol-h"]["transmission"] is None
    gaps = reported(report)[("Panda", "H")]["gaps"]
    assert {"metric": "transmission", "reason": "registries_disagree"} in gaps


def zipped(members: dict) -> bytes:
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w") as archive:
        for name, text in members.items():
            archive.writestr(name, text)
    return data.getvalue()


def test_a_bulk_file_is_downloaded_once_and_read_from_its_one_csv(
    tmp_path, monkeypatch
):
    script = load_script()
    calls = []

    def download(url, target):
        calls.append(url)
        data = zipped({"cars.csv": TRAFICOM.encode("latin-1")})
        target.parent.mkdir(exist_ok=True)
        target.write_bytes(data)
        return {
            "url": url,
            "sha256": script.hashlib.sha256(data).hexdigest(),
            "bytes": len(data),
        }

    monkeypatch.setattr(script, "download_bulk", download)
    get = script.bulk_get(tmp_path / "bulk")
    request = open_data.registry_request(open_data.TRAFICOM, (PANDA_LPG,))
    extract = json.loads(get(request))
    assert extract["file"]["member"] == {"name": "cars.csv", "bytes": len(TRAFICOM)}
    assert extract["file"]["url"] == open_data.TRAFICOM.url
    assert [v["make"] for v in extract["versions"]] == ["Fiat", "Tesla"]
    assert json.loads(get(request)) == extract
    assert calls == [open_data.TRAFICOM.url]  # the second read used the cached file
    (tmp_path / "bulk/traficom.download").write_bytes(b"damaged")
    get(request)
    assert len(calls) == 2  # a file that lost its hash is downloaded again


def test_an_archive_with_anything_but_one_csv_is_refused(tmp_path):
    script = load_script()
    for members in ({"a.csv": "x", "b.csv": "y"}, {"run.exe": "x"}):
        path = tmp_path / "file.download"
        path.write_bytes(zipped(members))
        with (
            pytest.raises(script.UnsafeResponse, match="one CSV"),
            script.bulk_lines(path, open_data.TRAFICOM),
        ):
            pass


def test_a_bulk_download_is_capped_and_never_left_half_written(tmp_path, monkeypatch):
    script = load_script()
    monkeypatch.setattr(script.time, "sleep", lambda seconds: None)
    url = open_data.REGITRA.url

    class Response(io.BytesIO):
        headers = {"Last-Modified": "Wed, 21 Oct 2026 07:28:00 GMT"}

        def geturl(self):
            return url

    class Opener:
        def __init__(self, data):
            self.data = data

        def open(self, request, timeout):
            assert "python" not in request.get_header("User-agent").lower()
            return Response(self.data)

    target = tmp_path / "bulk/regitra.download"
    monkeypatch.setattr(script, "_opener", lambda: Opener(b"abc"))
    info = script.download_bulk(url, target)
    assert target.read_bytes() == b"abc"
    assert (info["bytes"], info["last_modified"]) == (
        3,
        Response.headers["Last-Modified"],
    )
    assert info["sha256"] == script.hashlib.sha256(b"abc").hexdigest()
    monkeypatch.setattr(script, "MAX_BULK_BYTES", 2)
    with pytest.raises(script.UnsafeResponse, match="exceeds"):
        script.download_bulk(url, tmp_path / "bulk/too-large.download")
    assert [p.name for p in (tmp_path / "bulk").iterdir()] == ["regitra.download"]
    with pytest.raises(script.UnsafeResponse):
        script.download_bulk("https://attacker.example/file.zip", target)


def test_the_registers_cannot_change_an_identity_that_is_already_published(tmp_path):
    earlier = open_data.Run(tmp_path / "earlier")
    open_data.fetch(earlier, NAMES, TWO_WHEELERS, FakeRegistries(), now=lambda: NOW)
    published, _ = open_data.build_cars(earlier, NAMES)
    fresh, _ = open_data.build_cars(fetched(tmp_path), NAMES)
    merged, update = open_data.continue_bundle(published, fresh)
    # Published without a transmission, the variants stay so: the import never
    # edits an identity, and the report names every variant that would change.
    assert merged["variants"] == published["variants"]
    assert {v["transmission"] for v in merged["variants"]} == {None}
    assert sorted(update["identity_differs"]) == sorted(
        v["variant_key"] for v in fresh["variants"] if v["transmission"]
    )
    CatalogV2.model_validate(merged)
