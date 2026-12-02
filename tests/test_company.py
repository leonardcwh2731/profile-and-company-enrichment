from __future__ import annotations

import json

from profile_enrichment.adapters.mock import MockLLM
from profile_enrichment.company import (
    CompanyClassifier,
    CompanyProfile,
    VerdictCache,
    map_company,
    sanitize_domain,
)
from profile_enrichment.llm import extract_json_object


def co(name, desc=None, domain=None, industry=None):
    return CompanyProfile(name, domain, None, None, industry, desc, None, None, None)


def test_map_company_fields():
    c = map_company({"name": "Acme Studio", "website": "https://www.acme.example.com/about",
                     "staffCount": 45, "industry": None, "description": "Video studio.",
                     "headquarter": {"country": "US"}, "universalName": "acme-studio"})
    assert c.domain == "acme.example.com"
    assert c.staff_count == 45 and c.staff_band == "11-50"
    assert c.slug == "acme-studio"


def test_shortener_websites_are_not_company_domains():
    assert sanitize_domain("https://bit.ly/abc") is None
    assert sanitize_domain("not a url") is None


def test_industry_and_business_model_are_separate_axes():
    clf = CompanyClassifier(MockLLM())
    v = clf.classify([co("Copperleaf", "Independent creative agency.", "cl.example.com")])
    verdict = v["cl.example.com"]
    assert verdict.industry == "advertising_marketing"
    assert verdict.business_model == "agency"
    assert verdict.audience == "B2B"


def test_classification_reads_the_description_not_only_the_industry_string():
    clf = CompanyClassifier(MockLLM())
    v = clf.classify([co("Fernhill", "Coffee roaster that sells beans online.",
                         "fh.example.com", industry=None)])
    assert v["fh.example.com"].business_model == "dtc"


def test_verdicts_are_cached_once_per_company():
    llm = MockLLM()
    clf = CompanyClassifier(llm, VerdictCache())
    companies = [co("A", "Creative agency.", "a.example.com"),
                 co("A again", "Creative agency.", "a.example.com")]
    clf.classify(companies)
    clf.classify(companies)
    assert llm.calls == 1
    assert clf.cache_hits == 1


def test_thin_evidence_is_not_sent_to_the_model():
    llm = MockLLM()
    v = CompanyClassifier(llm).classify([co("Ridgeway Partners")])
    assert llm.calls == 0
    assert v["ridgewaypartners"].source == "thin-evidence"


def test_unknown_slugs_from_the_model_fall_back_to_other():
    class OddLLM:
        def complete(self, system, user):
            return json.dumps({"items": [{"i": 0, "industry": "space", "model": "magic",
                                          "audience": "B2X"}]})
    v = CompanyClassifier(OddLLM()).classify([co("X", "Something.", "x.example.com")])
    assert (v["x.example.com"].industry, v["x.example.com"].business_model) == ("other", "other")
    assert v["x.example.com"].audience is None


def test_last_json_object_wins_when_the_model_reconsiders():
    reply = 'First: {"items": [{"i": 0}]} Wait, correcting: {"items": [{"i": 1}]}'
    assert extract_json_object(reply) == {"items": [{"i": 1}]}
