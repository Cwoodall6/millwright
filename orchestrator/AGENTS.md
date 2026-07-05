# orchestrator — `mech` CLI

Project lifecycle and agent dispatch. The `mech` command lives here.

## Commands

| Command | Purpose |
|---|---|
| `mech new <name>` | Scaffold `projects/<name>/` from `templates/` |
| `mech status [name]` | Print manifest summary (last run, status per agent) |
| `mech cad <name>` | Run CAD harness on `projects/<name>/cad/model.py` |
| `mech cad-check <name>` | Validate investigation pack before a CAD run |
| `mech pcb <name>` | Run PCB harness on `projects/<name>/pcb/circuit.ato` |
| `mech fab <name>` | Bundle fab pack (Gerbers/BOM/CPL) for the last PCB run |

If invoked from inside `projects/<name>/`, the `<name>` arg is inferred.

## Layout

- `cli.py` — Typer entry point. One `@app.command` per subcommand.
- `project.py` — `Project.load(path)`, scaffold/lookup, `project.toml` parsing.
- `manifest.py` — read/write `projects/<name>/manifest.json`. Schema in `shared/`.
- `runners.py` — `invoke_runner(agent, project, ...)` dispatches to `agents/<name>/runner.py`.

## Manifest contract

Every agent run mutates `projects/<name>/manifest.json`:

- `agents.<name>.last_run`, `.status`, `.tier_used`, `.exports`, `.warnings`
- `contract.*` — cross-agent values (board outline DXF, board thickness, mounting holes). CAD reads these to mate parts to the PCB. See `agents/cad/refs/pcb-mating.md`.

## Extending

To add a new agent (e.g. `firmware/`):

1. Create `agents/<name>/runner.py` with a `run(project, **kwargs) -> dict` entry point.
2. Register it in `runners.py`.
3. Add a `@app.command` in `cli.py`.
4. Extend the manifest schema in `shared/`.

## Templates

`templates/` (sibling dir) — scaffolds copied by `mech new`. One subdir per agent default.
