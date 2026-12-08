"""Raw (bronze) layer: immutable landing files + DuckDB raw tables.

Idempotency model
-----------------
* ``raw.api_responses`` is content-addressed: one row per distinct page payload
  (``response_id`` = sha256 of request identity + canonical payload). Re-fetching
  unchanged data inserts nothing (``ON CONFLICT DO NOTHING``).
* ``raw.entity_snapshots`` records, per run, the *complete* set of pages that made
  up a logical dataset (``entity_key``). It is written in one transaction only
  after all pages of that dataset were fetched and validated, so a partially
  failed fetch can never become the "current" snapshot.
* Landing files under ``data/raw/<entity>/<response_id>.json`` are written once and
  never modified (data-lake analogue of S3/ADLS).
"""

from __future__ import annotations

import json
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import duckdb

from wbp.client import ApiPage
from wbp.config import ScopeConfig

DDL = """
CREATE SCHEMA IF NOT EXISTS raw;

CREATE TABLE IF NOT EXISTS raw.ingestion_runs (
    run_id            VARCHAR PRIMARY KEY,
    started_at        TIMESTAMPTZ NOT NULL,
    finished_at       TIMESTAMPTZ,
    status            VARCHAR NOT NULL,          -- running | succeeded | failed
    config_json       JSON NOT NULL,
    entities_ok       INTEGER,
    entities_failed   INTEGER,
    new_responses     INTEGER,
    error             VARCHAR,
    data_mode         VARCHAR                    -- live | replay
);

CREATE TABLE IF NOT EXISTS raw.api_responses (
    response_id          VARCHAR PRIMARY KEY,    -- sha256(entity|page|canonical payload)
    entity_key           VARCHAR NOT NULL,
    request_url          VARCHAR NOT NULL,
    page                 INTEGER NOT NULL,
    pages                INTEGER NOT NULL,
    total                INTEGER NOT NULL,
    source_last_updated  VARCHAR,
    http_status          INTEGER NOT NULL,
    payload              JSON NOT NULL,
    first_fetched_at     TIMESTAMPTZ NOT NULL,
    first_run_id         VARCHAR NOT NULL,
    landing_path         VARCHAR NOT NULL
);

CREATE TABLE IF NOT EXISTS raw.entity_snapshots (
    run_id        VARCHAR NOT NULL,
    entity_key    VARCHAR NOT NULL,
    page          INTEGER NOT NULL,
    response_id   VARCHAR NOT NULL,
    request_url   VARCHAR NOT NULL,
    fetched_at    TIMESTAMPTZ NOT NULL,
    PRIMARY KEY (run_id, entity_key, page)
);

-- Requested scope = the *current* configuration, replaced on every run.
-- dbt builds the dense country x indicator x year spine from these tables.
CREATE TABLE IF NOT EXISTS raw.config_countries (
    country_iso3 VARCHAR PRIMARY KEY
);

CREATE TABLE IF NOT EXISTS raw.config_years (
    year INTEGER PRIMARY KEY
);

CREATE TABLE IF NOT EXISTS raw.config_indicators (
    indicator_code          VARCHAR PRIMARY KEY,
    short_name              VARCHAR NOT NULL,
    unit                    VARCHAR,
    aggregation             VARCHAR NOT NULL,
    weight_code             VARCHAR,
    numerator_code          VARCHAR,
    denominator_code        VARCHAR,
    valid_min               DOUBLE,
    valid_max               DOUBLE,
    max_abs_yoy_pct         DOUBLE
);
"""


def _safe_dirname(entity_key: str) -> str:
    return entity_key.replace(":", "__").replace("/", "_")


