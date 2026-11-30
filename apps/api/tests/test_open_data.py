"""The open-data builder runs here against a fake registry; no test touches the network."""

import copy
import importlib.util
import io
import json
import shutil
import urllib.request
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pytest

from app.ingestion import open_data
from app.catalog.contract import CatalogValidationError
from app.ingestion.catalog_v2 import CatalogV2
from app.ingestion.catalog_v2_writer import (
    publish_catalog_v2,
    stage_catalog_v2,
)
from app.ingestion.files import verify_artifacts
from conftest import publish

NAMES = {
    "families": [
        {"make": "Fiat", "model": "Panda", "eea": [{"mk": "FIAT", "names": ["PANDA"]}]},
        {"make": "BMW", "model": "X1", "eea": [{"mk": "BMW", "prefixes": ["X1 "]}]},
        {"make": "BMW", "model": "X1 M", "eea": [{"mk": "BMW", "names": ["X1 M35I"]}]},
    ]
}
TWO_WHEELERS = {
    "models": [
        {
            "slug": "piaggio-liberty-125",
            "make": "Piaggio",
            "model": "Liberty 125",
            "vehicle_type": "scooter",
            "rdw_merk": "PIAGGIO",
            "rdw_handelsbenaming": "LIBERTY 125 ABS",
            "displacement_cc": 124,
            "motospecdb": {
                "slug": "piaggio-liberty-125-test",
                "model": "Liberty 125 (Test Gen)",
                "years_covered": "2021\u2013Present",
                "chassis_codes": ["TST1"],
            },
        },
        {
            "slug": "ghost-125",
            "make": "Ghost",
            "model": "125",
            "vehicle_type": "motorcycle",
            "rdw_merk": "GHOST",
            "rdw_handelsbenaming": "NOT REGISTERED",
            "displacement_cc": 125,
        },
    ]
}


def values(counts: dict, other: int = 0) -> dict:
    return {
        "doc_count_error_upper_bound": 0,
        "sum_other_doc_count": other,
        "buckets": [{"key": k, "doc_count": n} for k, n in counts.items()],
    }


def version(key: list, registrations: int, **fields) -> dict:
    empty = {name: values({}) for name in open_data.EEA_STATS}
    return {"key": key, "doc_count": registrations, **empty, **fields}


PANDA_HYBRID = version(
    ["petrol", "H", "E3*2007/46*0064*72", "PYD1B", "AA4"],
    1000,
    mass=values({1045: 1000}),
    # Eight registrations at twice the power are an entry error, not a second engine.
    power=values({52: 992, 150: 8}),
    displacement=values({999: 1000}),
    co2=values({108: 800, 110: 195, 190: 5}),
    consumption=values({4.800000190734863: 800, 4.900000095367432: 200}),
)
PANDA_LPG = version(
    ["lpg", "B", "E3*2007/46*0064*70", "PYL1B", "BB1"],
    300,
    mass=values({1080: 300}),
    power=values({51: 300}),
    displacement=values({1242: 300}),
    co2=values({115: 300}),
)
PANDA_METHANE = version(["ng", "M", "E3*2007/46*0064*60", "PYM", "C"], 200)
PANDA_RARE_DIESEL = version(["diesel", "M", "E3*2007/46*0064*50", "PYD", "D"], 10)
X1_PLUG_IN = version(
    ["petrol/electric", "P", "E1*2018/858*00153*06", "21EF", "EAW50000"],
    400,
    mass=values({1935: 400}),
    power=values({100: 400}),
    displacement=values({1499: 400}),
    co2=values({16: 300, 22: 100}),
    consumption=values({0.699999988079071: 400}),
    electric_consumption=values({173: 400}),
)
X1_ELECTRIC = version(
    ["electric", "E", "E1*2018/858*00160*03", "61EF", "BEV1"],
    100,
    mass=values({2010: 100}),
    power=values({150: 100}),
    co2=values({0: 100}),
    electric_consumption=values({155: 100}),
    electric_range=values({474: 80, 462: 20}),
)
EEA_FAMILIES = {
    "PANDA": [PANDA_HYBRID, PANDA_LPG, PANDA_METHANE, PANDA_RARE_DIESEL],
    "X1 SDRIVE18I": [X1_PLUG_IN, X1_ELECTRIC],
}
RDW_CARS = {
    "e3*2007/46*0064*72": [
        {
            "merk": "FIAT",
            "lengte": "365",
            "breedte": "164",
            "hoogte_voertuig": "155",
            "aantal_zitplaatsen": "4",
            "n": "787",
        },
        # One registration with the height typed into the width column.
        {
            "merk": "FIAT",
            "lengte": "365",
            "breedte": "155",
            "hoogte_voertuig": "155",
            "aantal_zitplaatsen": "4",
            "n": "1",
        },
    ],
    # The registry lists another make under this approval: never trust it.
    "e3*2007/46*0064*70": [
        {
            "merk": "TESLA",
            "lengte": "500",
            "breedte": "200",
            "hoogte_voertuig": "140",
            "aantal_zitplaatsen": "5",
            "n": "9",
        }
    ],
    "e1*2018/858*00153*06": [
        {
            "merk": "BMW",
            "lengte": "450",
            "breedte": "185",
            "aantal_zitplaatsen": "5",
            "n": "40",
        }
    ],
}


def bike(slug: str, model: str, years: str, codes: list, **ergonomics) -> dict:
    return {
        "slug": slug,
        "brand": "Piaggio",
        "model": model,
        "years_covered": years,
        "chassis_codes": codes,
        "ergonomics": ergonomics,
        "manual_source_citation": {"en": f"{model} owner's manual (synthetic)"},
        "urls": {"en": f"https://example.com/bikes/{slug}/"},
    }


MOTOSPECDB = {
    "license": "CC BY 4.0 (synthetic fixture)",
    "bikes": [
        bike(
            "piaggio-liberty-125-test",
            "Liberty 125 (Test Gen)",
            "2021\u2013Present",
            ["TST1"],
            seat_height_mm=790,
            seat_arch_factor="narrow",
            wet_weight_kg=121.5,
            fuel_tank_l=6,
            est_consumption_km_l=40,
        )
    ],
}
# The registered bodywork code per type approval (RDW "inrichting").
RDW_BODIES = {
    "e3*2007/46*0064*72": [
        {"merk": "FIAT", "inrichting": "sedan", "n": "780"},
        # One typing error in eighty is not a second body.
        {"merk": "FIAT", "inrichting": "hatchback", "n": "8"},
    ],
    "e1*2018/858*00153*06": [{"merk": "BMW", "inrichting": "stationwagen", "n": "40"}],
}


class FakeRegistries:
    def __init__(self):
        self.calls = 0

    def __call__(self, url: str) -> bytes:
        self.calls += 1
        if url == open_data.MOTOSPECDB_URL:
            return json.dumps(MOTOSPECDB).encode()
        query = parse_qs(urlsplit(url).query)
        if "source" in query:
            return json.dumps(self.eea(json.loads(query["source"][0]))).encode()
        return json.dumps(self.rdw(url, query)).encode()

    def eea(self, source: dict) -> dict:
        if "aggs" not in source:  # a split name's count; OrbaRegistries applies filters
            return {"hits": {"total": {"value": 0, "relation": "eq"}}}
        if "Cn" in json.dumps(source["aggs"]):
            buckets = [
                {"key": ["FIAT", "PANDA"], "doc_count": 1510},
                {"key": ["BMW", "X1 SDRIVE18I"], "doc_count": 500},
                {"key": ["BMW", "X1 M35I"], "doc_count": 40},
                {"key": ["BMW", "ISETTA"], "doc_count": 7},
            ]
        else:
            names = json.dumps(source["query"])
            groups: dict[tuple, dict] = {}
            for name, versions in EEA_FAMILIES.items():
                for item in versions if f'"{name}"' in names else []:
                    group = groups.setdefault(
                        tuple(item["key"][:2]),
                        {"key": item["key"][:2], "doc_count": 0, "v": {"buckets": []}},
                    )
                    group["doc_count"] += item["doc_count"]
                    group["v"]["buckets"].append({**item, "key": item["key"][2:]})
            return {
                "aggregations": {"g": values({}) | {"buckets": list(groups.values())}}
            }
        return {"aggregations": {"v": {"buckets": buckets}}}

    def rdw(self, url: str, query: dict) -> list:
        where = query["$where"][0]
        if "inrichting" in query["$select"][0]:
            return next((r for tan, r in RDW_BODIES.items() if tan in where), [])
        if open_data.RDW_FUEL in url:
            # The registry publishes the electric motor per registered vehicle.
            assert "brandstof_omschrijving='Elektriciteit'" in where
            return [
                {"kenteken": plate, "netto_max_vermogen_elektrisch": "2.07"}
                for plate in ("H001AA", "H002AA")
                if plate in where
            ]
        if query["$select"][0] == "kenteken":
            assert "e3*2007/46*0064*72" in where
            return [{"kenteken": "H001AA"}, {"kenteken": "H002AA"}]
        if open_data.RDW_APPROVAL_ENERGY in url:
            assert "e13*168/2013*02373*01" in where
            return [
                {
                    "codevarianttgk": "3",
                    "codeuitvoeringtgk": "0",
                    "codeenergiebron": "B",
                    "volgnummerrevisieuitvoering": "0",
                    "maximumnettovermogenogr": "7.00",
                    "maximumnettovermogenbgr": "7.00",
                },
                {
                    "codevarianttgk": "3",
                    "codeuitvoeringtgk": "0",
                    "codeenergiebron": "B",
                    "volgnummerrevisieuitvoering": "1",
                    "maximumnettovermogenogr": "8.10",
                    "maximumnettovermogenbgr": "8.10",
                },
                {
                    "codevarianttgk": "4",
                    "codeuitvoeringtgk": "0",
                    "codeenergiebron": "B",
                    "volgnummerrevisieuitvoering": "0",
                    "maximumnettovermogenogr": "11.00",
                    "maximumnettovermogenbgr": "11.00",
                },
            ]
        if "handelsbenaming='LIBERTY 125 ABS'" in where:
            assert "cilinderinhoud=124" in where
            return [
                {
                    "typegoedkeuringsnummer": "e13*168/2013*02373*01",
                    "variant": "3",
                    "uitvoering": "00",
                    "n": "14",
                },
                {
                    "typegoedkeuringsnummer": "e1*168/2013*00245*03",
                    "variant": "1",
                    "uitvoering": "00",
                    "n": "12",
                },
            ]
        if "handelsbenaming=" in where:
            return []
        if "merk='PIAGGIO'" in where:
            return [
                {
                    "lengte": "195",
                    "breedte": "69",
                    "hoogte_voertuig": "111",
                    "aantal_zitplaatsen": "2",
                    "massa_rijklaar": "128",
                    "cilinderinhoud": "124",
                    "n": "14",
                }
            ]
        return next((rows for tan, rows in RDW_CARS.items() if tan in where), [])


