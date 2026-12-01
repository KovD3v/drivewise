# Local Ingestion

Drivewise includes a local ingestion pipeline for synthetic fixture documents.

Real manufacturer collection is implemented separately by the
[OpenRouter catalog agent with Tinyfish Fetch and optional Firecrawl](scraping.md). This page describes the older
local-fixture command; its behavior is unchanged.

## Fixture Location

Default fixtures live in:

```text
data/fixtures/ingestion/
```

Supported file types:

- `.md`
- `.txt`
- `.json`

The initial fixtures are synthetic and cover Fiat Panda, Toyota Yaris Hybrid, and a Fiat Panda listing.

## Command

Run migrations first, then ingest local fixtures into the database configured by `DATABASE_URL`:

```bash
. .venv/bin/activate
python apps/api/scripts/migrate.py
python apps/api/scripts/ingest_local.py --path data/fixtures/ingestion
```

The command creates or reuses a `sources` row named `Drivewise Local Fixture Ingestion` with source type `curated_internal`, then writes fixture content into `documents`.

## Deduplication

The pipeline computes a SHA-256 `content_hash` after normalizing line endings. The hash is stored in `documents.metadata.content_hash`.

Document handling is conservative:

- same `source_id` and same `content_hash`: skip;
- same `source_id` and same `metadata.local_path` but changed content: update the document row;
- otherwise: insert a new document row.

The schema is not changed for this MVP pipeline.

## Read API

Ingested documents can be inspected through the backend read-only API:

```text
GET /documents
GET /documents/{document_id}
```

`GET /documents` supports filters for `source_id`, `vehicle_id`, `listing_id`, exact `document_type`, case-insensitive contains query `q`, `limit` up to `100`, and zero-based `offset`.

The API returns stored content and metadata, including `content_hash`, `local_path`, `proposed_vehicle`, `proposed_listing`, and `unparsed_fields`. It does not expose embeddings and does not write proposed values into `vehicles` or `listings`.

## Normalization

`normalize_vehicle_document` extracts only explicit labeled fields such as:

- `Make`
- `Model`
- `Year`
- `Price EUR`
- `Mileage km`
- `Fuel type`
- `Condition`
- `Location region`

Recognized values are stored as proposals in document metadata:

- `metadata.proposed_vehicle`
- `metadata.proposed_listing`

Uncertain or unparsed fields remain in `metadata.unparsed_fields`. The pipeline does not create or overwrite `vehicles`, `vehicle_specs`, or `listings`.

## Limits

- No external HTTP calls.
- No embeddings.
- No LLM parsing.
- No automatic vehicle/listing writes beyond `documents`.
- Fixture values are synthetic and not authoritative.

The manufacturer agent emits catalog v2 evidence bundles for explicit publication;
it does not route specifications through this older `documents` fixture importer.
