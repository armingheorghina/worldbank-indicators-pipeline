---
title: Year-over-year
toc: false
---

# Year-over-year change · Q2

% change versus the **previous calendar year**. If the prior year is missing or zero, no percentage is computed and the cell says why, rather than bridging the gap or dividing by zero.

```js
import {rows, fmt, pct, DIVERGING, indicatorOptions} from "./components/util.js";
const yoy = rows(await FileAttachment("data/wb/yoy.parquet").parquet());
const indicators = rows(await FileAttachment("data/wb/indicators.parquet").parquet());
```

```js
const indicator = view(Inputs.select(indicatorOptions(indicators), {label: "Indicator"}));
```

```js
const ind = indicators.find((d) => d.indicator_code === indicator);
const data = yoy.filter((d) => d.indicator_code === indicator && d.yoy_status !== "first_year_in_scope");
const ok = data.filter((d) => d.yoy_status === "ok");
const bound = d3.max(ok, (d) => Math.abs(d.pct_change)) || 1;
const STATUS = {prior_missing: "prior year missing", prior_zero: "prior year is zero", current_missing: "value missing"};
```

<p class="muted">${ind.indicator_name} · colour: decrease (red) ↔ no change (grey) ↔ increase (blue), symmetric around 0</p>

```js
display(resize((width) => Plot.plot({
  width,
  height: 60 + 9 * 40,
  marginLeft: 120,
  padding: 0.06,
  x: {type: "band", label: null, tickFormat: "d", axis: "top"},
  y: {label: null},
  color: {type: "diverging", domain: [-bound, bound], interpolate: DIVERGING, legend: true, label: "% change", tickFormat: (d) => `${d}%`},
  marks: [
    Plot.cell(ok, {
      x: "year", y: "country_name", fill: "pct_change", rx: 4,
      channels: {Value: (d) => fmt(d.value), "Prior year": (d) => fmt(d.prior_year_value), Change: (d) => pct(d.pct_change)},
      tip: {format: {x: "d", fill: false}}
    }),
    Plot.text(ok, {x: "year", y: "country_name", text: (d) => pct(d.pct_change), fill: (d) => (Math.abs(d.pct_change) > bound * 0.6 ? "white" : "black"), fontSize: 11}),
    Plot.cell(data.filter((d) => d.yoy_status !== "ok"), {
      x: "year", y: "country_name", fill: "none", stroke: "var(--theme-foreground-faint)", strokeDasharray: "3,3", rx: 4, inset: 1,
      channels: {Reason: (d) => STATUS[d.yoy_status]}, tip: {format: {x: "d"}}
    }),
    Plot.text(data.filter((d) => d.yoy_status !== "ok"), {x: "year", y: "country_name", text: () => "n/a", fill: "var(--theme-foreground-muted)", fontSize: 11})
  ]
})));
```

```js
const statusCounts = d3.rollups(data, (v) => v.length, (d) => d.yoy_status);
display(html`<p class="muted">Status counts: ${statusCounts.map(([s, n]) => `${s} ${n}`).join(" · ")}</p>`);
```

```js
const status = view(Inputs.checkbox(["ok", "prior_missing", "prior_zero", "current_missing"], {label: "Show status", value: ["ok", "prior_missing", "prior_zero", "current_missing"]}));
```

```js
display(Inputs.table(data.filter((d) => status.includes(d.yoy_status)), {
  columns: ["country_name", "year", "value", "prior_year_value", "abs_change", "pct_change", "yoy_status"],
  header: {country_name: "Country", year: "Year", value: "Value", prior_year_value: "Prior year", abs_change: "Abs. change", pct_change: "% change", yoy_status: "Status"},
  format: {value: fmt, prior_year_value: fmt, abs_change: fmt, pct_change: pct, year: (d) => d},
  select: false
}));
```