@pytest.fixture
def run(tmp_path):
    run = open_data.Run(tmp_path / "run")
    registries = FakeRegistries()
    fetched = open_data.fetch(
        run,
        NAMES,
        TWO_WHEELERS,
        registries,
        now=lambda: datetime(2026, 11, 23, tzinfo=UTC),
    )
    assert fetched == registries.calls == len(run.manifest)
    return run


def facts(bundle: dict, variant_part: str) -> dict:
    return {
        o["metric"]: o
        for o in bundle["observations"]
        if variant_part in o["variant_key"]
    }


def test_fetch_is_resumable_and_build_never_touches_the_network(run):
    def offline(url):
        raise AssertionError("everything is already stored")

    assert open_data.fetch(run, NAMES, TWO_WHEELERS, offline) == 0
    first = open_data.build_cars(run, NAMES)
    assert first == open_data.build_cars(open_data.Run(run.root), NAMES)
    bundle = CatalogV2.model_validate(first[0])
    verify_artifacts(bundle, run.artifact_root)
    assert {s.ranking_permission for s in bundle.sources} == {"manual_validation_only"}


def test_names_map_by_exact_rule_first_and_unmapped_names_are_reported(run):
    families, unmapped = open_data.resolve_families(
        NAMES, run.read(open_data.names_request())
    )
    assert [(f["model"], f["registrations"]) for f in families] == [
        ("Panda", 1510),
        ("X1", 500),
        ("X1 M", 40),
    ]
    assert unmapped == [{"make": "BMW", "name": "ISETTA", "registrations": 7}]


def test_car_values_drop_entry_errors_and_keep_real_spread(run):
    bundle, report = open_data.build_cars(run, NAMES)
    hybrid = facts(bundle, "it-fiat-panda.petrol-h.")
    assert (
        hybrid["engine_power_kw"]["value_min"],
        hybrid["engine_power_kw"]["value_max"],
    ) == ("52", "52")
    assert (hybrid["co2_g_km"]["value_min"], hybrid["co2_g_km"]["value_max"]) == (
        "108",
        "110",
    )
    assert hybrid["co2_g_km"]["context"]["cycle"] == "combined"
    assert hybrid["liquid_consumption_l_100km"]["raw_value"] == "4.8..4.9"
    assert hybrid["mass_kg"]["context"]["method"] == "mass_in_running_order"
    # Centimetres become millimetres; the stray width of one registration is dropped.
    assert (
        hybrid["body_width_mm"]["value_min"]
        == hybrid["body_width_mm"]["value_max"]
        == "1640"
    )
    assert hybrid["body_width_mm"]["raw_value"] == "164"
    assert hybrid["body_width_mm"]["raw_unit"] == "cm"
    assert '"155": 1' in hybrid["body_width_mm"]["evidence_excerpt"]
    assert hybrid["seats"]["value_min"] == "4"
    variants = {v["variant_key"].split(".")[1]: v for v in bundle["variants"]}
    # EEA cannot tell a mild from a full hybrid; the registered motor power can.
    assert variants["petrol-h"]["powertrain_type"] == "MHEV"
    assert len(variants["petrol-h"]["evidence_snapshot_ids"]) == 4
    assert report["families"][0]["variants"][0]["electric_motor_kw"] == ["2.07"]
    assert variants["petrol-h"]["fuel"] == "petrol"
    assert variants["lpg-b"]["fuel"] == "petrol_lpg"
    assert {"namespace": "eu-type-approval", "value": "E3*2007/46*0064*72"} in variants[
        "petrol-h"
    ]["external_references"]
    panda = report["families"][0]
    assert {(s["fuel"], s["reason"]) for s in panda["skipped_powertrains"]} == {
        ("ng", "fuel_unsupported"),
        ("diesel", "below_share_threshold"),
    }
    lpg = next(v for v in panda["variants"] if v["fuel"] == "lpg")
    # The registry row under this approval is another make: no dimensions at all.
    assert lpg["rdw_match"] == "none"
    assert {"metric": "co2_g_km", "reason": "bifuel_value_ambiguous"} in lpg["gaps"]
    assert "length_mm" not in facts(bundle, "it-fiat-panda.lpg-b.")
    # The hybrid's registrations say sedan, but the LPG variant states no body.
    hybrid = next(v for v in panda["variants"] if v["fuel_mode"] == "H")
    assert hybrid["rdw_body_codes"] == {"hatchback": 8, "sedan": 780}
    assert hybrid["rdw_body_code"] == "sedan"
    assert panda["gaps"] == [{"metric": "body_style", "reason": "rdw_no_exact_version"}]
    assert bundle["vehicles"][0]["body_style"] is None


def test_plug_in_and_electric_cars_carry_their_own_context(run):
    bundle, report = open_data.build_cars(run, NAMES)
    plug_in = facts(bundle, "it-bmw-x1.petrol-electric-p.")
    context = plug_in["co2_g_km"]["context"]
    assert (context["procedure"], context["cycle"], context["battery_condition"]) == (
        "WLTP",
        "weighted_combined",
        "weighted",
    )
    assert "electric_consumption_kwh_100km" not in plug_in
    assert "height_mm" not in plug_in
    electric = facts(bundle, "it-bmw-x1.electric-e.")
    assert electric["co2_g_km"]["value_max"] == "0"
    assert (
        electric["electric_range_km"]["value_min"],
        electric["electric_range_km"]["value_max"],
    ) == ("462", "474")
    assert electric["electric_consumption_kwh_100km"]["value_min"] == "15.5"
    assert electric["electric_consumption_kwh_100km"]["raw_unit"] == "Wh/km"
    assert "engine_power_kw" not in electric and "system_power_kw" not in electric
    x1 = report["families"][1]
    gaps = {
        (v["fuel_mode"], g["metric"], g["reason"])
        for v in x1["variants"]
        for g in v["gaps"]
    }
    assert ("P", "height_mm", "rdw_field_empty") in gaps
    assert ("E", "system_power_kw", "bev_power_definition_unknown") in gaps
    assert ("E", "length_mm", "rdw_no_exact_version") in gaps
    # Two approvals under one name may be two generations: a person must look.
    assert x1["gaps"] == [
        {"metric": "body_style", "reason": "rdw_no_exact_version"},
        {"metric": "generation", "reason": "several_type_approvals"},
    ]


@pytest.mark.parametrize(
    "counts,unlisted,single,expected",
    [
        ({}, 0, True, "empty"),
        ({Decimal(74): 1026, Decimal(150): 8}, 0, True, (Decimal(74), Decimal(74))),
        ({Decimal(100): 60, Decimal(150): 40}, 0, True, "registry_values_disagree"),
        ({Decimal(100): 60, Decimal(150): 40}, 0, False, (Decimal(100), Decimal(150))),
        ({Decimal(100): 60, Decimal(104): 40}, 0, True, (Decimal(100), Decimal(104))),
        ({Decimal(100): 60}, 40, False, "too_many_values"),
        ({Decimal(v): 1 for v in range(100, 200)}, 0, False, "too_many_values"),
    ],
)
def test_settle(counts, unlisted, single, expected):
    assert open_data.settle(counts, unlisted=unlisted, single_valued=single) == expected


@pytest.mark.parametrize(
    ("motors", "expected"),
    [
        (["2.07", "2.07"], "MHEV"),
        (["15.60", None], "MHEV"),
        (["36.00", "51.00"], "HEV"),
        (["24.60"], None),  # between the limits: a person decides
        (["15.60", "32.00"], None),  # the sample disagrees
        ([None], None),
        ([], None),
    ],
)
def test_hybrid_kind_follows_the_registered_motor_power(motors, expected):
    rows = [{"netto_max_vermogen_elektrisch": m} if m else {} for m in motors]
    assert open_data.hybrid_kind(rows)[0] == expected


def test_two_wheelers_match_approval_codes_without_leading_zeros(run):
    bundle, report = open_data.build_two_wheelers(run, TWO_WHEELERS)
    CatalogV2.model_validate(bundle)
    assert [v["canonical_key"] for v in bundle["vehicles"]] == [
        "it-piaggio-liberty-125"
    ]
    assert bundle["vehicles"][0]["vehicle_type"] == "scooter"
    liberty = facts(bundle, "it-piaggio-liberty-125.")
    # Version "00" in the registrations is "0" in the approvals; the last revision wins.
    assert liberty["engine_power_kw"]["value_min"] == "8.1"
    assert liberty["length_mm"]["value_min"] == "1950"
    masses = {
        o["context"]["method"]: o["value_min"]
        for o in bundle["observations"]
        if o["metric"] == "mass_kg"
    }
    assert masses == {"mass_in_running_order": "128", "wet": "121.5"}
    assert bundle["variants"][0]["fuel"] == "petrol"
    assert report["models"][1]["gaps"] == [
        {"metric": "identity", "reason": "rdw_not_found"}
    ]


