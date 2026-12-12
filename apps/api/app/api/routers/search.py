from typing import Annotated

from fastapi import APIRouter, Depends

from app.api.dependencies import get_documents_repository, require_internal_routes
from app.repositories.documents import DocumentsRepository
from app.schemas.search import DocumentSearchRequest, DocumentSearchResponse
from app.services.search.documents import search_documents as run_search


router = APIRouter(
    prefix="/search",
    tags=["search"],
    dependencies=[Depends(require_internal_routes)],
)


@router.post(
    "/documents",
    response_model=DocumentSearchResponse,
    response_model_exclude_none=True,
)
def search_documents(
    request: DocumentSearchRequest,
    repository: Annotated[DocumentsRepository, Depends(get_documents_repository)],
) -> dict:
    return run_search(request, repository)
