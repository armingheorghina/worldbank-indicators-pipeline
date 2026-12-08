---
title: Income groups
toc: false
---

<div class="page-head">
  <h1><span class="q">Q4</span>Income groups</h1>
  <p>How do the indicators compare across World Bank income groups, year by year? Each indicator is combined with the rule declared in the pipeline config, so a group figure is never a plain average of averages.</p>
</div>

```js
import {rows, fmt, GROUP_COLOR, indicatorOptions} from "./components/util.js";
const groups = rows(await FileAttachment("data/wb/income_groups.parquet").parquet());
const indicators = rows(await FileAttachment("data/wb/indicators.parquet").parquet());
```

```js
const indicatorInput = Inputs.select(indicatorOptions(indicators), {label: "Indicator"});
const indicator = Generators.input(indicatorInput);
```

```js
const ind = indicators.find((d) => d.indicator_code === indicator);
const data = groups.filter((d) => d.indicator_code === indicator);
const METHOD = {
  sum: "sum of country values",
  mean: "simple average of country values",
  weighted_mean: `population-weighted average (weight: ${ind.aggregation_weight_code})`,
  ratio: `ratio of sums: Σ ${ind.derived_numerator_code} / Σ ${ind.derived_denominator_code} (not an average of per-country ratios)`
};
const incomplete = data.filter((d) => !d.is_complete);
const membership = d3.rollups(data, (v) => v[0].countries, (d) => d.income_group_name);
```

<div class="controls">${indicatorInput}</div>

<p class="chart-caption">${ind.indicator_name}, ${ind.unit}. Aggregation: ${METHOD[ind.aggregation_method]}.</p>

```js
display(resize((width) => Plot.plot({
  width,
  height: 380,
  marginLeft: 64,
  x: {tickFormat: "d", label: null, ticks: data.length ? d3.max(data, (d) => d.year) - d3.min(data, (d) => d.year) : 5},
  y: {grid: true, label: null, tickFormat: fmt, zero: ind.aggregation_method === "sum"},
  color: {...GROUP_COLOR, legend: true},
  marks: [
    Plot.lineY(data, {x: "year", y: "group_value", stroke: "income_group_name", strokeWidth: 2}),
    Plot.dot(data, {
      x: "year", y: "group_value", fill: "income_group_name", r: 4, stroke: "var(--theme-background)", strokeWidth: 2,
      channels: {Value: (d) => fmt(d.group_value), Coverage: (d) => `${d.countries_contributing}/${d.countries_in_group} countries`},
      tip: {format: {x: "d", y: false, fill: true}}
    }),
    Plot.text(data.filter((d) => d.year === d3.max(data, (e) => e.year)), {
      x: "year", y: "group_value", text: "income_group_name", textAnchor: "start", dx: 8, fill: "currentColor"
    })
  ],
  marginRight: 150
})));
```

```js
display(incomplete.length
  ? html`<div class="warning" label="Partial groups">${incomplete.length} group-years are missing at least one country's inputs; their figure covers only the contributing countries (see <i>Coverage</i> in the tooltip and table).</div>`
  : html`<div class="tip" label="Full coverage">Every country contributes to every group-year for this indicator.</div>`);
```

<div class="grid grid-cols-3">
${membership.map(([g, c]) => html`<div class="card"><h2>${g}</h2><span class="muted">${c}</span></div>`)}
</div>

```js
display(Inputs.table(data, {
  columns: ["income_group_name", "year", "group_value", "min_country_value", "max_country_value", "countries_contributing", "countries_in_group", "is_complete"],
  header: {income_group_name: "Income group", year: "Year", group_value: "Group value", min_country_value: "Min country", max_country_value: "Max country", countries_contributing: "Contributing", countries_in_group: "In group", is_complete: "Complete"},
  format: {group_value: fmt, min_country_value: fmt, max_country_value: fmt, year: (d) => d, is_complete: (d) => (d ? "Yes" : "No")},
  select: false
}));
```

<div class="note" label="Classification">Income group is the World Bank's <b>current</b> classification, applied to every year (the API endpoint exposes no history). See the README's trade-offs section.</div>