def test_gap_register_lists_every_missing_field(run):
    _, cars = open_data.build_cars(run, NAMES)
    _, two_wheelers = open_data.build_two_wheelers(run, TWO_WHEELERS)
    register = open_data.gap_register(run, cars, two_wheelers)
    assert register["scope"] == {
        "market": "IT",
        "eea_year": open_data.EEA_YEAR,
        "car_families": 3,
        "car_variants": 4,
        "two_wheelers": 2,
    }
    gaps = {
        (g["model"], g["variant"], g["field"], g["reason"]) for g in register["gaps"]
    }
    assert ("Fiat Panda", "ng (M)", "powertrain", "fuel_unsupported") in gaps
    assert ("BMW X1", None, "generation", "several_type_approvals") in gaps
    assert ("BMW X1 M", None, "identity", "no_supported_powertrain") in gaps
    assert ("Ghost 125", None, "identity", "rdw_not_found") in gaps
    assert register["unmapped_names"][0]["name"] == "ISETTA"
    assert {g["reason"] for g in register["gaps"]} <= open_data.GAP_REASONS.keys()
    assert {
        g["reason"] for g in register["dataset_gaps"]
    } <= open_data.GAP_REASONS.keys()
    markdown = open_data.gap_register_markdown(register)
    assert "| car | Fiat Panda | ng (M) | powertrain | fuel_unsupported |" in markdown
    assert "| BMW | ISETTA | 7 |" in markdown


def test_changed_or_non_json_evidence_is_rejected(run):
    request = open_data.names_request()
    (run.artifacts / request.artifact_path).write_text("{}")
    with pytest.raises(open_data.OpenDataError, match="changed on disk"):
        open_data.Run(run.root).read(request)
    with pytest.raises(json.JSONDecodeError):
        run.store(request, b"<html>Access Denied</html>", datetime.now(UTC))


def test_a_version_that_is_a_small_slice_of_its_powertrain_is_flagged():
    family = {"key": "audi-q3", "registrations": 1000}
    fragmented = version(
        ["E1*2007/46*1900*34", "SDXPAF1", "A"], 60, mass=values({1600: 60})
    )
    whole = version(
        ["E1*2007/46*1900*34", "SDXDBF1", "B"], 300, mass=values({1500: 300})
    )
    response = {
        "aggregations": {
            "g": values({})
            | {
                "buckets": [
                    # 700 registrations, yet the best-selling version has only 60.
                    {
                        "key": ["diesel", "M"],
                        "doc_count": 700,
                        "v": {"buckets": [fragmented]},
                    },
                    {
                        "key": ["petrol", "M"],
                        "doc_count": 300,
                        "v": {"buckets": [whole]},
                    },
                    {"key": ["petrol", "H"], "doc_count": 80, "v": {"buckets": []}},
                ]
            }
        }
    }
    kept, skipped = open_data.powertrain_groups(family, response)
    assert [(g["fuel"], g["registrations"]) for g in kept] == [
        ("diesel", 700),
        ("petrol", 300),
    ]
    assert kept[0]["versions"][0]["key"] == [
        "diesel",
        "M",
        "E1*2007/46*1900*34",
        "SDXPAF1",
        "A",
    ]
    assert skipped == [
        {
            "fuel": "petrol",
            "mode": "H",
            "registrations": 80,
            "reason": "no_type_approval_version",
        }
    ]
    truncated = {"aggregations": {"g": values({}, other=5) | {"buckets": []}}}
    with pytest.raises(open_data.OpenDataError, match="too many powertrains"):
        open_data.powertrain_groups(family, truncated)


class LaterRegistries(FakeRegistries):
    """A later download: every EEA answer differs in its timing, one Panda grew."""

    def __call__(self, url: str) -> bytes:
        data = json.loads(super().__call__(url))
        if isinstance(data, dict):
            data["took"] = self.calls
        for row in data if isinstance(data, list) else []:
            if row.get("merk") == "FIAT":
                row["lengte"] = "368"
        return json.dumps(data).encode()


@pytest.fixture
def later(run):
    later = open_data.Run(run.root.parent / "run-later")
    open_data.fetch(
        later,
        NAMES,
        TWO_WHEELERS,
        LaterRegistries(),
        now=lambda: datetime(2026, 12, 23, tzinfo=UTC),
    )
    return later


def test_a_later_run_continues_the_earlier_bundle(run, later):
    first, _ = open_data.build_cars(run, NAMES)
    fresh, _ = open_data.build_cars(later, NAMES)
    # Rebuilt alone, the later bundle rests every identity on new evidence.
    assert fresh["vehicles"] != first["vehicles"]

    merged, update = open_data.continue_bundle(first, fresh)

    assert merged["vehicles"] == first["vehicles"]
    assert merged["variants"] == first["variants"]
    assert merged["decisions"][:-1] == first["decisions"]
    revised = merged["decisions"][-1]
    (old,) = [
        d
        for d in first["decisions"]
        if d["metric"] == "length_mm" and "it-fiat-panda.petrol-h." in d["variant_key"]
    ]
    assert revised["supersedes_id"] == old["id"]
    assert update["revised"] == [
        {
            "variant_key": old["variant_key"],
            "metric": "length_mm",
            "from": "365",
            "to": "368",
        }
    ]
    assert update["unchanged"] == len(first["decisions"]) - 1
    assert update["new_variants"] == update["identity_differs"] == []
    # Evidence of both runs resolves from their common folder.
    verify_artifacts(CatalogV2.model_validate(merged), run.artifact_root)
    assert open_data.continue_bundle(merged, fresh)[0] == merged
    # A model that enters the list later is added next to the published ones.
    panda_only, _ = open_data.build_cars(run, {"families": NAMES["families"][:1]})
    grown, update = open_data.continue_bundle(panda_only, fresh)
    assert update["new_vehicles"] == ["it-bmw-x1"]
    assert [v["canonical_key"] for v in grown["vehicles"]] == [
        "it-fiat-panda",
        "it-bmw-x1",
    ]


def test_a_continued_bundle_publishes_over_the_earlier_one(conn, run, later):
    first, _ = open_data.build_cars(run, NAMES)
    fresh, _ = open_data.build_cars(later, NAMES)
    merged, _ = open_data.continue_bundle(first, fresh)
    root = run.artifact_root
    publish(conn, first, root)

    def length():
        return conn.execute(
            "SELECT f.value_min FROM catalog_current_facts f "
            "JOIN vehicle_specs s ON s.id = f.spec_id "
            "WHERE f.metric = 'length_mm' "
            "AND s.variant_key LIKE 'it-fiat-panda.petrol-h.%'"
        ).fetchone()["value_min"]

    assert length() == 3650
    # The rebuilt bundle alone is refused: it would rewrite published identities.
    batch = stage_catalog_v2(conn, CatalogV2.model_validate(fresh), artifact_root=root)
    with pytest.raises(CatalogValidationError, match="Published identity differs"):
        publish_catalog_v2(conn, batch, artifact_root=root, allow_synthetic=True)
    assert length() == 3650

    publish(conn, merged, root)
    assert length() == 3680
    batch = stage_catalog_v2(conn, CatalogV2.model_validate(merged), artifact_root=root)
    assert publish_catalog_v2(conn, batch, artifact_root=root, allow_synthetic=True) == "unchanged"


def load_script():
    path = Path(__file__).resolve().parents[1] / "scripts/build_open_data_catalog.py"
    spec = importlib.util.spec_from_file_location("build_open_data_catalog", path)
    script = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(script)
    return script


def test_cli_builds_bundles_and_the_register_from_a_stored_run(run, tmp_path, capsys):
    script = load_script()
    names, two_wheelers = tmp_path / "names.json", tmp_path / "two-wheelers.json"
    names.write_text(json.dumps(NAMES))
    two_wheelers.write_text(json.dumps(TWO_WHEELERS))
    arguments = ["--run-dir", str(run.root), "--names", str(names)]
    arguments += [
        "--two-wheelers",
        str(two_wheelers),
        "--register-dir",
        str(tmp_path / "docs"),
    ]
    assert script.main(["build", *arguments]) == 0
    assert "cars: 2 vehicles, 4 variants" in capsys.readouterr().out
    CatalogV2.model_validate_json((run.root / "cars.catalog-v2.json").read_text())
    CatalogV2.model_validate_json(
        (run.root / "two-wheelers.catalog-v2.json").read_text()
    )
    register = json.loads((tmp_path / "docs/open-data-gaps.json").read_text())
    assert register["scope"]["car_variants"] == 4
    assert (
        (tmp_path / "docs/open-data-gaps.md")
        .read_text()
        .startswith("# Open-data import")
    )
    # A run with nothing stored fails with one clear line instead of a traceback.
    assert (
        script.main(["build", "--run-dir", str(tmp_path / "empty"), *arguments[2:]])
        == 1
    )
    assert "fetch first" in capsys.readouterr().err


LUMO_NAMES = {
    "families": [
        {"make": "Lumo", "model": "Arc", "eea": [{"mk": "LUMO", "names": ["ARC"]}]}
    ]
}
LUMO_ARC = version(
    ["petrol", "M", "E9*2018/858*00901*01", "AR1", "A1"], 900, mass=values({1200: 900})
)


class BodyRegistries(FakeRegistries):
    """One invented car, whose registrations name the given bodywork code."""

    def __init__(self, body: str):
        super().__init__()
        self.body = body

    def eea(self, source: dict) -> dict:
        if "Cn" in json.dumps(source["aggs"]):
            buckets = [{"key": ["LUMO", "ARC"], "doc_count": 900}]
            return {"aggregations": {"v": {"buckets": buckets}}}
        group = {
            "key": ["petrol", "M"],
            "doc_count": 900,
            "v": {"buckets": [{**LUMO_ARC, "key": LUMO_ARC["key"][2:]}]},
        }
        return {"aggregations": {"g": values({}) | {"buckets": [group]}}}

    def rdw(self, url: str, query: dict) -> list:
        if "e9*2018/858*00901*01" not in query["$where"][0]:
            return super().rdw(url, query)
        if "inrichting" in query["$select"][0]:
            return [{"merk": "LUMO", "inrichting": self.body, "n": "50"}]
        dimensions = {"lengte": "430", "breedte": "180", "hoogte_voertuig": "150"}
        return [{"merk": "LUMO", **dimensions, "aantal_zitplaatsen": "5", "n": "50"}]


