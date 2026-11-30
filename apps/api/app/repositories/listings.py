from typing import Any
from uuid import UUID

from app.repositories.filters import ListingFilters
from app.repositories.catalog_read import (
    LIKE_ESCAPE,
    contains_pattern,
    spec_columns,
    spec_from_row,
    vehicle_summary_columns,
)

_LISTING_SELECT = f"""
            SELECT
              l.id,
              l.vehicle_id,
              l.spec_id,
              l.source_id,
              source.source_key,
              source.name AS source_name,
              source.license AS source_license,
              source.ranking_permission AS source_ranking_permission,
              l.listing_ref,
              l.title,
              l.price_eur,
              l.mileage,
              l.condition,
              l.location_region,
              l.listed_at,
              l.source_url,
              l.first_seen_at,
              l.last_seen_at,
              l.valid_until,
              l.is_active,
              l.content_hash,
              v.id AS vehicle_id_nested,{vehicle_summary_columns("spec")},
              spec.id AS spec_id_nested,{spec_columns("spec")}
            FROM listings l
            JOIN vehicles v ON v.id = l.vehicle_id
            JOIN sources source ON source.id = l.source_id
            LEFT JOIN catalog_read_specs spec
              ON spec.id = l.spec_id AND spec.vehicle_id = l.vehicle_id"""


class ListingsRepository:
    def __init__(self, conn) -> None:
        self.conn = conn

    def list_listings(self, filters: ListingFilters) -> list[dict[str, Any]]:
        where_clauses: list[str] = []
        params: list[object] = []

        if filters.vehicle_id:
            where_clauses.append("l.vehicle_id = %s")
            params.append(filters.vehicle_id)
        if filters.spec_id:
            where_clauses.append("l.spec_id = %s")
            params.append(filters.spec_id)
        if filters.make:
            where_clauses.append(f"v.make ILIKE %s {LIKE_ESCAPE}")
            params.append(contains_pattern(filters.make))
        if filters.model:
            where_clauses.append(f"v.model ILIKE %s {LIKE_ESCAPE}")
            params.append(contains_pattern(filters.model))
        if filters.condition:
            where_clauses.append("l.condition = %s")
            params.append(filters.condition)
        if filters.active_only:
            where_clauses.append("l.is_active")
        if filters.max_price_eur is not None:
            where_clauses.append("l.price_eur <= %s")
            params.append(filters.max_price_eur)
        if filters.max_mileage is not None:
            where_clauses.append("l.mileage <= %s")
            params.append(filters.max_mileage)
        if filters.location_region:
            where_clauses.append(f"l.location_region ILIKE %s {LIKE_ESCAPE}")
            params.append(contains_pattern(filters.location_region))

        where_sql = ""
        if where_clauses:
            where_sql = "WHERE " + " AND ".join(where_clauses)

        query = f"""{_LISTING_SELECT}
            {where_sql}
            ORDER BY l.listed_at DESC NULLS LAST, l.created_at DESC
            LIMIT %s OFFSET %s
        """

        params.extend([filters.limit, filters.offset])
        return [self._row_to_listing(row) for row in self.conn.execute(query, params)]

    def get_listing(self, listing_id: UUID) -> dict[str, Any] | None:
        row = self.conn.execute(
            _LISTING_SELECT + "\n            WHERE l.id = %s\n", (listing_id,)
        ).fetchone()

        if row is None:
            return None

        return self._row_to_listing(row)

    def _row_to_listing(self, row: dict[str, Any]) -> dict[str, Any]:
        return {
            "id": row["id"],
            "vehicle_id": row["vehicle_id"],
            "spec_id": row["spec_id"],
            "source_id": row["source_id"],
            "source_key": row["source_key"],
            "source_name": row["source_name"],
            "source_license": row["source_license"],
            "source_ranking_permission": row["source_ranking_permission"],
            "listing_ref": row["listing_ref"],
            "title": row["title"],
            "price_eur": row["price_eur"],
            "mileage": row["mileage"],
            "condition": row["condition"],
            "location_region": row["location_region"],
            "listed_at": row["listed_at"],
            "source_url": row["source_url"],
            "first_seen_at": row["first_seen_at"],
            "last_seen_at": row["last_seen_at"],
            "valid_until": row["valid_until"],
            "is_active": row["is_active"],
            "content_hash": row["content_hash"],
            "vehicle": {
                "id": row["vehicle_id_nested"],
                "canonical_key": row["canonical_key"],
                "model_family_key": row["model_family_key"],
                "make": row["make"],
                "model": row["model"],
                "model_year": row["model_year"],
                "catalog_version": row.get("catalog_version", 1),
                "vehicle_type": row.get("vehicle_type"),
                "generation_key": row.get("generation_key"),
                "phase_key": row.get("phase_key"),
                "body_style": row["body_style"],
                "fuel_type": row["fuel_type"],
                "market": row["market"],
                "base_price_eur": row["base_price_eur"],
            },
            "spec": None
            if row["spec_id_nested"] is None
            else spec_from_row(row, id_key="spec_id_nested"),
        }
