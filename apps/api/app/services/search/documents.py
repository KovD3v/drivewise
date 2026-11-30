from datetime import datetime
from typing import Any

from app.embeddings.providers import DEFAULT_FAKE_EMBEDDING_MODEL, FakeEmbeddingProvider
from app.repositories.documents import DocumentsRepository
from app.schemas.search import DocumentSearchRequest


TITLE_EXACT_WEIGHT = 8.0
CONTENT_EXACT_WEIGHT = 4.0
TITLE_TOKEN_WEIGHT = 2.0
CONTENT_TOKEN_WEIGHT = 1.0
MAX_RECENCY_BOOST = 0.25
SINGLE_DOCUMENT_RECENCY_BOOST = 0.05
SNIPPET_CHARACTERS = 180
# Text candidates are fetched beyond the page size because the score reorders them.
TEXT_CANDIDATE_FACTOR = 5
MAX_TEXT_CANDIDATES = 250


def search_documents(
    request: DocumentSearchRequest, repository: DocumentsRepository
) -> dict[str, Any]:
    if request.mode == "vector_fake":
        query_embedding = FakeEmbeddingProvider().embed_texts(
            [request.query],
            DEFAULT_FAKE_EMBEDDING_MODEL,
        )[0]
        candidates = repository.search_document_vector_candidates(
            query_embedding=query_embedding,
            document_type=request.document_type,
            limit=request.limit,
        )
        return search_documents_vector_fake(request, candidates)

    candidates = repository.search_document_candidates(
        query=request.query,
        tokens=request.tokens,
        document_type=request.document_type,
        limit=min(request.limit * TEXT_CANDIDATE_FACTOR, MAX_TEXT_CANDIDATES),
    )
    return search_documents_text_only(request, candidates)


def search_documents_text_only(
    request: DocumentSearchRequest, candidates: list[dict[str, Any]]
) -> dict[str, Any]:
    tokens = request.tokens
    scored_candidates = []

    for candidate in candidates:
        base_score = score_document_candidate(candidate, request.query, tokens)
        if base_score <= 0:
            continue
        scored_candidates.append((candidate, base_score))

    recency_bounds = _recency_bounds(
        [candidate for candidate, _score in scored_candidates]
    )
    items = [
        _build_item(
            candidate,
            score=base_score + _recency_boost(candidate, recency_bounds),
            query=request.query,
            tokens=tokens,
            include_content=request.include_content,
        )
        for candidate, base_score in scored_candidates
    ]
    items.sort(
        key=lambda item: (
            -item["score"],
            item["title"].lower(),
            str(item["id"]),
        )
    )

    return {
        "query": request.query,
        "mode": request.mode,
        "items": items[: request.limit],
    }


def search_documents_vector_fake(
    request: DocumentSearchRequest, candidates: list[dict[str, Any]]
) -> dict[str, Any]:
    items = [
        _build_item(
            candidate,
            score=float(candidate["score"]),
            query=request.query,
            tokens=request.tokens,
            include_content=request.include_content,
        )
        for candidate in candidates
    ]

    return {
        "query": request.query,
        "mode": request.mode,
        "items": items[: request.limit],
    }


def score_document_candidate(
    candidate: dict[str, Any],
    normalized_query: str,
    tokens: tuple[str, ...],
) -> float:
    title = _normalized_text(candidate["title"])
    content = _normalized_text(candidate["content"])
    query = normalized_query.lower()
    score = 0.0

    if query and query in title:
        score += TITLE_EXACT_WEIGHT
    if query and query in content:
        score += CONTENT_EXACT_WEIGHT

    for token in tokens:
        if token in title:
            score += TITLE_TOKEN_WEIGHT
        if token in content:
            score += CONTENT_TOKEN_WEIGHT

    return score


def _build_item(
    candidate: dict[str, Any],
    *,
    score: float,
    query: str,
    tokens: tuple[str, ...],
    include_content: bool,
) -> dict[str, Any]:
    content = candidate["content"]
    item = {
        "id": candidate["id"],
        "title": candidate["title"],
        "document_type": candidate["document_type"],
        "score": round(score, 4),
        "snippet": build_search_snippet(
            title=candidate["title"],
            content=content,
            query=query,
            tokens=tokens,
        ),
        "metadata": _minimal_metadata(candidate),
    }
    if include_content:
        item["content"] = content
    return item


def build_search_snippet(
    *,
    title: str,
    content: str,
    query: str,
    tokens: tuple[str, ...],
) -> str:
    content_match = _first_match_index(content, (query, *tokens))
    if content_match is not None:
        return _snippet_from(content, content_match)

    title_match = _first_match_index(title, (query, *tokens))
    if title_match is not None:
        return _snippet_from(title, title_match)

    return _snippet_from(content, 0)


def _first_match_index(text: str, needles: tuple[str, ...]) -> int | None:
    normalized_text = text.lower()
    for needle in needles:
        if not needle:
            continue
        index = normalized_text.find(needle.lower())
        if index >= 0:
            return index
    return None


def _snippet_from(text: str, match_index: int) -> str:
    start = 0 if match_index <= 40 else max(match_index - 40, 0)
    end = min(start + SNIPPET_CHARACTERS, len(text))
    snippet = text[start:end].strip()
    if start > 0:
        snippet = f"...{snippet}"
    if end < len(text):
        snippet = f"{snippet}..."
    return snippet


def _minimal_metadata(candidate: dict[str, Any]) -> dict[str, Any]:
    created_at = candidate["created_at"]
    return {
        "source_id": _string_or_none(candidate["source_id"]),
        "vehicle_id": _string_or_none(candidate["vehicle_id"]),
        "listing_id": _string_or_none(candidate["listing_id"]),
        "created_at": _datetime_or_string(created_at),
    }


def _recency_bounds(
    candidates: list[dict[str, Any]],
) -> tuple[datetime | None, datetime | None]:
    dates = [
        created_at
        for created_at in (_parse_datetime(candidate["created_at"]) for candidate in candidates)
        if created_at is not None
    ]
    if not dates:
        return (None, None)
    return (min(dates), max(dates))


def _recency_boost(
    candidate: dict[str, Any],
    bounds: tuple[datetime | None, datetime | None],
) -> float:
    oldest, newest = bounds
    created_at = _parse_datetime(candidate["created_at"])
    if created_at is None or oldest is None or newest is None:
        return 0.0

    total_seconds = (newest - oldest).total_seconds()
    if total_seconds <= 0:
        return SINGLE_DOCUMENT_RECENCY_BOOST

    age_seconds = (created_at - oldest).total_seconds()
    return (age_seconds / total_seconds) * MAX_RECENCY_BOOST


def _parse_datetime(value: Any) -> datetime | None:
    if isinstance(value, datetime):
        return value
    if isinstance(value, str):
        try:
            return datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            return None
    return None


def _datetime_or_string(value: Any) -> str | None:
    parsed = _parse_datetime(value)
    if parsed is not None:
        return parsed.isoformat()
    return _string_or_none(value)


def _string_or_none(value: Any) -> str | None:
    if value is None:
        return None
    return str(value)


def _normalized_text(value: str) -> str:
    return " ".join(value.lower().split())

