"""Stage an artifact-backed bundle, or explicitly publish a staged batch."""

import argparse
import sys
from pathlib import Path
from uuid import UUID

import psycopg
from pydantic import ValidationError

from app.core.config import PROJECT_ROOT
from app.core.database_url import connect, script_database_url
from app.catalog.contract import CatalogValidationError
from app.ingestion.catalog_v2 import load_catalog_v2
from app.ingestion.catalog_v2_writer import (
    SyntheticSourceError,
    check_synthetic_sources,
    publish_catalog_v2,
    stage_catalog_v2,
)
from app.ingestion.files import verify_artifacts


def main(argv=None, env_path=PROJECT_ROOT / ".env") -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check", type=Path, metavar="BUNDLE")
    mode.add_argument("--stage", type=Path, metavar="BUNDLE")
    mode.add_argument("--publish", type=UUID, metavar="BATCH_ID")
    parser.add_argument("--artifact-root", type=Path, required=True)
    parser.add_argument("--adopt-legacy", action="store_true")
    parser.add_argument(
        "--allow-synthetic",
        action="store_true",
        help="Demo or test databases only: let sourced evidence from test hosts "
        "or synthetic licences rank.",
    )
    args = parser.parse_args(argv)
    if args.adopt_legacy and not args.publish:
        parser.error("--adopt-legacy requires --publish")
    try:
        payload = (
            load_catalog_v2(args.check or args.stage) if not args.publish else None
        )
        if payload is not None:
            check_synthetic_sources(payload, allow_synthetic=args.allow_synthetic)
        if args.check:
            verify_artifacts(payload, args.artifact_root)
            print("Catalog v2 and artifact hashes are valid.")
            return 0
        refusal = "Configure DATABASE_URL before staging or publishing."
        database_url = script_database_url(
            env_path, missing=refusal, placeholder=refusal
        )
        if database_url is None:
            return 1
        with connect(database_url, autocommit=True) as conn:
            if args.stage:
                batch_id = stage_catalog_v2(
                    conn, payload, artifact_root=args.artifact_root
                )
                print(f"Staged batch: {batch_id}")
            else:
                result = publish_catalog_v2(
                    conn,
                    args.publish,
                    artifact_root=args.artifact_root,
                    adopt_legacy=args.adopt_legacy,
                    allow_synthetic=args.allow_synthetic,
                )
                print(f"Batch {args.publish}: {result}")
        return 0
    except SyntheticSourceError as error:
        print(f"Catalog v2 operation refused: {error}", file=sys.stderr)
        return 1
    except (CatalogValidationError, ValidationError, psycopg.Error, OSError) as error:
        # SQL errors and validation input can contain credentials or scraped content.
        print(
            f"Catalog v2 operation failed ({type(error).__name__}); no partial publication.",
            file=sys.stderr,
        )
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
