"""Command-line entry point for the Baysöz Labs GitOps reconciliation oracle."""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence

from . import __author__, __email__, __version__
from .loader import LoadError, load_paths, load_text
from .model import Severity
from .report import render_json, render_text
from .rules import run_rules
from .sarif import to_sarif

__all__ = ["build_parser", "main"]

_DESCRIPTION = (
    "Offline GitOps reconciliation-graph oracle for Argo CD and Flux. "
    "Detects dependency cycles, readiness gaps, dual ownership, and "
    "sync-order hazards with deterministic text, JSON, and SARIF output. "
    f"{__author__} <{__email__}>"
)
_EPILOG = (
    f"Maintained by {__author__} <{__email__}> | "
    "https://github.com/yazilimbaysoz-svg/baysoz-gitopslattice"
)


def build_parser() -> argparse.ArgumentParser:
    """Construct the argument parser (exposed for documentation and tests)."""
    parser = argparse.ArgumentParser(
        prog="gitopslattice",
        description=_DESCRIPTION,
        epilog=_EPILOG,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "path",
        nargs="*",
        metavar="PATH",
        help="YAML file or directory to scan; use '-' to read from stdin",
    )
    parser.add_argument(
        "--format",
        choices=("text", "json", "sarif"),
        default="text",
        help="output format (default: text)",
    )
    parser.add_argument(
        "--fail-on",
        choices=("critical", "high", "medium", "low", "none"),
        default="high",
        help="exit non-zero when a finding reaches this severity (default: high)",
    )
    parser.add_argument(
        "--no-dangling",
        action="store_true",
        help="disable GITOPS002 dangling dependsOn checks for multi-repo corpora",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"gitopslattice {__version__} — {__author__} <{__email__}>",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Run the CLI and return a process exit code."""
    parser = build_parser()
    args = parser.parse_args(argv)

    threshold = None if args.fail_on == "none" else Severity(args.fail_on)
    paths = list(args.path) or ["."]

    try:
        if paths == ["-"]:
            resources, documents = load_text(sys.stdin.read(), "<stdin>")
            files = 1
        else:
            resources, files, documents = load_paths(paths)
    except LoadError as exc:
        print(f"gitopslattice: error: {exc}", file=sys.stderr)
        return 2

    result = run_rules(
        resources,
        files_scanned=files,
        documents_scanned=documents,
        check_dangling=not args.no_dangling,
    )

    if args.format == "json":
        print(render_json(result, __version__))
    elif args.format == "sarif":
        print(to_sarif(result, __version__))
    else:
        print(render_text(result, __version__, threshold))

    return 1 if result.fails(threshold) else 0
