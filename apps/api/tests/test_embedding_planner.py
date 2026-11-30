from app.embeddings.pipeline import list_embedding_candidates
from app.embeddings.planner import estimate_embedding_input, plan_embedding_batch


def test_plan_embedding_batch_estimates_input(conn):
    conn.execute("UPDATE documents SET content = repeat('A', 160), embedding = NULL")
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
