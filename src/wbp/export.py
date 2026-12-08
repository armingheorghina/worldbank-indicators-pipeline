"""Export the reporting layer to CSV (deterministically ordered, diff-friendly)."""

from __future__ import annotations

import logging
from pathlib import Path

import duckdb

log = logging.getLogger(__name__)

EXPORTS = {
    "q1_missing_data": "reporting.rpt_missing_data",
    "q1_completeness_summary": "reporting.rpt_completeness_summary",
    "q2_yoy_change": "reporting.rpt_yoy_change",
    "q3_latest_comparison": "reporting.rpt_latest_comparison",
    "q4_income_group_by_year": "reporting.rpt_income_group_by_year",
    "country_year_wide": "marts.fct_country_year_wide",
}


def export_reports(warehouse_path: Path, reports_dir: Path) -> list[Path]:
    reports_dir.mkdir(parents=True, exist_ok=True)
    written = []
    # same (read-write) config as dbt-duckdb, which may still hold the file open in-process
    with duckdb.connect(str(warehouse_path)) as con:
        for name, relation in EXPORTS.items():
            out = reports_dir / f"{name}.csv"
            con.execute(
                f"COPY (SELECT * FROM {relation} ORDER BY ALL) TO '{out}' (HEADER, DELIMITER ',')"
            )
            n = con.execute(f"SELECT count(*) FROM {relation}").fetchone()[0]  # type: ignore[index]
            log.info("exported %-28s %5d rows -> %s", name, n, out)
            written.append(out)
    return written
