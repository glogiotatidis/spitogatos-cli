"""Live smoke test. Opt in with SPITOGATOS_LIVE=1 (needs a valid cookie).

    SPITOGATOS_LIVE=1 pytest -m live
"""

from __future__ import annotations

import json
import os
import subprocess
import sys

import pytest

pytestmark = [
    pytest.mark.live,
    pytest.mark.skipif(
        os.environ.get("SPITOGATOS_LIVE") != "1",
        reason="set SPITOGATOS_LIVE=1 (and a valid session cookie)",
    ),
]


def test_search_schema():
    completed = subprocess.run(
        [sys.executable, "-m", "spitogatos_cli", "search", "athina-kentro",
         "--json", "-n", "3"],
        capture_output=True, text=True, timeout=120,
    )
    document = json.loads(completed.stdout)
    error = document.get("error") or {}
    if completed.returncode == 4 and (
        error.get("code") == "blocked" or error.get("status") == 403
    ):
        pytest.skip("Imperva block (no/expired cookie or flagged IP)")
    assert completed.returncode == 0, completed.stderr
    assert document["ok"] is True
    assert document["count"] == len(document["results"])
    assert 1 <= document["count"] <= 3
    assert len({row["id"] for row in document["results"]}) == document["count"]
    for row in document["results"]:
        assert row["id"]
        assert row["url"] and row["url"].startswith("http")
