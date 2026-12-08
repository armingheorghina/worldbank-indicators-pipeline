"""Shared fixtures. Nothing here touches the network: every test uses recorded API responses."""

from __future__ import annotations

import json
import shutil
import socket
from collections.abc import Callable
from pathlib import Path

import pytest

from wbp.config import PipelineConfig

ROOT = Path(__file__).resolve().parents[1]
RECORDED = ROOT / "tests" / "fixtures" / "api"


@pytest.fixture(autouse=True)
def _no_network(monkeypatch: pytest.MonkeyPatch) -> None:
    """Hard guarantee that tests never call the live API."""

    def guard(*args: object, **kwargs: object) -> None:
        raise RuntimeError("network access is disabled in tests")

    monkeypatch.setattr(socket, "create_connection", guard)
    monkeypatch.setattr(socket.socket, "connect", guard)


@pytest.fixture
def fixtures_dir(tmp_path: Path) -> Path:
    """A private, mutable copy of the recorded API responses."""
    dst = tmp_path / "api"
    shutil.copytree(RECORDED, dst)
    return dst


@pytest.fixture
def cfg(tmp_path: Path) -> PipelineConfig:
    """Project config with storage redirected to tmp and instant retries."""
    base = PipelineConfig.load(ROOT / "config" / "pipeline.yaml")
    data = base.model_dump()
    data["storage"] = {
        "raw_dir": tmp_path / "raw",
        "warehouse_path": tmp_path / "warehouse.duckdb",
        "reports_dir": tmp_path / "reports",
    }
    data["api"].update(per_page=25, backoff_initial_seconds=0, backoff_max_seconds=0, max_retries=2)
    return PipelineConfig.model_validate(data)


Mutator = Callable[[list], None]


@pytest.fixture
def mutate_fixture(fixtures_dir: Path) -> Callable[[str, Mutator], None]:
    """Edit a recorded response in place, e.g. to simulate a correction or a gap."""

    def _mutate(name: str, fn: Mutator) -> None:
        path = fixtures_dir / name
        payload = json.loads(path.read_text())
        fn(payload)
        payload[0]["total"] = len(payload[1] or [])
        path.write_text(json.dumps(payload))

    return _mutate


def find_row(payload: list, iso3: str, year: int) -> dict:
    return next(r for r in payload[1] if r["countryiso3code"] == iso3 and r["date"] == str(year))
