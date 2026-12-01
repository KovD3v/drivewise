from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, get_args

from app.catalog.contract import BodyStyle, FuelType
from app.schemas.advisor import (
    MAX_ANNUAL_KM,
    MAX_PRICE_EUR,
    AdvisorCondition,
    AdvisorConstraintModes,
    AdvisorPriority,
)
from app.schemas.guided_decisions import (
    DecisionProfile,
    MissingInformation,
    NextQuestion,
    ParkingType,
    QuestionConstraints,
)
from app.services.advisor.policy import PrimaryUse
from app.services.advisor.scoring import PREFERENCE_WEIGHTS
from app.services.guided_decisions.garage import parks_in_garage


@dataclass(frozen=True)
class QuestionDefinition:
    priority: float
    completion_weight: float
    affects: tuple[str, ...]
    question: NextQuestion
    is_answered: Callable[[DecisionProfile], bool]
    is_applicable: Callable[[DecisionProfile], bool] = lambda _profile: True
    # A count answer is a bare number or an Italian number word, never a quantity with a unit.
    is_count: bool = False


# Display order of the category options; the frontend renders options in this order.
BODY_STYLE_OPTIONS: tuple[BodyStyle, ...] = (
    "city_car",
    "small_hatchback",
    "hatchback",
    "crossover",
    "suv",
    "sedan",
    "wagon",
    "mpv",
    "van",
)
PRIORITY_OPTIONS: tuple[AdvisorPriority, ...] = (
    "price",
    "efficiency_range",
    "space",
    "running_cost",
)


def _has(field_name: str) -> Callable[[DecisionProfile], bool]:
    return lambda profile: getattr(profile, field_name) is not None


def _garage_has(field_name: str) -> Callable[[DecisionProfile], bool]:
    return lambda profile: getattr(profile.garage, field_name) is not None


def _explicit_family(profile: DecisionProfile) -> bool:
    return profile.family is not None and profile.family.value is True


def _family_use(profile: DecisionProfile) -> bool:
    """Children matter when the user says family, in words or as the primary use."""
    return _explicit_family(profile) or (
        profile.primary_use is not None and profile.primary_use.value == "family"
    )


def _explicit_profile(profile: DecisionProfile) -> bool:
    return profile.vehicle_type is not None or _explicit_family(profile)


