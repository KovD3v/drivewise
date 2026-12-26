"""Fetch ACI's running-cost tables, then build a catalog v2 overlay bundle.

    build_aci_costs.py fetch --dir <run>
    build_aci_costs.py build --dir <run> --cars <open-data run>/cars.catalog-v2.json

`fetch` downloads one zip from aci.gov.it and records it in <run>/manifest.json.
`build` is offline and deterministic: it writes aci.catalog-v2.json and
report.json. <run> sits directly under the artifact root, which the snapshot's
artifact path is relative to.
"""

import argparse
import hashlib
import json
import os
import sys
import urllib.error
import urllib.request
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from urllib.parse import urlsplit

from pydantic import ValidationError

from app.core.config import PROJECT_ROOT
from app.ingestion import aci_costs
from app.ingestion.catalog import CatalogValidationError
from app.ingestion.catalog_v2 import load_catalog_v2

NAMES = PROJECT_ROOT / "data" / "open-data" / "aci-names.it.json"
USER_AGENT = "drivewise-open-data-builder/2 (+https://github.com/KovD3v/drivewise)"
ALLOWED_HOST = "aci.gov.it"
BUNDLE, REPORT, MANIFEST = "aci.catalog-v2.json", "report.json", "manifest.json"


class FetchError(Exception):
    pass


def check_url(url: str) -> str:
    parts = urlsplit(url)
    if parts.scheme != "https" or parts.hostname != ALLOWED_HOST:
        raise FetchError(f"Refused a request outside https://{ALLOWED_HOST}: {url}")
    return url


class _ApprovedRedirects(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        check_url(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def http_get(url: str, limit: int = aci_costs.MAX_ZIP_BYTES) -> bytes:
    opener = urllib.request.build_opener(_ApprovedRedirects())
    request = urllib.request.Request(check_url(url), headers={"User-Agent": USER_AGENT})
    try:
        with opener.open(request, timeout=60) as response:
            declared = response.headers.get("Content-Length")
            if declared and declared.isdigit() and int(declared) > limit:
                raise FetchError(f"Response declares {declared} bytes; limit {limit}.")
            data = response.read(limit + 1)
    except urllib.error.URLError as error:
        raise FetchError(f"Download failed: {error}") from error
    if len(data) > limit:
        raise FetchError(f"Response exceeds {limit} bytes.")
    return data


def _write_atomic(path: Path, data: bytes) -> None:
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_bytes(data)
    os.replace(tmp, path)


def artifact_name(url: str) -> str:
    return Path(urlsplit(url).path).name


def fetch(run: Path, url: str = aci_costs.ZIP_URL, get=http_get) -> dict:
    """Download the zip once. A repeat with an intact file changes nothing."""
    run.mkdir(parents=True, exist_ok=True)
    manifest_path = run / MANIFEST
    if manifest_path.exists():
        manifest = json.loads(manifest_path.read_text())
        artifact = run / manifest["artifact"]
        if (
            manifest["url"] == url
            and artifact.exists()
            and hashlib.sha256(artifact.read_bytes()).hexdigest() == manifest["sha256"]
        ):
            return manifest
    data = get(url)
    aci_costs.read_rows(data)  # An error page or a changed layout is never stored.
    manifest = {
        "url": url,
        "artifact": artifact_name(url),
        "retrieved_at": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "sha256": hashlib.sha256(data).hexdigest(),
        "bytes": len(data),
        "user_agent": USER_AGENT,
    }
    _write_atomic(run / manifest["artifact"], data)
    _write_atomic(manifest_path, (json.dumps(manifest, indent=1) + "\n").encode())
    return manifest


def build(run: Path, cars_path: Path, names_path: Path = NAMES) -> dict:
    manifest = json.loads((run / MANIFEST).read_text())
    data = (run / manifest["artifact"]).read_bytes()
    sha256 = hashlib.sha256(data).hexdigest()
    if sha256 != manifest["sha256"]:
        raise CatalogValidationError("The stored zip does not match its manifest.")
    rows, skipped = aci_costs.read_rows(data)
    load_catalog_v2(cars_path)  # The car bundle must itself be valid.
    cars = json.loads(cars_path.read_text(), parse_float=Decimal)
    snapshot = {
        "id": aci_costs.stable_id("snapshot", aci_costs.SOURCE_KEY, sha256),
        "source_key": aci_costs.SOURCE_KEY,
        "url": manifest["url"],
        "retrieved_at": manifest["retrieved_at"],
        "published_at": None,
        "content_sha256": sha256,
        # Relative to the artifact root: the run folder's parent.
        "artifact_path": f"{run.resolve().name}/{manifest['artifact']}",
        "media_type": "application/zip",
        "evidence_kind": "sourced",
    }
    bundle, report = aci_costs.build_bundle(
        cars, rows, aci_costs.NameRules.load(names_path), snapshot
    )
    report = {"cars": str(cars_path), "skipped_sheets": skipped, **report}
    payload = bundle.model_dump(mode="json")
    _write_atomic(
        run / BUNDLE,
        (json.dumps(payload, indent=2, ensure_ascii=False) + "\n").encode(),
    )
    _write_atomic(
        run / REPORT, (json.dumps(report, indent=1, ensure_ascii=False) + "\n").encode()
    )
    return report


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)
    fetch_cmd = commands.add_parser("fetch")
    fetch_cmd.add_argument("--dir", type=Path, required=True)
    build_cmd = commands.add_parser("build")
    build_cmd.add_argument("--dir", type=Path, required=True)
    build_cmd.add_argument("--cars", type=Path, required=True)
    build_cmd.add_argument("--names", type=Path, default=NAMES)
    args = parser.parse_args(argv)
    try:
        if args.command == "fetch":
            manifest = fetch(args.dir)
            print(f"Stored {manifest['artifact']} ({manifest['bytes']} bytes).")
            return 0
        report = build(args.dir, args.cars, args.names)
    except (
        FetchError,
        aci_costs.AciError,
        CatalogValidationError,
        ValidationError,
        OSError,
        KeyError,
        json.JSONDecodeError,
    ) as error:
        print(f"ACI costs {args.command} failed: {error}", file=sys.stderr)
        return 1
    print(
        f"{report['variants_with_value']} of {report['variants']} variants and "
        f"{report['models_with_value']} of {report['models']} models have a cost; "
        f"{report['variants_with_range']} from several rows. Reasons: {report['reasons']}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