def lumo(tmp_path, folder: str, body: str, day: int) -> open_data.Run:
    run = open_data.Run(tmp_path / folder)
    open_data.fetch(
        run,
        LUMO_NAMES,
        TWO_WHEELERS,
        BodyRegistries(body),
        now=lambda: datetime(2026, 11, day, tzinfo=UTC),
    )
    return run


@pytest.mark.parametrize(
    "rows,expected",
    [
        ([{"merk": "FIAT", "inrichting": "sedan", "n": "99"}], "sedan"),
        # Under 2% of the registrations is a typing error, not a second body.
        (
            [
                {"merk": "FIAT", "inrichting": "sedan", "n": "99"},
                {"merk": "FIAT", "inrichting": "hatchback", "n": "1"},
            ],
            "sedan",
        ),
        # One version registered as two bodies: not guessed.
        (
            [
                {"merk": "FIAT", "inrichting": "sedan", "n": "60"},
                {"merk": "FIAT", "inrichting": "stationwagen", "n": "40"},
            ],
            None,
        ),
        # Rows of another make under the same approval do not count.
        ([{"merk": "TESLA", "inrichting": "sedan", "n": "9"}], None),
        ([], None),
    ],
)
def test_registered_body_drops_rare_codes_and_other_makes(rows, expected):
    assert open_data.registered_body("Fiat", rows)[0] == expected


@pytest.mark.parametrize("merk", ["LU", "LUMO MOTORS"])
def test_a_make_that_contains_or_is_contained_in_the_model_s_make_is_another(merk):
    rows = [{"merk": merk, "inrichting": "sedan", "n": "9"}]
    assert open_data.registered_body("Lumo", rows)[0] is None
    assert (
        open_data.registered_body("Lumo", [{**rows[0], "merk": "LUMO"}])[0] == "sedan"
    )


def body_variant(code, match="exact", codes=None, snapshot="s-body"):
    return {
        "rdw_match": match,
        "rdw_body_code": code,
        "rdw_body_codes": {code: 1} if codes is None and code else (codes or {}),
        "rdw_body_snapshot": snapshot,
    }


@pytest.mark.parametrize(
    "variants,reason",
    [
        ([body_variant("sedan"), body_variant("sedan", snapshot="s-2")], None),
        (
            [body_variant("sedan"), body_variant(None, match="none")],
            "rdw_no_exact_version",
        ),
        (
            [body_variant("sedan"), body_variant("stationwagen")],
            "rdw_body_styles_differ",
        ),
        (
            [body_variant(None, codes={"sedan": 60, "stationwagen": 40})],
            "rdw_body_styles_differ",
        ),
        # The EU code for a hatchback also covers crossovers: no catalogue body.
        ([body_variant("hatchback")], "rdw_body_code_not_catalogue"),
        ([body_variant(None)], "rdw_field_empty"),
    ],
)
def test_a_vehicle_gets_a_body_only_when_every_variant_states_the_same(
    variants, reason
):
    vehicle = {"body_style": None, "evidence_snapshot_ids": ["s-eea"]}
    entry = {"variants": variants, "gaps": []}
    open_data._vehicle_body(vehicle, entry)
    if reason is None:
        assert vehicle["body_style"] == entry["body_style"] == "sedan"
        # The snapshots that state the body follow the identity evidence.
        assert vehicle["evidence_snapshot_ids"] == ["s-eea", "s-body", "s-2"]
        assert entry["gaps"] == []
    else:
        assert vehicle == {"body_style": None, "evidence_snapshot_ids": ["s-eea"]}
        assert entry["gaps"] == [{"metric": "body_style", "reason": reason}]


def test_a_later_run_fills_an_unknown_body_style_on_published_data(conn, tmp_path):
    first, first_report = open_data.build_cars(
        lumo(tmp_path, "run", "stationwagen", 23), LUMO_NAMES
    )
    assert first["vehicles"][0]["body_style"] is None
    assert first_report["families"][0]["gaps"] == [
        {"metric": "body_style", "reason": "rdw_body_code_not_catalogue"}
    ]
    later = lumo(tmp_path, "run-later", "sedan", 24)
    fresh, _ = open_data.build_cars(later, LUMO_NAMES)
    assert fresh["vehicles"][0]["body_style"] == "sedan"

    merged, update = open_data.continue_bundle(first, fresh)

    assert update["body_style_filled"] == ["it-lumo-arc"]
    assert update["identity_differs"] == []
    (vehicle,) = merged["vehicles"]
    body = later.evidence_path(
        open_data.rdw_body_request("E9*2018/858*00901*01", "AR1", "A1")
    )
    snapshots = {s["id"]: s["artifact_path"] for s in merged["snapshots"]}
    # The published evidence stays first; only the snapshot stating the body is new.
    assert (
        vehicle["evidence_snapshot_ids"][:-1]
        == first["vehicles"][0]["evidence_snapshot_ids"]
    )
    assert snapshots[vehicle["evidence_snapshot_ids"][-1]] == body
    assert merged["variants"] == first["variants"]
    # Once known, a body style is never overwritten by a later run.
    other = {**fresh, "vehicles": [{**fresh["vehicles"][0], "body_style": "wagon"}]}
    assert open_data.continue_bundle(merged, other)[1]["identity_differs"] == [
        "it-lumo-arc"
    ]

    root = tmp_path
    publish(conn, first, root)
    publish(conn, merged, root)
    row = conn.execute(
        "SELECT body_style, identity_evidence FROM vehicles "
        "WHERE canonical_key = 'it-lumo-arc'"
    ).fetchone()
    assert row["body_style"] == "sedan"
    assert str(row["identity_evidence"][-1]) == vehicle["evidence_snapshot_ids"][-1]
    batch = stage_catalog_v2(conn, CatalogV2.model_validate(merged), artifact_root=root)
    assert publish_catalog_v2(conn, batch, artifact_root=root, allow_synthetic=True) == "unchanged"



def test_motospecdb_supplies_measured_two_wheel_facts_only(run):
    bundle, report = open_data.build_two_wheelers(run, TWO_WHEELERS)
    liberty = [
        o
        for o in bundle["observations"]
        if o["snapshot_id"]
        in {s["id"] for s in bundle["snapshots"] if s["source_key"] == "motospecdb"}
    ]
    assert {
        (o["metric"], o["value_min"], o["context"].get("method")) for o in liberty
    } == {
        ("seat_height_mm", "790", None),
        ("mass_kg", "121.5", "wet"),
        ("fuel_tank_capacity_liters", "6", None),
    }
    # Estimated fields never enter: ADR-016 scores measured facts only.
    assert all("est_" not in o["evidence_excerpt"] for o in liberty)
    assert all("seat_arch" not in o["evidence_excerpt"] for o in liberty)
    excerpt = json.loads(liberty[0]["evidence_excerpt"])
    assert (
        excerpt["model_page"] == "https://example.com/bikes/piaggio-liberty-125-test/"
    )
    assert "owner's manual" in excerpt["manual_source_citation"]
    reasons = {
        d["reason"]
        for d in bundle["decisions"]
        if d["selected_observation_id"] in {o["id"] for o in liberty}
    }
    assert len(reasons) == 1 and "MotoSpecDB" in reasons.pop()
    (source,) = [s for s in bundle["sources"] if s["source_key"] == "motospecdb"]
    assert source["ranking_permission"] == "manual_validation_only"
    assert "CC BY 4.0" in source["license"]
    # MotoSpecDB states no identity: it never joins the identity evidence.
    motospecdb = {
        s["id"] for s in bundle["snapshots"] if s["source_key"] == "motospecdb"
    }
    for record in [*bundle["vehicles"], *bundle["variants"]]:
        assert not motospecdb & set(record["evidence_snapshot_ids"])
    assert report["models"][0]["motospecdb"] == "piaggio-liberty-125-test"


def reviewed(found: dict) -> dict:
    """The link a person writes after checking the entry: its slug and what it said."""
    return {k: found[k] for k in ("slug", "model", "years_covered", "chassis_codes")}


ASTER = bike("x", "Aster 300", "2021–Present", ["AS3"])


@pytest.mark.parametrize(
    "found,link,reason",
    [
        (ASTER, reviewed(ASTER), None),
        # Variants or generations joined in one entry: refused.
        (
            bike("x", "Aster 300 / Aster 300 S", "2021–Present", ["AS3"]),
            None,
            "motospecdb_combined_entry",
        ),
        (
            bike("x", "Aster 300", "2017–Present", ["AS1", "AS3"]),
            None,
            "motospecdb_combined_entry",
        ),
        # Years that miss the registrations read.
        (
            bike("x", "Aster 300", "2025–Present", ["AS3"]),
            None,
            "motospecdb_years_differ",
        ),
        (bike("x", "Aster 300", "2018-2023", ["AS3"]), None, "motospecdb_years_differ"),
        # A chassis code equal to the commercial name does not prove the generation.
        (
            bike("x", "Aster 300", "2001-2008", ["ASTER 300"]),
            None,
            "motospecdb_years_differ",
        ),
        (
            {**ASTER, "brand": "Other"},
            None,
            "motospecdb_brand_differs",
        ),
        # The source changed the entry after the review: the link must be reviewed again.
        (
            bike("x", "Aster 300 & Aster Touring", "2021–Present", ["AS3"]),
            reviewed(ASTER),
            "motospecdb_link_changed",
        ),
        (
            bike("x", "Aster 300", "2001-2008", ["AS3"]),
            reviewed(ASTER),
            "motospecdb_link_changed",
        ),
        # A bare slug records no review of what the entry said.
        (ASTER, "x", "motospecdb_link_unbound"),
        # A name match without a reviewed link is never made.
        (ASTER, "none", "motospecdb_no_entry"),
        # CC BY needs the model page; the reason cites the manual: both must be there.
        ({**ASTER, "urls": {}}, None, "motospecdb_attribution_missing"),
        (
            {**ASTER, "manual_source_citation": None},
            None,
            "motospecdb_attribution_missing",
        ),
    ],
)
def test_a_motospecdb_entry_must_fit_one_model(found, link, reason):
    if link is None:
        link = reviewed(found)
    elif link == "none":
        link = None
    entry = {"make": "Piaggio", "rdw_handelsbenaming": "ASTER 300", "motospecdb": link}
    match, refused = open_data.motospecdb_entry(entry, [found], 2026)
    assert refused == reason
    assert (match is found) == (reason is None)



