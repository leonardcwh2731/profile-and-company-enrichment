from __future__ import annotations

from pathlib import Path

from profile_enrichment import CompanyClassifier, Enricher, TokenBucket
from profile_enrichment.adapters.mock import FixtureProvider, MockLLM
from profile_enrichment.providers import RateLimitedProvider

SAMPLE = Path(__file__).resolve().parents[1] / "data" / "sample"


def test_demo_fixtures_end_to_end(today):
    import json

    records = json.loads((SAMPLE / "contacts.json").read_text())
    fixtures = FixtureProvider.from_dir(SAMPLE)
    bucket = TokenBucket(rate=300, period=60)
    results = Enricher(RateLimitedProvider(fixtures, bucket), CompanyClassifier(MockLLM()),
                       today).run(records)
    by_story = {r["story"]: e for r, e in zip(records, results)}

    coo = by_story["COO since 2022, old email domain on file"]
    assert coo.change.signal is None and coo.change.stale_email_domain

    side = by_story["Freelance side project listed first"]
    assert side.profile.company_name == "Acme Studio"

    congrats = [e for e in results if e.change and e.change.signal
                and e.change.signal.may_congratulate(today)]
    assert len(congrats) == 3
    assert bucket.acquired == fixtures.calls


def test_domain_lookup_rejects_a_different_company(today):
    profiles = {"u": {"firstName": "A", "lastName": "B",
                      "position": [{"title": "COO", "companyName": "Bluefin Software",
                                    "start": {"year": 2022, "month": 1}, "end": {"year": 0}}]}}
    companies = {"old": {"name": "Old Co", "website": "https://oldco.example.com"}}
    enricher = Enricher(FixtureProvider(profiles, companies), CompanyClassifier(MockLLM()), today)
    [e] = enricher.run([{"id": "x", "profile_url": "u", "work_email": "a@oldco.example.com"}])
    assert e.company is None


def test_domain_lookup_accepts_the_same_company(today):
    profiles = {"u": {"firstName": "A", "lastName": "B",
                      "position": [{"title": "COO", "companyName": "Bluefin Software",
                                    "start": {"year": 2022, "month": 1}, "end": {"year": 0}}]}}
    companies = {"b": {"name": "Bluefin Software", "website": "https://bluefin.example.com"}}
    enricher = Enricher(FixtureProvider(profiles, companies), CompanyClassifier(MockLLM()), today)
    [e] = enricher.run([{"id": "x", "profile_url": "u", "work_email": "a@bluefin.example.com"}])
    assert e.company.name == "Bluefin Software"
