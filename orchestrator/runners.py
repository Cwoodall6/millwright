"""Subprocess wrappers for sub-agent CLIs.

Each sub-agent's `runner.py` must:
  - Take its config from CLI flags (we pass --project <path>).
  - Print human-readable logs to stdout (and stderr) freely.
  - Print a SINGLE JSON document on the LAST line of stdout.
  - Exit 0 on success, non-zero on failure.

`invoke_runner` runs the subprocess, captures stdout, parses the trailing
JSON line, and returns it (or raises AgentRunFailure)."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Any


class AgentRunFailure(RuntimeError):
    """Raised when a sub-agent runner fails or emits an unparseable result."""


def parse_trailing_json(stdout: str) -> dict[str, Any]:
    """Parse the last non-empty line of `stdout` as JSON."""
    lines = [ln for ln in stdout.splitlines() if ln.strip()]
    if not lines:
        raise AgentRunFailure("agent produced no output")
    last = lines[-1]
    try:
        return json.loads(last)
    except json.JSONDecodeError as exc:
        raise AgentRunFailure(
            f"trailing line is not JSON: {last!r}\n--- full stdout ---\n{stdout}"
        ) from exc


def invoke_runner(
    cmd: list[str],
    *,
    cwd: Path | None = None,
    env: dict[str, str] | None = None,
    timeout: float = 600.0,
) -> dict[str, Any]:
    """Run a sub-agent runner as a subprocess and return its parsed JSON.

    Stdout is captured. Stderr is forwarded to the parent's stderr (so
    error output is visible to the user immediately). Non-zero exit
    raises AgentRunFailure with the full stdout attached."""
    proc = subprocess.run(
        cmd,
        cwd=cwd,
        env=env,
        capture_output=True,
        text=True,
        timeout=timeout,
    )
    if proc.stderr:
        # Forward agent stderr to ours so users see logs in real time.
        # (subprocess.run capture_output buffers it — this is a one-shot dump.)
        import sys as _sys
        _sys.stderr.write(proc.stderr)
    if proc.returncode != 0:
        # Try to parse the trailing JSON anyway for the error block;
        # fall back to raising with raw output if even that fails.
        try:
            payload = parse_trailing_json(proc.stdout)
            raise AgentRunFailure(
                f"agent {cmd[0]!r} exited {proc.returncode}: "
                f"errors={payload.get('errors')}"
            )
        except AgentRunFailure:
            raise AgentRunFailure(
                f"agent {cmd[0]!r} exited {proc.returncode}; "
                f"stdout was:\n{proc.stdout}"
            )
    return parse_trailing_json(proc.stdout)