QUESTION_DEFINITIONS = {
    definition.question.id: definition
    for definition in (
        QuestionDefinition(
            affects=("eligibility", "price_fit"),
            priority=1.0,
            completion_weight=1.0,
            question=NextQuestion(
                id="budget_eur",
                type="number",
                label="Qual è il budget massimo che vuoi considerare?",
                reason="Il budget definisce quali offerte possono entrare nel confronto.",
                constraints=QuestionConstraints(
                    minimum=1_000, maximum=MAX_PRICE_EUR, unit="EUR"
                ),
            ),
            is_answered=_has("budget_eur"),
        ),
        QuestionDefinition(
            affects=("use_case_fit", "space", "running_cost"),
            priority=0.97,
            completion_weight=0.95,
            question=NextQuestion(
                id="primary_use",
                type="single_select",
                label="Quale sarà l'uso principale del veicolo?",
                reason="L'uso principale cambia il peso di spazio, consumi e autonomia.",
                constraints=QuestionConstraints(
                    options=list(get_args(PrimaryUse))
                ),
            ),
            is_answered=_has("primary_use"),
        ),
        QuestionDefinition(
            affects=("running_cost", "efficiency_range"),
            priority=0.92,
            completion_weight=0.90,
            question=NextQuestion(
                id="annual_km",
                type="number",
                label="Quanti chilometri percorri ogni anno?",
                reason=(
                    "La percorrenza annua incide sulla scelta dell'alimentazione e "
                    "sulla stima dei costi di utilizzo."
                ),
                constraints=QuestionConstraints(
                    minimum=1, maximum=MAX_ANNUAL_KM, unit="km/year"
                ),
            ),
            is_answered=_has("annual_km"),
        ),
        QuestionDefinition(
            affects=("eligibility", "price_fit"),
            priority=0.82,
            completion_weight=0.55,
            question=NextQuestion(
                id="condition",
                type="single_select",
                label="Vuoi considerare auto nuove, usate o entrambe?",
                reason="La condizione cambia prezzi, disponibilità e controlli necessari.",
                constraints=QuestionConstraints(options=list(get_args(AdvisorCondition))),
            ),
            is_answered=_has("condition"),
        ),
        QuestionDefinition(
            affects=("use_case_fit",),
            priority=0.76,
            completion_weight=0.60,
            question=NextQuestion(
                id="category",
                type="single_select",
                label="Hai già in mente una categoria di carrozzeria?",
                reason="La categoria aiuta a restringere spazio, ingombri e tipo di utilizzo.",
                constraints=QuestionConstraints(
                    options=list(BODY_STYLE_OPTIONS)
                ),
            ),
            is_answered=_has("category"),
        ),
        QuestionDefinition(
            affects=("use_case_fit", "running_cost"),
            priority=0.68,
            completion_weight=0.40,
            question=NextQuestion(
                id="preferred_fuel_type",
                type="single_select",
                label="Hai una preferenza sull'alimentazione?",
                reason="Una preferenza esplicita può cambiare il ranking, ma resta un vincolo morbido.",
                constraints=QuestionConstraints(
                    options=list(get_args(FuelType))
                ),
            ),
            is_answered=_has("preferred_fuel_type"),
        ),
        QuestionDefinition(
            affects=("garage_compatibility", "charging_context"),
            priority=0.64,
            completion_weight=0.35,
            question=NextQuestion(
                id="parking",
                type="single_select",
                label="Dove parcheggi normalmente il veicolo?",
                reason="Garage e posto auto possono introdurre vincoli reali di ingombro e ricarica.",
                constraints=QuestionConstraints(
                    options=list(get_args(ParkingType))
                ),
            ),
            is_answered=_has("parking"),
        ),
        QuestionDefinition(
            affects=("component_weights",),
            priority=0.55,
            completion_weight=0.30,
            question=NextQuestion(
                id="priorities",
                type="multi_select",
                label="Quali aspetti vuoi privilegiare?",
                reason="Le priorità dichiarate modificano in modo trasparente i pesi del ranking.",
                constraints=QuestionConstraints(
                    options=list(PRIORITY_OPTIONS),
                    max_selections=len(PREFERENCE_WEIGHTS),
                ),
            ),
            is_answered=_has("priorities"),
        ),
        QuestionDefinition(
            affects=("use_case_fit",),
            priority=0.48,
            completion_weight=0.35,
            question=NextQuestion(
                id="usage",
                type="multi_select",
                label="In quali contesti userai normalmente il veicolo?",
                reason="Più contesti espliciti rendono il confronto meno dipendente da un solo uso.",
                constraints=QuestionConstraints(
                    options=list(get_args(PrimaryUse))
                ),
            ),
            is_answered=_has("usage"),
            is_applicable=_explicit_profile,
        ),
        QuestionDefinition(
            affects=("space", "family_fit"),
            priority=0.46,
            completion_weight=0.30,
            question=NextQuestion(
                id="children_count",
                type="number",
                label="Quanti figli viaggiano abitualmente con te?",
                reason="Il numero di bambini incide su spazio e compatibilità familiare.",
                constraints=QuestionConstraints(minimum=0, unit="children"),
            ),
            is_answered=_has("children_count"),
            is_count=True,
            is_applicable=_family_use,
        ),
        QuestionDefinition(
            affects=("space", "family_fit"),
            priority=0.45,
            completion_weight=0.30,
            question=NextQuestion(
                id="passengers_usual",
                type="number",
                label="Quante persone viaggiano normalmente insieme?",
                reason="I posti necessari sono un vincolo pratico distinto dall'uso principale.",
                constraints=QuestionConstraints(minimum=1, unit="passengers"),
            ),
            is_answered=_has("passengers_usual"),
            is_count=True,
            is_applicable=_explicit_profile,
        ),
        QuestionDefinition(
            affects=("eligibility", "powertrain_fit"),
            priority=0.43,
            completion_weight=0.25,
            question=NextQuestion(
                id="automatic_required",
                type="boolean",
                label="Il cambio automatico è obbligatorio?",
                reason="Un requisito di trasmissione può diventare un vincolo esplicito.",
            ),
            is_answered=_has("automatic_required"),
            is_applicable=_explicit_profile,
        ),
        QuestionDefinition(
            affects=("eligibility", "component_weights"),
            priority=0.40,
            completion_weight=0.20,
            question=NextQuestion(
                id="constraint_modes",
                type="multi_select",
                label="Quali preferenze vuoi trattare come vincoli rigidi?",
                reason="Separare vincoli rigidi e preferenze morbide rende il ranking trasparente.",
                constraints=QuestionConstraints(
                    options=[*AdvisorConstraintModes.model_fields, "none"]
                ),
            ),
            is_answered=lambda profile: (
                profile.constraint_modes_confirmed is not None
                and profile.constraint_modes_confirmed.value
            ) or any(
                value == "hard"
                for value in profile.constraint_modes.model_dump().values()
            ),
            is_applicable=_explicit_profile,
        ),
        QuestionDefinition(
            affects=("garage_compatibility",),
            priority=0.80,
            completion_weight=0.40,
            question=NextQuestion(
                id="garage.door_width_mm",
                type="number",
                label="Quanto è larga l'apertura del garage?",
                reason="La larghezza dell'ingresso può escludere un veicolo anche se lo spazio interno è sufficiente.",
                constraints=QuestionConstraints(minimum=1_000, unit="mm"),
            ),
            is_answered=_garage_has("door_width_mm"),
            is_applicable=parks_in_garage,
        ),
        QuestionDefinition(
            affects=("garage_compatibility",),
            priority=0.74,
            completion_weight=0.35,
            question=NextQuestion(
                id="garage.useful_width_mm",
                type="number",
                label="Qual è la larghezza utile interna del garage?",
                reason="Serve per stimare lo spazio laterale disponibile attorno al veicolo.",
                constraints=QuestionConstraints(minimum=1_000, unit="mm"),
            ),
            is_answered=_garage_has("useful_width_mm"),
            is_applicable=parks_in_garage,
        ),
        QuestionDefinition(
            affects=("garage_compatibility",),
            priority=0.72,
            completion_weight=0.35,
            question=NextQuestion(
                id="garage.useful_length_mm",
                type="number",
                label="Qual è la lunghezza utile interna del garage?",
                reason="La lunghezza utile permette di verificare l'ingombro longitudinale.",
                constraints=QuestionConstraints(minimum=1_500, unit="mm"),
            ),
            is_answered=_garage_has("useful_length_mm"),
            is_applicable=parks_in_garage,
        ),
        QuestionDefinition(
            affects=("garage_compatibility",),
            priority=0.61,
            completion_weight=0.25,
            question=NextQuestion(
                id="garage.door_height_mm",
                type="number",
                label="Quanto è alta l'apertura del garage?",
                reason="L'altezza dell'ingresso è un vincolo distinto dall'altezza interna.",
                constraints=QuestionConstraints(minimum=1_000, unit="mm"),
            ),
            is_answered=_garage_has("door_height_mm"),
            is_applicable=parks_in_garage,
        ),
        QuestionDefinition(
            affects=("garage_compatibility",),
            priority=0.50,
            completion_weight=0.20,
            question=NextQuestion(
                id="garage.useful_height_mm",
                type="number",
                label="Qual è l'altezza utile interna del garage?",
                reason="Completa la verifica geometrica dello spazio disponibile.",
                constraints=QuestionConstraints(minimum=1_000, unit="mm"),
            ),
            is_answered=_garage_has("useful_height_mm"),
            is_applicable=parks_in_garage,
        ),
    )
}


