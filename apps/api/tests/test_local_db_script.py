import importlib.util
import os
import signal
import subprocess
from contextlib import contextmanager
from pathlib import Path

import pytest


API_ROOT = Path(__file__).resolve().parents[1]
SCRIPT_PATH = API_ROOT / "scripts/test_with_local_db.py"
URL = "postgresql://postgres@/postgres?host=/tmp/throwaway"


@pytest.fixture
def script():
    spec = importlib.util.spec_from_file_location("drivewise_local_db", SCRIPT_PATH)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    previous = signal.getsignal(signal.SIGTERM)
    yield module
    signal.signal(signal.SIGTERM, previous)


@pytest.fixture
def events(script, monkeypatch):
    seen = []

    @contextmanager
    def database():
        try:
            yield URL
        finally:
            seen.append("stopped")

    monkeypatch.setattr(script, "local_database", database)
    return seen


def test_failing_run_keeps_its_exit_code_and_never_sees_another_database(
    script, events, monkeypatch
):
    monkeypatch.setenv("DATABASE_URL", "postgresql://remote.invalid/app")
    monkeypatch.setenv("TEST_DATABASE_URL", "postgresql://remote.invalid/test")

    def run(command, env):
        events.append((command[1:], env["DATABASE_URL"], env["TEST_DATABASE_URL"]))
        return subprocess.CompletedProcess(command, 1)

    monkeypatch.setattr(script.subprocess, "run", run)

    assert script.main([str(SCRIPT_PATH), "-x"]) == 1
    assert events == [
        (["-m", "pytest", str(SCRIPT_PATH), "-x"], URL, URL),
        "stopped",
    ]


def test_terminated_run_still_stops_its_database(script, events, monkeypatch):
    def run(command, env):
        os.kill(os.getpid(), signal.SIGTERM)

    monkeypatch.setattr(script.subprocess, "run", run)

    with pytest.raises(SystemExit) as stopped:
        script.main([])
    assert stopped.value.code == 128 + signal.SIGTERM
    assert events == ["stopped"]


def test_whole_suite_runs_only_when_no_path_is_named(script):
    assert script.pytest_arguments(["-q"]) == ["-q", str(API_ROOT)]
    named = [f"{SCRIPT_PATH}::test_x", "-q"]
    assert script.pytest_arguments(named) == named
