"""Repository filters against the vehicles, listings and documents seeded by 0003."""

import pytest

from app.repositories.documents import DocumentsRepository
from app.repositories.filters import ListingFilters, VehicleFilters
from app.repositories.listings import ListingsRepository
from app.repositories.vehicles import VehiclesRepository

PANDA_LISTING = "30000000-0000-4000-8000-000000000001"
PANDA_SPEC = "20000000-0000-4000-8000-000000000001"


def makes(rows):
    return [row["make"] for row in rows]


def test_vehicle_text_filters_match_substrings_and_enum_filters_match_exactly(conn):
    vehicles = VehiclesRepository(conn)

    assert makes(vehicles.list_vehicles(VehicleFilters(make="OYO"))) == ["Toyota"]
    assert makes(vehicles.list_vehicles(VehicleFilters(model="aris"))) == ["Toyota"]
    # mild_hybrid_petrol (the Panda) is a different fuel type.
    assert makes(vehicles.list_vehicles(VehicleFilters(fuel_type="hybrid_petrol"))) == [
        "Toyota"
    ]
    assert makes(
        vehicles.list_vehicles(VehicleFilters(body_style="hatchback", market="IT"))
    ) == ["Dacia", "Toyota"]


def test_vehicle_list_pages_with_limit_and_offset(conn):
    vehicles = VehiclesRepository(conn)
    everything = makes(vehicles.list_vehicles(VehicleFilters(limit=100)))

    page = makes(vehicles.list_vehicles(VehicleFilters(limit=2, offset=1)))

    assert len(everything) > 3
    assert page == everything[1:3]


def test_resolve_candidates_belong_to_the_market_and_keep_vehicles_without_specs(conn):
    conn.execute(
        """
        INSERT INTO vehicles
        SELECT (jsonb_populate_record(
          NULL::vehicles,
          to_jsonb(v) || jsonb_build_object(
            'id', '00000000-0000-4000-8000-0000000000f1',
            'canonical_key', 'it-fiat-specless-2024',
            'model_family_key', 'it-fiat-specless',
            'model', 'Specless'
          )
        )).*
        FROM vehicles AS v
        WHERE v.make = 'Fiat'
        """
    )

    candidates = VehiclesRepository(conn).list_resolve_candidates("IT")

    assert {row["market"] for row in candidates} == {"IT"}
    specless = [row for row in candidates if row["model"] == "Specless"]
    assert len(specless) == 1
    assert specless[0]["spec_id"] is None


def test_listing_text_filters_match_substrings_and_page(conn):
    listings = ListingsRepository(conn)

    def listed(**filters):
        return [row["vehicle"]["make"] for row in listings.list_listings(ListingFilters(**filters))]

    assert listed(make="volks") == ["Volkswagen"]
    assert listed(model="gol") == ["Volkswagen"]
    assert listed(location_region="OMBAR") == ["Toyota"]
    everything = listed(limit=100)
    assert listed(limit=2, offset=1) == everything[1:3]


def test_listing_filters_select_spec_condition_and_active_rows(conn):
    listings = ListingsRepository(conn)

    def ids(**filters):
        return [str(row["id"]) for row in listings.list_listings(ListingFilters(**filters))]

    assert ids(spec_id=PANDA_SPEC, condition="used") == [PANDA_LISTING]
    assert ids(spec_id=PANDA_SPEC, condition="new") == []
    conn.execute("UPDATE listings SET is_active = false WHERE id = %s", (PANDA_LISTING,))
    assert ids(spec_id=PANDA_SPEC, active_only=True) == []
    assert ids(spec_id=PANDA_SPEC, active_only=False) == [PANDA_LISTING]


def test_document_search_filters_by_type_and_text(conn):
    documents = DocumentsRepository(conn)

    def titles(document_type):
        return [
            row["title"]
            for row in documents.search_document_candidates(
                query="fiat panda",
                tokens=("fiat", "panda"),
                document_type=document_type,
                limit=50,
            )
        ]

    assert titles("seed_note") == ["Synthetic profile: Fiat Panda"]
    assert titles("review") == []


def test_document_vector_search_ranks_by_similarity_without_returning_embeddings(conn):
    embedding = [1.0] + [0.0] * 1535
    conn.execute(
        "UPDATE documents SET embedding = %s::vector WHERE title = %s",
        (str(embedding), "Synthetic profile: Fiat Panda"),
    )

    rows = DocumentsRepository(conn).search_document_vector_candidates(
        query_embedding=embedding, document_type="seed_note", limit=7
    )

    assert [row["title"] for row in rows] == ["Synthetic profile: Fiat Panda"]
    assert "embedding" not in rows[0]
    assert rows[0]["score"] == pytest.approx(1.0)


def test_document_vector_search_rejects_wrong_embedding_dimension():
    with pytest.raises(ValueError, match="1536 dimensions"):
        DocumentsRepository(None).search_document_vector_candidates(
            query_embedding=[0.0, 0.1], document_type=None, limit=10
        )