def matches(doc: dict, query: dict) -> bool:
    """The few Elasticsearch filters the builder sends, applied to one record."""
    if "bool" in query:
        clause = query["bool"]
        should = clause.get("should", [])
        return (
            all(matches(doc, q) for q in clause.get("filter", []))
            and not any(matches(doc, q) for q in clause.get("must_not", []))
            and (
                not should
                or sum(matches(doc, q) for q in should)
                >= clause.get("minimum_should_match", 1)
            )
        )
    ((kind, body),) = query.items()
    ((field, wanted),) = body.items()
    value = doc.get(field)
    if kind == "term":
        return value == wanted
    if kind == "terms":
        return value in wanted
    assert kind == "prefix"
    return value is not None and value.startswith(wanted)


def orba(name, tan, fuel, mode, n):
    """Invented registrations: n Italian cars of one version, mode None when unset."""
    doc = {"MS": "IT", "year": open_data.EEA_YEAR, "Status": open_data.EEA_STATUS}
    doc |= {"Mk": "ORBA", "Cn": name, "TAN": tan, "Va": "OV1", "Ve": "A"}
    doc |= {"Ft": fuel, "n": n, "m__kg_": 1300}
    return doc | ({"Fm": mode} if mode else {})


VELA = "E9*2018/858*00700*03"
VELA_CROSS = "E9*2018/858*00710*01"
ORBA_DOCS = [
    orba("VELA", VELA, "petrol", "M", 47),
    orba("VELA", VELA, "diesel", "M", 3),
    # Registrations without a fuel mode belong to the model but to no powertrain.
    orba("VELA", VELA, "petrol", None, 50),
    orba("VELA", VELA_CROSS, "petrol", "M", 1),
    orba("NOVA", "E9*2018/858*00720*02", "petrol", "M", 90),
]
ORBA_NAMES = {
    "families": [
        {"make": "Orba", "model": "Vela", "eea": [{"mk": "ORBA", "names": ["VELA"]}]},
        {
            "make": "Orba",
            "model": "Vela Cross",
            "eea": [
                {
                    "mk": "ORBA",
                    "names": ["VELA"],
                    "type_approvals": ["E9*2018/858*00710"],
                }
            ],
        },
        {"make": "Orba", "model": "Nova", "eea": [{"mk": "ORBA", "names": ["NOVA"]}]},
    ]
}


class OrbaRegistries(FakeRegistries):
    """An EEA that answers from invented records, applying the query's filter, and an
    RDW that knows the invented approvals."""

    def __init__(self, docs=None, bodies=None):
        super().__init__()
        self.docs = ORBA_DOCS if docs is None else docs
        self.bodies = bodies or {}

    def rdw(self, url: str, query: dict) -> list:
        where = query["$where"][0]
        tan = next((d["TAN"] for d in self.docs if d["TAN"].lower() in where), None)
        if tan is None or "kenteken" in query["$select"][0]:
            return super().rdw(url, query)
        if "inrichting" in query["$select"][0]:
            body = self.bodies.get(tan, "hatchback")
            return [{"merk": "ORBA", "inrichting": body, "n": "20"}]
        size = {"lengte": "420", "breedte": "180", "hoogte_voertuig": "150"}
        return [{"merk": "ORBA", **size, "aantal_zitplaatsen": "5", "n": "20"}]

    def eea(self, source: dict) -> dict:
        docs = [d for d in self.docs if matches(d, source["query"])]
        answer = {
            "hits": {"total": {"value": sum(d["n"] for d in docs), "relation": "eq"}}
        }
        aggs = source.get("aggs", {})

        def buckets(fields, rows):
            grouped: dict[tuple, list] = {}
            for d in rows:
                if all(d.get(f) is not None for f in fields):
                    grouped.setdefault(tuple(d[f] for f in fields), []).append(d)
            return grouped

        if "v" in aggs:
            answer["aggregations"] = {
                "v": {
                    "buckets": [
                        {"key": list(k), "doc_count": sum(d["n"] for d in rows)}
                        for k, rows in buckets(("Mk", "Cn"), docs).items()
                    ]
                }
            }
        elif "g" in aggs:
            groups = []
            for key, rows in buckets(("Ft", "Fm"), docs).items():
                versions = [
                    version(
                        list(v),
                        sum(d["n"] for d in vrows),
                        mass=values({1300: sum(d["n"] for d in vrows)}),
                    )
                    for v, vrows in buckets(("TAN", "Va", "Ve"), rows).items()
                ]
                groups.append(
                    {
                        "key": list(key),
                        "doc_count": sum(d["n"] for d in rows),
                        "v": {"buckets": versions},
                    }
                )
            answer["aggregations"] = {"g": values({}) | {"buckets": groups}}
        return answer


def test_a_name_shared_by_two_models_is_split_by_type_approval(tmp_path, monkeypatch):
    monkeypatch.setattr(open_data, "TOP_FAMILIES", 2)
    run = open_data.Run(tmp_path / "run")
    open_data.fetch(run, ORBA_NAMES, TWO_WHEELERS, OrbaRegistries())
    bundle, report = open_data.build_cars(run, ORBA_NAMES)
    # Each part is ranked at its own exact count, so the one-car Vela Cross does not
    # push the 90-car Nova out of the list.
    registrations = {f["key"]: f["registrations"] for f in report["families"]}
    assert registrations == {"it-orba-vela": 100, "it-orba-nova": 90}
    (vela,) = [f for f in report["families"] if f["key"] == "it-orba-vela"]
    # The share counts registrations without a fuel mode: diesel is 3 of 100.
    assert [
        (v["fuel"], v["registrations_of_powertrain"]) for v in vela["variants"]
    ] == [("petrol", 47)]
    assert vela["skipped_powertrains"] == [
        {
            "fuel": "diesel",
            "mode": "M",
            "registrations": 3,
            "reason": "below_share_threshold",
        }
    ]
    # Only the Vela approval is in the Vela model.
    (variant,) = [v for v in bundle["variants"] if v["vehicle_key"] == "it-orba-vela"]
    assert variant["external_references"][0]["value"] == VELA

    monkeypatch.setattr(open_data, "TOP_FAMILIES", 3)
    open_data.fetch(run, ORBA_NAMES, TWO_WHEELERS, OrbaRegistries())
    bundle, report = open_data.build_cars(run, ORBA_NAMES)
    (cross,) = [f for f in report["families"] if f["key"] == "it-orba-vela-cross"]
    assert cross["registrations"] == 1
    (variant,) = [
        v for v in bundle["variants"] if v["vehicle_key"] == "it-orba-vela-cross"
    ]
    assert variant["external_references"][0]["value"] == VELA_CROSS

    # A family without a split asks EEA exactly what it asked before.
    names = run.read(open_data.names_request())
    plain = {"families": [ORBA_NAMES["families"][2]]}
    (nova,) = open_data.resolve_families(plain, names)[0]
    assert open_data.family_request(nova) == open_data.family_request(
        next(
            f
            for f in open_data.resolve_families(
                ORBA_NAMES, names, open_data.partition_counter(run)
            )[0]
            if f["key"] == "orba-nova"
        )
    )
    with pytest.raises(open_data.OpenDataError, match="exact names only"):
        open_data.resolve_families(
            {
                "families": [
                    {
                        "make": "A",
                        "model": "B",
                        "eea": [
                            {"mk": "A", "prefixes": ["B"], "type_approvals": ["E1*1"]}
                        ],
                    }
                ]
            },
            names,
        )
    # An approximate count is never used as a total.
    with pytest.raises(open_data.OpenDataError, match="exact"):
        open_data.partition_total(
            {"hits": {"total": {"value": 10000, "relation": "gte"}}}
        )


def test_the_register_dates_every_response_and_counts_the_values(run):
    bundle, cars = open_data.build_cars(run, NAMES)
    bikes, two_wheelers = open_data.build_two_wheelers(run, TWO_WHEELERS)
    covered = {
        "cars": open_data.coverage(bundle),
        "two_wheelers": open_data.coverage(bikes),
    }
    register = open_data.gap_register(run, cars, two_wheelers, covered)
    hosts = {(r["host"], r["date"]) for r in register["retrieval"]}
    assert ("motospecdb.com", "2026-11-23") in hosts
    assert sum(r["responses"] for r in register["retrieval"]) == len(run.manifest)
    assert covered["two_wheelers"]["mass_kg (wet)"] == 1
    assert covered["two_wheelers"]["mass_kg (mass_in_running_order)"] == 1
    assert covered["cars"]["body_style"] == 0
    markdown = open_data.gap_register_markdown(register)
    assert "| motospecdb.com | 2026-11-23 | 1 |" in markdown
    assert "| seat_height_mm | 1 |" in markdown



def test_a_fetch_never_replaces_evidence_of_the_run_s_own_bundle(tmp_path, capsys):
    run = open_data.Run(tmp_path / "run")
    open_data.fetch(run, UNSPLIT, TWO_WHEELERS, OrbaRegistries())
    bundle, _ = open_data.build_cars(run, UNSPLIT)
    (run.root / "cars.catalog-v2.json").write_text(json.dumps(bundle))
    family = "eea/family-orba-vela.json"
    stored = (run.artifacts / family).read_bytes()
    # The split asks EEA another question under the same artifact path.
    with pytest.raises(open_data.OpenDataError, match="new run folder"):
        open_data.fetch(
            open_data.Run(run.root), ORBA_NAMES, TWO_WHEELERS, OrbaRegistries()
        )
    assert (run.artifacts / family).read_bytes() == stored
    verify_artifacts(CatalogV2.model_validate(bundle), run.artifact_root)

    script = load_script()
    names, two_wheelers = tmp_path / "names.json", tmp_path / "two-wheelers.json"
    names.write_text(json.dumps(UNSPLIT))
    two_wheelers.write_text(json.dumps(TWO_WHEELERS))
    before = sorted(p.name for p in run.root.iterdir())
    argv = ["build", "--run-dir", str(run.root), "--names", str(names)]
    argv += ["--two-wheelers", str(two_wheelers)]
    assert script.main([*argv, "--previous", f"{run.root}/../{run.root.name}"]) == 1
    assert "same run folder" in capsys.readouterr().err
    assert sorted(p.name for p in run.root.iterdir()) == before


