"""Run the dbt project (staging -> marts -> reporting + all data tests) against the warehouse."""

from __future__ import annotations

import logging
import os
from pathlib import Path

from dbt.cli.main import dbtRunner

log = logging.getLogger(__name__)

DBT_DIR = Path(__file__).resolve().parents[2] / "dbt"


def run_dbt(warehouse_path: Path, command: str = "build", extra: list[str] | None = None) -> bool:
    """Invoke dbt programmatically. Returns True when all models built and no test errored."""
    os.environ["WBP_WAREHOUSE_PATH"] = str(warehouse_path.resolve())
    args = [command, "--project-dir", str(DBT_DIR), "--profiles-dir", str(DBT_DIR), *(extra or [])]
    log.info("dbt %s", " ".join(args))
    result = dbtRunner().invoke(args)
    if result.exception:
        log.error("dbt crashed: %s", result.exception)
    return bool(result.success)
