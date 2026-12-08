// Observable Framework config - https://observablehq.com/framework/config
import {readFileSync} from "node:fs";

// Country profile pages are generated for every country in the pipeline config (single source of truth).
const pipelineYaml = readFileSync(new URL("../config/pipeline.yaml", import.meta.url), "utf8");
const countries = pipelineYaml.match(/countries:\s*\[([^\]]+)\]/)[1].split(",").map((c) => c.trim().toUpperCase());

// Sidebar labels: country names from the pipeline's own report output, falling back to ISO3 codes.
const names = new Map();
try {
  const csv = readFileSync(new URL("../reports/country_year_wide.csv", import.meta.url), "utf8");
  for (const line of csv.split("\n").slice(1)) {
    const [iso3, name] = line.split(",");
    if (iso3 && name) names.set(iso3, name);
  }
} catch {
  // reports not generated yet: ISO3 labels
}
const countryPages = countries
  .map((iso3) => ({name: names.get(iso3) ?? iso3, path: `/countries/${iso3}`}))
  .sort((a, b) => a.name.localeCompare(b.name));

const REPO = "https://github.com/armingheorghina/worldbank-indicators-pipeline";

export default {
  title: "World Bank indicators",
  root: "src",
  style: "style.css", // light, institutional theme (src/style.css)
  pages: [
    {
      name: "Analytics questions",
      pages: [
        {name: "Q1 Data quality & lineage", path: "/data-quality"},
        {name: "Q2 Year-over-year change", path: "/yoy"},
        {name: "Q3 Latest comparison", path: "/latest"},
        {name: "Q4 Income groups", path: "/income-groups"}
      ]
    },
    {name: "Explore", pages: [{name: "Trends by country", path: "/trends"}]},
    {name: "Countries", collapsible: true, open: false, pages: countryPages}
  ],
  dynamicPaths: countries.map((iso3) => `/countries/${iso3}`),
  // data loaders run with the pipeline's own locked Python environment (duckdb etc.)
  interpreters: {".py": ["uv", "run", "--frozen", "--project", "..", "python"]},
  head: '<link rel="icon" href="data:image/svg+xml,<svg xmlns=%22http://www.w3.org/2000/svg%22 viewBox=%220 0 100 100%22><rect width=%22100%22 height=%22100%22 rx=%2218%22 fill=%22%2316233a%22/><path d=%22M22 72V48M40 72V34M58 72V54M76 72V26%22 stroke=%22white%22 stroke-width=%229%22 stroke-linecap=%22round%22/></svg>">',
  footer: `Data: <a href="https://data.worldbank.org/">World Bank</a>, CC BY 4.0. Built by <a href="${REPO}">worldbank-indicators-pipeline</a> with Python, DuckDB, dbt and <a href="https://observablehq.com/framework/">Observable Framework</a>.`,
  search: true
};
