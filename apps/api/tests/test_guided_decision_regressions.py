from datetime import datetime, timezone
from typing import get_args
from uuid import UUID

import pytest

from app.catalog.contract import BodyStyle
from app.schemas.advisor import AdvisorPriority
from app.schemas.guided_decisions import DecisionProfile
from app.services.guided_decisions.engine import process_guided_decision_turn
from app.services.guided_decisions.interpreter import extract_profile_updates
from app.services.guided_decisions.questions import (
    BODY_STYLE_OPTIONS,
    PRIORITY_OPTIONS,
    QUESTION_DEFINITIONS,
    next_question,
)
from conftest import (
    GUIDED_AS_OF,
    CandidateAdvisorRepository,
    EmptyAdvisorRepository,
    complete_guided_profile,
    decision_fact,
)

AS_OF = datetime(2026, 9, 7, tzinfo=timezone.utc)
DECISION_ID = UUID("60000000-0000-4000-8000-000000000001")


@pytest.mark.parametrize(
    "key,answer,value",
    [
        ("budget_eur", "25000", 25000),
        ("annual_km", "12000", 12000),
        ("children_count", "2", 2),
        ("children_count", "due", 2),
        ("children_count", "zero", 0),
        ("passengers_usual", "2", 2),
        ("passengers_usual", "due", 2),
        ("automatic_required", "sì", True),
        ("automatic_required", "no", False),
        ("parking", "sì", "garage"),
        ("parking", "no", "none"),
        ("primary_use", "città", "city"),
        ("condition", "entrambe", "any"),
        ("category", "utilitaria", "city_car"),
        ("preferred_fuel_type", "benzina", "petrol"),
        ("priorities", "spazio e consumi", ["space", "running_cost"]),
        ("usage", "famiglia", ["family"]),
        ("usage", "famiglia e autostrada", ["family", "highway"]),
        *[
            (key, "2500", 2500)
            for key in QUESTION_DEFINITIONS
            if key.startswith("garage.")
        ],
        *[
            (key, option, [option] if q.question.type == "multi_select" else option)
            for key, q in QUESTION_DEFINITIONS.items()
            if key != "constraint_modes" and q.question.constraints
            for option in q.question.constraints.options
        ],
    ],
)
def test_short_answer_advances_active_question(key, answer, value):
    profile = complete_guided_profile()
    profile.parking = decision_fact("garage")
    for name in type(profile.garage).model_fields:
        setattr(profile.garage, name, decision_fact(5000))
    target = profile.garage if key.startswith("garage.") else profile
    setattr(target, key.split(".")[-1], None)
    assert next_question(profile).id == key

    result = process_guided_decision_turn(
        decision_id=DECISION_ID,
        profile_version=2,
        current_profile=profile,
        message=answer,
        advisor_repository=EmptyAdvisorRepository(),
        as_of=AS_OF,
    )
    target = result.decision_profile.garage if key.startswith("garage.") else result.decision_profile
    assert getattr(target, key.split(".")[-1]).value == value
    assert key in result.updated_fields
    assert (
        result.next_question is None or result.next_question.id != key
    )
    DecisionProfile.model_validate_json(result.decision_profile.model_dump_json())


@pytest.mark.parametrize(
    "answer",
    [
        "nessuno",
        "nessun vincolo obbligatorio",
        "nessun vincolo",
        "nessuna preferenza obbligatoria",
        "tutti morbidi",
        "none",
    ],
)
def test_no_hard_constraints_is_explicit_and_round_trips(answer):
    original = complete_guided_profile()
    profile, updated = extract_profile_updates(
        answer,
        original,
        expected_question_id="constraint_modes",
        captured_at=AS_OF,
    )
    assert profile.constraint_modes_confirmed.value is True
    assert all(
        value == "soft" for value in profile.constraint_modes.model_dump().values()
    )
    assert "constraint_modes_confirmed" in updated
    assert profile.parking == original.parking
    restored = DecisionProfile.model_validate_json(profile.model_dump_json())
    assert next_question(restored) is None
    assert DecisionProfile().constraint_modes_confirmed is None


