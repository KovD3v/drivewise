"""Observation and decision IDs hash the proposal dump: pin both byte for byte."""

from uuid import NAMESPACE_URL, uuid5

import pytest

from app.ingestion.catalog_v2 import DecisionProposal
from app.ingestion.scraping import encoded, digest, proposal_observation
from app.ingestion.scraping_contract import ObservationProposal

SNAP = "8a1f7c3e-0000-5000-8000-000000000001"
CTX = {"market": "IT", "valid_from": "2020-07-10", "valid_to": "2021-01-01"}
GOLDEN_OBSERVATIONS = [
    # Power printed in CV, normalized to kW.
    {
        "snapshot_id": SNAP,
        "variant_key": "yaris-active",
        "metric": "engine_power_kw",
        "raw_value": "68",
        "raw_unit": "CV",
        "value_min": "50.013915",
        "value_max": "50.013915",
        "unit": "kW",
        "context": CTX,
        "evidence_excerpt": "Potenza: 68 CV",
        "evidence_locator": "markdown line 3",
    },
    # A km/l range converted to l/100km, with its procedure and cycle.
    {
        "snapshot_id": SNAP,
        "variant_key": "yaris-active",
        "metric": "liquid_consumption_l_100km",
        "raw_value": "20,0 - 25,0",
        "raw_unit": "km/l",
        "value_min": "4",
        "value_max": "5",
        "unit": "l/100km",
        "context": {**CTX, "procedure": "WLTP", "cycle": "combined"},
        "evidence_excerpt": "Consumo WLTP: 20,0 - 25,0 km/l",
        "evidence_locator": "markdown line 4",
    },
    # An unresolved count with candidate variants and no raw unit.
    {
        "snapshot_id": SNAP,
        "variant_key": None,
        "candidate_variant_keys": ["yaris-active", "yaris-style"],
        "metric": "seats",
        "raw_value": "5",
        "raw_unit": None,
        "value_min": 5,
        "value_max": 5,
        "unit": "count",
        "context": {"market": "IT"},
        "evidence_excerpt": "Posti: 5",
        "evidence_locator": "markdown line 5",
    },
    # Litres printed as `litri`, with its method and seating configuration.
    {
        "snapshot_id": SNAP,
        "variant_key": "yaris-active",
        "metric": "cargo_volume_liters",
        "raw_value": "286",
        "raw_unit": "litri",
        "value_min": "286",
        "value_max": "286",
        "unit": "l",
        "context": {**CTX, "method": "VDA", "seating_configuration": "5 seats up"},
        "evidence_excerpt": "Bagagliaio (VDA): 286 litri",
        "evidence_locator": "markdown line 6",
    },
    # Dotted thousands are accepted in millimetres.
    {
        "snapshot_id": SNAP,
        "variant_key": "yaris-active",
        "metric": "length_mm",
        "raw_value": "3.940",
        "raw_unit": "mm",
        "value_min": "3940",
        "value_max": "3940",
        "unit": "mm",
        "context": CTX,
        "evidence_excerpt": "Lunghezza: 3.940 mm",
        "evidence_locator": "markdown line 7",
    },
    # Battery energy in Wh, normalized to kWh.
    {
        "snapshot_id": SNAP,
        "variant_key": "yaris-active",
        "metric": "battery_gross_kwh",
        "raw_value": "760",
        "raw_unit": "Wh",
        "value_min": "0.76",
        "value_max": "0.76",
        "unit": "kWh",
        "context": CTX,
        "evidence_excerpt": "Batteria: 760 Wh",
        "evidence_locator": "markdown line 8",
    },
    # A VAT-inclusive list price.
    {
        "snapshot_id": SNAP,
        "variant_key": "yaris-active",
        "metric": "list_price_eur",
        "raw_value": "25.900",
        "raw_unit": "EUR",
        "value_min": "25900",
        "value_max": "25900",
        "unit": "EUR",
        "context": CTX,
        "evidence_excerpt": "Active 25.900 EUR",
        "evidence_locator": "markdown line 9",
        "list_price": {
            "printed_amount_eur": "25900",
            "printed_basis": "incl_vat",
            "trim_label": "Active",
            "price_list_valid_from": "2020-07-10",
        },
    },
    # A list price printed without VAT.
    {
        "snapshot_id": SNAP,
        "variant_key": "yaris-style",
        "metric": "list_price_eur",
        "raw_value": "20.000,50",
        "raw_unit": "€",
        "value_min": "24400.61",
        "value_max": "24400.61",
        "unit": "EUR",
        "context": CTX,
        "evidence_excerpt": "Style € 20.000,50 IVA esclusa",
        "evidence_locator": "markdown line 10",
        "list_price": {
            "printed_amount_eur": "20000.50",
            "printed_basis": "excl_vat",
            "vat_rate_percent": "22",
            "trim_label": "Style",
            "price_list_valid_from": "2020-07-10",
        },
    },
]
OBS_ID = "5b0c2f4e-0000-5000-8000-000000000002"
GOLDEN_DECISIONS = [
    {
        "variant_key": "yaris-active",
        "metric": "engine_power_kw",
        "context": CTX,
        "status": "verified",
        "selected_observation_id": OBS_ID,
        "evidence_ids": [OBS_ID],
        "reason": "Re-read the primary document.",
    },
    {
        "variant_key": "yaris-active",
        "metric": "mass_kg",
        "context": CTX,
        "status": "unknown",
        "reason": "No mass definition is printed.",
    },
    {
        "variant_key": "yaris-active",
        "metric": "cylinders",
        "context": {"market": "IT"},
        "status": "not_applicable",
        "reason": "Battery electric.",
    },
]

