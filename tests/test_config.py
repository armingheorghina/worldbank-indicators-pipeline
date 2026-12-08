import pytest
from pydantic import ValidationError

from tests.conftest import ROOT
from wbp.config import PipelineConfig

BASE = PipelineConfig.load(ROOT / "config" / "pipeline.yaml")


def _with_scope(**changes):
    data = BASE.model_dump()
    data["scope"].update(changes)
    return PipelineConfig.model_validate(data)


def test_project_config_is_valid():
    assert BASE.scope.countries == sorted(
        ["BRA", "CAN", "DEU", "GBR", "IND", "JPN", "MEX", "USA", "ZAF"]
    )
    assert BASE.scope.years == list(range(2018, 2025))
    assert len(BASE.scope.indicators) == 4


def test_countries_are_normalised_and_deduplicated():
    cfg = _with_scope(countries=["usa", "USA ", "bra"])
    assert cfg.scope.countries == ["BRA", "USA"]


@pytest.mark.parametrize("bad", [["US"], ["USAA"], ["U1A"], []])
def test_invalid_countries_rejected(bad):
    with pytest.raises(ValidationError):
        _with_scope(countries=bad)


def test_year_range_validated():
    with pytest.raises(ValidationError):
        _with_scope(start_year=2025, end_year=2018)


def test_weighted_mean_requires_weight():
    data = BASE.model_dump()
    data["scope"]["indicators"][3]["weight"] = None
    with pytest.raises(ValidationError, match="requires `weight`"):
        PipelineConfig.model_validate(data)


def test_references_must_be_in_scope():
    data = BASE.model_dump()
    data["scope"]["indicators"] = [
        i for i in data["scope"]["indicators"] if i["code"] != "SP.POP.TOTL"
    ]
    with pytest.raises(ValidationError, match="not in scope"):
        PipelineConfig.model_validate(data)


def test_duplicate_indicator_rejected():
    data = BASE.model_dump()
    data["scope"]["indicators"].append(data["scope"]["indicators"][0])
    with pytest.raises(ValidationError, match="duplicate"):
        PipelineConfig.model_validate(data)


def test_cli_overrides_add_country_and_indicator_without_code_changes():
    cfg = BASE.with_overrides(add_countries=["fra"], add_indicators=["sp.urb.totl"], end_year=2023)
    assert "FRA" in cfg.scope.countries
    new = cfg.scope.indicators[-1]
    assert (new.code, new.short_name, new.aggregation) == ("SP.URB.TOTL", "sp_urb_totl", "mean")
    assert cfg.scope.years[-1] == 2023
