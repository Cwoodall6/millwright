import subprocess
import sys
from pathlib import Path

import pytest

FIXTURES = Path(__file__).parent / "fixtures"


def _run(args: list[str]) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, "-m", "agents.cad.plan_render", *args],
        capture_output=True,
        text=True,
    )


@pytest.mark.parametrize(
    "screen,inputs_name",
    [
        ("approach-cards", "approach-cards-default.json"),
        ("decomposition", "decomposition-default.json"),
        ("fastener-map", "fastener-map-default.json"),
        ("fillet-swatches", "fillet-swatches-default.json"),
        ("grid-overlay", "grid-overlay-default.json"),
    ],
)
def test_cli_screen_writes_html(tmp_path: Path, screen: str, inputs_name: str):
    out = tmp_path / "screen.html"
    result = _run(
        [
            screen,
            "--project-dir",
            str(FIXTURES / "proj_with_contract"),
            "--inputs",
            str(FIXTURES / inputs_name),
            "--out",
            str(out),
        ]
    )
    assert result.returncode == 0, result.stderr
    text = out.read_text()
    assert "<h2>" in text
    assert "</" in text


def test_cli_missing_project_toml_exits_2(tmp_path: Path):
    out = tmp_path / "screen.html"
    result = _run(
        [
            "approach-cards",
            "--project-dir",
            str(tmp_path),
            "--inputs",
            str(FIXTURES / "approach-cards-default.json"),
            "--out",
            str(out),
        ]
    )
    assert result.returncode == 2, (result.returncode, result.stderr)
    assert "project.toml" in result.stderr


def test_cli_bad_inputs_exits_3(tmp_path: Path):
    bad = tmp_path / "bad.json"
    bad.write_text('{"approaches": "not a list"}')
    out = tmp_path / "screen.html"
    result = _run(
        [
            "approach-cards",
            "--project-dir",
            str(FIXTURES / "proj_with_contract"),
            "--inputs",
            str(bad),
            "--out",
            str(out),
        ]
    )
    assert result.returncode == 3, (result.returncode, result.stderr)


def test_cli_unknown_screen_exits_nonzero(tmp_path: Path):
    out = tmp_path / "screen.html"
    result = _run(
        [
            "nonsense",
            "--project-dir",
            str(FIXTURES / "proj_with_contract"),
            "--inputs",
            str(FIXTURES / "approach-cards-default.json"),
            "--out",
            str(out),
        ]
    )
    assert result.returncode != 0
