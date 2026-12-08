---
title: Data quality & lineage
---

# Data quality & lineage · Q1

Which country-indicator-year combinations are missing or incomplete? Can every number be traced back to the API response it came from? And did the quality checks pass?

```js
import {rows, fmt, STATUS_LABEL} from "./components/util.js";
const obs = rows(await FileAttachment("data/wb/observations.parquet").parquet());
const completeness = rows(await FileAttachment("data/wb/completeness.parquet").parquet());
const missing = rows(await FileAttachment("data/wb/missing.parquet").parquet());
const runs = rows(await FileAttachment("data/wb/runs.parquet").parquet());
const meta = rows(await FileAttachment("data/wb/meta.parquet").parquet())[0];
const dq = rows(await FileAttachment("data/wb/dq_results.parquet").parquet());
```

```js
const tests = dq.filter((d) => d.resource_type === "test");
const passed = tests.filter((d) => d.status === "pass").length;
const warned = tests.filter((d) => d.status === "warn").length;
const failed = tests.filter((d) => ["fail", "error"].includes(d.status)).length;
```

<div class="grid grid-cols-4">
  <div class="card"><h2>Completeness</h2><span class="big">${(100 * meta.reported / meta.expected).toFixed(1)}%</span><span class="muted"> ${meta.reported}/${meta.expected}</span></div>
  <div class="card"><h2>Missing combinations</h2><span class="big">${missing.length}</span></div>
  <div class="card"><h2>dbt tests passed</h2><span class="big">${passed}</span><span class="muted"> of ${tests.length}${warned ? ` · ${warned} warn` : ""}${failed ? ` · ${failed} failed` : ""}</span></div>
  <div class="card"><h2>Latest run</h2><span class="big">${meta.run_status}</span><span class="muted"> ${meta.data_mode}</span></div>
</div>

## Completeness by country and indicator

```js
display(resize((width) => Plot.plot({
  width,
  height: 60 + 9 * 34,
  marginLeft: 120,
  marginBottom: 40,
  x: {label: null, axis: "top"},
  y: {label: null},
  color: {type: "linear", domain: [0, 100], range: ["#efefef", "#1b64be"], legend: true, label: "% of years reported"},
  marks: [
    Plot.cell(completeness, {
      x: "indicator_short_name", y: "country_name", fill: "completeness_pct", rx: 4, inset: 1,
      channels: {Reported: (d) => `${d.years_reported}/${d.years_expected}`, "Missing years": (d) => d.missing_years ?? "none"},
      tip: true
    }),
    Plot.text(completeness, {x: "indicator_short_name", y: "country_name", text: (d) => `${d.completeness_pct}%`, fill: (d) => (d.completeness_pct > 60 ? "white" : "black"), fontSize: 11})
  ]
})));
```

## Missing or incomplete combinations

```js
display(missing.length
  ? Inputs.table(missing, {
      columns: ["country_name", "indicator_short_name", "year", "observation_status", "missing_reason", "country_year_completeness", "country_year_missing_indicators"],
      header: {country_name: "Country", indicator_short_name: "Indicator", year: "Year", observation_status: "Status", missing_reason: "Reason", country_year_completeness: "Country-year complete", country_year_missing_indicators: "Missing in that country-year"},
      format: {year: (d) => d},
      select: false
    })
  : html`<div class="tip" label="No gaps">The World Bank currently reports every value in scope (${meta.expected} of ${meta.expected}). Gaps would appear here with their reason: <i>null in source</i>, <i>not returned by the API</i> or <i>not ingested</i>. The repository's <code>make demo-gaps</code> shows this with injected gaps (<a href="https://github.com/armingheorghina/worldbank-indicators-pipeline/tree/main/reports/demo_missing_data">sample output</a>).</div>`);
