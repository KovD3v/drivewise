from dataclasses import dataclass
from math import ceil, isfinite
from typing import Any, get_args
from uuid import UUID

from app.catalog.contract import DocumentType
from app.embeddings.providers import (
    EMBEDDING_DIMENSION,
    EmbeddingProvider,
    EmbeddingProviderError,
    format_pgvector,
)


DEFAULT_EMBEDDING_BATCH_LIMIT = 20
MAX_EMBEDDING_BATCH_LIMIT = 100
DOCUMENT_TYPES = frozenset(get_args(DocumentType))
DEFAULT_PREVIEW_CHARACTERS = 120


class EmbeddingPlanError(ValueError):
    pass


@dataclass(frozen=True)
class EmbeddingInputEstimate:
    character_count: int
    estimated_tokens: int
    preview: str


@dataclass(frozen=True)
class EmbeddingDocumentCandidate:
    id: UUID
    title: str
    document_type: str
    content: str
    estimated_characters: int
    estimated_tokens: int
    preview: str


@dataclass(frozen=True)
class EmbeddingBatchPlan:
    model: str
    limit: int
    document_type: str | None
    documents: tuple[EmbeddingDocumentCandidate, ...]

    @property
    def total_documents(self) -> int:
        return len(self.documents)

    @property
    def total_estimated_characters(self) -> int:
        return sum(document.estimated_characters for document in self.documents)

    @property
    def total_estimated_tokens(self) -> int:
        return sum(document.estimated_tokens for document in self.documents)


@dataclass(frozen=True)
class EmbeddingExecutionResult:
    provider_name: str
    plan: EmbeddingBatchPlan
    embedded: int
    skipped_existing: int
    write: bool
    force: bool


def validate_embedding_request(
    *, model: str, limit: int, document_type: str | None
) -> tuple[str, int, str | None]:
    """The stripped model, the limit and the stripped document type of a batch,
    or EmbeddingPlanError."""
    if limit < 1 or limit > MAX_EMBEDDING_BATCH_LIMIT:
        raise EmbeddingPlanError(
            f"limit must be between 1 and {MAX_EMBEDDING_BATCH_LIMIT}"
        )
    if document_type is not None:
        document_type = document_type.strip()
        if not document_type:
            raise EmbeddingPlanError("document_type must not be empty")
        if document_type not in DOCUMENT_TYPES:
            allowed = ", ".join(sorted(DOCUMENT_TYPES))
            raise EmbeddingPlanError(f"document_type must be one of: {allowed}")
    model_name = model.strip()
    if not model_name:
        raise EmbeddingPlanError("model must not be empty")
    return model_name, limit, document_type


def embed_document_batch(
    conn,
    *,
    provider: EmbeddingProvider,
    model: str,
    provider_name: str = "fake",
    limit: int = DEFAULT_EMBEDDING_BATCH_LIMIT,
    document_type: str | None = None,
    write: bool = False,
    force: bool = False,
) -> EmbeddingExecutionResult:
    model, limit, document_type = validate_embedding_request(
        model=model, limit=limit, document_type=document_type
    )
    plan = EmbeddingBatchPlan(
        model=model,
        limit=limit,
        document_type=document_type,
        documents=tuple(
            list_embedding_candidates(
                conn,
                limit=limit,
                document_type=document_type,
                include_existing=force,
            )
        ),
    )
    skipped_existing = (
        0
        if force
        else count_existing_embeddings(
            conn,
            document_type=document_type,
        )
    )

    if not write or not plan.documents:
        return EmbeddingExecutionResult(
            provider_name=provider_name,
            plan=plan,
            embedded=0,
            skipped_existing=skipped_existing,
            write=write,
            force=force,
        )

    vectors = provider.embed_texts(
        [document.content for document in plan.documents],
        plan.model,
    )
    _validate_provider_vectors(vectors, expected_count=len(plan.documents))

    for document, vector in zip(plan.documents, vectors, strict=True):
        update_document_embedding(
            conn,
            document_id=document.id,
            embedding=vector,
            model=plan.model,
        )

    return EmbeddingExecutionResult(
        provider_name=provider_name,
        plan=plan,
        embedded=len(plan.documents),
        skipped_existing=skipped_existing,
        write=write,
        force=force,
    )


def list_embedding_candidates(
    conn,
    *,
    limit: int,
    document_type: str | None,
    include_existing: bool,
) -> list[EmbeddingDocumentCandidate]:
    where_clauses: list[str] = []
    params: list[object] = []

    if not include_existing:
        where_clauses.append("embedding IS NULL")
    if document_type is not None:
        where_clauses.append("document_type = %s")
        params.append(document_type)

    where_sql = f"WHERE {' AND '.join(where_clauses)}" if where_clauses else ""
    params.append(limit)

    query = f"""
        SELECT
          id,
          title,
          document_type,
          content
        FROM documents
        {where_sql}
        ORDER BY created_at ASC
        LIMIT %s
    """

    rows = conn.execute(query, params).fetchall()
    return [_candidate_from_row(row) for row in rows]


def count_existing_embeddings(conn, *, document_type: str | None) -> int:
    where_clauses = ["embedding IS NOT NULL"]
    params: list[object] = []

    if document_type is not None:
        where_clauses.append("document_type = %s")
        params.append(document_type)

    query = f"""
        SELECT count(*) AS count
        FROM documents
        WHERE {" AND ".join(where_clauses)}
    """
    return int(conn.execute(query, params).fetchone()["count"])


def update_document_embedding(
    conn,
    *,
    document_id,
    embedding: list[float],
    model: str,
) -> None:
    conn.execute(
        """
        UPDATE documents
        SET embedding = %s::vector,
            embedding_model = %s
        WHERE id = %s
        """,
        (format_pgvector(embedding), model, document_id),
    )


def _validate_provider_vectors(
    vectors: list[list[float]],
    *,
    expected_count: int,
) -> None:
    if len(vectors) != expected_count:
        raise EmbeddingProviderError(
            "embedding provider returned a different number of vectors"
        )

    for vector in vectors:
        if len(vector) != EMBEDDING_DIMENSION:
            raise EmbeddingProviderError(
                f"embedding provider must return {EMBEDDING_DIMENSION}-dimensional "
                "vectors"
            )
        if not all(isfinite(value) for value in vector):
            raise EmbeddingProviderError("embedding provider returned non-finite values")


def _candidate_from_row(row: dict[str, Any]) -> EmbeddingDocumentCandidate:
    content = row["content"]
    estimate = estimate_embedding_input(content)
    return EmbeddingDocumentCandidate(
        id=row["id"],
        title=row["title"],
        document_type=row["document_type"],
        content=content,
        estimated_characters=estimate.character_count,
        estimated_tokens=estimate.estimated_tokens,
        preview=estimate.preview,
    )


def estimate_embedding_input(
    content: str,
    *,
    preview_characters: int = DEFAULT_PREVIEW_CHARACTERS,
) -> EmbeddingInputEstimate:
    normalized_content = " ".join(content.strip().split())
    character_count = len(normalized_content)
    estimated_tokens = ceil(character_count / 4) if character_count else 0
    preview = _short_preview(normalized_content, preview_characters)

    return EmbeddingInputEstimate(
        character_count=character_count,
        estimated_tokens=estimated_tokens,
        preview=preview,
    )


def _short_preview(content: str, preview_characters: int) -> str:
    if preview_characters < 1:
        return ""
    if len(content) <= preview_characters:
        return content
    return f"{content[:preview_characters].rstrip()}..."
