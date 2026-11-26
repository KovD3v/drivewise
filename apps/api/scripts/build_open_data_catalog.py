"""Fetch open registry data into a run directory, then build catalog v2 bundles."""

import argparse
import csv
import hashlib
import io
import json
import os
import sys
import time
import urllib.error
import urllib.request
import zipfile
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlsplit

from pydantic import ValidationError

from app.core.config import PROJECT_ROOT
from app.ingestion import open_data

DATA = PROJECT_ROOT / "data" / "open-data"
# The Lithuanian host answers a library's default name with a challenge page; it
# serves a client that says who it is.
USER_AGENT = "drivewise-open-data-builder/2 (+https://github.com/KovD3v/drivewise)"
CARS, TWO_WHEELERS = "cars.catalog-v2.json", "two-wheelers.catalog-v2.json"
# Only the registries the builder asks, over HTTPS, may answer or redirect.
ALLOWED_HOSTS = frozenset(
    urlsplit(url).hostname
    for url in (
        open_data.EEA_URL,
        open_data.RDW_URL,
        open_data.MOTOSPECDB_URL,
        *(registry.url for registry in open_data.REGISTRIES),
    )
)
# The largest response kept; the MotoSpecDB dataset, the biggest, is far below it.
MAX_RESPONSE_BYTES = 50 * 1024 * 1024
CHUNK_BYTES = 1024 * 1024
# A bulk register is one file of up to 1 GB. It is cached, never kept as evidence.
MAX_BULK_BYTES = 2 * 1024**3
MAX_BULK_CSV_BYTES = 4 * 1024**3
# The Swiss approval file holds cells of several thousand characters.
MAX_CSV_FIELD = 4 * 1024 * 1024


class UnsafeResponse(open_data.OpenDataError):
    """A response that must not become evidence; retrying cannot heal it."""


def check_url(url: str) -> str:
    parts = urlsplit(url)
    if parts.scheme != "https" or parts.hostname not in ALLOWED_HOSTS:
        raise UnsafeResponse(
            f"Refused a request outside the approved registries: {url}"
        )
    return url


