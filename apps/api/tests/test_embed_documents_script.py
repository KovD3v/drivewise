import importlib.util
from contextlib import nullcontext
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[3]
SCRIPT_PATH = ROOT / "apps/api/scripts/embed_documents.py"


def load_embed_script():
    spec = importlib.util.spec_from_file_location(
        "drivewise_embed_documents",
        SCRIPT_PATH,
    )
    assert spec is not None
    assert spec.loader is not None

    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_embed_documents_script_requires_fake_provider(monkeypatch, capsys, tmp_path):
    monkeypatch.setenv(
        "DATABASE_URL",
        "postgresql://drivewise:secret@db.example.test/drivewise?sslmode=require",
    )
    module = load_embed_script()

    exit_code = module.main(["--provider", "openai"], env_path=tmp_path / ".env")

    captured = capsys.readouterr()
    assert exit_code == 1
    assert "Only the fake provider is available" in captured.err


def test_embed_documents_script_dry_run_does_not_write(
    monkeypatch,
    capsys,
    tmp_path,
    conn,
):
    monkeypatch.setenv(
        "DATABASE_URL",
        "postgresql://drivewise:secret@db.example.test/drivewise?sslmode=require",
    )
    module = load_embed_script()
    monkeypatch.setattr(module.psycopg, "connect", lambda *args, **kwargs: nullcontext(conn))

    exit_code = module.main(
        ["--provider", "fake", "--limit", "1"],
        env_path=tmp_path / ".env",
    )

    captured = capsys.readouterr()
    assert exit_code == 0
    assert "Embedding dry-run plan" in captured.out
    assert "Provider: fake" in captured.out
    assert "Documents selected: 1" in captured.out
    assert "Embedded: 0" in captured.out
    assert "No database writes were made." in captured.out
    assert embedded_count(conn) == 0
    assert "secret" not in captured.out


def test_embed_documents_script_write_updates_embeddings(
    monkeypatch,
    capsys,
    tmp_path,
    conn,
):
    monkeypatch.setenv(
        "DATABASE_URL",
        "postgresql://drivewise:secret@db.example.test/drivewise?sslmode=require",
    )
    module = load_embed_script()
    monkeypatch.setattr(module.psycopg, "connect", lambda *args, **kwargs: nullcontext(conn))

    exit_code = module.main(
        [
            "--provider",
            "fake",
            "--write",
            "--limit",
            "1",
            "--model",
            "fake-embedding-1536",
        ],
        env_path=tmp_path / ".env",
    )

    captured = capsys.readouterr()
    assert exit_code == 0
    assert "Embedding write result" in captured.out
    assert "Embedded: 1" in captured.out
    assert "Skipped existing: 0" in captured.out
    assert embedded_count(conn, model="fake-embedding-1536") == 1


def test_embed_documents_script_rejects_a_bad_limit_before_connecting(
    monkeypatch, capsys, tmp_path
):
    module = load_embed_script()
    monkeypatch.setattr(module.psycopg, "connect", lambda *args, **kwargs: pytest.fail("connected"))

    exit_code = module.main(
        ["--provider", "fake", "--limit", "0"], env_path=tmp_path / ".env"
    )

    assert exit_code == 1
    assert "limit must be between 1 and 100" in capsys.readouterr().err


def test_embed_documents_script_does_not_import_openai():
    module = load_embed_script()

    assert "openai" not in module.__dict__


def embedded_count(conn, *, model: str | None = None) -> int:
    return conn.execute(
        "SELECT count(*) AS count FROM documents WHERE embedding IS NOT NULL "
        "AND (%s::text IS NULL OR embedding_model = %s)",
        (model, model),
    ).fetchone()["count"]
