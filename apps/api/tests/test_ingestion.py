from dataclasses import replace
from pathlib import Path

from app.ingestion.local import (
    LocalDocument,
    compute_content_hash,
    ingest_local_documents,
    load_local_documents,
    normalize_vehicle_document,
    upsert_document,
    upsert_source,
)


ROOT = Path(__file__).resolve().parents[3]
FIXTURES_PATH = ROOT / "data/fixtures/ingestion"
SOURCE_NAME = "Drivewise Local Fixture Ingestion"


def test_content_hash_is_stable_and_normalizes_newlines():
    assert compute_content_hash("Fiat Panda\n2024") == compute_content_hash(
        "Fiat Panda\r\n2024"
    )
    assert compute_content_hash("Fiat Panda\n2024") != compute_content_hash(
        "Toyota Yaris\n2024"
    )


def test_load_local_documents_reads_supported_fixture_files():
    documents = load_local_documents(FIXTURES_PATH)

    assert [document.file_name for document in documents] == [
        "fiat-panda-listing.txt",
        "fiat-panda.md",
        "toyota-yaris-hybrid.md",
    ]
    assert documents[0].document_type == "listing_snapshot"
    assert documents[1].document_type == "vehicle_profile"


def test_normalize_vehicle_document_extracts_only_explicit_fields():
    document = LocalDocument(
        title="Fiat Panda local note",
        content=(
            "Make: Fiat\n"
            "Model: Panda\n"
            "Year: 2024\n"
            "Indicative price EUR: 15500\n"
            "Mileage km: about 7000\n"
            "Fuel type: mild_hybrid_petrol\n"
            "Free text: compact city car\n"
        ),
        document_type="vehicle_profile",
        file_name="fiat-panda.md",
        local_path="data/fixtures/ingestion/fiat-panda.md",
        metadata={},
    )

    normalized = normalize_vehicle_document(document)

    assert normalized["proposed_vehicle"] == {
        "make": "Fiat",
        "model": "Panda",
        "model_year": 2024,
        "fuel_type": "mild_hybrid_petrol",
    }
    assert normalized["proposed_listing"] == {"price_eur": 15500}
    assert normalized["unparsed_fields"]["mileage_km"] == "about 7000"
    assert normalized["unparsed_fields"]["free_text"] == "compact city car"


def _source_documents(conn, source_id):
    return conn.execute(
        "SELECT content, metadata FROM documents WHERE source_id = %s",
        (source_id,),
    ).fetchall()


def test_upsert_document_skips_duplicate_content_hash(conn):
    source_id = upsert_source(conn, name=SOURCE_NAME, source_type="curated_internal")
    document = load_local_documents(FIXTURES_PATH)[1]

    first = upsert_document(conn, source_id, document)
    second = upsert_document(conn, source_id, document)

    assert first == "inserted"
    assert second == "skipped"
    assert len(_source_documents(conn, source_id)) == 1


def test_upsert_document_updates_same_path_when_content_changes(conn):
    source_id = upsert_source(conn, name=SOURCE_NAME, source_type="curated_internal")
    document = load_local_documents(FIXTURES_PATH)[1]
    changed_document = replace(
        document, content=f"{document.content}\nNota locale aggiornata."
    )

    first = upsert_document(conn, source_id, document)
    second = upsert_document(conn, source_id, changed_document)

    assert first == "inserted"
    assert second == "updated"
    [stored] = _source_documents(conn, source_id)
    assert stored["content"].endswith("Nota locale aggiornata.")
    assert stored["metadata"]["local_path"] == document.local_path
    assert stored["metadata"]["proposed_vehicle"]["make"] == "Fiat"


def test_ingest_local_documents_counts_inserted_and_skipped(conn):

    first = ingest_local_documents(conn, FIXTURES_PATH)
    second = ingest_local_documents(conn, FIXTURES_PATH)

    assert first.inserted == 3
    assert first.skipped == 0
    assert first.updated == 0
    assert second.inserted == 0
    assert second.skipped == 3
    assert second.updated == 0

