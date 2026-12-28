"""Every script in the book runs and prints exactly what the book shows.

After an intended change: UPDATE_BOOK=1 uv run pytest tests/test_book.py
"""
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

BOOK = Path(__file__).parents[1] / "book"
NOT_RUN = {"workshop", "ch15_mcp_server"}
SCRIPTS = sorted(p.stem for p in BOOK.glob("*.py") if p.stem not in NOT_RUN)
NEEDS_DOCKER = {"ch08_sandbox", "agent"}


def run(name):
    return subprocess.run([sys.executable, BOOK / f"{name}.py"], capture_output=True,
                          text=True, timeout=120)


@pytest.fixture(scope="module")
def runs():
    with ThreadPoolExecutor(4) as pool:
        return dict(zip(SCRIPTS, pool.map(run, SCRIPTS)))


@pytest.fixture(scope="module")
def docker():
    try:
        return subprocess.run(["docker", "info"], capture_output=True).returncode == 0
    except FileNotFoundError:
        return False


@pytest.mark.parametrize("name", SCRIPTS)
def test_script_prints_what_the_book_shows(name, runs, docker):
    if name in NEEDS_DOCKER and not docker:
        pytest.skip("needs a running Docker")
    if name == "ch15_mcp":
        pytest.importorskip("mcp")
    done = runs[name]
    assert done.returncode == 0, done.stderr
    expected = BOOK / "output" / f"{name}.txt"
    if os.environ.get("UPDATE_BOOK"):
        expected.write_text(done.stdout)
    assert done.stdout == expected.read_text()
