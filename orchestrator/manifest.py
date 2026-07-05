"""Atomic load/save of projects/<name>/manifest.json."""

from __future__ import annotations

import json
import os
from pathlib import Path

from shared.manifest_schema import (
    AgentRecord,
    CadAgentRecord,
    Manifest,
    migrate,
)


class ManifestNotFoundError(FileNotFoundError):
    """Raised when manifest.json is expected but absent."""


def load_manifest(path: Path) -> Manifest:
    """Read and validate a manifest. Migrates older versions on the fly."""
    if not path.exists():
        raise ManifestNotFoundError(str(path))
    raw = json.loads(path.read_text())
    raw = migrate(raw)
    return Manifest.model_validate(raw)


def save_manifest(path: Path, manifest: Manifest) -> None:
    """Atomically write a manifest. Validates before writing."""
    dumped = manifest.model_dump(mode="json")
    Manifest.model_validate(dumped)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(dumped, indent=2) + "\n")
    os.replace(tmp, path)


def update_agent(path: Path, agent_name: str, record: AgentRecord | CadAgentRecord) -> Manifest:
    """Read manifest, set agents[agent_name] = record, write back atomically."""
    m = load_manifest(path)
    m.agents[agent_name] = record
    save_manifest(path, m)
    return m
