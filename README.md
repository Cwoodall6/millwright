<p align="center">
  <img src="static/pipeline.svg" alt="Millwright CAD workflow" width="100%">
</p>

# Millwright

**Millwright** is an open-source CAD agent workflow for turning mechanical intent into printable, validated CAD assemblies.

Describe the part, bracket, fixture, enclosure, or assembly you want. Millwright gives a coding agent the project structure, build123d workflow, export rules, and validation loop needed to produce manufacturing-ready CAD artifacts instead of one-off scripts.

## What it does

- **Builds parametric CAD models** with build123d, named dimensions, and reusable part boundaries
- **Supports CAD-mini edits** for small constrained changes without reopening the whole design problem
- **Exports named artifacts** such as STL, STEP, SVG previews, and manifest records
- **Checks printability** before handoff, including geometry health and fabrication profile expectations
- **Validates assemblies** with FreeCAD-oriented checks where the project needs multi-part fit
- **Persists project context** through manifests so downstream tools can render, lay out, document, or fabricate from the same source of truth

## Setup prompt

Paste into Claude Code, Codex, or another coding agent with shell access:

```text
Set up https://github.com/Cwoodall6/millwright for me.

Clone the repo, install the Python dependencies with uv, read the README, and run the CLI help commands for millwright-cad and millwright-cad-mini. Do not use any private project folders or existing personal project assets as examples. After setup, tell me where the repo is installed and wait for the CAD brief.
```

## Manual install

```bash
git clone https://github.com/Cwoodall6/millwright ~/Developer/millwright
cd ~/Developer/millwright
uv sync
```

Check the installed entry points:

```bash
uv run millwright-cad --help
uv run millwright-cad-mini --help
```

## Usage

Start from a project folder that contains a clear design brief:

```bash
cd /path/to/your/cad-project
claude    # or codex, opencode, another shell-capable coding agent
```

Then ask for the smallest useful CAD outcome:

```text
Use Millwright to design a printable wall-mount bracket for a small rectangular device. Propose the model structure, wait for approval, then generate the CAD artifacts and validation manifest.
```

Millwright is intentionally workflow-oriented: the agent should propose the modeling strategy, wait for approval, build the model, export artifacts, validate the result, and leave the project state readable for the next tool.

## How it works

The CAD agent does not guess from a blank file. It works through a structured loop:

1. **Brief** - capture dimensions, constraints, manufacturing method, and acceptance checks
2. **Model** - create focused build123d parts with named dimensions and clear coordinate frames
3. **Check** - run printability, geometry, and assembly checks against the intended fabrication profile
4. **Export** - emit named STL/STEP/SVG artifacts and previews
5. **Manifest** - record what was built so renderers, layout tools, and documentation agents can continue from the same state

## Design principles

1. **Parametric first.** Dimensions should be named and adjustable, not buried in one-off geometry.
2. **Validate before handoff.** A pretty preview is not enough; exported geometry must survive checks.
3. **Small agents, clear contracts.** CAD, CAD-mini, rendering, layout, and documentation should communicate through artifacts and manifests.
4. **No private examples.** Public examples must be synthetic and generic.
5. **Readable projects beat clever scripts.** Six months later, another agent or human should understand what changed and why.

## Compatibility note

This public split still exposes the current implementation under `agents.cad.*` and `agents.cad_mini.*`. The package names `millwright.cad.*` and `millwright.cad_mini.*` are compatibility aliases for downstream migration.