UNSPLIT = {"families": [ORBA_NAMES["families"][0], ORBA_NAMES["families"][2]]}
# Before the split, the best-selling Vela version is a Vela Cross.
CROSS_ON_TOP = [
    orba("VELA", VELA, "petrol", "M", 10),
    orba("VELA", VELA_CROSS, "petrol", "M", 40),
    orba("NOVA", "E9*2018/858*00720*02", "petrol", "M", 30),
]


def copy_run(earlier: open_data.Run, folder: str) -> open_data.Run:
    """A new run folder that starts as a copy of the earlier one's responses."""
    later = earlier.root.parent / folder
    shutil.copytree(earlier.artifacts, later / "artifacts")
    shutil.copy(earlier.manifest_path, later / "manifest.json")
    return open_data.Run(later)


def cli_build(tmp_path, run_dir, names, previous=None) -> int:
    paths = {"names": tmp_path / "n.json", "two-wheelers": tmp_path / "t.json"}
    paths["names"].write_text(json.dumps(names))
    paths["two-wheelers"].write_text(json.dumps(TWO_WHEELERS))
    argv = ["build", "--run-dir", str(run_dir)]
    for key, path in paths.items():
        argv += [f"--{key}", str(path)]
    if previous:
        argv += ["--previous", str(previous)]
    return load_script().main(argv)


def split_later(tmp_path):
    """A published unsplit run, and a copy of it fetched again after the split."""
    first = open_data.Run(tmp_path / "run")
    open_data.fetch(
        first,
        UNSPLIT,
        TWO_WHEELERS,
        OrbaRegistries(CROSS_ON_TOP),
        now=lambda: datetime(2026, 11, 23, tzinfo=UTC),
    )
    assert cli_build(tmp_path, first.root, UNSPLIT) == 0
    earlier = json.loads((first.root / "cars.catalog-v2.json").read_text())
    later = copy_run(first, "run-later")
    open_data.fetch(
        later,
        ORBA_NAMES,
        TWO_WHEELERS,
        OrbaRegistries(CROSS_ON_TOP),
        now=lambda: datetime(2026, 11, 24, tzinfo=UTC),
    )
    return first, earlier, later


def test_a_copied_run_reuses_the_snapshots_of_the_responses_it_copied(tmp_path, capsys):
    first, earlier, later = split_later(tmp_path)
    assert cli_build(tmp_path, later.root, ORBA_NAMES, previous=first.root) == 0, (
        capsys.readouterr().err
    )

    fresh, _ = open_data.build_cars(later, ORBA_NAMES, previous=earlier)
    paths = {s["id"]: s["artifact_path"] for s in fresh["snapshots"]}
    cross = open_data.rdw_car_request(VELA_CROSS, "OV1", "A").artifact_path
    # The copied response keeps its earlier snapshot; a response fetched later is new.
    assert f"run/artifacts/{cross}" in paths.values()
    assert f"run-later/artifacts/{cross}" not in paths.values()
    assert "run-later/artifacts/eea/family-orba-vela-cross.json" in paths.values()
    earlier_ids = {s["id"] for s in earlier["snapshots"]}
    reused = {i for i, p in paths.items() if p.startswith("run/")}
    assert reused and reused <= earlier_ids


def test_a_split_never_publishes_an_approval_twice(tmp_path):
    first, earlier, later = split_later(tmp_path)
    fresh, report = open_data.build_cars(later, ORBA_NAMES, previous=earlier)
    (moved,) = [v for v in earlier["variants"] if v["vehicle_key"] == "it-orba-vela"]
    (cross,) = [
        v["variant_key"]
        for v in fresh["variants"]
        if v["vehicle_key"] == "it-orba-vela-cross"
    ]

    merged, update = open_data.continue_bundle(earlier, fresh, report)

    # The published Vela keeps the Vela Cross version; the Vela Cross is held back
    # until a person reviews the identity correction.
    tuples = [
        tuple(r["value"] for r in v["external_references"]) for v in merged["variants"]
    ]
    assert len(set(tuples)) == len(tuples)
    assert "it-orba-vela-cross" not in {v["canonical_key"] for v in merged["vehicles"]}
    assert all(o["variant_key"] != cross for o in merged["observations"])
    assert update["identity_review"] == [
        {
            "variant_key": cross,
            "published_variant_key": moved["variant_key"],
            "reason": "approval_published_under_other_model",
        }
    ]
    assert update["withheld_vehicles"] == ["it-orba-vela-cross"]
    register = open_data.gap_register(later, report, {"models": []})
    (gap,) = [
        g
        for g in register["gaps"]
        if g["reason"] == "approval_published_under_other_model"
    ]
    assert cross in gap["detail"] and moved["variant_key"] in gap["detail"]
    assert moved["variant_key"] in open_data.gap_register_markdown(register)
    # Without a split nothing is held back.
    again, again_report = open_data.build_cars(first, UNSPLIT, previous=earlier)
    assert (
        open_data.continue_bundle(earlier, again, again_report)[1]["identity_review"]
        == []
    )


A1, A2, A3 = (f"E9*2018/858*00730*0{n}" for n in (1, 2, 3))
VELA_ONLY = {"families": [ORBA_NAMES["families"][0]]}


def body_run(tmp_path, folder, day, docs, bodies):
    run = open_data.Run(tmp_path / folder)
    open_data.fetch(
        run,
        VELA_ONLY,
        TWO_WHEELERS,
        OrbaRegistries(
            [orba("VELA", tan, "petrol", "M", n) for tan, n in docs], bodies
        ),
        now=lambda: datetime(2026, 11, day, tzinfo=UTC),
    )
    return run


def published_bodies(db):
    return {
        row["variant_key"]: row["body_style"]
        for row in db.execute(
            "SELECT s.variant_key, v.body_style FROM vehicle_specs s "
            "JOIN vehicles v ON v.id = s.vehicle_id "
            "WHERE v.canonical_key = 'it-orba-vela'"
        ).fetchall()
    }


def test_a_body_style_is_filled_only_when_every_kept_variant_agrees(conn, tmp_path):
    first, _ = open_data.build_cars(
        body_run(tmp_path, "run", 23, [(A1, 50)], {A1: "stationwagen"}), VELA_ONLY
    )
    publish(conn, first, tmp_path)
    # The later run selects only another version, a sedan.
    later = body_run(tmp_path, "run-2", 24, [(A1, 10), (A2, 60)], {A2: "sedan"})
    fresh, report = open_data.build_cars(later, VELA_ONLY, previous=first)
    assert fresh["vehicles"][0]["body_style"] == "sedan"

    merged, update = open_data.continue_bundle(first, fresh, report)

    assert merged["vehicles"][0]["body_style"] is None
    assert update["body_style_filled"] == []
    assert {
        "metric": "body_style",
        "reason": "rdw_body_unconfirmed_for_kept_variants",
    } in report["families"][0]["gaps"]
    publish(conn, merged, tmp_path)
    assert set(published_bodies(conn).values()) == {None}


def test_a_new_version_whose_body_conflicts_with_the_published_one_is_withheld(
    conn,
    tmp_path,
):
    first, _ = open_data.build_cars(
        body_run(tmp_path, "run", 23, [(A1, 50)], {A1: "sedan"}), VELA_ONLY
    )
    assert first["vehicles"][0]["body_style"] == "sedan"
    publish(conn, first, tmp_path)
    later = body_run(tmp_path, "run-2", 24, [(A1, 10), (A3, 60)], {A1: "sedan"})
    fresh, report = open_data.build_cars(later, VELA_ONLY, previous=first)
    (added,) = [v["variant_key"] for v in fresh["variants"]]

    merged, update = open_data.continue_bundle(first, fresh, report)

    assert merged["variants"] == first["variants"]
    assert all(o["variant_key"] != added for o in merged["observations"])
    assert update["identity_review"] == [
        {
            "variant_key": added,
            "published_variant_key": None,
            "reason": "rdw_body_conflicts_published",
        }
    ]
    (variant,) = report["families"][0]["variants"]
    assert variant["gaps"][-1]["reason"] == "rdw_body_conflicts_published"
    batch = stage_catalog_v2(
        conn, CatalogV2.model_validate(merged), artifact_root=tmp_path
    )
    # Nothing is added: the published bundle stays as it was.
    assert publish_catalog_v2(conn, batch, artifact_root=tmp_path, allow_synthetic=True) == "unchanged"
    assert published_bodies(conn) == {first["variants"][0]["variant_key"]: "sedan"}


# Hardening: make isolation, safe paths, row caps, history.

PANDA_TAN = "e3*2007/46*0064*72"
PANDA_VERSION = ("E3*2007/46*0064*72", "PYD1B", "AA4")
LIBERTY_TAN = "e13*168/2013*02373*01"
NOW = datetime(2026, 11, 23, tzinfo=UTC)


def fetched(tmp_path, registries, two_wheelers=TWO_WHEELERS) -> open_data.Run:
    stored = open_data.Run(tmp_path / "stored")
    open_data.fetch(stored, NAMES, two_wheelers, registries, now=lambda: NOW)
    return stored


def panda_hybrid(report: dict) -> dict:
    (family,) = [f for f in report["families"] if f["key"] == "it-fiat-panda"]
    (variant,) = [v for v in family["variants"] if v["fuel_mode"] == "H"]
    return variant


