"""Pipeline configuration: loaded from YAML, validated with pydantic, overridable from the CLI."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, Field, field_validator, model_validator

ISO3 = re.compile(r"^[A-Z]{3}$")
INDICATOR = re.compile(r"^[A-Z0-9]+(\.[A-Z0-9]+)+$")
SHORT_NAME = re.compile(r"^[a-z][a-z0-9_]*$")


class ApiConfig(BaseModel):
    base_url: str = "https://api.worldbank.org/v2"
    per_page: int = Field(1000, ge=1, le=32_500)
    timeout_seconds: float = Field(30, gt=0)
    max_retries: int = Field(5, ge=0)
    backoff_initial_seconds: float = Field(1, ge=0)
    backoff_max_seconds: float = Field(30, ge=0)


class DerivedFrom(BaseModel):
    numerator: str
    denominator: str


class IndicatorConfig(BaseModel):
    code: str
    short_name: str
    unit: str | None = None
    aggregation: Literal["sum", "mean", "weighted_mean", "ratio"] = "mean"
    weight: str | None = None
    derived_from: DerivedFrom | None = None
    valid_min: float | None = None
    valid_max: float | None = None
    max_abs_yoy_pct: float | None = Field(None, gt=0)

    @model_validator(mode="after")
    def _aggregation_args(self) -> IndicatorConfig:
        if self.aggregation == "weighted_mean" and not self.weight:
            raise ValueError(f"{self.code}: aggregation 'weighted_mean' requires `weight`")
        if self.aggregation == "ratio" and not self.derived_from:
            raise ValueError(f"{self.code}: aggregation 'ratio' requires `derived_from`")
        if (
            self.valid_min is not None
            and self.valid_max is not None
            and self.valid_min > self.valid_max
        ):
            raise ValueError(f"{self.code}: valid_min > valid_max")
        return self

    @field_validator("code")
    @classmethod
    def _code(cls, v: str) -> str:
        v = v.strip().upper()
        if not INDICATOR.match(v):
            raise ValueError(f"invalid World Bank indicator code: {v!r}")
        return v

    @field_validator("short_name")
    @classmethod
    def _short(cls, v: str) -> str:
        if not SHORT_NAME.match(v):
            raise ValueError(f"short_name must be snake_case: {v!r}")
        return v


class ScopeConfig(BaseModel):
    countries: list[str]
    indicators: list[IndicatorConfig]
    start_year: int = Field(ge=1960)
    end_year: int = Field(le=2100)

    @field_validator("countries")
    @classmethod
    def _countries(cls, v: list[str]) -> list[str]:
        out = sorted({c.strip().upper() for c in v})
        bad = [c for c in out if not ISO3.match(c)]
        if bad:
            raise ValueError(f"countries must be ISO3 codes, got {bad}")
        if not out:
            raise ValueError("at least one country is required")
        return out

    @model_validator(mode="after")
    def _check(self) -> ScopeConfig:
        if self.start_year > self.end_year:
            raise ValueError("start_year must be <= end_year")
        if not self.indicators:
            raise ValueError("at least one indicator is required")
        for attr in ("code", "short_name"):
            vals = [getattr(i, attr) for i in self.indicators]
            if len(vals) != len(set(vals)):
                raise ValueError(f"duplicate indicator {attr} in config")
        codes = set(self.indicator_codes)
        for ind in self.indicators:
            refs = [ind.weight] if ind.weight else []
            if ind.derived_from:
                refs += [ind.derived_from.numerator, ind.derived_from.denominator]
            missing = [r for r in refs if r not in codes]
            if missing:
                raise ValueError(f"{ind.code} references indicators not in scope: {missing}")
        return self

    @property
    def years(self) -> list[int]:
        return list(range(self.start_year, self.end_year + 1))

    @property
    def indicator_codes(self) -> list[str]:
        return [i.code for i in self.indicators]


class StorageConfig(BaseModel):
    raw_dir: Path = Path("data/raw")
    warehouse_path: Path = Path("data/warehouse.duckdb")
    reports_dir: Path = Path("reports")


class PipelineConfig(BaseModel):
    api: ApiConfig = ApiConfig()
    scope: ScopeConfig
    storage: StorageConfig = StorageConfig()

    @classmethod
    def load(cls, path: str | Path) -> PipelineConfig:
        with open(path, encoding="utf-8") as fh:
            return cls.model_validate(yaml.safe_load(fh))

    def with_overrides(
        self,
        *,
        add_countries: list[str] | None = None,
        add_indicators: list[str] | None = None,
        start_year: int | None = None,
        end_year: int | None = None,
    ) -> PipelineConfig:
        """Return a new, re-validated config with CLI overrides applied."""
        data = self.model_dump()
        scope = data["scope"]
        if add_countries:
            scope["countries"] = [*scope["countries"], *add_countries]
        if add_indicators:
            known = {i["code"] for i in scope["indicators"]}
            for code in add_indicators:
                code = code.strip().upper()
                if code not in known:
                    short = re.sub(r"[^a-z0-9]+", "_", code.lower()).strip("_")
                    scope["indicators"].append({"code": code, "short_name": short})
        if start_year is not None:
            scope["start_year"] = start_year
        if end_year is not None:
            scope["end_year"] = end_year
        return PipelineConfig.model_validate(data)
