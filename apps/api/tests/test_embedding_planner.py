from uuid import UUID

from app.embeddings.pipeline import list_embedding_candidates
from app.embeddings.planner import estimate_embedding_input, plan_embedding_batch


FIRST_DOCUMENT_ID = UUID("40000000-0000-4000-8000-000000000001")


def test_plan_embedding_batch_estimates_input():
    document = document_row(
        FIRST_DOCUMENT_ID,
        "Long document",
        "seed_note",
        None,
        content="A" * 160,
    )
    conn = FakeReadOnlyConnection([document])
    documents = list_embedding_candidates(
        conn, limit=1, document_type=None, include_existing=False
    )

    plan = plan_embedding_batch(
        documents,
        model="text-embedding-3-small",
        limit=1,
        document_type=None,
    )

    assert plan.model == "text-embedding-3-small"
    assert plan.total_documents == 1
    assert plan.total_estimated_characters == 160
    assert plan.documents[0].preview.endswith("...")
    assert len(plan.documents[0].preview) <= 123


def test_estimate_embedding_input_uses_short_preview():
    estimate = estimate_embedding_input("  Drivewise document content " + ("x" * 80))

    assert estimate.character_count == 107
    assert estimate.estimated_tokens == 27
    assert estimate.preview.startswith("Drivewise document content")
    assert len(estimate.preview) <= 123


def document_row(
    document_id: UUID,
    title: str,
    document_type: str,
    embedding: str | None,
    *,
    content: str = "Synthetic Drivewise content",
) -> dict:
    return {
        "id": document_id,
        "title": title,
        "document_type": document_type,
        "content": content,
        "embedding": embedding,
        "created_at": "2026-01-01T00:00:00Z",
    }


class FakeCursor:
    def __init__(self, rows: list[dict]) -> None:
        self.rows = rows

    def fetchall(self) -> list[dict]:
        return self.rows


class FakeReadOnlyConnection:
    def __init__(self, rows: list[dict]) -> None:
        self.rows = rows
        self.query = ""
        self.params: list[object] = []
        self.write_queries: list[str] = []

    def execute(self, query: str, params=()) -> FakeCursor:
        normalized_query = " ".join(query.split())
        self.query = normalized_query
        self.params = list(params)

        query_upper = normalized_query.upper()
        if any(
            query_upper.startswith(prefix)
            for prefix in ("INSERT", "UPDATE", "DELETE", "ALTER", "CREATE", "DROP")
        ):
            self.write_queries.append(normalized_query)
            raise AssertionError(f"Unexpected write query: {normalized_query}")

        rows = [row for row in self.rows if row["embedding"] is None]
        if "document_type = %s" in normalized_query:
            document_type = self.params[0]
            limit = self.params[1]
            rows = [row for row in rows if row["document_type"] == document_type]
        else:
            limit = self.params[0]

        return FakeCursor(rows[:limit])
