"""Command line entry. Generation is intentionally absent until the pipeline exists."""

import argparse
import json
import sys

from app.core.config import get_settings
from app.core.health import build_health
from app.core.logging import configure_logging


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m app.cli")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("health", help="Print process health as JSON.")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    settings = get_settings()
    configure_logging(settings.log_level)
    if args.command == "health":
        report = build_health(settings)
        json.dump(report.model_dump(), sys.stdout, indent=2)
        sys.stdout.write("\n")
        return 0 if report.status == "ok" else 1
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
