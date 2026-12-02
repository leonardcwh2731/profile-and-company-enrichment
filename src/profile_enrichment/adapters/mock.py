"""Mock adapters: the DEFAULT for the demo and tests. No network, no keys."""
from __future__ import annotations

import json
import re
import threading
from pathlib import Path
from typing import Dict, List, Optional

from profile_enrichment.text import clean_domain


class FixtureProvider:
    """Mock provider: serves synthetic records from data/sample/. No network."""

    def __init__(self, profiles: Dict[str, dict], companies: Dict[str, dict]) -> None:
        self._profiles = profiles
        self._companies = companies
        self._by_domain = {clean_domain(c.get("website")): c for c in companies.values()}
        self._lock = threading.Lock()
        self.calls = 0

    @classmethod
    def from_dir(cls, path: Path) -> FixtureProvider:
        """Load profiles.json and companies.json from a folder."""
        profiles = json.loads((path / "profiles.json").read_text())
        companies = json.loads((path / "companies.json").read_text())
        return cls(profiles, companies)

    def _count(self) -> None:
        with self._lock:
            self.calls += 1

    def get_profile(self, profile_url: str) -> Optional[dict]:
        self._count()
        return self._profiles.get(profile_url)

    def get_company(self, slug: str) -> Optional[dict]:
        self._count()
        return self._companies.get(slug)

    def get_company_by_domain(self, domain: str) -> Optional[dict]:
        self._count()
        return self._by_domain.get(domain)


# Keyword rules the mock uses to imitate Claude Haiku. Invented for the demo.
_MOCK_RULES = (
    (r"\bagency\b|creative shop|brand consultancy", "advertising_marketing", "agency", "B2B"),
    (r"marketplace|connects .* with", "software_tech", "marketplace", "B2C"),
    (r"subscription software|saas|platform for (teams|businesses)", "software_tech", "saas", "B2B"),
    (r"skincare|apparel|footwear", "fashion_beauty", "dtc", "B2C"),
    (r"coffee|roaster|snack", "food_beverage", "dtc", "B2C"),
    (r"sells? .* (online|direct)", "consumer_goods", "dtc", "B2C"),
    (r"production company|film studio|post-production|video studio", "media_entertainment",
     "services_firm", "B2B"),
    (r"clinic|dental practice|law firm", "health_medical", "local_business", "B2C"),
    (r"manufactur|wholesale|distribut", "manufacturing_industrial", "manufacturer", "B2B"),
    (r"bank|insurer|university|hospital system", "financial_services", "institution", "B2C"),
    (r"consulting|advisory firm|research firm", "professional_services", "services_firm", "B2B"),
)


class MockLLM:
    """Deterministic stand-in: answers the classification prompt with keyword rules.

    It reads the same numbered lines a real model would see and returns JSON in the
    same shape, so the parsing and caching code is exercised for real.
    """

    def __init__(self) -> None:
        self.calls = 0

    def complete(self, system: str, user: str) -> str:
        self.calls += 1
        items: List[dict] = []
        for line in user.splitlines():
            parts = [x.strip() for x in line.split("|")]
            if len(parts) < 4 or not parts[0].isdigit():
                continue
            text = " ".join(parts[1:]).lower()
            item = {"i": int(parts[0]), "industry": "other", "model": "other", "audience": None}
            for pattern, industry, model, audience in _MOCK_RULES:
                if re.search(pattern, text):
                    item.update(industry=industry, model=model, audience=audience)
                    break
            items.append(item)
        return "Here is the classification.\n" + json.dumps({"items": items})
