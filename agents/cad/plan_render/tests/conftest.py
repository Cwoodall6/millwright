"""Snapshot helper. Run with SNAPSHOT_UPDATE=1 to regenerate expected files."""
from __future__ import annotations

import os
from pathlib import Path

import pytest

FIXTURES = Path(__file__).parent / "fixtures"
EXPECTED = FIXTURES / "expected"


@pytest.fixture
def assert_snapshot():
    def _assert(actual: str, name: str) -> None:
        EXPECTED.mkdir(parents=True, exist_ok=True)
        path = EXPECTED / name
        if os.environ.get("SNAPSHOT_UPDATE") == "1":
            path.write_text(actual)
            return
        if not path.exists():
            raise AssertionError(
                f"snapshot missing: {path}. Re-run with SNAPSHOT_UPDATE=1 to create it."
            )
        expected = path.read_text()
        assert actual == expected, (
            f"snapshot mismatch for {name}. Diff actual vs {path}; "
            "re-run with SNAPSHOT_UPDATE=1 to update if the change is intended."
        )

    return _assert