@pytest.mark.parametrize(
    "raw,value",
    [
        ("12,5k", 12500),
        ("12.5k", 12500),
        ("2,5k", 2500),
        ("12k", 12000),
        ("12 mila", 12000),
        ("12,5 mila", 12500),
        ("12.500", 12500),
        ("12,500", 12500),
        ("12 500", 12500),
    ],
)
@pytest.mark.parametrize(
    "key,template",
    [
        ("budget_eur", "{}"),
        ("annual_km", "{}"),
        ("budget_eur", "budget {} euro"),
        ("annual_km", "{} km annui"),
    ],
)
def test_quantities_preserve_decimal_multiplier(key, template, raw, value):
    profile, _ = extract_profile_updates(
        template.format(raw),
        DecisionProfile(),
        expected_question_id=key,
        captured_at=AS_OF,
    )
    assert getattr(profile, key).value == value


def test_no_hard_constraints_survives_api_get_and_new_session(guided_client):
    client, repository = guided_client
    created = client.post(
        "/guided-decisions", json={"message": "SUV per la famiglia, budget 35000 euro"}
    ).json()
    repository.record = repository.record.model_copy(
        update={"decision_profile": complete_guided_profile()}
    )
    response = client.post(
        f"/guided-decisions/{created['decisionId']}/turns",
        json={"message": "nessuno", "expectedProfileVersion": 1},
    )
    assert response.status_code == 200
    assert response.json()["nextQuestion"] is None
    fetched = client.get(f"/guided-decisions/{created['decisionId']}").json()
    assert fetched["decisionProfile"]["constraintModesConfirmed"]["value"] is True
    fresh = client.post(
        "/guided-decisions", json={"message": "SUV per la famiglia, budget 35000 euro"}
    ).json()
    assert fresh["decisionProfile"]["constraintModesConfirmed"] is None


@pytest.mark.parametrize(
    "answer", ["budget", "body_style", "fuel_type", "transmission", "garage"]
)
def test_each_hard_constraint_option_completes_question(answer):
    profile, _ = extract_profile_updates(
        answer,
        complete_guided_profile(),
        expected_question_id="constraint_modes",
        captured_at=AS_OF,
    )
    assert getattr(profile.constraint_modes, answer) == "hard"
    assert profile.constraint_modes_confirmed.value is True
    assert next_question(profile) is None


def test_no_constraints_can_clear_previous_hard_modes():
    profile = complete_guided_profile()
    profile.constraint_modes.budget = "hard"
    profile.constraint_modes.transmission = "hard"
    updated, _ = extract_profile_updates(
        "nessuno",
        profile,
        expected_question_id="constraint_modes",
        captured_at=AS_OF,
    )
    assert all(
        mode == "soft" for mode in updated.constraint_modes.model_dump().values()
    )
    assert updated.constraint_modes_confirmed.value is True


@pytest.mark.parametrize(
    "key,answer",
    [
        ("annual_km", "0"),
        ("budget_eur", "0"),
        ("passengers_usual", "0"),
        ("children_count", "-1"),
        ("automatic_required", "forse"),
        ("constraint_modes", "non so"),
    ],
)
def test_invalid_short_answers_do_not_complete_question(key, answer):
    profile, fields = extract_profile_updates(
        answer,
        DecisionProfile(),
        expected_question_id=key,
        captured_at=AS_OF,
    )
    assert profile == DecisionProfile()
    assert fields == []


def _extract(message, expected_question_id=None):
    profile, _ = extract_profile_updates(
        message,
        DecisionProfile(),
        expected_question_id=expected_question_id,
        captured_at=AS_OF,
    )
    return profile


@pytest.mark.parametrize(
    "message,budget",
    [
        ("Cerco una SUV usata con massimo 80.000 km, budget 20000 euro", 20_000),
        ("faccio fino a 15.000 km all'anno", None),
        ("budget 18.500,50 euro", 18_501),
        ("massimo 25.000 euro", 25_000),
    ],
)
def test_budget_ignores_distances_and_reads_italian_decimals(message, budget):
    profile = _extract(message)
    assert (profile.budget_eur.value if profile.budget_eur else None) == budget


