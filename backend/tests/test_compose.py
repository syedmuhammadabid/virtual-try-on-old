"""Phase 9 compose layout. The live health check is run outside pytest."""

from pathlib import Path

from app.core.config import repo_root


def _service_names(compose_text: str) -> list[str]:
    names: list[str] = []
    in_services = False
    for line in compose_text.splitlines():
        if line == "services:":
            in_services = True
            continue
        if in_services and line and not line.startswith(" "):
            break
        if in_services and line.startswith("  ") and not line.startswith("   ") and line.endswith(":"):
            names.append(line.strip()[:-1])
    return names


def test_compose_runs_api_and_web_without_a_queue() -> None:
    root = repo_root()
    compose = (root / "docker-compose.yml").read_text(encoding="utf-8")
    assert _service_names(compose) == ["api", "web"]
    assert "redis" not in compose.lower()
    assert "8765:8765" in compose
    assert "3460:3460" in compose
    assert "./assets:/opt/virtual-try-on/assets:ro" in compose
    assert (root / "backend" / "Dockerfile").is_file()
    assert (root / "frontend" / "Dockerfile").is_file()
    assert Path(root / "docs" / "image-quality.md").is_file()
