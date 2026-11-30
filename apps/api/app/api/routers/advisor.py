from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends

from app.api.dependencies import (
    get_advisor_repository,
    get_clock,
    get_vehicles_repository,
    require_internal_routes,
)
from app.repositories.advisor import AdvisorRepository
from app.repositories.vehicles import VehiclesRepository
from app.schemas.advisor import (
    AdvisorRecommendationRequest,
    AdvisorRecommendationResponse,
    ModelAnalysisRequest,
    ModelAnalysisResponse,
)
from app.services.advisor.model_analysis import build_model_analysis
from app.services.advisor.policy import SCORING_VERSION
from app.services.advisor.scoring import build_assumptions, score_recommendations
from app.schemas.vehicles import VehicleResolveRequest
from app.services.vehicles.resolver import resolve_vehicle_query


router = APIRouter(prefix="/advisor", tags=["advisor"])


@router.post(
    "/recommendations",
    response_model=AdvisorRecommendationResponse,
    dependencies=[Depends(require_internal_routes)],
)
def create_recommendations(
    request: AdvisorRecommendationRequest,
    repository: Annotated[AdvisorRepository, Depends(get_advisor_repository)],
    as_of: Annotated[datetime, Depends(get_clock)],
) -> AdvisorRecommendationResponse:
    candidates = repository.list_candidates(as_of=as_of)
    repository_exclusions = repository.count_excluded_candidates(as_of=as_of)
    result = score_recommendations(
        request,
        candidates,
        as_of=as_of,
        initial_excluded_counts=repository_exclusions,
    )
    assumptions = build_assumptions(request)
    run_id = repository.record_run(
        request, result, assumptions=assumptions, as_of=as_of
    )

    return AdvisorRecommendationResponse(
        run_id=run_id,
        scoring_version=SCORING_VERSION,
        assumptions=assumptions,
        excluded_counts_by_reason=result.excluded_counts_by_reason,
        groups=result.groups,
        insufficient_data_counts_by_reason=result.insufficient_data_counts_by_reason,
    )


@router.post("/model-analysis", response_model=ModelAnalysisResponse)
def create_model_analysis(
    request: ModelAnalysisRequest,
    advisor_repository: Annotated[
        AdvisorRepository,
        Depends(get_advisor_repository),
    ],
    vehicles_repository: Annotated[
        VehiclesRepository,
        Depends(get_vehicles_repository),
    ],
    as_of: Annotated[datetime, Depends(get_clock)],
) -> ModelAnalysisResponse:
    resolve_response = None
    if request.vehicle_id is None and request.query is not None:
        resolve_request = VehicleResolveRequest(
            query=request.query,
            market=request.market,
            model_year=request.model_year,
            fuel_type=request.fuel_type,
            body_style=request.body_style,
        )
        # Model Analysis is a car flow: a query must never resolve to a two-wheeler.
        car_candidates = [
            row
            for row in vehicles_repository.list_resolve_candidates(
                resolve_request.market
            )
            if (row.get("vehicle_type") or "car") == "car"
        ]
        resolve_response = resolve_vehicle_query(resolve_request, car_candidates)

    return build_model_analysis(
        request,
        advisor_repository.list_model_analysis_candidates(as_of=as_of),
        resolve_response,
        as_of=as_of,
    )