def liberty(report: dict) -> dict:
    return next(m for m in report["models"] if m["key"] == "it-piaggio-liberty-125")


def metrics(bundle: dict, variant_key: str) -> dict:
    return {
        o["metric"]: o
        for o in bundle["observations"]
        if o["variant_key"] == variant_key
    }



class SharedApprovalRegistries(FakeRegistries):
    """A second make registers the Panda's approval version, many times over."""

    def __init__(self):
        super().__init__()
        self.plate_queries = []

    def rdw(self, url, query):
        rows = super().rdw(url, query)
        where, select = query["$where"][0], query["$select"][0]
        if select == "kenteken":
            self.plate_queries.append(where)
        if PANDA_TAN in where and "lengte" in select:
            tesla = {
                "merk": "TESLA",
                "lengte": "500",
                "breedte": "200",
                "hoogte_voertuig": "140",
                "aantal_zitplaatsen": "5",
                "n": "5000",
            }
            rows = [tesla, *rows]
        return rows


def test_dimensions_and_hybrid_plates_come_from_the_family_make_only(tmp_path):
    registries = SharedApprovalRegistries()
    stored = fetched(tmp_path, registries)
    bundle, report = open_data.build_cars(stored, NAMES)

    variant = panda_hybrid(report)
    values = metrics(bundle, variant["variant_key"])
    assert (
        values["length_mm"]["value_min"] == values["length_mm"]["value_max"] == "3650"
    )
    assert values["seats"]["value_min"] == "4"
    assert "TESLA" not in values["length_mm"]["evidence_excerpt"]
    # The plate sample is asked for the registry's spelling of the make.
    assert registries.plate_queries
    assert all("merk in ('FIAT')" in where for where in registries.plate_queries)


def test_a_version_complete_only_under_another_make_is_not_chosen(tmp_path):
    stored = open_data.Run(tmp_path / "stored")
    first = {"key": ["petrol", "M", "E1*1", "A", "1"], "doc_count": 10}
    second = {"key": ["petrol", "M", "E1*2", "B", "2"], "doc_count": 5}
    complete = {"lengte": "400", "breedte": "180", "hoogte_voertuig": "150"}
    responses = {
        tuple(first["key"][2:]): [
            {"merk": "OTHER", **complete, "aantal_zitplaatsen": "5", "n": "90"},
            {"merk": "FIAT", "lengte": "400", "n": "3"},
        ],
        tuple(second["key"][2:]): [
            {"merk": "FIAT", **complete, "aantal_zitplaatsen": "5", "n": "4"}
        ],
    }
    for approval, rows in responses.items():
        request = open_data.rdw_car_request(*approval)
        stored.store(request, json.dumps(rows).encode(), NOW)

    bucket, request, missing = open_data.choose_version(
        stored, {"make": "Fiat"}, {"versions": [first, second]}
    )

    assert missing == []
    assert bucket is second
    assert request == open_data.rdw_car_request(*second["key"][2:])



@pytest.mark.parametrize(
    "value",
    ["../escape", "a/b", "a\\b", "..", ".", "", "Upper", "-lead", "x\n", None, 7],
)
def test_an_unsafe_two_wheeler_slug_is_refused_before_any_fetch(tmp_path, value):
    models = [{**TWO_WHEELERS["models"][0], "slug": value}]

    def offline(url):
        raise AssertionError("nothing may be fetched")

    with pytest.raises(open_data.OpenDataError, match="slug"):
        open_data.fetch(
            open_data.Run(tmp_path / "run"), NAMES, {"models": models}, offline
        )
    assert not (tmp_path / "run").exists()


def test_a_duplicate_two_wheeler_slug_is_refused():
    entry = TWO_WHEELERS["models"][0]
    with pytest.raises(open_data.OpenDataError, match="twice"):
        open_data.validate_two_wheelers({"models": [entry, dict(entry)]})


@pytest.mark.parametrize(
    "path", ["../outside.json", "rdw/../../outside.json", "/tmp/outside.json", "", "."]
)
def test_the_run_never_writes_outside_its_artifacts_folder(tmp_path, path):
    stored = open_data.Run(tmp_path / "stored")
    request = open_data.Request(path, "https://opendata.rdw.nl/x")
    with pytest.raises(open_data.OpenDataError, match="leaves the artifacts folder"):
        stored.store(request, b"[]", NOW)
    assert not (tmp_path / "outside.json").exists()
    assert not stored.artifacts.exists()
    assert stored.manifest == {}


def test_a_symlink_out_of_the_artifacts_folder_is_refused(tmp_path):
    stored = open_data.Run(tmp_path / "stored")
    stored.artifacts.mkdir(parents=True)
    (tmp_path / "elsewhere").mkdir()
    (stored.artifacts / "rdw").symlink_to(tmp_path / "elsewhere")
    request = open_data.Request("rdw/x.json", "https://opendata.rdw.nl/x")
    with pytest.raises(open_data.OpenDataError, match="leaves the artifacts folder"):
        stored.store(request, b"[]", NOW)
    assert list((tmp_path / "elsewhere").iterdir()) == []



def test_a_damaged_or_missing_artifact_is_fetched_again(run):
    request = open_data.motospecdb_request()
    path = run.artifacts / request.artifact_path
    original = path.read_bytes()
    for damage in (lambda: path.write_bytes(original[:10]), path.unlink):
        damage()
        reopened = open_data.Run(run.root)
        assert not reopened.has(request)
        with pytest.raises(open_data.OpenDataError):
            reopened.read(request)
        assert open_data.fetch(reopened, NAMES, TWO_WHEELERS, FakeRegistries()) == 1
        assert path.read_bytes() == original
        assert open_data.Run(run.root).has(request)


def test_an_artifact_stored_without_its_manifest_entry_reads_as_missing(
    tmp_path, monkeypatch
):
    stored = open_data.Run(tmp_path / "stored")
    request = open_data.Request("rdw/x.json", "https://opendata.rdw.nl/x")
    stored.store(request, b"[1]", NOW)
    manifest = stored.manifest_path.read_text()
    real = open_data.write_atomic

    def crash_on_manifest(path, data):
        if path == stored.manifest_path:
            raise OSError("power cut")
        real(path, data)

    monkeypatch.setattr(open_data, "write_atomic", crash_on_manifest)
    second = open_data.Request("rdw/y.json", "https://opendata.rdw.nl/y")
    with pytest.raises(OSError):
        stored.store(second, b"[2]", NOW)
    # The manifest on disk is the earlier one, whole; the new file is not trusted.
    assert stored.manifest_path.read_text() == manifest
    reopened = open_data.Run(stored.root)
    assert reopened.has(request) and not reopened.has(second)
    assert not list(stored.root.rglob("*.tmp"))


def test_a_refetch_of_cited_evidence_must_return_the_same_bytes(run, tmp_path):
    assert cli_build(tmp_path, run.root, NAMES) == 0
    request = open_data.rdw_car_request(*PANDA_VERSION)
    path = run.artifacts / request.artifact_path
    path.write_bytes(b"[]")
    # The registry now answers differently: the bundle's hash would break.
    with pytest.raises(open_data.OpenDataError, match="evidence of a bundle"):
        open_data.fetch(open_data.Run(run.root), NAMES, TWO_WHEELERS, LaterRegistries())
    # The same answer as before restores the evidence.
    assert (
        open_data.fetch(open_data.Run(run.root), NAMES, TWO_WHEELERS, FakeRegistries())
        == 1
    )



class CappedRegistries(FakeRegistries):
    def rdw(self, url, query):
        rows = super().rdw(url, query)
        where, select = query["$where"][0], query["$select"][0]
        if PANDA_TAN in where and ("lengte" in select or "inrichting" in select):
            return [rows[0]] * open_data.RDW_GROUP_LIMIT
        if open_data.RDW_APPROVAL_ENERGY in url:
            return [rows[0]] * open_data.RDW_APPROVAL_LIMIT
        if "merk='PIAGGIO'" in where and "massa_rijklaar" in select:
            return [rows[0]] * open_data.RDW_GROUP_LIMIT
        return rows


def test_a_capped_rdw_answer_records_gaps_instead_of_values(tmp_path):
    stored = fetched(tmp_path, CappedRegistries())
    cars, car_report = open_data.build_cars(stored, NAMES)
    variant = panda_hybrid(car_report)
    values = metrics(cars, variant["variant_key"])
    for metric in ("length_mm", "body_width_mm", "height_mm", "seats"):
        assert metric not in values
        assert {"metric": metric, "reason": "rdw_rows_truncated"} in variant["gaps"]
    family = next(f for f in car_report["families"] if f["key"] == "it-fiat-panda")
    assert {"metric": "body_style", "reason": "rdw_rows_truncated"} in family["gaps"]

    bikes, bike_report = open_data.build_two_wheelers(stored, TWO_WHEELERS)
    item = liberty(bike_report)
    assert {"metric": "engine_power_kw", "reason": "rdw_rows_truncated"} in item["gaps"]
    assert {"metric": "length_mm", "reason": "rdw_rows_truncated"} in item["gaps"]
    (bike_variant,) = [
        v for v in bikes["variants"] if v["variant_key"] == item["variant_key"]
    ]
    # Rows past the cap could hold a later revision: the fuel is not read either.
    assert bike_variant["fuel"] is None
    assert set(metrics(bikes, item["variant_key"])) == {
        "seat_height_mm",
        "mass_kg",
        "fuel_tank_capacity_liters",
    }
    assert "rdw_rows_truncated" in open_data.GAP_REASONS



class ApprovalRegistries(FakeRegistries):
    def __init__(self, rows):
        super().__init__()
        self.rows = rows

    def rdw(self, url, query):
        if open_data.RDW_APPROVAL_ENERGY in url:
            return self.rows
        return super().rdw(url, query)


def approval_row(**fields) -> dict:
    return {"codeenergiebron": "B", "volgnummerrevisieuitvoering": "0", **fields}


