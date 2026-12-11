import os
import sys
from pathlib import Path

import psycopg
from psycopg.rows import dict_row

from app.core.config import ENV_FILE_KEYS, load_env_file


PLACEHOLDER_TOKENS = (
    "your-user",
    "your-password",
    "***",
    "your-neon-host",
    "your-test-host",
    "your-database",
    "your-test-database",
)
DATABASE_URL_NOT_SET = (
    "DATABASE_URL is not set. Create .env from .env.example and set "
    "DATABASE_URL, or export DATABASE_URL in your shell."
)


def contains_placeholder_database_url(database_url: str) -> bool:
    return any(token in database_url for token in PLACEHOLDER_TOKENS)


def script_database_url(
    env_path: Path,
    *,
    placeholder: str,
    missing: str = DATABASE_URL_NOT_SET,
    allowed_keys: frozenset[str] = ENV_FILE_KEYS,
) -> str | None:
    """DATABASE_URL from the environment or env_path; None after printing the
    script's message when it is empty or still a placeholder."""
    load_env_file(env_path, allowed_keys=allowed_keys)
    database_url = os.getenv("DATABASE_URL", "").strip()
    if not database_url:
        print(missing, file=sys.stderr)
        return None
    if contains_placeholder_database_url(database_url):
        print(placeholder, file=sys.stderr)
        return None
    return database_url


def connect(database_url: str, *, autocommit: bool = False) -> psycopg.Connection:
    return psycopg.connect(database_url, row_factory=dict_row, autocommit=autocommit)
