"""End-to-end: replayed API -> raw layer -> dbt build (models + DQ tests). Offline.

Covers idempotent re-runs, corrected source data, missing data, failure isolation,
data-quality failures and config-driven scope changes.
"""

from __future__ import annotations

from pathlib import Path

import duckdb
import httpx
import pytest

from tests.conftest import find_row
from wbp.config import PipelineConfig
from wbp.export import export_reports
from wbp.ingest import IngestResult, run_ingestion
from wbp.replay import replay_transport
from wbp.transform import run_dbt

pytestmark = pytest.mark.e2e

FACT_KEY_COLS = "country_iso3, indicator_code, year, value, observation_status, source_response_id"


def run(cfg: PipelineConfig, fixtures: Path, transport: httpx.BaseTransport | None = None):
    result = run_ingestion(
        cfg, transport=transport or replay_transport(fixtures), data_mode="replay"
    )
    return result, run_dbt(cfg.storage.warehouse_path)


def q(cfg: PipelineConfig, sql: str) -> list[tuple]:
    with duckdb.connect(str(cfg.storage.warehouse_path)) as con:
        return con.execute(sql).fetchall()


def scalar(cfg: PipelineConfig, sql: str):
    return q(cfg, sql)[0][0]


def fact_snapshot(cfg: PipelineConfig) -> list[tuple]:
    return q(cfg, f"select {FACT_KEY_COLS} from marts.fct_indicator_observation order by all")


# --------------------------------------------------------------------------- idempotency
def test_rerun_with_unchanged_source_creates_no_duplicates(cfg, fixtures_dir):
    r1, ok1 = run(cfg, fixtures_dir)
    assert ok1 and r1.succeeded
    first = fact_snapshot(cfg)
    raw_rows = scalar(cfg, "select count(*) from raw.api_responses")
    files = sorted(p.name for p in Path(cfg.storage.raw_dir).rglob("*.json"))

    r2, ok2 = run(cfg, fixtures_dir)
    assert ok2 and r2.succeeded
    assert r2.new_responses == 0
    assert scalar(cfg, "select count(*) from raw.api_responses") == raw_rows
    assert sorted(p.name for p in Path(cfg.storage.raw_dir).rglob("*.json")) == files
    assert fact_snapshot(cfg) == first
    assert len(first) == 9 * 4 * 7
    assert {m for (m,) in q(cfg, "select distinct data_mode from raw.ingestion_runs")} == {"replay"}
    # every analytical row is traceable to a stored raw page
    assert (
        scalar(
            cfg,
            """select count(*) from marts.fct_indicator_observation f
           left join raw.api_responses r on f.source_response_id = r.response_id
           where f.is_reported and r.response_id is null""",
        )
        == 0
    )


def test_lineage_points_at_the_exact_raw_json_value(cfg, fixtures_dir):
    run(cfg, fixtures_dir)
    value, from_raw = q(
        cfg,
        """select f.value,
                  cast(json_extract(r.payload, f.source_json_path) ->> 'value' as double)
           from marts.fct_indicator_observation f
           join raw.api_responses r on r.response_id = f.source_response_id
           where country_iso3 = 'USA' and indicator_code = 'SP.POP.TOTL' and year = 2022""",
    )[0]
    assert value == from_raw


# --------------------------------------------------------------------------- changed source
def test_corrected_source_value_replaces_old_one_without_duplicates(
    cfg, fixtures_dir, mutate_fixture
):
    run(cfg, fixtures_dir)
    old = scalar(
        cfg,
        "select value from marts.fct_indicator_observation "
        "where country_iso3='USA' and indicator_code='SP.POP.TOTL' and year=2022",
    )

    mutate_fixture(
        "observations_SP.POP.TOTL.json",
        lambda p: find_row(p, "USA", 2022).update(value=find_row(p, "USA", 2022)["value"] + 1000),
    )
    r2, ok = run(cfg, fixtures_dir)
    assert ok
    assert r2.new_responses >= 1  # only the changed page(s) are new
    new = scalar(
        cfg,
        "select value from marts.fct_indicator_observation "
        "where country_iso3='USA' and indicator_code='SP.POP.TOTL' and year=2022",
    )
    assert new == old + 1000
    assert scalar(cfg, "select count(*) from marts.fct_indicator_observation") == 252