def missing_information(profile: DecisionProfile) -> list[MissingInformation]:
    missing = [
        MissingInformation(
            key=key,
            priority=definition.priority,
            reason=definition.question.reason,
            affects=list(definition.affects),
        )
        for key, definition in QUESTION_DEFINITIONS.items()
        if definition.is_applicable(profile) and not definition.is_answered(profile)
    ]
    return sorted(missing, key=lambda item: (-item.priority, item.key))


def next_question(profile: DecisionProfile) -> NextQuestion | None:
    missing = missing_information(profile)
    return QUESTION_DEFINITIONS[missing[0].key].question if missing else None


def profile_completion(profile: DecisionProfile) -> float:
    applicable = [
        definition
        for definition in QUESTION_DEFINITIONS.values()
        if definition.is_applicable(profile)
    ]
    total = sum(definition.completion_weight for definition in applicable)
    completed = sum(
        definition.completion_weight
        for definition in applicable
        if definition.is_answered(profile)
    )
    return round(completed / total, 2) if total else 0.0


def weighted_fact_confidence(profile: DecisionProfile) -> float:
    applicable = [
        (key, definition)
        for key, definition in QUESTION_DEFINITIONS.items()
        if definition.is_applicable(profile)
    ]
    total = sum(definition.completion_weight for _, definition in applicable)
    if not total:
        return 0.0

    confidence_sum = 0.0
    for key, definition in applicable:
        fact = _fact_for_key(profile, key)
        if fact is None:
            continue
        confirmation_factor = 1.0 if fact.confirmed else 0.8
        confidence_sum += (
            definition.completion_weight * fact.confidence * confirmation_factor
        )
    return confidence_sum / total


def _fact_for_key(profile: DecisionProfile, key: str):
    if key.startswith("garage."):
        return getattr(profile.garage, key.split(".", maxsplit=1)[1])
    if key == "constraint_modes":
        return profile.constraint_modes_confirmed
    return getattr(profile, key)
