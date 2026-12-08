# World Bank indicators pipeline

A local, configuration-driven pipeline that pulls yearly country indicators from the public
[World Bank API v2](https://datahelpdesk.worldbank.org/knowledgebase/articles/889392), keeps a
traceable raw copy of every response, models it into an analytics-ready star schema, checks data
quality, and publishes a small reporting layer (SQL views + CSV).

**Interactive site: <https://armingheorghina.github.io/worldbank-indicators-pipeline/>**
This site lets you explore the four analytics questions, plus data quality and per-value lineage, without running anything.
It is rebuilt on every push to `main` from a fresh live run of this pipeline. See [Interactive site](#interactive-site).

[![Interactive site overview: headline facts, run provenance and latest values for the nine countries](docs/site-overview.png)](https://armingheorghina.github.io/worldbank-indicators-pipeline/)

**Scope (from `config/pipeline.yaml`):** BRA, CAN, DEU, GBR, IND, JPN, MEX, USA, ZAF ×
`SP.POP.TOTL`, `NY.GDP.MKTP.CD`, `NY.GDP.PCAP.CD`, `SP.DYN.LE00.IN` × 2018–2024.

**Stack:** Python 3.12 (uv) · httpx + tenacity · DuckDB · dbt-core + dbt-duckdb · pytest · Observable Framework (site) · (optional) Streamlit, Docker.

---

## Quick start

Prerequisites: [`uv`](https://docs.astral.sh/uv/getting-started/installation/) and `make`
(uv downloads Python 3.12 itself if needed). No accounts, keys or cloud resources.

```bash
git clone https://github.com/armingheorghina/worldbank-indicators-pipeline.git && cd worldbank-indicators-pipeline
make run            # = uv sync --frozen && uv run wbp run
```

That single command ingests from the live API → builds and tests all dbt models → writes the report
CSVs to `reports/`. It is safe to run repeatedly.

| Command | What it does |
|---|---|
| `make run` | Full pipeline against the live API |
| `make run-offline` | Same pipeline, replaying recorded API responses (no network) |
| `make test` | Unit + end-to-end tests (offline) + ruff + mypy |
| `make demo-gaps` | Replays responses with injected gaps → `reports/demo_missing_data/` |
| `make docs` | dbt docs with lineage graph and column documentation on :8080 |
| `make site` | Interactive site (Observable Framework) on :3000. Needs Node 20+ |
| `make dashboard` | Optional Streamlit dashboard on :8501 |
| `make docker-run` | Full pipeline in Docker (`docker compose run --rm pipeline`) |

Without make: `uv run wbp run [--country FRA] [--indicator SP.URB.TOTL] [--start-year 2015] [--replay DIR] [--skip-ingest]`.
Exit codes: `0` ok · `1` some dataset failed to ingest (previous snapshot served, reports still built) · `2` model build or data-quality gate failed (reports not exported).

---

## Architecture

```mermaid
flowchart LR
    CFG[config/pipeline.yaml] --> ING
    API[(World Bank API v2)] -->|paged JSON, retries| ING[wbp ingest<br/>Python]
    ING -->|immutable, content-addressed| FILES[data/raw/&lt;dataset&gt;/&lt;sha256&gt;.json]
    ING --> RAW[(DuckDB raw.*<br/>api_responses · entity_snapshots<br/>ingestion_runs · config_*)]
    RAW --> STG[staging<br/>typed, renamed, 1:1 with source]
    STG --> INT[intermediate<br/>dense spine country×indicator×year]
    INT --> MART[marts<br/>dim_country · dim_indicator<br/>fct_indicator_observation]
    MART --> RPT[reporting views<br/>rpt_*]
    RPT --> CSV[reports/*.csv]
    MART -.-> DQ{{dbt data tests<br/>quality gate}}
```

| Layer | Where | Materialisation | Purpose |
|---|---|---|---|
| Landing | `data/raw/` | JSON files | Verbatim API pages, one file per distinct payload (lake/S3 analogue) |
| Raw (bronze) | `raw.*` | tables (Python) | Same payloads + request metadata, run log, current config |
| Staging (silver) | `staging.*` | views | Typed/renamed/standardised; JSON flattened; no business logic |
| Intermediate | `intermediate.*` | view | Dense spine + missing-data classification |
| Marts (gold) | `marts.*` | tables, **contracts enforced** | Star schema for analysts |
| Reporting | `reporting.*` | views | Answers to the four business questions |

### Ingestion: paging, failures, idempotency, traceability

* **Paging:** every request is paged (`page`/`pages` in the metadata element) until exhausted. Total
  rows received must equal the advertised `total`, otherwise the dataset is rejected.
* **API failures:**
  * **Transient failures are retried** with exponential backoff and jitter: timeouts, connection
    errors, HTTP 429/5xx, and non-JSON bodies.
  * **Hard errors fail fast:** HTTP 4xx, and the World Bank's *HTTP 200 + `[{"message": …}]`*
    error payload (for example, an unknown country or indicator).
  * **Datasets fail independently:** a dataset is countries, one indicator's metadata, or one
    indicator's observations. Each is fetched and committed **atomically and separately**. If
    GDP fails, the other datasets still refresh, and GDP keeps serving its last *complete*
    snapshot. The run is marked `failed`, the CLI exits 1, and a warn-level dbt test reports it.
* **Idempotency:**
  * **Raw is deduplicated by content:** each page's `response_id` is
    `sha256(dataset | page | canonical JSON)`. Inserts use `ON CONFLICT DO NOTHING`, and landing
    files are write-once. A re-run with unchanged source data adds **0 raw rows and 0 files**.
  * **Snapshots are recorded per run:** `raw.entity_snapshots` records which pages formed each
    dataset in each run. Staging reads only the **latest complete snapshot per dataset**, so
    corrected or deleted source rows are reflected and old versions never leak in.
  * **Marts are rebuilt deterministically:** they are rebuilt from staging, and their composite
    keys are unique-tested. A re-run can never duplicate analytical records. A corrected source
    value *replaces* the old one, which is still kept in raw for audit.
* **Traceability:** every fact row carries:
  * `source_response_id`: the raw page it came from.
  * `source_request_url`: the exact API call.
  * `source_page`.
  * `source_json_path`: for example `$[1][51]`, the exact element inside the payload.
  * `source_last_updated`: the World Bank's `lastupdated`.
  * `ingestion_run_id` and `fetched_at`.

  A test asserts that the value in the fact equals the value at that JSON path in raw.
  Gap rows keep the request URL that *didn't* return them.

---

## Data model

```mermaid
erDiagram
    dim_country ||--o{ fct_indicator_observation : country_iso3
    dim_indicator ||--o{ fct_indicator_observation : indicator_code
    dim_country {
        varchar country_iso3 PK
        varchar country_name
        varchar region_name
        varchar income_group_code
        varchar income_group_name
    }
    dim_indicator {
        varchar indicator_code PK
        varchar indicator_short_name
        varchar indicator_name
        varchar unit
        varchar aggregation_method
    }
    fct_indicator_observation {
        varchar country_iso3 PK,FK
        varchar indicator_code PK,FK
        int year PK
        double value "NULL when not reported"
        varchar observation_status
        varchar source_response_id
        varchar source_request_url
        varchar source_json_path
    }
```

| Model | Grain | Business key | Notes |
|---|---|---|---|
| `dim_country` | one row per country in scope | `country_iso3` | Region, income group, lending type, capital, coordinates. Income group = current WB classification (SCD1). |
| `dim_indicator` | one row per indicator in scope | `indicator_code` | API name/description/source + config semantics (unit, aggregation rule, DQ thresholds). |
| `fct_indicator_observation` | one row per **country × indicator × year in scope** (dense) | (`country_iso3`, `indicator_code`, `year`) | Long/narrow fact. 9 × 4 × 7 = 252 rows. |
| `fct_country_year_wide` | one row per country × year | (`country_iso3`, `year`) | Convenience pivot: one column per indicator `short_name`. |

**Missing data is a first-class outcome.** The fact is built from a spine of everything requested, so
a gap is a row, not an absence. `value` stays `NULL` (never 0), and `observation_status` says why:

| status | meaning |
|---|---|
| `reported` | value present |
| `null_in_source` | API returned the row with `value: null` |
| `not_returned` | API returned no row for that country/year |
| `not_ingested` | the indicator's dataset has never been fetched successfully |

**Standardisation for analysts:**
- **Codes and names:** ISO3 codes everywhere (upper-cased) and integer years. Names and labels are
  trimmed (the API returns trailing spaces in region names).
- **Units and metadata:** units are explicit and there is a snake_case `indicator_short_name`. The
  API's nested JSON is flattened.
- **Types:** column types are enforced by dbt model contracts.

### Adding a country or an indicator (no code changes)

Edit `config/pipeline.yaml`:

```yaml
scope:
  countries: [BRA, CAN, ..., FRA]          # add a country
  indicators:
    - code: SP.URB.TOTL                    # add an indicator
      short_name: urban_population
      unit: people
      aggregation: sum                     # sum | mean | weighted_mean (+weight) | ratio (+derived_from)
      valid_min: 0
```

…or pass it ad hoc: `uv run wbp run --country FRA --indicator SP.URB.TOTL`. An indicator added with
`--indicator` has no semantics configured, so it defaults to `aggregation: mean` with no range checks.
For counts such as population, declare `aggregation: sum` in the YAML so the income-group totals are right. The config is validated
with pydantic: it checks ISO3 format, indicator-code format, year range, duplicates, and that
`weight`/`derived_from` reference indicators in scope.

The ingestion loops over the config. The scope is mirrored into `raw.config_*`, so the dbt spine,
dimensions, wide table, income-group aggregation and DQ tests all pick it up automatically.

---

## Analytics outputs

All are dbt views in the `reporting` schema, exported (deterministically ordered) to `reports/`.

| Question | View → CSV | How it handles the hard parts |
|---|---|---|
| **Q1** Which country-indicator-year combinations are missing or incomplete? | `rpt_missing_data` → `q1_missing_data.csv`, plus `rpt_completeness_summary` → `q1_completeness_summary.csv` | Every non-reported cell with reason, the country-year's completeness (`3/4`) and which indicators are missing. The summary gives % complete and missing years per country × indicator. |
| **Q2** Year-over-year change, handling missing/zero prior values | `rpt_yoy_change` → `q2_yoy_change.csv` | Compared with the **previous calendar year** only (no silent bridging over gaps). `pct_change` is NULL when the prior value is missing or 0. `abs_change` is still given for a 0 prior, and the % uses `abs(prior)` so a negative base keeps the sign right. `yoy_status` ∈ `ok / prior_missing / prior_zero / current_missing / first_year_in_scope`. |
| **Q3** Country comparison at the latest available year | `rpt_latest_comparison` → `q3_latest_comparison.csv` | Each country's own latest reported year/value, rank, % of leader, and a flag if that year lags the indicator's latest. Also the value/rank at the **latest year common to all countries**, for a like-for-like comparison. |
| **Q4** Indicators across income groups by year | `rpt_income_group_by_year` → `q4_income_group_by_year.csv` | Aggregation is *per indicator, from config*: population and GDP are **summed**. GDP per capita is **ΣGDP / Σpopulation** (not an average of ratios). Life expectancy is **population-weighted**. Only countries with all inputs contribute, and `countries_contributing / countries_in_group / is_complete` expose partial groups. |

**About the sample output:** at fetch time (source `lastupdated` 2026-11-11), the World Bank had all
252 observations for this scope, so `reports/q1_missing_data.csv` is legitimately empty. To show
the gap handling, `make demo-gaps` replays the same recorded responses with 4 injected gaps (one
`null_in_source`, three `not_returned`). Its output is committed in `reports/demo_missing_data/`.
See `q1_missing_data.csv`, the `prior_missing`/`current_missing` rows in `q2`, the differing latest
years in `q3`, and `is_complete = false` in `q4`.

---

## Data quality and testing

**dbt data tests (run on every `wbp run`; any `error` failure blocks the CSV export, exit code 2):**

- **Keys and relationships:** unique/not-null keys, the composite PK on the fact,
  fact → dimension relationships, accepted values, and enforced model contracts (column types).
- **Cross-indicator consistency:** for any indicator declared `derived_from` in config,
  `value ≈ numerator / denominator` within 2%. Here that is GDP per capita ≈ GDP / population.
  It is driven by config, so it applies to future derived indicators too.
- **Plausibility:** each reported value must be within the config's `valid_min`/`valid_max`.
  Population ≥ 1, GDP ≥ 0, life expectancy 20–100.
- **Year-over-year plausibility** (warn): `|pct_change|` above the config's `max_abs_yoy_pct`
  (for example, population ±10%).
- **Completeness of the model:** the fact has exactly countries × indicators × years rows, and
  every configured country resolves to a known World Bank country.
- **Re-verified source completeness:** inside the warehouse, each current snapshot's row count
  equals the API's advertised `total`, the stored page count matches, and the source has no
  duplicate observations.
- **Operational** (warn): the latest ingestion run succeeded.

**pytest (37 tests, ~13 s, fully offline):**
- **No live API:** an autouse fixture disables sockets. The API is replayed from responses recorded
  in `tests/fixtures/api`, and the replay transport re-pages them exactly like the API.
- **Client behaviour:**
  - **Paging:** 63 rows over 3 pages, with none lost or duplicated.
  - **Retries:** 503, 429, HTML body, timeout and connection reset are each retried. Retries are
    bounded.
  - **Hard errors:** error payloads and 4xx responses are not retried.
  - **Response checks:** a `total` mismatch is detected, an empty result is accepted, and
    content-addressed IDs are verified.
- **Config validation:** invalid ISO3 codes, year range, aggregation arguments, references and
  duplicates, plus the CLI overrides.
- **End to end** (ingest → `dbt build`):
  - **Re-runs and lineage:**
    - A re-run adds no raw rows, files or fact changes.
    - The lineage JSON path resolves to the exact raw value.
  - **Changing source data:**
    - A corrected source value replaces the old one without duplicates.
    - Injected gaps get the correct status, YoY reasons, latest/common years and income-group
      coverage.
    - A zero prior value gives no divide-by-zero.
    - A failed dataset keeps its previous snapshot.
  - **Quality gates:** inconsistent GDP per capita, out-of-range life expectancy, negative
    population and an unknown country all **fail the gate**.
  - **Config and output:** a config-driven subset scope works, and every report is exported.

CI (`.github/workflows/ci.yml`) runs lint, mypy, pytest, a full offline pipeline run and the gap demo on every push.

---

## Key decisions and trade-offs

- **Custom thin client vs dlt or Airbyte.** About 200 lines make paging, the World Bank's
  HTTP-200 error payloads, completeness checks and lineage explicit and testable. A framework
  would hide exactly the parts this exercise is about. In production, with dozens of sources, I
  would reconsider.
- **DuckDB + dbt.** Zero-infrastructure and in-process, with the same SQL and modelling workflow
  that moves to Snowflake almost unchanged. dbt also provides tests, contracts, docs and lineage.
- **Snapshot per dataset, not row-level merges in raw.** The API returns whole small datasets, so
  "latest complete snapshot" is simpler and handles corrections *and* deletions correctly. Raw
  keeps every distinct version for audit and replay. For large sources I would switch marts to
  `incremental` + `unique_key` merges.
- **Marts are full rebuilds (tables).** At 252 rows, determinism and simplicity beat incremental
  complexity.
- **Long fact + wide convenience table.** The long fact is the stable contract: new indicators
  don't change the schema. The wide table is what most analysts want to query.
- **Income group is SCD1.** The World Bank re-classifies countries every July. Historical income
  groups are not available from this endpoint, so Q4 uses today's classification for all years.
  This is documented; an SCD2 snapshot is a next step.
- **Two aggregation choices in Q4.** Summing GDP and population over a partial group understates
  the total. Coverage columns flag this rather than silently extrapolating.
- **The quality gate is soft for views.** Failing tests stop the run and the CSV export. However,
  reporting *views* in the local DuckDB file read the freshly rebuilt marts, so they reflect bad
  data until it's fixed. In production I'd use write-audit-publish (see below).
- **Assumptions:**
  - `value` is used as published (the API's `decimal` field is a display hint and is passed
    through).
  - Years are calendar years.
  - Aggregates and regions are out of scope; only the configured countries are modelled.

---

## Production design note

**Scheduling and incremental refreshes**
- **Orchestration:** Airflow (MWAA) or Dagster, with one task per dataset so they fail and retry
  independently.
- **Schedule:** daily or weekly. WDI updates a few times a year, but runs are cheap and no-ops when
  nothing changed.
- **Change detection:** an incremental check of the `lastupdated` watermark, either from
  `/v2/sources/2` or from the metadata of the first page. Pages are only re-pulled for sources whose
  watermark moved, or on a forced refresh. Content hashing makes accidental re-pulls harmless anyway.

**Late, corrected or changed source data**
- **Corrections are routine:** World Bank values are revised (GDP rebasing, UN population
  revisions). Every fetch is content-hashed, so a revision appears as a new payload version and a
  new current snapshot, and marts are rebuilt from it.
- **Audit and diffing:** raw keeps all versions. A `dbt snapshot` (SCD2) on the fact would give
  analysts "as-of" history and a revision log, for example a report of values that changed by more
  than X% since the last release.
- **Classification changes:** income-group changes are snapshotted (SCD2 on `dim_country`), so Q4
  can use the classification valid in each year.

**Monitoring, alerting and data-quality failures**
- **Write-audit-publish:**
  1. Build into a staging schema or a Snowflake zero-copy clone.
  2. Run `dbt build` tests there.
  3. Atomically swap or promote only on success.

  Consumers never see data that failed the gate.
- **Severity:** `error` tests block publication and page on-call. `warn` tests (YoY outliers, a
  stale or failed run) post to Slack and a DQ dashboard. Results are stored with
  `dbt-artifacts`/Elementary for trends.
- **Metrics:** run duration, rows per dataset, pages, retries, new payload versions,
  freshness (`now - source_last_updated`, `now - last successful run`), and completeness % per
  indicator. Alerts fire on freshness SLA breaches and on completeness drops.

**Backfills and replay-ability**
- **Replay without the API:** raw is immutable and content-addressed, so any historical state can
  be rebuilt with no API calls. Use `wbp run --skip-ingest` (rebuild from raw), or replay stored
  responses, which is what tests and CI already do.
- **Backfills are configuration:** widen `start_year`/`end_year` (or pass `--start-year`) and run.
  Ingestion is idempotent, so an overlapping backfill can't create duplicates.
- **Point-in-time rebuild:** pin `stg_wb__current_responses` to a given `ingestion_run_id` (a dbt
  var) to reproduce exactly what was published on a date.

**Mapping to cloud services**

| Local | AWS + Snowflake | Azure |
|---|---|---|
| `data/raw/*.json` landing | S3 (versioned, Object Lock) | ADLS Gen2 |
| Python ingestion (`wbp ingest`) | Glue Python shell job, or Lambda/ECS task for this size. EMR/Glue Spark only if volume demands. | Azure Functions / Container Apps job, or ADF Copy (REST, paging rules) |
| `raw.*` tables | Snowpipe / `COPY INTO` → Snowflake `RAW` (VARIANT) | Snowflake on Azure or Fabric/Synapse, via ADF |
| dbt-duckdb | dbt-snowflake (dbt Cloud or dbt Core in MWAA/ECS) | dbt-snowflake / dbt-fabric, Databricks SQL |
| Orchestration (`make run`) | MWAA (Airflow) / Step Functions + EventBridge schedule | ADF pipelines / Azure Managed Airflow |
| DQ gate + alerts | dbt tests + Elementary → SNS/Slack, CloudWatch metrics | dbt tests → Azure Monitor / Logic Apps → Teams |
| Secrets/config | SSM Parameter Store / Secrets Manager (none needed here) | Key Vault |
| Reporting views / CSV | Snowflake secure views → BI (Power BI, Tableau) | Power BI over Snowflake/Fabric |

The JSON flattening in staging moves to Snowflake `LATERAL FLATTEN` over `VARIANT`. Everything else
is portable dbt SQL.

---

## Interactive site

The site is not part of the brief. It is a static [Observable Framework](https://observablehq.com/framework/) site published to GitHub Pages
by `.github/workflows/pages.yml`:

```
uv run wbp run (live API) ─► data/warehouse.duckdb ─► site/src/data/wb.zip.py ─► Parquet ─► static site ─► GitHub Pages
          └─ on failure: uv run wbp run --replay tests/fixtures/api
```

- **No new modelling:** the data loader reads the existing marts and reporting views, plus `dbt/target/run_results.json`
  for the test results, and writes them to Parquet. Filtering and charting run in the browser (Observable Plot), so no
  server is needed.
- **Pages:**
  - One page for each analytics question: Q1 data quality and lineage, Q2 YoY heatmap, Q3 latest comparison, Q4 income groups.
  - Trends by country (small multiples).
  - A profile page for each country.
- **Provenance:** every build shows whether it came from the live API or the recorded-response fallback, along with
  the ingestion run id and the source's `lastupdated` date.
- **Lineage explorer:** shows any value's API request URL, raw response sha256 and JSON path.
- **Why Observable Framework:** it is built for data apps as code, with data loaders, static output and good charting
  defaults. Evidence.dev was the first choice, but its maintained path is now the hosted Evidence Studio.
- **Local preview:** `make run && make site` (Node 20+).

## Repository layout

```
config/            pipeline.yaml (scope + indicator semantics), demo_gaps.yaml
src/wbp/           client.py (API) · raw_store.py (bronze) · ingest.py · transform.py (dbt) · export.py · replay.py · cli.py
dbt/models/        staging/ · intermediate/ · marts/ · reporting/   (+ _*.yml docs, tests, contracts)
dbt/tests/         singular data-quality tests (+ generic/)
tests/             pytest suite + recorded API fixtures
reports/           sample CSV outputs (live run) and demo_missing_data/ (gap demo)
site/              Observable Framework site (pages + data loader) deployed to GitHub Pages
dashboard/app.py   optional Streamlit dashboard
docs/              README screenshot of the site
scripts/           make_gap_fixtures.py
```

## Unfinished work / next steps

- **Income-group history:** SCD2 snapshots of `dim_country.income_group` (and `dbt snapshot` on the
  fact for a revision history), so Q4 can use each year's classification.
- **Smarter refresh:** refresh only on a watermark change via `/v2/sources`.
- **Publish safely and observe it:** a write-audit-publish swap for the reporting schema, plus
  structured JSON logs and metrics export.
- **Large scopes:** split long country lists into batches, to stay within URL-length limits.

## AI usage

The brief encourages AI tools, and I used Claude Code (Claude Opus) throughout, as a pair programmer.

- **My decisions:**
  - the stack (dbt + DuckDB, a custom httpx client, uv) and the scope of the extras (Docker, CI, the
    dashboard, and later the interactive site, where I switched from Evidence.dev to Observable Framework);
  - how the repo is shared;
  - approving the implementation plan before any code was written.
- **Proposed by the AI, reviewed and approved by me:**
  - the task plan and the modelling approach: snapshot-per-dataset idempotency, a dense spine with
    an explicit missing-data status, config-driven aggregation and consistency rules, and the layer
    boundaries. I can walk through each of these trade-offs.
- **Done by the AI:**
  - probing the live API for response shapes and quirks (HTTP-200 error payloads, string
    `per_page`, trailing spaces);
  - writing the code, SQL, tests, site and CI workflows;
  - drafting this README.
- **How it was checked:** mostly automatically, and I reviewed the results.
  - 54 dbt models and data-quality tests run on every build, including cross-indicator consistency.
  - The offline pytest suite (37 tests) covers paging, retries, idempotency, corrections and
    injected gaps.
  - CI runs everything on each push.
  - Full runs against the live API, a re-run to confirm idempotency, and a clean-clone run.
  - Headless-browser screenshots of every site page.
  - Each value carries its source API URL, so any number can be checked against the World Bank directly.
- **Bugs caught along the way:**
  - dbt-duckdb holding the database file open during export;
  - root logging configured before the CLI's;
  - a possible fan-out join when a dataset has several pages;
  - the site failing to load in the browser until the Parquet files were extracted at build time;
  - retry warnings that didn't name the failed request.

Data © World Bank, licensed CC BY 4.0.
