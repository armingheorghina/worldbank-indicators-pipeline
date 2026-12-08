// Shared helpers: data shaping, number formatting and the validated chart palette.
import * as d3 from "npm:d3";

/** Arrow table (from FileAttachment(...).parquet()) -> array of plain objects. */
export function rows(table) {
  return table.toArray().map((r) => r.toJSON());
}

// Categorical slots 1-3 of the validated palette (CVD-checked); colour follows the entity, never rank.
export const BLUE = "#257de0";
export const MUTED = "var(--theme-foreground-muted)";
export const GROUP_COLOR = {
  domain: ["High income", "Upper middle income", "Lower middle income"],
  range: ["#257de0", "#f47230", "#00b894"]
};

// Diverging scale for % change: red (decrease) <-> neutral grey <-> blue (increase).
export const DIVERGING = d3.interpolateRgbBasis(["#c4302f", "#ee8a85", "#efefef", "#84b9f3", "#1b64be"]);

/** Compact, unit-aware formatting: 2.43 T, 211.1 M, 72.2 */
export function fmt(value) {
  if (value == null || Number.isNaN(value)) return "–";
  const abs = Math.abs(value);
  if (abs >= 1e12) return `${(value / 1e12).toFixed(2)} T`;
  if (abs >= 1e9) return `${(value / 1e9).toFixed(2)} B`;
  if (abs >= 1e6) return `${(value / 1e6).toFixed(1)} M`;
  if (abs >= 1e4) return d3.format(",.0f")(value);
  return d3.format(",.1f")(value);
}

export function pct(v) {
  if (v == null) return "–";
  const s = Math.abs(v) < 0.05 ? "0.0" : v.toFixed(1); // avoid "-0.0%"
  return `${v >= 0.05 ? "+" : ""}${s}%`;
}

/** Indicator <select> options keyed by display name. */
export function indicatorOptions(indicators) {
  return new Map(indicators.map((d) => [`${d.indicator_name}`, d.indicator_code]));
}

export const STATUS_LABEL = {
  reported: "Reported",
  null_in_source: "Null in source",
  not_returned: "Not returned by API",
  not_ingested: "Not ingested"
};
