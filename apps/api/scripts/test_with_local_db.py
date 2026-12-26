"""Run the API tests against a throwaway local PostgreSQL 18 with pgvector.

Needs no Docker and no installed PostgreSQL: the binaries come from the `local-db`
extra. Arguments go to pytest; without a path the whole API suite runs.

    bun run test:api:db
    bun run test:api:db apps/api/tests/test_migrations.py -x
"""

import os
import signal
import subprocess
import sys
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path


API_ROOT = Path(__file__).resolve().parents[1]
# The major version of the CI service image, pgvector/pgvector:pg18.
POSTGRES_VERSION = 18


@contextmanager
def local_database() -> Iterator[str]:
    """Yield the URL of a new, empty server that is stopped and deleted at the end."""
    from pixeltable_pgserver import get_server

    with tempfile.TemporaryDirectory(prefix="drivewise-test-db-") as folder:
        server = get_server(
            Path(folder) / "data",
            cleanup_mode="stop",
            postgres_version=POSTGRES_VERSION,
        )
        try:
            yield server.get_uri()
        finally:
            server.stop()


def pytest_arguments(arguments: list[str]) -> list[str]:
    """Add the API suite when no argument names an existing file or folder."""
    if any(Path(argument.split("::")[0]).exists() for argument in arguments):
        return arguments
    return [*arguments, str(API_ROOT)]


def main(argv: list[str] | None = None) -> int:
    arguments = pytest_arguments(sys.argv[1:] if argv is None else argv)
    # A terminated run (a tool timeout, for example) must still stop its server.
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(128 + signal.SIGTERM))
    with local_database() as url:
        # Both URLs, so no test can reach a database named in .env or the shell.
        environment = os.environ | {
            "APP_ENV": "test",
            "DATABASE_URL": url,
            "TEST_DATABASE_URL": url,
        }
        return subprocess.run(
            [sys.executable, "-m", "pytest", *arguments], env=environment
        ).returncode


if __name__ == "__main__":
    raise SystemExit(main())
