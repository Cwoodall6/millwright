"""Top-level Millwright orchestration CLI."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path


def _run_cad_mini(args: argparse.Namespace) -> int:
    """Invoke the CAD-mini runner with the positional project subcommand shape."""
    from agents.cad_mini.runner import main as cad_mini_main

    argv = ["cad-mini", "--project", str(args.project)]
    if args.file is not None:
        argv.extend(["--file", str(args.file)])
    if args.name:
        argv.extend(["--name", args.name])
    if args.render:
        argv.append("--render")
    if args.drawings:
        argv.append("--drawings")
    if args.step:
        argv.append("--step")

    old_argv = sys.argv
    try:
        sys.argv = argv
        return cad_mini_main()
    finally:
        sys.argv = old_argv


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)

    cad_mini = subparsers.add_parser("cad-mini", help="Run the CAD-mini workflow")
    cad_mini.add_argument("project", type=Path)
    cad_mini.add_argument("--file", type=Path, default=None)
    cad_mini.add_argument("--name", default="")
    cad_mini.add_argument("--render", action="store_true")
    cad_mini.add_argument("--drawings", action="store_true")
    cad_mini.add_argument("--step", action="store_true")
    cad_mini.set_defaults(func=_run_cad_mini)

    args = parser.parse_args()
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