OBSERVATION_DUMPS = [
    (
        '{"candidate_variant_keys": [], "context": {"battery_condition": null, "configuration_key": null, "cycle": null, "market": "IT", "method": null, "procedure": null, "seating_configuration": null, "valid_from": "2020-07-10", "valid_to": "2021-01-01"}, "evidence_excerpt": "Potenza: 68 CV", "evidence_locator": "markdown line 3", "metric": "engine_power_kw", "raw_unit": "CV", "raw_value": "68", "snapshot_id": "8a1f7c3e-0000-5000-8000-000000000001", "unit": "kW", "value_max": "50.013915", "value_min": "50.013915", "variant_key": "yaris-active"}',
        "1c3bc6f3-9676-532f-82d0-b296a28c04fc",
    ),
    (
        '{"candidate_variant_keys": [], "context": {"battery_condition": null, "configuration_key": null, "cycle": "combined", "market": "IT", "method": null, "procedure": "WLTP", "seating_configuration": null, "valid_from": "2020-07-10", "valid_to": "2021-01-01"}, "evidence_excerpt": "Consumo WLTP: 20,0 - 25,0 km/l", "evidence_locator": "markdown line 4", "metric": "liquid_consumption_l_100km", "raw_unit": "km/l", "raw_value": "20,0 - 25,0", "snapshot_id": "8a1f7c3e-0000-5000-8000-000000000001", "unit": "l/100km", "value_max": "5", "value_min": "4", "variant_key": "yaris-active"}',
        "e057d2dd-7a1b-526d-b8a3-a6cdc10ff6ab",
    ),
    (
        '{"candidate_variant_keys": ["yaris-active", "yaris-style"], "context": {"battery_condition": null, "configuration_key": null, "cycle": null, "market": "IT", "method": null, "procedure": null, "seating_configuration": null, "valid_from": null, "valid_to": null}, "evidence_excerpt": "Posti: 5", "evidence_locator": "markdown line 5", "metric": "seats", "raw_unit": null, "raw_value": "5", "snapshot_id": "8a1f7c3e-0000-5000-8000-000000000001", "unit": "count", "value_max": "5", "value_min": "5", "variant_key": null}',
        "175c9821-fb2b-5284-a4be-7c8a11a1237f",
    ),
    (
        '{"candidate_variant_keys": [], "context": {"battery_condition": null, "configuration_key": null, "cycle": null, "market": "IT", "method": "VDA", "procedure": null, "seating_configuration": "5 seats up", "valid_from": "2020-07-10", "valid_to": "2021-01-01"}, "evidence_excerpt": "Bagagliaio (VDA): 286 litri", "evidence_locator": "markdown line 6", "metric": "cargo_volume_liters", "raw_unit": "litri", "raw_value": "286", "snapshot_id": "8a1f7c3e-0000-5000-8000-000000000001", "unit": "l", "value_max": "286", "value_min": "286", "variant_key": "yaris-active"}',
        "74e8316d-30cd-5e44-9b92-e16b06252f7f",
    ),
    (
        '{"candidate_variant_keys": [], "context": {"battery_condition": null, "configuration_key": null, "cycle": null, "market": "IT", "method": null, "procedure": null, "seating_configuration": null, "valid_from": "2020-07-10", "valid_to": "2021-01-01"}, "evidence_excerpt": "Lunghezza: 3.940 mm", "evidence_locator": "markdown line 7", "metric": "length_mm", "raw_unit": "mm", "raw_value": "3.940", "snapshot_id": "8a1f7c3e-0000-5000-8000-000000000001", "unit": "mm", "value_max": "3940", "value_min": "3940", "variant_key": "yaris-active"}',
        "fd861d6b-912a-5f7d-bbaa-3a6d65279655",
    ),
    (
        '{"candidate_variant_keys": [], "context": {"battery_condition": null, "configuration_key": null, "cycle": null, "market": "IT", "method": null, "procedure": null, "seating_configuration": null, "valid_from": "2020-07-10", "valid_to": "2021-01-01"}, "evidence_excerpt": "Batteria: 760 Wh", "evidence_locator": "markdown line 8", "metric": "battery_gross_kwh", "raw_unit": "Wh", "raw_value": "760", "snapshot_id": "8a1f7c3e-0000-5000-8000-000000000001", "unit": "kWh", "value_max": "0.76", "value_min": "0.76", "variant_key": "yaris-active"}',
        "ea0952ae-eeeb-54ab-bfdb-19dda328edcf",
    ),
    (
        '{"candidate_variant_keys": [], "context": {"battery_condition": null, "configuration_key": null, "cycle": null, "market": "IT", "method": null, "procedure": null, "seating_configuration": null, "valid_from": "2020-07-10", "valid_to": "2021-01-01"}, "evidence_excerpt": "Active 25.900 EUR", "evidence_locator": "markdown line 9", "list_price": {"price_list_valid_from": "2020-07-10", "printed_amount_eur": "25900", "printed_basis": "incl_vat", "substitute_note": null, "trim_label": "Active", "vat_rate_percent": null}, "metric": "list_price_eur", "raw_unit": "EUR", "raw_value": "25.900", "snapshot_id": "8a1f7c3e-0000-5000-8000-000000000001", "unit": "EUR", "value_max": "25900", "value_min": "25900", "variant_key": "yaris-active"}',
        "f9305f95-b5af-5b35-b91d-bb3ee7908512",
    ),
    (
        '{"candidate_variant_keys": [], "context": {"battery_condition": null, "configuration_key": null, "cycle": null, "market": "IT", "method": null, "procedure": null, "seating_configuration": null, "valid_from": "2020-07-10", "valid_to": "2021-01-01"}, "evidence_excerpt": "Style € 20.000,50 IVA esclusa", "evidence_locator": "markdown line 10", "list_price": {"price_list_valid_from": "2020-07-10", "printed_amount_eur": "20000.50", "printed_basis": "excl_vat", "substitute_note": null, "trim_label": "Style", "vat_rate_percent": "22"}, "metric": "list_price_eur", "raw_unit": "€", "raw_value": "20.000,50", "snapshot_id": "8a1f7c3e-0000-5000-8000-000000000001", "unit": "EUR", "value_max": "24400.61", "value_min": "24400.61", "variant_key": "yaris-style"}',
        "9fd9451e-968d-5f55-a2bc-a0f6b326d592",
    ),
]
DECISION_DUMPS = [
    (
        '{"context": {"battery_condition": null, "configuration_key": null, "cycle": null, "market": "IT", "method": null, "procedure": null, "seating_configuration": null, "valid_from": "2020-07-10", "valid_to": "2021-01-01"}, "evidence_ids": ["5b0c2f4e-0000-5000-8000-000000000002"], "metric": "engine_power_kw", "reason": "Re-read the primary document.", "selected_observation_id": "5b0c2f4e-0000-5000-8000-000000000002", "status": "verified", "variant_key": "yaris-active"}',
        "d50277de-c5c0-559a-8e2d-400619e1f9a0",
    ),
    (
        '{"context": {"battery_condition": null, "configuration_key": null, "cycle": null, "market": "IT", "method": null, "procedure": null, "seating_configuration": null, "valid_from": "2020-07-10", "valid_to": "2021-01-01"}, "evidence_ids": [], "metric": "mass_kg", "reason": "No mass definition is printed.", "selected_observation_id": null, "status": "unknown", "variant_key": "yaris-active"}',
        "3ae127c1-c08a-5c86-b647-6993ec497f6a",
    ),
    (
        '{"context": {"battery_condition": null, "configuration_key": null, "cycle": null, "market": "IT", "method": null, "procedure": null, "seating_configuration": null, "valid_from": null, "valid_to": null}, "evidence_ids": [], "metric": "cylinders", "reason": "Battery electric.", "selected_observation_id": null, "status": "not_applicable", "variant_key": "yaris-active"}',
        "6bc9818a-4f89-5560-9693-f57508005f2a",
    ),
]


@pytest.mark.parametrize(
    ("proposal", "expected"), zip(GOLDEN_OBSERVATIONS, OBSERVATION_DUMPS)
)
def test_observation_dump_and_id_are_stable(proposal, expected):
    observation = ObservationProposal.model_validate(proposal)
    dump, observation_id = expected

    assert encoded(observation.model_dump(mode="json")).decode() == dump
    assert str(proposal_observation(observation).id) == observation_id


@pytest.mark.parametrize(
    ("proposal", "expected"), zip(GOLDEN_DECISIONS, DECISION_DUMPS)
)
def test_decision_dump_and_id_are_stable(proposal, expected):
    values = DecisionProposal.model_validate(proposal).model_dump(mode="json")
    dump, decision_id = expected

    assert encoded(values).decode() == dump
    # The collector derives decision IDs from its run ID and this dump.
    assert str(uuid5(NAMESPACE_URL, "golden-run" + digest(values))) == decision_id
