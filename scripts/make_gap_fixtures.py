"""Build a copy of the recorded API responses with realistic gaps, for the missing-data demo.

    uv run python scripts/make_gap_fixtures.py <out_dir>

Gaps introduced (all deterministic):
  * IND life expectancy 2024 -> value null        (null_in_source)
  * ZAF life expectancy 2023 -> row not returned  (not_returned)
  * JPN GDP and GDP per capita 2024 -> not returned (latest year differs per country)
"""

from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

SRC = Path(__file__).resolve().parents[1] / "tests" / "fixtures" / "api"


def _edit(path: Path, fn) -> None:
    payload = json.loads(path.read_text())
    fn(payload[1])
    payload[0]["total"] = len(payload[1])
    path.write_text(json.dumps(payload, indent=1))


def _row(rows, iso3, year):
    return next(r for r in rows if r["countryiso3code"] == iso3 and r["date"] == str(year))


def main(out: Path) -> None:
    if out.exists():
        shutil.rmtree(out)
    shutil.copytree(SRC, out)

    def life_exp(rows):
        _row(rows, "IND", 2024)["value"] = None
        rows.remove(_row(rows, "ZAF", 2023))

    _edit(out / "observations_SP.DYN.LE00.IN.json", life_exp)
    for code in ("NY.GDP.MKTP.CD", "NY.GDP.PCAP.CD"):
        _edit(out / f"observations_{code}.json", lambda rows: rows.remove(_row(rows, "JPN", 2024)))
    print(f"gap fixtures written to {out}")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
