"""Tests for server.py. Run from starter/:  python -m pytest -q

Live tests call the real dataset (need network). Failure-mode tests monkeypatch
httpx.get so they run offline.
"""
import httpx
import pytest

import server

FIXTURE = [
    {
        "name": {"common": "Germany", "official": "Federal Republic of Germany"},
        "cca2": "DE", "cca3": "DEU", "capital": ["Berlin"],
        "region": "Europe", "subregion": "Western Europe",
        "currencies": {"EUR": {"name": "Euro", "symbol": "€"}},
        "languages": {"deu": "German"},
        "borders": ["AUT", "BEL"],
        "altSpellings": ["DE"],
    },
    {
        "name": {"common": "Austria", "official": "Republic of Austria"},
        "cca2": "AT", "cca3": "AUT", "capital": ["Vienna"],
        "region": "Europe", "subregion": "Central Europe",
        "currencies": {"EUR": {"name": "Euro", "symbol": "€"}},
        "languages": {"deu": "German"},
        "borders": ["DEU"],
    },
]


@pytest.fixture
def fixture_data(monkeypatch):
    """Serve FIXTURE as the dataset, with a clean cache."""
    monkeypatch.setattr(server, "_countries", None)
    monkeypatch.setattr(
        server.httpx, "get",
        lambda *a, **k: httpx.Response(200, json=FIXTURE, request=httpx.Request("GET", server.DATA_URL)),
    )
    yield
    monkeypatch.setattr(server, "_countries", None)


def _raising(exc):
    def _get(*a, **k):
        raise exc
    return _get


@pytest.fixture
def no_cache(monkeypatch):
    monkeypatch.setattr(server, "_countries", None)


# ---- good input (fixture) ----

def test_search_good(fixture_data):
    out = server.search_countries("germ")
    assert out == [{"name": "Germany", "capital": "Berlin",
                    "region": "Europe", "subregion": "Western Europe"}]


def test_details_good(fixture_data):
    out = server.get_country_details("Germany")
    assert "error" not in out
    assert out["cca3"] == "DEU"
    assert out["currencies"] == [{"code": "EUR", "name": "Euro", "symbol": "€"}]
    assert out["languages"] == [{"code": "deu", "name": "German"}]
    assert out["borders"] == [{"cca3": "AUT", "name": "Austria"},
                              {"cca3": "BEL", "name": None}]  # BEL not in fixture
    assert out["flag_url"] == server.FLAG_URL.format(cca3="DEU")


def test_details_by_code_and_case(fixture_data):
    assert server.get_country_details("  de  ")["name"] == "Germany"
    assert server.get_country_details("aut")["name"] == "Austria"


# ---- bad input ----

@pytest.mark.parametrize("bad", ["", "   ", "x" * 101])
def test_details_bad_input(fixture_data, bad):
    out = server.get_country_details(bad)
    assert set(out) == {"error"}


@pytest.mark.parametrize("bad", ["", "   "])
def test_search_bad_input(fixture_data, bad):
    assert server.search_countries(bad)[0]["error"].startswith("query:")


def test_details_no_match_has_suggestions(fixture_data):
    out = server.get_country_details("germ")  # substring, not exact
    assert "no country matches" in out["error"]
    assert out["suggestions"] == ["Germany"]
    assert server.get_country_details("zzzz")["suggestions"] == []


def test_search_no_match_is_empty_list(fixture_data):
    assert server.search_countries("zzzz") == []


def test_search_limit_clamped(fixture_data):
    assert len(server.search_countries("a", limit=0)) == 1
    assert len(server.search_countries("a", limit=10**6)) <= server.MAX_LIMIT


# ---- upstream failures ----

@pytest.mark.parametrize("exc", [
    httpx.ReadTimeout("timed out"),
    httpx.ConnectError("no route"),
])
def test_network_failures_return_errors(no_cache, monkeypatch, exc):
    monkeypatch.setattr(server.httpx, "get", _raising(exc))
    assert "error" in server.search_countries("germ")[0]
    assert "error" in server.get_country_details("Germany")


def test_http_500_returns_error(no_cache, monkeypatch):
    req = httpx.Request("GET", server.DATA_URL)
    monkeypatch.setattr(server.httpx, "get",
                        lambda *a, **k: httpx.Response(500, request=req))
    out = server.get_country_details("Germany")
    assert "upstream request failed" in out["error"]
    assert server._countries is None  # failure is not cached


def test_bad_json_returns_error(no_cache, monkeypatch):
    req = httpx.Request("GET", server.DATA_URL)
    monkeypatch.setattr(server.httpx, "get",
                        lambda *a, **k: httpx.Response(200, content=b"<html>", request=req))
    assert "unreadable data" in server.get_country_details("Germany")["error"]


def test_wrong_shape_returns_error(no_cache, monkeypatch):
    req = httpx.Request("GET", server.DATA_URL)
    monkeypatch.setattr(server.httpx, "get",
                        lambda *a, **k: httpx.Response(200, json={"oops": 1}, request=req))
    assert "not a JSON list" in server.get_country_details("Germany")["error"]


# ---- live (real dataset) ----

@pytest.fixture
def live(no_cache):
    countries, problem = server._load_or_error()
    if problem:
        pytest.skip(f"network unavailable: {problem}")


def test_live_details_germany(live):
    out = server.get_country_details("Germany")
    assert out["cca3"] == "DEU"
    assert any(c["code"] == "EUR" for c in out["currencies"])
    assert out["flag_url"].endswith("/DEU.svg")


def test_live_search_and_bad_input(live):
    assert server.search_countries("switz")[0]["name"] == "Switzerland"
    assert "error" in server.get_country_details("")