# --------------------------------------------------------------------------- missing data
def test_missing_data_is_explicit_and_never_zero(cfg, fixtures_dir, mutate_fixture):
    def make_gaps(p):
        find_row(p, "IND", 2024)["value"] = None  # null in source
        p[1].remove(find_row(p, "ZAF", 2023))  # row not returned

    mutate_fixture("observations_SP.DYN.LE00.IN.json", make_gaps)
    _, ok = run(cfg, fixtures_dir)
    assert ok

    rows = dict(
        ((c, y), (v, s))
        for c, y, v, s in q(
            cfg,
            "select country_iso3, year, value, observation_status from marts.fct_indicator_observation "
            "where indicator_code = 'SP.DYN.LE00.IN' and country_iso3 in ('IND','ZAF')",
        )
    )
    assert rows[("IND", 2024)] == (None, "null_in_source")
    assert rows[("ZAF", 2023)] == (None, "not_returned")
    assert scalar(cfg, "select count(*) from marts.fct_indicator_observation") == 252

    missing = q(
        cfg,
        "select country_iso3, year, observation_status from reporting.rpt_missing_data order by all",
    )
    assert missing == [("IND", 2024, "null_in_source"), ("ZAF", 2023, "not_returned")]

    yoy = dict(
        ((c, y), (pct, s))
        for c, y, pct, s in q(
            cfg,
            "select country_iso3, year, pct_change, yoy_status from reporting.rpt_yoy_change "
            "where indicator_code = 'SP.DYN.LE00.IN' and country_iso3 = 'ZAF'",
        )
    )
    assert yoy[("ZAF", 2023)] == (None, "current_missing")
    assert yoy[("ZAF", 2024)] == (None, "prior_missing")

    # Q3: ZAF latest value is 2024; common year across all countries falls back to 2022
    latest = q(
        cfg,
        "select latest_year, common_year from reporting.rpt_latest_comparison "
        "where indicator_code='SP.DYN.LE00.IN' and country_iso3='IND'",
    )
    assert latest == [(2023, 2022)]

    # Q4: coverage flags show the incomplete income groups
    incomplete = q(
        cfg,
        "select income_group_code, year from reporting.rpt_income_group_by_year "
        "where indicator_code='SP.DYN.LE00.IN' and not is_complete order by all",
    )
    assert incomplete == [("LMC", 2024), ("UMC", 2023)]


def test_prior_zero_does_not_divide_by_zero(cfg, fixtures_dir, mutate_fixture):
    # zero GDP *and* zero GDP per capita keeps the dataset internally consistent
    for name in ("observations_NY.GDP.MKTP.CD.json", "observations_NY.GDP.PCAP.CD.json"):
        mutate_fixture(name, lambda p: find_row(p, "BRA", 2019).update(value=0))
    _, ok = run(cfg, fixtures_dir)
    assert ok
    row = q(
        cfg,
        "select abs_change, pct_change, yoy_status from reporting.rpt_yoy_change "
        "where country_iso3='BRA' and indicator_code='NY.GDP.MKTP.CD' and year=2020",
    )[0]
    assert row[0] is not None and row[1] is None and row[2] == "prior_zero"


# --------------------------------------------------------------------------- failures
def test_failed_dataset_keeps_previous_snapshot(cfg, fixtures_dir):
    run(cfg, fixtures_dir)
    before = fact_snapshot(cfg)

    good = replay_transport(fixtures_dir)

    def flaky(request: httpx.Request) -> httpx.Response:
        if "NY.GDP.MKTP.CD" in request.url.path and "/country/" in request.url.path:
            return httpx.Response(503)
        return good.handle_request(request)

    result, ok = run(cfg, fixtures_dir, transport=httpx.MockTransport(flaky))
    assert isinstance(result, IngestResult)
    assert not result.succeeded
    assert list(result.entities_failed) == ["observations:NY.GDP.MKTP.CD"]
    assert ok  # models still build; the "latest run succeeded" check only warns
    assert fact_snapshot(cfg) == before
    assert (
        scalar(cfg, "select status from raw.ingestion_runs order by started_at desc limit 1")
        == "failed"
    )


# --------------------------------------------------------------------------- data quality
@pytest.mark.parametrize(
    ("fixture", "iso3", "year", "factor", "why"),
    [
        (
            "observations_NY.GDP.PCAP.CD.json",
            "DEU",
            2021,
            2.0,
            "gdp per capita != gdp / population",
        ),
        ("observations_SP.DYN.LE00.IN.json", "JPN", 2020, 2.0, "life expectancy > 100"),
        ("observations_SP.POP.TOTL.json", "MEX", 2019, -1.0, "negative population"),
    ],
)
def test_data_quality_tests_catch_bad_source_data(
    cfg, fixtures_dir, mutate_fixture, fixture, iso3, year, factor, why
):
    mutate_fixture(
        fixture,
        lambda p: find_row(p, iso3, year).update(value=find_row(p, iso3, year)["value"] * factor),
    )
    _, ok = run(cfg, fixtures_dir)
    assert not ok, why


# --------------------------------------------------------------------------- config-driven scope
def test_scope_is_driven_by_config(cfg, fixtures_dir):
    data = cfg.model_dump()
    data["scope"]["countries"] = ["DEU", "JPN"]
    data["scope"]["start_year"] = 2020
    data["scope"]["indicators"] = [
        i for i in data["scope"]["indicators"] if i["code"] in ("SP.POP.TOTL", "SP.DYN.LE00.IN")
    ]
    small = PipelineConfig.model_validate(data)
    _, ok = run(small, fixtures_dir)
    assert ok
    assert scalar(small, "select count(*) from marts.fct_indicator_observation") == 2 * 2 * 5
    assert scalar(small, "select count(*) from marts.dim_country") == 2


def test_unknown_country_fails_quality_gate(cfg, fixtures_dir):
    _, ok = run(cfg.with_overrides(add_countries=["XXX"]), fixtures_dir)
    assert not ok  # dim_country.country_name not_null + spine coverage make it visible


def test_export_writes_all_reports(cfg, fixtures_dir):
    run(cfg, fixtures_dir)
    written = export_reports(cfg.storage.warehouse_path, cfg.storage.reports_dir)
    assert {p.name for p in written} >= {
        "q1_missing_data.csv",
        "q2_yoy_change.csv",
        "q3_latest_comparison.csv",
        "q4_income_group_by_year.csv",
    }
    assert all(p.stat().st_size > 0 for p in written)