@pytest.mark.parametrize(
    ("variant_code", "version_code", "matches"),
    [
        # The Liberty is variant "3", version "00".
        ("3", "00", True),
        ("03", "0", True),
        ("3", None, False),
        ("3", "", False),
        ("3", "  ", False),
        (None, "00", False),
        ("3", "10", False),
    ],
)
def test_approval_codes_match_only_when_both_are_present(
    tmp_path, variant_code, version_code, matches
):
    codes = {"codevarianttgk": variant_code, "codeuitvoeringtgk": version_code}
    row = approval_row(
        maximumnettovermogenogr="7.00",
        maximumnettovermogenbgr="7.00",
        **{key: value for key, value in codes.items() if value is not None},
    )
    stored = fetched(tmp_path, ApprovalRegistries([row]))
    bikes, report = open_data.build_two_wheelers(stored, TWO_WHEELERS)
    found = "engine_power_kw" in metrics(bikes, liberty(report)["variant_key"])
    assert found is matches


def test_a_missing_approval_code_never_matches_a_zero_code(tmp_path):
    # The Liberty's version is "00"; a row without a version code is not it.
    rows = [approval_row(codevarianttgk="3", maximumnettovermogenogr="99")]
    stored = fetched(tmp_path, ApprovalRegistries(rows))
    bikes, report = open_data.build_two_wheelers(stored, TWO_WHEELERS)
    item = liberty(report)
    assert "engine_power_kw" not in metrics(bikes, item["variant_key"])
    assert {"metric": "engine_power_kw", "reason": "rdw_field_empty"} in item["gaps"]


def test_a_petrol_code_without_power_keeps_its_approval_evidence(tmp_path):
    rows = [approval_row(codevarianttgk="3", codeuitvoeringtgk="0")]
    stored = fetched(tmp_path, ApprovalRegistries(rows))
    bikes, report = open_data.build_two_wheelers(stored, TWO_WHEELERS)
    item = liberty(report)
    (variant,) = [
        v for v in bikes["variants"] if v["variant_key"] == item["variant_key"]
    ]
    assert variant["fuel"] == "petrol" and variant["powertrain_type"] == "ICE"
    power = open_data.two_wheel_power_request(
        TWO_WHEELERS["models"][0], LIBERTY_TAN, "3", "00"
    )
    approval_snapshots = [
        s["id"]
        for s in bikes["snapshots"]
        if s["artifact_path"].endswith(power.artifact_path)
    ]
    assert approval_snapshots
    assert approval_snapshots[0] in variant["evidence_snapshot_ids"]
    assert {"metric": "engine_power_kw", "reason": "rdw_field_empty"} in item["gaps"]


def test_a_motospecdb_slug_listed_twice_is_a_gap():
    entry = TWO_WHEELERS["models"][0]
    bike = {"slug": entry["motospecdb"]["slug"], "brand": "Piaggio"}
    found, reason = open_data.motospecdb_entry(entry, [bike, dict(bike)], 2026)
    assert found is None
    assert reason == "motospecdb_duplicate_slug"
    assert reason in open_data.GAP_REASONS



def test_every_published_owner_of_an_approval_is_checked():
    refs = [
        {"namespace": "eu-type-approval", "value": "E3*1"},
        {"namespace": "eu-type-approval-variant", "value": "A"},
        {"namespace": "eu-type-approval-version", "value": "1"},
    ]
    previous = {
        "vehicles": [
            {"canonical_key": "it-fiat-panda", "make": "Fiat", "body_style": None},
            # Another make, listed last, shares the approval.
            {"canonical_key": "it-lancia-y", "make": "Lancia", "body_style": None},
        ],
        "variants": [
            {
                "variant_key": "it-fiat-panda.a",
                "vehicle_key": "it-fiat-panda",
                "external_references": refs,
            },
            {
                "variant_key": "it-lancia-y.a",
                "vehicle_key": "it-lancia-y",
                "external_references": refs,
            },
        ],
    }
    fresh = {
        "vehicles": [{"canonical_key": "it-fiat-600", "make": "FIAT"}],
        "variants": [
            {
                "variant_key": "it-fiat-600.a",
                "vehicle_key": "it-fiat-600",
                "external_references": list(reversed(refs)),
            },
        ],
    }
    report = {"identity_review": []}

    held = open_data._held_back(previous, fresh, {}, report)

    assert held == {"it-fiat-600.a"}
    assert report["identity_review"] == [
        {
            "variant_key": "it-fiat-600.a",
            "published_variant_key": "it-fiat-panda.a",
            "reason": "approval_published_under_other_model",
        }
    ]


def test_a_value_may_return_to_an_earlier_observation(run, later):
    a, _ = open_data.build_cars(run, NAMES)
    b, _ = open_data.build_cars(later, NAMES)
    ab, _ = open_data.continue_bundle(a, b)

    aba, update = open_data.continue_bundle(ab, a)

    CatalogV2.model_validate(aba)
    assert [r["to"] for r in update["revised"]] == ["365"]
    returned = aba["decisions"][-1]
    assert returned["supersedes_id"] == ab["decisions"][-1]["id"]
    (first_length,) = [
        d
        for d in a["decisions"]
        if d["metric"] == "length_mm" and d["variant_key"] == returned["variant_key"]
    ]
    assert (
        returned["selected_observation_id"] == first_length["selected_observation_id"]
    )
    assert returned["id"] != first_length["id"]
    # The observation is kept once: it is immutable evidence, not a new fact.
    assert aba["observations"] == ab["observations"]
    assert open_data.coverage(aba) == open_data.coverage(ab)
    # And back again: B's observation and every decision stay unique.
    abab, _ = open_data.continue_bundle(aba, b)
    CatalogV2.model_validate(abab)
    assert len(abab["decisions"]) == len(aba["decisions"]) + 1


def test_a_changed_observation_under_a_published_id_is_refused(run):
    a, _ = open_data.build_cars(run, NAMES)
    changed = copy.deepcopy(a)
    (observation,) = [
        o
        for o in changed["observations"]
        if o["metric"] == "length_mm" and ".petrol-h." in o["variant_key"]
    ]
    observation.update(value_min="3700", value_max="3700", raw_value="370")

    with pytest.raises(open_data.OpenDataError, match="bump the builder VERSION"):
        open_data.continue_bundle(a, changed)



def test_redirects_stay_on_https_and_approved_hosts():
    script = load_script()
    handler = script.ApprovedRedirects()
    request = urllib.request.Request("https://opendata.rdw.nl/resource/a.json")
    for target in (
        "http://opendata.rdw.nl/resource/a.json",
        "https://attacker.example/a.json",
        "https://opendata.rdw.nl.attacker.example/a.json",
        "file:///etc/passwd",
    ):
        with pytest.raises(script.UnsafeResponse):
            handler.redirect_request(request, None, 302, "Found", {}, target)
    allowed = handler.redirect_request(
        request, None, 302, "Found", {}, "https://motospecdb.com/api/v1/bikes.json"
    )
    assert allowed.full_url == "https://motospecdb.com/api/v1/bikes.json"
    assert script.ALLOWED_HOSTS == {
        "co2cars.apps.eea.europa.eu",
        "opendata.rdw.nl",
        "motospecdb.com",
    }


class FakeResponse(io.BytesIO):
    def __init__(self, data, url, headers=None):
        super().__init__(data)
        self.url, self.headers = url, headers or {}

    def geturl(self):
        return self.url


class FakeOpener:
    def __init__(self, response):
        self.response, self.calls = response, 0

    def open(self, request, timeout):
        self.calls += 1
        return self.response


def test_http_get_caps_the_body_and_checks_the_final_address(monkeypatch):
    script = load_script()
    monkeypatch.setattr(script.time, "sleep", lambda seconds: None)
    url = "https://opendata.rdw.nl/resource/a.json"

    handlers = []

    def get(response, limit=None):
        opener = FakeOpener(response)

        def build_opener(*given):
            handlers[:] = given
            return opener

        monkeypatch.setattr(urllib.request, "build_opener", build_opener)
        if limit is not None:
            monkeypatch.setattr(script, "MAX_RESPONSE_BYTES", limit)
        return opener, lambda: script.http_get(url)

    _, call = get(FakeResponse(b"[1]", url))
    assert call() == b"[1]"
    # Redirects are followed only through the handler that checks each address.
    redirects = [h for h in handlers if isinstance(h, urllib.request.HTTPRedirectHandler)]
    assert [type(h) for h in redirects] == [script.ApprovedRedirects]
    opener, call = get(FakeResponse(b"x" * 11, url), limit=10)
    with pytest.raises(script.UnsafeResponse, match="exceeds"):
        call()
    assert opener.calls == 1  # never retried
    _, call = get(FakeResponse(b"[]", url, {"Content-Length": "999"}), limit=10)
    with pytest.raises(script.UnsafeResponse, match="declares"):
        call()
    _, call = get(FakeResponse(b"[]", "http://opendata.rdw.nl/resource/a.json"))
    with pytest.raises(script.UnsafeResponse):
        call()
    with pytest.raises(script.UnsafeResponse):
        script.http_get("http://opendata.rdw.nl/resource/a.json")


def test_previous_must_hold_a_published_bundle(run, tmp_path, capsys):
    assert cli_build(tmp_path, run.root, NAMES, previous=tmp_path / "missing") == 1
    assert "not a run folder" in capsys.readouterr().err
    (tmp_path / "empty-run").mkdir()
    assert cli_build(tmp_path, run.root, NAMES, previous=tmp_path / "empty-run") == 1
    assert "holds no" in capsys.readouterr().err
    assert not (run.root / "cars.catalog-v2.json").exists()


def test_a_rebuild_without_cars_removes_the_obsolete_car_bundle(run, tmp_path):
    assert cli_build(tmp_path, run.root, NAMES) == 0
    assert (run.root / "cars.catalog-v2.json").exists()

    assert cli_build(tmp_path, run.root, {"families": []}) == 0

    assert not (run.root / "cars.catalog-v2.json").exists()
    assert (run.root / "two-wheelers.catalog-v2.json").exists()
    assert not list(run.root.glob(".*.tmp"))
