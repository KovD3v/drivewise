import pytest

from app.embeddings.pipeline import (
    EmbeddingPlanError,
    embed_document_batch,
    estimate_embedding_input,
)
from app.embeddings.providers import (
    EMBEDDING_DIMENSION,
    EmbeddingProviderError,
    FakeEmbeddingProvider,
    format_pgvector,
)

MODEL = "fake-embedding-1536"


def embed(conn, **options):
    return embed_document_batch(
        conn, provider=FakeEmbeddingProvider(), model=MODEL, **options
    )


def document_ids(conn) -> list:
    return [
        row["id"]
        for row in conn.execute("SELECT id FROM documents ORDER BY created_at, id")
    ]


def embed_one_with_old_model(conn):
    document_id = document_ids(conn)[0]
    vector = FakeEmbeddingProvider().embed_texts(["old"], "old-model")[0]
    conn.execute(
        "UPDATE documents SET embedding = %s::vector, embedding_model = 'old-model' "
        "WHERE id = %s",
        (format_pgvector(vector), document_id),
    )
    return document_id


def embedding_models(conn) -> dict:
    return {
        row["id"]: row["embedding_model"]
        for row in conn.execute(
            "SELECT id, embedding_model FROM documents WHERE embedding IS NOT NULL"
        )
    }


def test_dry_run_plans_the_missing_embeddings_and_writes_nothing(conn):
    embedded_id = embed_one_with_old_model(conn)

    result = embed(conn, write=False)

    assert result.embedded == 0
    assert result.skipped_existing == 1
    assert result.plan.total_documents == len(document_ids(conn)) - 1
    assert embedded_id not in {document.id for document in result.plan.documents}
    assert embedding_models(conn) == {embedded_id: "old-model"}


def test_write_embeds_every_missing_document(conn):
    result = embed(conn, write=True)

    assert result.embedded == len(document_ids(conn))
    assert set(embedding_models(conn).values()) == {MODEL}
    dimensions = conn.execute(
        "SELECT DISTINCT vector_dims(embedding) AS dims FROM documents"
    ).fetchall()
    assert dimensions == [{"dims": EMBEDDING_DIMENSION}]


def test_write_keeps_existing_embeddings_without_force(conn):
    embedded_id = embed_one_with_old_model(conn)

    result = embed(conn, write=True)

    assert result.embedded == len(document_ids(conn)) - 1
    assert result.skipped_existing == 1
    assert embedding_models(conn)[embedded_id] == "old-model"


def test_force_overwrites_existing_embeddings(conn):
    embedded_id = embed_one_with_old_model(conn)

    result = embed(conn, write=True, force=True)

    assert result.embedded == len(document_ids(conn))
    assert result.skipped_existing == 0
    assert embedding_models(conn)[embedded_id] == MODEL


def test_batch_honours_document_type_and_limit(conn):
    second = document_ids(conn)[1]
    conn.execute(
        "UPDATE documents SET document_type = 'spec_sheet' WHERE id = %s", (second,)
    )

    by_type = embed(conn, document_type=" spec_sheet ")
    limited = embed(conn, limit=1)

    assert by_type.plan.document_type == "spec_sheet"
    assert [document.id for document in by_type.plan.documents] == [second]
    assert limited.plan.total_documents == 1


def test_plan_estimates_each_document(conn):
    conn.execute("UPDATE documents SET content = repeat('A', 160)")

    plan = embed(conn, limit=1).plan

    assert plan.model == MODEL
    assert plan.total_documents == 1
    assert plan.total_estimated_characters == 160
    assert plan.documents[0].preview.endswith("...")
    assert len(plan.documents[0].preview) <= 123


@pytest.mark.parametrize(
    ("options", "message"),
    [
        ({"limit": 0}, "limit must be between 1 and 100"),
        ({"document_type": " "}, "document_type must not be empty"),
        ({"document_type": "brochure"}, "document_type must be one of"),
    ],
)
def test_invalid_batch_is_rejected(conn, options, message):
    with pytest.raises(EmbeddingPlanError, match=message):
        embed(conn, **options)


def test_estimate_embedding_input_uses_short_preview():
    estimate = estimate_embedding_input("  Drivewise document content " + ("x" * 80))

    assert estimate.character_count == 107
    assert estimate.estimated_tokens == 27
    assert estimate.preview.startswith("Drivewise document content")
    assert len(estimate.preview) <= 123


def test_format_pgvector_outputs_vector_literal():
    assert format_pgvector([0.1, -0.25, 1.0]) == "[0.1,-0.25,1.0]"
    with pytest.raises(EmbeddingProviderError):
        format_pgvector([float("nan")])
