---
title: Overview
toc: false
---

```js
import {rows, fmt} from "./components/util.js";

```

```js
const meta = rows(await FileAttachment("data/wb/meta.parquet").parquet())[0];
const obs = rows(await FileAttachment("data/wb/observations.parquet").parquet());
const countries = rows(await FileAttachment("data/wb/countries.parquet").parquet());
const indicators = rows(await FileAttachment("data/wb/indicators.parquet").parquet());
```

<div class="hero">
  <h1>Country indicators, ${meta.first_year}–${meta.last_year}</h1>
  <p>Population, GDP, GDP per capita and life expectancy for ${meta.countries} countries from the World Bank API, modelled by a traceable, idempotent pipeline.</p>
</div>

```js
const live = meta.data_mode === "live";
display(html`<div class="${live ? "tip" : "warning"}" label="${live ? "Data provenance" : "Built from recorded responses"}">
  ${live
    ? html`Built from a <b>live</b> World Bank API pull during this site's deployment.`
    : html`The World Bank API was unavailable when this site was built, so it was rebuilt from the <b>recorded API responses</b> committed in the repository.`}
  Ingestion run <code>${meta.run_id}</code> (${meta.run_status}) · source last updated <b>${new Date(meta.source_last_updated).toISOString().slice(0, 10)}</b> · site built ${new Date(meta.built_at).toISOString().slice(0, 16).replace("T", " ")} UTC.
</div>`);
```

<div class="grid grid-cols-4">
  <div class="card"><h2>Countries</h2><span class="big">${meta.countries}</span></div>
  <div class="card"><h2>Indicators</h2><span class="big">${meta.indicators}</span></div>
  <div class="card"><h2>Years</h2><span class="big">${meta.years}</span><span class="muted"> ${meta.first_year}–${meta.last_year}</span></div>
  <div class="card"><h2>Observations reported</h2><span class="big">${(100 * meta.reported / meta.expected).toFixed(1)}%</span><span class="muted"> ${meta.reported} of ${meta.expected}</span></div>
</div>

## At a glance: latest reported values

Each country's most recent reported value per indicator (the year is shown when it lags). Select a row's country to open its profile.

```js
const latestBy = d3.rollup(
  obs.filter((d) => d.is_reported),
  (v) => d3.greatest(v, (d) => d.year),
  (d) => d.country_iso3,
  (d) => d.indicator_short_name
);
const lastYear = meta.last_year;
const glance = countries.map((c) => {
  const row = {Country: c.country_name, iso3: c.country_iso3, "Income group": c.income_group_name};
  for (const ind of indicators) {
    const d = latestBy.get(c.country_iso3)?.get(ind.indicator_short_name);
    row[ind.indicator_name] = d ? {v: d.value, y: d.year} : null;
  }
  return row;
});
const cell = (x) => (x == null ? "–" : x.y === lastYear ? fmt(x.v) : html`${fmt(x.v)} <span class="muted">(${x.y})</span>`);
display(Inputs.table(glance, {
  columns: ["Country", "Income group", ...indicators.map((d) => d.indicator_name)],
  format: {
    Country: (name, i, data) => html`<a href="./countries/${data[i].iso3}">${name}</a>`,
    ...Object.fromEntries(indicators.map((d) => [d.indicator_name, cell]))
  },
  sort: "Country",
  rows: 12,
  select: false
}));
```

## Explore

<div class="grid grid-cols-3">
  <a class="card link" href="./trends"><h2>Trends by country</h2><p>Each indicator over time, one panel per country; switch between independent, shared and indexed scales.</p></a>
  <a class="card link" href="./latest"><h2>Latest comparison · Q3</h2><p>How the countries rank at their latest reported year, and at the latest year all of them report.</p></a>
  <a class="card link" href="./income-groups"><h2>Income groups · Q4</h2><p>Indicators aggregated by World Bank income group and year, using the right rule for each indicator.</p></a>
  <a class="card link" href="./yoy"><h2>Year-over-year · Q2</h2><p>% change versus the previous calendar year, with missing and zero prior values handled explicitly.</p></a>
  <a class="card link" href="./data-quality"><h2>Data quality & lineage · Q1</h2><p>Completeness, missing combinations, dbt test results, run log, and a per-value lineage explorer.</p></a>
  <a class="card link" href="https://github.com/armingheorghina/worldbank-indicators-pipeline#readme"><h2>How it's built ↗</h2><p>README: architecture, data model, decisions, production design.</p></a>
</div>

## How this site is built

<div class="flow">
  <span>World Bank API</span><b>→</b><span><code>wbp run</code><br/>ingest → dbt build + tests</span><b>→</b><span>DuckDB warehouse<br/>marts + reporting views</span><b>→</b><span>data loader<br/>→ Parquet</span><b>→</b><span>Observable Framework<br/>static site</span><b>→</b><span>GitHub Pages</span>
</div>

A GitHub Actions workflow runs the full pipeline (falling back to the recorded responses if the API is down), exports the marts to Parquet, and builds this static site. All the filtering and charting happens in your browser, so the site needs no server.

<style>
.hero { margin: 2rem 0 1rem; }
.hero h1 { font-size: 2.4rem; max-width: none; margin: 0; }
.hero p { color: var(--theme-foreground-muted); max-width: 46rem; font-size: 1.05rem; }
.big { font-size: 2rem; font-weight: 700; font-variant-numeric: tabular-nums; }
.card h2 { color: var(--theme-foreground-muted); }
a.card.link { text-decoration: none; color: inherit; }
a.card.link:hover { border-color: var(--theme-foreground-focus); }
a.card.link p { color: var(--theme-foreground-muted); margin: 0.25rem 0 0; }
.flow { display: flex; flex-wrap: wrap; align-items: center; gap: 0.5rem; margin: 1rem 0; }
.flow span { border: 1px solid var(--theme-foreground-faintest); border-radius: 8px; padding: 0.5rem 0.75rem; font-size: 0.85rem; background: var(--theme-background-alt); }
.flow b { color: var(--theme-foreground-muted); }
</style>
