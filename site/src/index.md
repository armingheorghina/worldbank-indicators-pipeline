---
title: Overview
toc: false
---

```js
import {rows, fmt} from "./components/util.js";
const meta = rows(await FileAttachment("data/wb/meta.parquet").parquet())[0];
const obs = rows(await FileAttachment("data/wb/observations.parquet").parquet());
const countries = rows(await FileAttachment("data/wb/countries.parquet").parquet());
const indicators = rows(await FileAttachment("data/wb/indicators.parquet").parquet());
const nTests = rows(await FileAttachment("data/wb/dq_results.parquet").parquet()).filter((d) => d.resource_type === "test").length;
const live = meta.data_mode === "live";
const day = (d) => new Date(d).toISOString().slice(0, 10);
```

<header class="masthead">
  <p class="kicker">World Bank Open Data, yearly indicators</p>
  <h1>Country indicators, ${meta.first_year} to ${meta.last_year}</h1>
  <p>Population, GDP, GDP per capita and life expectancy for ${meta.countries} countries. Each value on this site came through a tested, idempotent pipeline and can be traced to the API response it came from.</p>
  <dl class="facts">
    <div><dt>Countries</dt><dd>${meta.countries}</dd></div>
    <div><dt>Indicators</dt><dd>${meta.indicators}</dd></div>
    <div><dt>Years</dt><dd>${meta.years}<small>${meta.first_year}–${meta.last_year}</small></dd></div>
    <div><dt>Values reported</dt><dd>${(100 * meta.reported / meta.expected).toFixed(0)}%<small>${meta.reported} of ${meta.expected}</small></dd></div>
  </dl>
  <div class="release">
    <span class="status ${live ? "" : "replay"}">${live ? "Live API pull" : "Recorded responses (API unavailable)"}, run ${meta.run_status}</span>
    <span>Run <code>${meta.run_id}</code></span>
    <span>Source updated <b>${day(meta.source_last_updated)}</b></span>
    <span>Site built <b>${new Date(meta.built_at).toISOString().slice(0, 16).replace("T", " ")} UTC</b></span>
  </div>
</header>

## Latest reported values

The most recent value each country reports for each indicator. If a value is older than ${meta.last_year}, its year is shown in brackets. Select a country to open its profile.

```js
const latestBy = d3.rollup(
  obs.filter((d) => d.is_reported),
  (v) => d3.greatest(v, (d) => d.year),
  (d) => d.country_iso3,
  (d) => d.indicator_short_name
);
const glance = countries.map((c) => {
  const row = {Country: c.country_name, iso3: c.country_iso3, "Income group": c.income_group_name};
  for (const ind of indicators) {
    const d = latestBy.get(c.country_iso3)?.get(ind.indicator_short_name);
    row[ind.indicator_name] = d ? {v: d.value, y: d.year} : null;
  }
  return row;
});
const cell = (x) => (x == null ? "–" : x.y === meta.last_year ? fmt(x.v) : html`${fmt(x.v)} <span class="muted">(${x.y})</span>`);
const indCols = indicators.map((d) => d.indicator_name);
display(Inputs.table(glance, {
  columns: ["Country", "Income group", ...indCols],
  format: {
    Country: (name, i, data) => html`<a href="./countries/${data[i].iso3}">${name}</a>`,
    ...Object.fromEntries(indCols.map((c) => [c, cell]))
  },
  align: Object.fromEntries(indCols.map((c) => [c, "right"])),
  width: {Country: 150, "Income group": 170},
  sort: "Country",
  rows: 12,
  select: false
}));
```

## Analytics questions

<nav class="explore">
  <a href="./data-quality"><h3><span class="q">Q1</span>Data quality and lineage</h3><p>Which country, indicator and year combinations are missing, why, and where each value came from.</p></a>
  <a href="./yoy"><h3><span class="q">Q2</span>Year-over-year change</h3><p>Percentage change from the previous calendar year. Missing or zero prior years are flagged, not computed.</p></a>
  <a href="./latest"><h3><span class="q">Q3</span>Latest comparison</h3><p>Countries ranked at their latest reported year, and at the latest year every country reports.</p></a>
  <a href="./income-groups"><h3><span class="q">Q4</span>Income groups</h3><p>Indicators by World Bank income group and year. Each indicator uses its own aggregation rule.</p></a>
  <a href="./trends"><h3>Trends by country</h3><p>Every indicator over time, with one panel for each country and independent, shared or indexed scales.</p></a>
  <a href="https://github.com/armingheorghina/worldbank-indicators-pipeline#readme"><h3>Architecture and decisions ↗</h3><p>The README covers the data model, quality gates, trade-offs and production design.</p></a>
</nav>

## How this site is built

<div class="flow">
  <div><b>World Bank API v2</b>Paged JSON, retried with backoff</div>
  <div><b>Ingest</b>Raw responses stored by content hash</div>
  <div><b>dbt build</b>Staging, marts, reports, ${nTests} tests</div>
  <div><b>DuckDB</b>Star schema with lineage columns</div>
  <div><b>Data loader</b>Marts exported to Parquet</div>
  <div><b>GitHub Pages</b>Static site, charts run in the browser</div>
</div>

On every push to `main`, a GitHub Actions workflow runs the full pipeline against the live API, then builds and publishes this site. If the API is unavailable, the workflow uses the recorded responses committed in the repository, and the status in the header above says so.