class RawStore:
    def __init__(self, warehouse_path: Path, raw_dir: Path) -> None:
        warehouse_path.parent.mkdir(parents=True, exist_ok=True)
        raw_dir.mkdir(parents=True, exist_ok=True)
        self.raw_dir = raw_dir
        self.con = duckdb.connect(str(warehouse_path))
        self.con.execute(DDL)
        # forward-compatible with warehouses created before `data_mode` existed
        self.con.execute(
            "ALTER TABLE raw.ingestion_runs ADD COLUMN IF NOT EXISTS data_mode VARCHAR"
        )

    def close(self) -> None:
        self.con.close()

    # ------------------------------------------------------------------ runs
    def start_run(self, run_id: str, config: dict[str, Any], data_mode: str = "live") -> None:
        self.con.execute(
            "INSERT INTO raw.ingestion_runs (run_id, started_at, status, config_json, data_mode) "
            "VALUES (?, ?, 'running', ?, ?)",
            [run_id, datetime.now(UTC), json.dumps(config, default=str), data_mode],
        )

    def finish_run(
        self,
        run_id: str,
        *,
        status: str,
        entities_ok: int,
        entities_failed: int,
        new_responses: int,
        error: str | None,
    ) -> None:
        self.con.execute(
            "UPDATE raw.ingestion_runs SET finished_at = ?, status = ?, entities_ok = ?, "
            "entities_failed = ?, new_responses = ?, error = ? WHERE run_id = ?",
            [datetime.now(UTC), status, entities_ok, entities_failed, new_responses, error, run_id],
        )

    # ------------------------------------------------------------------ snapshots
    def save_entity_snapshot(self, run_id: str, pages: Sequence[ApiPage]) -> int:
        """Persist all pages of one dataset atomically. Returns number of *new* payloads."""
        new = 0
        self.con.execute("BEGIN TRANSACTION")
        try:
            for p in pages:
                landing = self._write_landing_file(p)
                inserted = self.con.execute(
                    """
                    INSERT INTO raw.api_responses VALUES (?,?,?,?,?,?,?,?,?,?,?,?)
                    ON CONFLICT (response_id) DO NOTHING
                    RETURNING response_id
                    """,
                    [
                        p.response_id,
                        p.entity_key,
                        p.request_url,
                        p.page,
                        p.pages,
                        p.total,
                        p.source_last_updated,
                        p.http_status,
                        p.payload_canonical,
                        p.fetched_at,
                        run_id,
                        str(landing),
                    ],
                ).fetchall()
                new += len(inserted)
                self.con.execute(
                    "INSERT INTO raw.entity_snapshots VALUES (?,?,?,?,?,?)",
                    [run_id, p.entity_key, p.page, p.response_id, p.request_url, p.fetched_at],
                )
            self.con.execute("COMMIT")
        except Exception:
            self.con.execute("ROLLBACK")
            raise
        return new

    def _write_landing_file(self, p: ApiPage) -> Path:
        path = self.raw_dir / _safe_dirname(p.entity_key) / f"{p.response_id}.json"
        if not path.exists():  # immutable, content-addressed: never overwrite
            path.parent.mkdir(parents=True, exist_ok=True)
            tmp = path.with_suffix(".tmp")
            tmp.write_text(
                json.dumps(
                    {
                        "request_url": p.request_url,
                        "fetched_at": p.fetched_at.isoformat(),
                        "http_status": p.http_status,
                        "payload": p.payload,
                    },
                    indent=1,
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
            tmp.replace(path)  # atomic rename
        return path

    # ------------------------------------------------------------------ scope
    def replace_config_scope(self, scope: ScopeConfig) -> None:
        """Mirror the current config into raw.config_* (single source of truth for dbt)."""
        indicators = [
            (
                i.code,
                i.short_name,
                i.unit,
                i.aggregation,
                i.weight,
                i.derived_from.numerator if i.derived_from else None,
                i.derived_from.denominator if i.derived_from else None,
                i.valid_min,
                i.valid_max,
                i.max_abs_yoy_pct,
            )
            for i in scope.indicators
        ]
        self.con.execute("BEGIN TRANSACTION")
        try:
            for table in ("config_countries", "config_years", "config_indicators"):
                self.con.execute(f"DELETE FROM raw.{table}")
            self.con.executemany(
                "INSERT INTO raw.config_countries VALUES (?)", [(c,) for c in scope.countries]
            )
            self.con.executemany(
                "INSERT INTO raw.config_years VALUES (?)", [(y,) for y in scope.years]
            )
            self.con.executemany(
                "INSERT INTO raw.config_indicators VALUES (?,?,?,?,?,?,?,?,?,?)", indicators
            )
            self.con.execute("COMMIT")
        except Exception:
            self.con.execute("ROLLBACK")
            raise
