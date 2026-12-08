"""API client behaviour: paging, retries, error payloads, completeness - all offline."""

import json

import httpx
import pytest

from tests.conftest import RECORDED
from wbp.client import (
    IncompleteResponseError,
    TransientApiError,
    WorldBankApiError,
    WorldBankClient,
    parse_payload,
)
from wbp.replay import INVALID_VALUE_PAYLOAD, replay_transport

COUNTRIES = ["BRA", "CAN", "DEU", "GBR", "IND", "JPN", "MEX", "USA", "ZAF"]
OBS = json.loads((RECORDED / "observations_SP.POP.TOTL.json").read_text())


class Scripted(httpx.BaseTransport):
    """Returns queued responses/exceptions in order and records every request."""

    def __init__(self, *steps):
        self.steps = list(steps)
        self.requests: list[httpx.Request] = []

    def handle_request(self, request):
        self.requests.append(request)
        step = self.steps.pop(0)
        if isinstance(step, Exception):
            raise step
        return step


def ok(payload=OBS):
    return httpx.Response(200, json=payload)


def client(cfg, transport):
    return WorldBankClient(cfg.api, transport=transport)


def test_paging_fetches_every_page(cfg):
    # per_page=25 in the test config -> 63 rows arrive over 3 pages
    with client(cfg, replay_transport(RECORDED)) as c:
        pages = c.observations("SP.POP.TOTL", COUNTRIES, 2018, 2024)
    assert [p.page for p in pages] == [1, 2, 3]
    assert sum(len(p.rows) for p in pages) == 63
    assert {p.pages for p in pages} == {3}
    keys = {(r["countryiso3code"], r["date"]) for p in pages for r in p.rows}
    assert len(keys) == 63  # no row lost or duplicated across pages


def test_request_shape(cfg):
    t = Scripted(ok())
    with client(cfg, t) as c:
        c.observations("SP.POP.TOTL", COUNTRIES, 2018, 2024)
    url = t.requests[0].url
    assert url.path.endswith("/country/BRA;CAN;DEU;GBR;IND;JPN;MEX;USA;ZAF/indicator/SP.POP.TOTL")
    assert url.params["date"] == "2018:2024"
    assert url.params["format"] == "json"
    assert url.params["page"] == "1"


@pytest.mark.parametrize(
    "failure",
    [
        httpx.Response(503),
        httpx.Response(429),
        httpx.Response(200, text="<html>Service Unavailable</html>"),
        httpx.ReadTimeout("timeout"),
        httpx.ConnectError("reset"),
    ],
    ids=["503", "429", "html-body", "timeout", "connect-error"],
)
def test_transient_failures_are_retried(cfg, failure):
    t = Scripted(failure, ok())
    with client(cfg, t) as c:
        pages = c.observations("SP.POP.TOTL", COUNTRIES, 2018, 2024)
    assert len(t.requests) == 2
    assert len(pages[0].rows) == 63


def test_retries_are_bounded(cfg):
    t = Scripted(*[httpx.Response(500)] * 3)  # max_retries=2 -> 3 attempts
    with client(cfg, t) as c, pytest.raises(TransientApiError):
        c.observations("SP.POP.TOTL", COUNTRIES, 2018, 2024)
    assert len(t.requests) == 3


def test_api_error_payload_is_not_retried(cfg):
    t = Scripted(httpx.Response(200, json=INVALID_VALUE_PAYLOAD))
    with client(cfg, t) as c, pytest.raises(WorldBankApiError, match="Invalid value"):
        c.observations("NOT.REAL", COUNTRIES, 2018, 2024)
    assert len(t.requests) == 1


def test_client_error_status_is_not_retried(cfg):
    t = Scripted(httpx.Response(404, text="nope"))
    with client(cfg, t) as c, pytest.raises(WorldBankApiError):
        c.countries(COUNTRIES)
    assert len(t.requests) == 1


def test_total_mismatch_is_detected(cfg):
    bad = [dict(OBS[0], total=64), OBS[1]]
    with client(cfg, Scripted(ok(bad))) as c, pytest.raises(IncompleteResponseError):
        c.observations("SP.POP.TOTL", COUNTRIES, 2018, 2024)


def test_empty_result_is_valid(cfg):
    empty = [{"page": 1, "pages": 0, "per_page": 50, "total": 0}, None]
    with client(cfg, Scripted(ok(empty))) as c:
        pages = c.observations("SP.POP.TOTL", ["BRA"], 1900, 1901)
    assert pages[0].rows == []


def test_response_id_is_content_addressed(cfg):
    with client(cfg, Scripted(ok(), ok())) as c:
        a = c.observations("SP.POP.TOTL", COUNTRIES, 2018, 2024)[0]
        b = c.observations("SP.POP.TOTL", COUNTRIES, 2018, 2024)[0]
    assert a.response_id == b.response_id  # same content -> same id (idempotent raw insert)

    changed = json.loads(json.dumps(OBS))
    changed[1][0]["value"] += 1
    with client(cfg, Scripted(ok(changed))) as c:
        d = c.observations("SP.POP.TOTL", COUNTRIES, 2018, 2024)[0]
    assert d.response_id != a.response_id


def test_parse_payload_rejects_unexpected_shapes():
    with pytest.raises(TransientApiError):
        parse_payload({"unexpected": True}, "x")
    with pytest.raises(TransientApiError):
        parse_payload([{"no": "paging"}, []], "x")
