"""Command line entry. Generation uses the same job service as the API."""

import argparse
import json
import sys
from pathlib import Path

from app.core.config import get_settings
from app.core.health import build_health
from app.core.logging import configure_logging
from app.domain.errors import IngestionError
from app.pipeline.ingest import IncomingFile
from app.providers.registry import select_provider
from app.benchmark import run_benchmark
from app.services.pipeline import run_job


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m app.cli")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("health", help="Print process health as JSON.")
    generate = sub.add_parser("generate", help="Run the try-on pipeline.")
    generate.add_argument("--garment", required=True, type=Path)
    generate.add_argument("--mannequin", required=True, type=Path)
    generate.add_argument("--category", required=True)
    generate.add_argument("--output", required=True, type=Path)
    generate.add_argument("--provider", default="none")
    benchmark = sub.add_parser("benchmark", help="Run the four priority garments and write quality reports.")
    benchmark.add_argument("--output", required=True, type=Path)
    benchmark.add_argument("--provider", default="none")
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
    if args.command == "generate":
        return _generate(args)
    if args.command == "benchmark":
        return _benchmark(args)
    return 2


def _generate(args: argparse.Namespace) -> int:
    settings = get_settings().model_copy(
        update={
            "tryon_provider": args.provider,
            "storage_dir": Path(args.output).resolve(),
        }
    )
    mannequin = Path(args.mannequin).resolve()
    if mannequin != settings.mannequin_path.resolve():
        _emit_error("mannequin_mismatch", "The mannequin does not match the locked reference.")
        return 1
    garment = Path(args.garment)
    if not garment.is_file():
        _emit_error("missing_garment", "The garment file could not be read.")
        return 1
    try:
        record = run_job(
            primary=IncomingFile(
                filename=garment.name,
                content=garment.read_bytes(),
                content_type=None,
                role="primary",
            ),
            details=[],
            category=args.category,
            mannequin_id="men",
            settings=settings,
            provider=select_provider(settings),
        )
    except IngestionError as exc:
        _emit_error(exc.code, exc.message)
        return 1
    json.dump(record.model_dump(), sys.stdout, indent=2)
    sys.stdout.write("\n")
    return 0 if record.status in {"review_required", "succeeded"} else 1


def _benchmark(args: argparse.Namespace) -> int:
    settings = get_settings().model_copy(
        update={
            "tryon_provider": args.provider,
            "storage_dir": Path(args.output).resolve(),
        }
    )
    reports = run_benchmark(settings, Path(args.output).resolve())
    json.dump([report.model_dump() for report in reports], sys.stdout, indent=2)
    sys.stdout.write("\n")
    return 1 if any(report.machine_status == "FAIL" for report in reports) else 0


def _emit_error(code: str, message: str) -> None:
    json.dump({"code": code, "message": message, "details": []}, sys.stdout, indent=2)
    sys.stdout.write("\n")


if __name__ == "__main__":
    raise SystemExit(main())
