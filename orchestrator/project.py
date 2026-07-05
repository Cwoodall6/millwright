"""Project lifecycle: scaffolding, loading, status reporting.

A Project is a directory under projects/<name>/ containing project.toml,
manifest.json, and per-agent subdirs. Scaffolding copies from
templates/project/ — see Task 9 for the template files."""

from __future__ import annotations

import shutil
import tomllib
from dataclasses import dataclass
from pathlib import Path

from orchestrator.manifest import load_manifest, save_manifest
from shared.manifest_schema import Manifest


REPO_ROOT = Path(__file__).resolve().parent.parent
TEMPLATE_DIR = REPO_ROOT / "templates" / "project"


class ProjectAlreadyExistsError(FileExistsError):
    pass


class ProjectNotFoundError(FileNotFoundError):
    pass


@dataclass(frozen=True)
class Project:
    root: Path
    name: str

    @classmethod
    def scaffold(cls, root: Path, *, name: str) -> "Project":
        if root.exists():
            raise ProjectAlreadyExistsError(str(root))
        if not TEMPLATE_DIR.exists():
            raise FileNotFoundError(
                f"project template missing at {TEMPLATE_DIR} — "
                "run Task 9 first."
            )
        shutil.copytree(TEMPLATE_DIR, root)
        # Patch the templated project name into both project.toml and manifest.json
        proj_toml = root / "project.toml"
        text = proj_toml.read_text().replace("__PROJECT_NAME__", name)
        proj_toml.write_text(text)
        m = Manifest(schema_version=1, project_name=name)
        save_manifest(root / "manifest.json", m)
        return cls(root=root, name=name)

    @classmethod
    def load(cls, root: Path) -> "Project":
        if not (root / "project.toml").exists():
            raise ProjectNotFoundError(f"{root} is not a mechatronics project")
        raw = tomllib.loads((root / "project.toml").read_text())
        return cls(root=root, name=raw["project"]["name"])

    def load_manifest(self) -> Manifest:
        return load_manifest(self.root / "manifest.json")

    def status(self) -> dict:
        m = self.load_manifest()
        agents = {}
        for agent in ("cad", "pcb", "drafter"):
            rec = m.agents.get(agent)
            agents[agent] = rec.status if rec else "pending"
        return {
            "name": self.name,
            "root": str(self.root),
            "agents": agents,
            "contract_present": m.contract is not None,
        }
