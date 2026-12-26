import re
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, Field, field_validator


SearchMode = Literal["text_only", "vector_fake"]
_TOKEN = re.compile(r"[a-zA-Z0-9]+")
MAX_QUERY_TOKENS = 16


def _unique_tokens(normalized_query: str) -> tuple[str, ...]:
    return tuple(dict.fromkeys(_TOKEN.findall(normalized_query.lower())))


class DocumentSearchRequest(BaseModel):
    query: str = Field(min_length=1, max_length=160)
    document_type: str | None = None
    limit: int = Field(default=10, ge=1, le=50)
    include_content: bool = False
    mode: SearchMode = "text_only"

    @field_validator("query")
    @classmethod
    def normalize_query(cls, value: str) -> str:
        normalized = " ".join(value.strip().split())
        if not normalized:
            raise ValueError("query must not be blank")
        if len(_unique_tokens(normalized)) > MAX_QUERY_TOKENS:
            raise ValueError(
                f"query must contain at most {MAX_QUERY_TOKENS} unique tokens"
            )
        return normalized

    @property
    def tokens(self) -> tuple[str, ...]:
        return _unique_tokens(self.query)


# The search route excludes None values, so these models keep optional fields
# optional in the response schema instead of using ApiModel.
class DocumentSearchItem(BaseModel):
    id: UUID
    title: str
    document_type: str
    score: float
    snippet: str
    metadata: dict[str, Any]
    content: str | None = None


class DocumentSearchResponse(BaseModel):
    query: str
    mode: SearchMode
    items: list[DocumentSearchItem]