def test_budget_answer_with_italian_decimals_is_not_inflated():
    assert _extract("25.000,00", "budget_eur").budget_eur.value == 25_000


def test_mileage_limit_and_yearly_distance_stay_separate():
    profile = _extract("faccio fino a 15.000 km all'anno")
    assert profile.annual_km.value == 15_000


@pytest.mark.parametrize(
    "message,expected",
    [
        ("non voglio il cambio automatico, solo manuale", False),
        ("niente automatico", False),
        ("solo cambio automatico", True),
        ("cambio automatico obbligatorio", True),
        ("automatico, e solo benzina", None),
    ],
)
def test_automatic_requirement_respects_negation(message, expected):
    profile = _extract(message)
    value = profile.automatic_required.value if profile.automatic_required else None
    assert value == expected


def test_zero_yearly_distance_is_not_recorded():
    assert _extract("0 km all'anno").annual_km is None


@pytest.mark.parametrize(
    "answer,millimetres",
    [("2,50", 2_500), ("250", 2_500), ("2500", 2_500), ("2,5 m", 2_500), ("250 cm", 2_500)],
)
def test_garage_answers_read_metres_centimetres_and_millimetres(answer, millimetres):
    profile = _extract(answer, "garage.useful_width_mm")
    assert profile.garage.useful_width_mm.value == millimetres


def test_garage_answer_below_question_minimum_is_rejected():
    assert _extract("500 mm", "garage.useful_width_mm").garage.useful_width_mm is None


@pytest.mark.parametrize(
    "message,expected",
    [
        ("preferisco spazio, poi consumi, infine prezzo", ["space", "running_cost", "price"]),
        ("prezzo, consumi e spazio", ["price", "running_cost", "space"]),
    ],
)
def test_priorities_keep_the_order_the_user_wrote(message, expected):
    assert _extract(message, "priorities").priorities.value == expected


def _with_garage(profile, parking):
    profile.parking = decision_fact(parking)
    for field in ("useful_length_mm", "useful_width_mm", "useful_height_mm",
                  "door_width_mm", "door_height_mm"):
        setattr(profile.garage, field, decision_fact(2_500))
    return profile


def _preview_garage_fit(parking):
    result = process_guided_decision_turn(
        decision_id=DECISION_ID,
        profile_version=1,
        current_profile=_with_garage(complete_guided_profile(), parking),
        message="ok",
        advisor_repository=CandidateAdvisorRepository(),
        as_of=GUIDED_AS_OF,
    )
    (item,) = [item for group in result.preview_ranking.groups for item in group.items]
    return item.evidence["assessments"]["garage_fit"]


def test_garage_dimensions_only_apply_while_parking_in_a_garage():
    assert "request.garage" not in _preview_garage_fit("garage")["missing_data"]
    assert _preview_garage_fit("outdoor_space")["missing_data"] == ["request.garage"]


def test_family_primary_use_makes_children_question_applicable():
    definition = QUESTION_DEFINITIONS["children_count"]
    profile = DecisionProfile(primary_use=decision_fact("family"))
    assert definition.is_applicable(profile)
    assert not definition.is_applicable(DecisionProfile(primary_use=decision_fact("city")))


def test_hand_ordered_options_are_schema_values():
    assert sorted(BODY_STYLE_OPTIONS) == sorted(get_args(BodyStyle))
    assert set(PRIORITY_OPTIONS) <= set(get_args(AdvisorPriority))


def test_contextual_number_answer_above_the_question_maximum_is_ignored():
    for key in ("budget_eur", "annual_km"):
        maximum = QUESTION_DEFINITIONS[key].question.constraints.maximum
        _, fields = extract_profile_updates(
            str(int(maximum) + 1), DecisionProfile(),
            expected_question_id=key, captured_at=AS_OF,
        )
        assert key not in fields


@pytest.mark.parametrize(
    "message,expected",
    [
        ("guido soprattutto in extraurbano", ["highway"]),
        ("uso urbano e autostrada", ["city", "highway"]),
        ("tragitti brevi e trasporto merci", ["city", "work"]),
    ],
)
def test_usage_matches_whole_terms(message, expected):
    assert _extract(message).usage.value == expected
