from dataclasses import dataclass
from math import ceil, isfinite
from typing import get_args
from uuid import UUID

from app.catalog.contract import DocumentType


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


def plan_embedding_batch(
    documents: list[EmbeddingDocumentCandidate]
    | tuple[EmbeddingDocumentCandidate, ...],
    *,
    model: str,
    limit: int = DEFAULT_EMBEDDING_BATCH_LIMIT,
    document_type: str | None = None,
) -> EmbeddingBatchPlan:
    validated_limit = validate_embedding_limit(limit)
    validated_document_type = validate_document_type(document_type)
    model_name = model.strip()
    if not model_name:
        raise EmbeddingPlanError("model must not be empty")

    return EmbeddingBatchPlan(
        model=model_name,
        limit=validated_limit,
        document_type=validated_document_type,
        documents=tuple(documents),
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


def validate_embedding_limit(limit: int) -> int:
    if limit < 1 or limit > MAX_EMBEDDING_BATCH_LIMIT:
        raise EmbeddingPlanError(
            f"limit must be between 1 and {MAX_EMBEDDING_BATCH_LIMIT}"
        )
    return limit


def validate_document_type(document_type: str | None) -> str | None:
    if document_type is None:
        return None

    normalized_document_type = document_type.strip()
    if not normalized_document_type:
        raise EmbeddingPlanError("document_type must not be empty")

    if normalized_document_type not in DOCUMENT_TYPES:
        allowed = ", ".join(sorted(DOCUMENT_TYPES))
        raise EmbeddingPlanError(
            f"document_type must be one of: {allowed}"
        )

    return normalized_document_type


def _short_preview(content: str, preview_characters: int) -> str:
    if preview_characters < 1:
        return ""
    if len(content) <= preview_characters:
        return content
    return f"{content[:preview_characters].rstrip()}..."


def format_pgvector(embedding: list[float]) -> str:
    if not all(isfinite(value) for value in embedding):
        raise EmbeddingPlanError("embedding values must be finite")

    return "[" + ",".join(repr(float(value)) for value in embedding) + "]"
