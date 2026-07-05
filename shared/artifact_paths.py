"""Helpers for manifest artifact paths.

The current monorepo has a mix of absolute paths and project-relative paths in
``manifest.json`` exports.  The split repositories should write
project-relative paths, but readers need to keep accepting old manifests.
"""

from __future__ import annotations

from pathlib import Path
from urllib.parse import urlparse


PROJECT_URI_PREFIX = "project://"


def is_external_reference(value: str) -> bool:
    """Return True for URLs or other non-filesystem references."""
    parsed = urlparse(value)
    return bool(parsed.scheme and parsed.scheme not in {"project", "file"})


def resolve_artifact_path(project_root: Path, value: str | Path) -> Path:
    """Resolve a manifest artifact value to a filesystem path.

    Accepted input forms:
    - absolute legacy path: ``/Users/.../projects/demo/cad/current/model.stl``
    - project-relative path: ``cad/current/model.stl``
    - explicit project URI: ``project://cad/current/model.stl``
    - file URI: ``file:///Users/.../model.stl``
    """
    raw = str(value)
    if raw.startswith(PROJECT_URI_PREFIX):
        return project_root / raw[len(PROJECT_URI_PREFIX):].lstrip("/")
    if raw.startswith("file://"):
        return Path(urlparse(raw).path)
    path = Path(raw)
    if path.is_absolute():
        return path
    return project_root / path


def manifest_artifact_value(project_root: Path, path: str | Path) -> str:
    """Return the preferred manifest representation for a local artifact.

    Paths under ``project_root`` are written as POSIX project-relative strings.
    Paths outside the project root are preserved as absolute strings because the
    manifest cannot safely make them portable.
    """
    p = Path(path)
    if not p.is_absolute():
        return p.as_posix()

    try:
        rel = p.resolve().relative_to(project_root.resolve())
    except ValueError:
        return str(p)
    return rel.as_posix()


def normalize_export_paths(project_root: Path, exports: dict[str, str]) -> dict[str, str]:
    """Normalize filesystem export paths while preserving external references."""
    out: dict[str, str] = {}
    for key, value in exports.items():
        if is_external_reference(value):
            out[key] = value
        else:
            out[key] = manifest_artifact_value(
                project_root,
                resolve_artifact_path(project_root, value),
            )
    return out