class ApprovedRedirects(urllib.request.HTTPRedirectHandler):
    """Follow a redirect only over HTTPS to an approved registry host."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        check_url(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _opener() -> urllib.request.OpenerDirector:
    return urllib.request.build_opener(ApprovedRedirects())


def read_capped(response, limit: int | None = None) -> bytes:
    """The whole body, refused as soon as it passes the limit."""
    limit = MAX_RESPONSE_BYTES if limit is None else limit
    declared = response.headers.get("Content-Length") if response.headers else None
    if declared and declared.isdigit() and int(declared) > limit:
        raise UnsafeResponse(
            f"Response declares {declared} bytes; the limit is {limit}."
        )
    chunks, size = [], 0
    while chunk := response.read(CHUNK_BYTES):
        size += len(chunk)
        if size > limit:
            raise UnsafeResponse(f"Response exceeds {limit} bytes.")
        chunks.append(chunk)
    return b"".join(chunks)


def http_get(url: str, *, attempts: int = 4, pause: float = 1.0) -> bytes:
    """One request per second (the RDW robots file asks for it); retry what can heal."""
    check_url(url)
    opener = _opener()
    for attempt in range(1, attempts + 1):
        time.sleep(pause)
        request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        try:
            with opener.open(request, timeout=90) as response:
                check_url(response.geturl())
                return read_capped(response)
        except urllib.error.HTTPError as error:
            if error.code < 500 and error.code != 429:
                raise
            failure = error
        except (urllib.error.URLError, TimeoutError) as error:
            failure = error
        if attempt == attempts:
            raise failure
        time.sleep(2**attempt)
    raise AssertionError("unreachable")


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as file:
        while chunk := file.read(CHUNK_BYTES):
            digest.update(chunk)
    return digest.hexdigest()


def download_bulk(url: str, target: Path, *, attempts: int = 3) -> dict:
    """Stream one bulk file to disk; return what the extract records about it."""
    check_url(url)
    partial = target.with_name(f".{target.name}.{os.getpid()}.part")
    target.parent.mkdir(parents=True, exist_ok=True)
    try:
        for attempt in range(1, attempts + 1):
            time.sleep(1.0)
            request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
            try:
                with _opener().open(request, timeout=90) as response:
                    final_url = check_url(response.geturl())
                    declared = response.headers.get("Content-Length")
                    if (
                        declared
                        and declared.isdigit()
                        and int(declared) > MAX_BULK_BYTES
                    ):
                        raise UnsafeResponse(
                            f"{url} declares {declared} bytes; the limit is "
                            f"{MAX_BULK_BYTES}."
                        )
                    digest, size = hashlib.sha256(), 0
                    with partial.open("wb") as file:
                        while chunk := response.read(CHUNK_BYTES):
                            size += len(chunk)
                            if size > MAX_BULK_BYTES:
                                raise UnsafeResponse(
                                    f"{url} exceeds {MAX_BULK_BYTES} bytes."
                                )
                            digest.update(chunk)
                            file.write(chunk)
                    if declared and declared.isdigit() and int(declared) != size:
                        raise TimeoutError(f"{url} ended after {size} bytes")
                    os.replace(partial, target)
                    return {
                        "url": url,
                        "final_url": final_url,
                        "retrieved_at": datetime.now(UTC).isoformat(timespec="seconds"),
                        "last_modified": response.headers.get("Last-Modified"),
                        "bytes": size,
                        "sha256": digest.hexdigest(),
                    }
            except urllib.error.HTTPError as error:
                if error.code < 500 and error.code != 429:
                    raise
                failure = error
            except (urllib.error.URLError, TimeoutError, ConnectionError) as error:
                failure = error
            if attempt == attempts:
                raise failure
            time.sleep(2**attempt)
    finally:
        partial.unlink(missing_ok=True)
    raise AssertionError("unreachable")


def bulk_file(registry: open_data.Registry, directory: Path) -> tuple[Path, dict]:
    """The registry's file in the cache folder, downloaded when it is not there.

    A cached file is used again only while it still has the recorded hash."""
    target = directory / f"{registry.key}.download"
    record = directory / f"{registry.key}.json"
    if target.is_file() and record.is_file():
        info = json.loads(record.read_text())
        if info.get("url") == registry.url and info.get("sha256") == _sha256(target):
            return target, info
    info = download_bulk(registry.url, target)
    _write(record, _json(info))
    return target, info


@contextmanager
def bulk_lines(path: Path, registry: open_data.Registry) -> Iterator[tuple]:
    """(lines of the registry's CSV, the zip member read or None)."""
    if not zipfile.is_zipfile(path):
        with path.open(encoding=registry.encoding, newline="") as lines:
            yield lines, None
        return
    with zipfile.ZipFile(path) as archive:
        members = [m for m in archive.infolist() if not m.is_dir()]
        if len(members) != 1 or not members[0].filename.lower().endswith(".csv"):
            raise UnsafeResponse(
                f"{registry.key}: the archive must hold one CSV file; it holds "
                f"{[m.filename for m in members][:5]}."
            )
        member = members[0]
        if member.file_size > MAX_BULK_CSV_BYTES:
            raise UnsafeResponse(
                f"{registry.key}: {member.filename} unpacks to {member.file_size} bytes."
            )
        with archive.open(member) as raw:
            lines = io.TextIOWrapper(raw, encoding=registry.encoding, newline="")
            yield lines, {"name": member.filename, "bytes": member.file_size}


def bulk_get(directory: Path):
    """How `fetch` turns the request of a bulk registry into its stored extract."""

    def get(request: open_data.Request) -> bytes:
        registry = next(r for r in open_data.REGISTRIES if r.key == request.registry)
        print(f"{registry.key}: reading {registry.url}", flush=True)
        path, info = bulk_file(registry, directory)
        csv.field_size_limit(MAX_CSV_FIELD)
        with bulk_lines(path, registry) as (lines, member):
            file = info | ({"member": member} if member else {})
            return open_data.registry_extract(request, lines, file)

    return get


def _write(path: Path, text: str) -> None:
    """Replace the file whole: readers see the old file or the new one, never half."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    try:
        temporary.write_text(text)
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def _previous_bundles(previous: Path, artifact_root: Path) -> dict:
    """The published bundles of the previous run; refused when there are none."""
    if not previous.is_dir():
        raise open_data.OpenDataError(
            f"--previous {previous} is not a run folder; the history would be lost."
        )
    if previous.resolve().parent != artifact_root:
        raise open_data.OpenDataError(
            "Keep the previous run next to the new one: evidence paths are "
            "relative to their common folder."
        )
    earlier = {
        name: json.loads((previous / name).read_text())
        for name in (CARS, TWO_WHEELERS)
        if (previous / name).is_file()
    }
    if not earlier:
        raise open_data.OpenDataError(
            f"--previous {previous} holds no {CARS} or {TWO_WHEELERS}; refusing to "
            "build without the published history."
        )
    return {CARS: None, TWO_WHEELERS: None} | earlier


def _json(data) -> str:
    return json.dumps(data, indent=1, ensure_ascii=False) + "\n"


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["fetch", "build"])
    parser.add_argument("--run-dir", type=Path, required=True)
    parser.add_argument("--names", type=Path, default=DATA / "car-names.it.json")
    parser.add_argument(
        "--two-wheelers", type=Path, default=DATA / "two-wheelers.it.json"
    )
    parser.add_argument(
        "--register-dir",
        type=Path,
        help="Also write the gap register here (the committed copy lives in docs/).",
    )
    parser.add_argument(
        "--previous",
        type=Path,
        help="The run directory whose bundles are already published. The new bundles "
        "then keep its vehicles, variants and history, and add only what changed.",
    )
    parser.add_argument(
        "--bulk-dir",
        type=Path,
        help="Where fetch caches the bulk registers of Finland, Lithuania and "
        "Switzerland (1.6 GB). Default: bulk/ in the run directory. Delete it after "
        "the fetch: the run keeps an extract of each file.",
    )
    parser.add_argument(
        "--no-bulk",
        action="store_true",
        help="Fetch without the bulk registers; the build then leaves transmission "
        "and drivetrain unknown.",
    )
    parser.add_argument(
        "--without-register",
        action="append",
        default=[],
        choices=[registry.key for registry in open_data.REGISTRIES],
        help="Build the cars without this bulk register, as if it had not been "
        "fetched. Repeat for several.",
    )
    args = parser.parse_args(argv)
    if args.previous and args.previous.resolve() == args.run_dir.resolve():
        # Building into the published run would rewrite its bundles and report.
        print(
            "Open-data build failed: --previous and --run-dir are the same run folder; "
            "fetch into a new run folder.",
            file=sys.stderr,
        )
        return 1
    name_map = json.loads(args.names.read_text())
    two_wheelers = json.loads(args.two_wheelers.read_text())
    run = open_data.Run(args.run_dir)
    try:
        if args.command == "fetch":
            fetched = open_data.fetch(
                run,
                name_map,
                two_wheelers,
                http_get,
                bulk_get=None
                if args.no_bulk
                else bulk_get(args.bulk_dir or args.run_dir / "bulk"),
            )
            print(f"Fetched {fetched} responses; the run holds {len(run.manifest)}.")
            return 0
        earlier = {CARS: None, TWO_WHEELERS: None}
        if args.previous:
            earlier = _previous_bundles(args.previous, run.artifact_root)
        # The previous bundles go in first: a copied response keeps its snapshot.
        cars, car_report = open_data.build_cars(
            run, name_map, earlier[CARS], frozenset(args.without_register)
        )
        bikes, bike_report = open_data.build_two_wheelers(
            run, two_wheelers, earlier[TWO_WHEELERS]
        )
        report = {"cars": car_report, "two_wheelers": bike_report}
        if args.without_register:
            report["without_registers"] = sorted(args.without_register)
            print(f"built without: {', '.join(report['without_registers'])}")
        if args.previous:
            report["update"] = {}
            for label, name in (("cars", CARS), ("two_wheelers", TWO_WHEELERS)):
                if earlier[name] is None:
                    continue
                fresh, fresh_report = (
                    (cars, car_report) if label == "cars" else (bikes, bike_report)
                )
                merged, update = open_data.continue_bundle(
                    earlier[name], fresh, fresh_report
                )
                report["update"][label] = update
                if label == "cars":
                    cars = merged
                else:
                    bikes = merged
                print(
                    f"{label} update: {len(update['revised'])} values revised, "
                    f"{update['unchanged']} unchanged, "
                    f"{len(update['new_variants'])} new variants, "
                    f"{len(update['identity_differs'])} identities differ, "
                    f"{len(update['identity_review'])} additions held for review"
                )
        # Coverage describes the bundles written, so after --previous the merged ones.
        covered = {
            "cars": open_data.coverage(cars),
            "two_wheelers": open_data.coverage(bikes),
        }
        register = open_data.gap_register(run, car_report, bike_report, covered)
        # Everything is serialised before the first file is replaced.
        texts = {
            args.run_dir / name: _json(data)
            for name, data in {
                CARS: cars,
                TWO_WHEELERS: bikes,
                "report.json": report,
            }.items()
            if data is not None
        }
        markdown = open_data.gap_register_markdown(register)
        for directory in filter(None, [args.run_dir, args.register_dir]):
            texts[directory / "open-data-gaps.json"] = _json(register)
            texts[directory / "open-data-gaps.md"] = markdown
        for path, text in texts.items():
            _write(path, text)
        for name, bundle in ((CARS, cars), (TWO_WHEELERS, bikes)):
            if bundle is None:
                # A bundle from an earlier build of this folder no longer matches it.
                (args.run_dir / name).unlink(missing_ok=True)
        for label, bundle in (("cars", cars), ("two-wheelers", bikes)):
            if bundle:
                print(
                    f"{label}: {len(bundle['vehicles'])} vehicles, "
                    f"{len(bundle['variants'])} variants, "
                    f"{len(bundle['observations'])} observations"
                )
        print(
            f"gaps: {len(register['gaps'])} per-model, "
            f"{len(register['dataset_gaps'])} for every model"
        )
        print(f"artifact root for the import: {run.artifact_root}")
        return 0
    except (open_data.OpenDataError, ValidationError, OSError, ValueError) as error:
        print(
            f"Open-data {args.command} failed: {type(error).__name__}: {error}",
            file=sys.stderr,
        )
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
