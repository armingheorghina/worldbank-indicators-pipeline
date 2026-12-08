"""Observable Framework data loader: warehouse marts + reporting views -> Parquet files in a zip.

Runs at build time (`npm run build`). Reads the DuckDB warehouse produced by `wbp run`
(path from $WBP_WAREHOUSE_PATH, default ../data/warehouse.duckdb relative to site/).
"""

from __future__ import annotations

import io
import json
import os
import sys
import tempfile
import zipfile
from pathlib import Path

import duckdb

WAREHOUSE = Path(os.environ.get("WBP_WAREHOUSE_PATH", "../data/warehouse.duckdb")).resolve()
DBT_RESULTS = Path("../dbt/target/run_results.json").resolve()

TABLES = {
    "observations": """
        select f.country_iso3, c.country_name, c.income_group_name, c.region_name,
               f.indicator_code, i.indicator_short_name, i.indicator_name, i.unit,
               f.year, f.value, f.observation_status, f.is_reported,
               f.source_request_url, f.source_page, f.source_json_path, f.source_response_id,
               f.source_last_updated, f.ingestion_run_id, f.fetched_at
        from marts.fct_indicator_observation f
        join marts.dim_country c using (country_iso3)
        join marts.dim_indicator i using (indicator_code)
    """,
    "countries": "select * exclude (source_response_id) from marts.dim_country",
    "indicators": "select * exclude (source_response_id) from marts.dim_indicator",
    "missing": "select * from reporting.rpt_missing_data",
    "completeness": "select * from reporting.rpt_completeness_summary",
    "yoy": "select * from reporting.rpt_yoy_change",
    "latest": "select * from reporting.rpt_latest_comparison",
    "income_groups": "select * from reporting.rpt_income_group_by_year",
    "runs": """
        select run_id, started_at, finished_at, status, coalesce(data_mode, 'live') as data_mode,
               entities_ok, entities_failed, new_responses, error
        from raw.ingestion_runs
    """,
    "meta": """
        select
            (select run_id from raw.ingestion_runs order by started_at desc limit 1)   as run_id,
            (select coalesce(data_mode, 'live') from raw.ingestion_runs
              order by started_at desc limit 1)                                        as data_mode,
            (select status from raw.ingestion_runs order by started_at desc limit 1)  as run_status,
            (select max(source_last_updated) from marts.fct_indicator_observation)    as source_last_updated,
            (select count(*) from marts.dim_country)                                  as countries,
            (select count(*) from marts.dim_indicator)                                as indicators,
            (select count(distinct year) from marts.fct_indicator_observation)        as years,
            (select min(year) from marts.fct_indicator_observation)                   as first_year,
            (select max(year) from marts.fct_indicator_observation)                   as last_year,
            (select count(*) filter (where is_reported) from marts.fct_indicator_observation) as reported,
            (select count(*) from marts.fct_indicator_observation)                    as expected,
            current_timestamp                                                         as built_at
    """,
}


def js_friendly(con: duckdb.DuckDBPyConnection, sql: str) -> str:
    """Cast 64-bit integers to INTEGER so they reach JavaScript as numbers, not BigInt."""
    cols = con.execute(f"DESCRIBE ({sql})").fetchall()
    exprs = [
        f'CAST("{name}" AS INTEGER) AS "{name}"' if typ in ("BIGINT", "HUGEINT", "UBIGINT")
        else f'"{name}"'
        for name, typ, *_ in cols
    ]
    return f"SELECT {', '.join(exprs)} FROM ({sql})"


def load_dbt_results(con: duckdb.DuckDBPyConnection) -> str | None:
    """Expose the latest `dbt build` results (tests + models) as a table, if available."""
    if not DBT_RESULTS.exists():
        return None
    data = json.loads(DBT_RESULTS.read_text())
    rows = [
        (
            r["unique_id"].split(".")[0],
            r["unique_id"].split(".")[-1] if r["unique_id"].startswith("model.")
            else r["unique_id"].split(".")[2],
            r["status"],
            r.get("failures"),
            round(r.get("execution_time") or 0, 3),
        )
        for r in data["results"]
    ]
    con.execute(
        "CREATE TEMP TABLE dbt_results (resource_type VARCHAR, name VARCHAR, status VARCHAR, "
        "failures INTEGER, execution_time DOUBLE)"
    )
    con.executemany("INSERT INTO dbt_results VALUES (?,?,?,?,?)", rows)
    generated = data.get("metadata", {}).get("generated_at")
    return f"select *, '{generated}' as generated_at from dbt_results"


def main() -> None:
    if not WAREHOUSE.exists():
        sys.exit(f"warehouse not found at {WAREHOUSE} - run `make run` first")
    buf = io.BytesIO()
    with (
        duckdb.connect(str(WAREHOUSE), read_only=True) as con,
        tempfile.TemporaryDirectory() as tmp,
        zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf,
    ):
        tables = dict(TABLES)
        if dbt_sql := load_dbt_results(con):
            tables["dq_results"] = dbt_sql
        for name, sql in tables.items():
            out = Path(tmp) / f"{name}.parquet"
            con.execute(f"COPY ({js_friendly(con, sql)}) TO '{out}' (FORMAT parquet)")
            zf.write(out, f"{name}.parquet")
    sys.stdout.buffer.write(buf.getvalue())


if __name__ == "__main__":
    main()
