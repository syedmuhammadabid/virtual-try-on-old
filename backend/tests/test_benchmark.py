"""The priority benchmark records a measured provider failure and writes no try-on PNG."""

import hashlib
import json
from pathlib import Path

from app.benchmark import BENCHMARK_SAMPLES, run_benchmark
from app.core.config import Settings, repo_root


def test_priority_benchmark_reports_the_blocked_provider(tmp_path: Path) -> None:
    originals = {
        relative: hashlib.sha256((repo_root() / relative).read_bytes()).hexdigest()
        for _sample, _name, relative, _category in BENCHMARK_SAMPLES
    }
    settings = Settings(
        storage_dir=tmp_path / "storage",
        assets_dir=repo_root() / "assets",
        allow_paid_inference=False,
        tryon_provider="none",
        fashn_poll_interval_seconds=0,
    )
    output = tmp_path / "reports"
    reports = run_benchmark(settings, output)

    assert [report.sample_id for report in reports] == ["B1", "B2", "B3", "B4"]
    assert [report.product_name for report in reports] == [
        "midnight_pique",
        "burgundy_fleece",
        "forest_technical",
        "charcoal_flat_front",
    ]
    for report in reports:
        assert report.generation_status == "failed"
        assert report.error_code == "unavailable"
        assert report.machine_status == "FAIL"
        assert report.visual_status == "REVIEW_REQUIRED"
        assert report.review_status == "REVIEW_REQUIRED"
        assert report.deliverable_count == 0
        names = [check.name for check in report.checks]
        assert "opaque_rgb" in names
        assert "alpha_edge" in names
        edge = next(check for check in report.checks if check.name == "alpha_edge")
        assert edge.status == "REVIEW_REQUIRED"
        written = json.loads((output / f"{report.product_name}_quality_report.json").read_text(encoding="utf-8"))
        assert written["visual_status"] == "REVIEW_REQUIRED"
        assert written["machine_status"] == "FAIL"
    assert list(tmp_path.rglob("*_mannequin.png")) == []
    assert list(tmp_path.rglob("*_transparent.png")) == []
    assert list(tmp_path.rglob("*_overlay.png")) == []
    for relative, digest in originals.items():
        assert hashlib.sha256((repo_root() / relative).read_bytes()).hexdigest() == digest