```

## Lineage explorer

Pick a data point to see exactly where it came from. Every value in the warehouse keeps the API request, the stored raw response (sha256), and the JSON path of the element inside it.

```js
const lineageCountry = view(Inputs.select(new Map(d3.sort(d3.groups(obs, (d) => d.country_name), ([a]) => a).map(([n, v]) => [n, v[0].country_iso3])), {label: "Country"}));
const lineageIndicator = view(Inputs.select(new Map(d3.groups(obs, (d) => d.indicator_name).map(([n, v]) => [n, v[0].indicator_code])), {label: "Indicator"}));
const lineageYear = view(Inputs.range(d3.extent(obs, (d) => d.year), {label: "Year", step: 1, value: meta.last_year}));
```

```js
const point = obs.find((d) => d.country_iso3 === lineageCountry && d.indicator_code === lineageIndicator && d.year === lineageYear);
display(html`<div class="card lineage">
  <div class="value">${fmt(point.value)} <span class="muted">${point.unit ?? ""}</span></div>
  <div class="muted">${point.country_name} · ${point.indicator_name} · ${point.year} · <b>${STATUS_LABEL[point.observation_status]}</b></div>
  <dl>
    <dt>API request</dt><dd>${point.source_request_url ? html`<a href="${point.source_request_url}" target="_blank" rel="noopener">${point.source_request_url}</a>` : "–"}</dd>
    <dt>Page · JSON path</dt><dd><code>${point.source_page ?? "–"}</code> · <code>${point.source_json_path ?? "–"}</code></dd>
    <dt>Raw response id</dt><dd><code>${point.source_response_id ?? "–"}</code> <span class="muted">(sha256; also the landing file name <code>data/raw/…/&lt;id&gt;.json</code>)</span></dd>
    <dt>Ingestion run</dt><dd><code>${point.ingestion_run_id}</code>${point.fetched_at ? ` · fetched ${new Date(point.fetched_at).toISOString().slice(0, 19).replace("T", " ")} UTC` : ""}</dd>
    <dt>Source last updated</dt><dd>${point.source_last_updated ? new Date(point.source_last_updated).toISOString().slice(0, 10) : "–"}</dd>
  </dl>
</div>`);
```

## dbt data-quality tests

Results of the `dbt build` that produced this data. A failing `error` test stops the pipeline before anything is published; `warn` tests are reported but don't block.

```js
const testStatus = view(Inputs.checkbox(["pass", "warn", "fail", "error"], {label: "Status", value: ["pass", "warn", "fail", "error"]}));
```

```js
display(dq.length
  ? Inputs.table(tests.filter((d) => testStatus.includes(d.status)), {
      columns: ["name", "status", "failures", "execution_time"],
      header: {name: "Test", status: "Status", failures: "Failing rows", execution_time: "Seconds"},
      width: {name: "60%"},
      sort: "name",
      rows: 15,
      select: false
    })
  : html`<p class="muted">No dbt results available in this build.</p>`);
```

## Ingestion runs

```js
display(Inputs.table(runs, {
  columns: ["run_id", "data_mode", "status", "entities_ok", "entities_failed", "new_responses", "started_at", "error"],
  header: {run_id: "Run", data_mode: "Mode", status: "Status", entities_ok: "Datasets ok", entities_failed: "Failed", new_responses: "New raw payloads", started_at: "Started (UTC)", error: "Error"},
  format: {started_at: (d) => new Date(d).toISOString().slice(0, 19).replace("T", " ")},
  sort: "started_at",
  reverse: true,
  select: false
}));
```

<div class="note"><b>New raw payloads = 0</b> on a re-run means the source was unchanged: raw responses are content-addressed, so nothing is duplicated.</div>

<style>
.big { font-size: 2rem; font-weight: 700; font-variant-numeric: tabular-nums; }
.card h2 { color: var(--theme-foreground-muted); }
.lineage .value { font-size: 2.2rem; font-weight: 700; }
.lineage dl { display: grid; grid-template-columns: max-content 1fr; gap: 0.35rem 1rem; margin-top: 1rem; }
.lineage dt { color: var(--theme-foreground-muted); }
.lineage dd { margin: 0; word-break: break-all; }
</style>
