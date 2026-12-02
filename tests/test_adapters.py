from __future__ import annotations

import pytest

from profile_enrichment.adapters.rapidapi_linkedin import RapidAPIProfessionalNetwork, profile_slug


@pytest.fixture
def adapter(monkeypatch):
    monkeypatch.setenv("RAPIDAPI_KEY", "test-key-not-real")
    calls = []

    def fake_fetch(url, headers):  # stands in for the network; tests never call out
        calls.append((url, headers))
        return {"success": True, "data": {"name": "X"}} if "found" in url else {"success": False}

    a = RapidAPIProfessionalNetwork(fetch=fake_fetch)
    a.calls = calls
    return a


def test_profile_slug_parsing():
    assert profile_slug("https://www.linkedin.com/in/demo-person-01/") == "demo-person-01"
    assert profile_slug("not a profile") == ""


def test_requests_use_the_real_endpoint_shape(adapter):
    adapter.get_profile("https://www.linkedin.com/in/found-me")
    adapter.get_company("found-co")
    adapter.get_company_by_domain("found.example.com")
    paths = [u.split("?")[0].split(adapter.host)[1] for u, _ in adapter.calls]
    assert paths == ["/data-connection-count", "/get-company-details", "/get-company-by-domain"]
    assert adapter.calls[0][1]["X-RapidAPI-Host"] == adapter.host


def test_not_found_returns_none(adapter):
    assert adapter.get_company("missing") is None
    assert adapter.get_company_by_domain("") is None
