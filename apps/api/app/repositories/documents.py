from typing import Any
from uuid import UUID

from app.embeddings.pipeline import format_pgvector
from app.embeddings.providers import EMBEDDING_DIMENSION
from app.repositories.filters import DocumentFilters
from app.repositories.vehicles import LIKE_ESCAPE, contains_pattern


class DocumentsRepository:
    def __init__(self, conn) -> None:
        self.conn = conn

    def list_documents(self, filters: DocumentFilters) -> list[dict[str, Any]]:
        where_clauses: list[str] = []
        params: list[object] = []

        if filters.source_id:
            where_clauses.append("source_id = %s")
            params.append(filters.source_id)
        if filters.vehicle_id:
            where_clauses.append("vehicle_id = %s")
            params.append(filters.vehicle_id)
        if filters.listing_id:
            where_clauses.append("listing_id = %s")
            params.append(filters.listing_id)
        if filters.document_type:
            where_clauses.append("document_type = %s")
            params.append(filters.document_type)
        if filters.q:
            where_clauses.append(
                f"(title ILIKE %s {LIKE_ESCAPE} OR content ILIKE %s {LIKE_ESCAPE})"
            )
            q_pattern = contains_pattern(filters.q)
            params.extend([q_pattern, q_pattern])

        where_sql = ""
        if where_clauses:
            where_sql = "WHERE " + " AND ".join(where_clauses)

        query = f"""
            SELECT
              id,
              source_id,
              vehicle_id,
              listing_id,
              document_type,
              title,
              content,
              metadata,
              created_at
            FROM documents
            {where_sql}
            ORDER BY created_at DESC
            LIMIT %s OFFSET %s
        """

        return list(
            self.conn.execute(query, [*params, filters.limit, filters.offset]).fetchall()
        )

    def get_document(self, document_id: UUID) -> dict[str, Any] | None:
        return self.conn.execute(
            """
            SELECT
              id,
              source_id,
              vehicle_id,
              listing_id,
              document_type,
              title,
              content,
              metadata,
              created_at
            FROM documents
            WHERE id = %s
            """,
            (document_id,),
        ).fetchone()

    def search_document_candidates(
        self,
        *,
        query: str,
        tokens: tuple[str, ...],
        document_type: str | None,
        limit: int,
    ) -> list[dict[str, Any]]:
        where_clauses: list[str] = []
        params: list[object] = []

        if document_type:
            where_clauses.append("document_type = %s")
            params.append(document_type)

        text_clauses: list[str] = []
        patterns = [contains_pattern(query), *map(contains_pattern, tokens)]
        for pattern in patterns:
            text_clauses.append(
                f"(title ILIKE %s {LIKE_ESCAPE} OR content ILIKE %s {LIKE_ESCAPE})"
            )
            params.extend([pattern, pattern])

        where_clauses.append("(" + " OR ".join(text_clauses) + ")")
        where_sql = "WHERE " + " AND ".join(where_clauses)

        sql = f"""
            SELECT
              id,
              source_id,
              vehicle_id,
              listing_id,
              document_type,
              title,
              content,
              metadata,
              created_at
            FROM documents
            {where_sql}
            ORDER BY created_at DESC
            LIMIT %s
        """

        return list(self.conn.execute(sql, [*params, limit]).fetchall())

    def search_document_vector_candidates(
        self,
        *,
        query_embedding: list[float],
        document_type: str | None,
        limit: int,
    ) -> list[dict[str, Any]]:
        if len(query_embedding) != EMBEDDING_DIMENSION:
            raise ValueError(
                f"query_embedding must have {EMBEDDING_DIMENSION} dimensions"
            )

        where_clauses = ["d.embedding IS NOT NULL"]
        params: list[object] = [format_pgvector(query_embedding)]

        if document_type:
            where_clauses.append("d.document_type = %s")
            params.append(document_type)

        params.append(limit)
        where_sql = "WHERE " + " AND ".join(where_clauses)

        query = f"""
            WITH query_embedding AS (
              SELECT %s::vector AS value
            )
            SELECT
              d.id,
              d.source_id,
              d.vehicle_id,
              d.listing_id,
              d.document_type,
              d.title,
              d.content,
              d.metadata,
              d.created_at,
              (1 - (d.embedding <=> q.value))::double precision AS score
            FROM documents d
            CROSS JOIN query_embedding q
            {where_sql}
            ORDER BY
              d.embedding <=> q.value ASC,
              d.created_at DESC,
              d.title ASC,
              d.id ASC
            LIMIT %s
        """

        return list(self.conn.execute(query, params).fetchall())
