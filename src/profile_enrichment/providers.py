"""Profile/company data providers behind one small interface."""
from __future__ import annotations

import json
import os
import threading
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Dict, Optional, Protocol

from profile_enrichment.rate_limiter import TokenBucket
from profile_enrichment.text import clean_domain


class ProfileProvider(Protocol):
    """Where profile and company records come from."""

    def get_profile(self, profile_url: str) -> Optional[dict]:  # pragma: no cover
        ...

    def get_company(self, slug: str) -> Optional[dict]:  # pragma: no cover
        ...

    def get_company_by_domain(self, domain: str) -> Optional[dict]:  # pragma: no cover
        ...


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


class RateLimitedProvider:
    """Wrap any provider so every call takes a token from a shared bucket."""

    def __init__(self, inner: ProfileProvider, bucket: TokenBucket) -> None:
        self.inner = inner
        self.bucket = bucket

    def get_profile(self, profile_url: str) -> Optional[dict]:
        self.bucket.acquire()
        return self.inner.get_profile(profile_url)

    def get_company(self, slug: str) -> Optional[dict]:
        self.bucket.acquire()
        return self.inner.get_company(slug)

    def get_company_by_domain(self, domain: str) -> Optional[dict]:
        self.bucket.acquire()
        return self.inner.get_company_by_domain(domain)


class HttpProfileProvider:  # pragma: no cover - needs a network and a key
    """Real adapter for a RapidAPI-style profile API. Keys come from env vars only.

    Endpoint paths differ between vendors, so they are constructor arguments.
    """

    def __init__(self, profile_path: str = "/profile", company_path: str = "/company",
                 domain_path: str = "/company-by-domain", timeout: float = 15.0) -> None:
        self.key = os.environ["PROFILE_API_KEY"]
        self.host = os.environ["PROFILE_API_HOST"]
        self.paths = (profile_path, company_path, domain_path)
        self.timeout = timeout

    def _get(self, path: str, params: dict) -> Optional[dict]:
        url = f"https://{self.host}{path}?{urllib.parse.urlencode(params)}"
        req = urllib.request.Request(url, headers={"X-RapidAPI-Key": self.key,
                                                   "X-RapidAPI-Host": self.host})
        with urllib.request.urlopen(req, timeout=self.timeout) as resp:
            body = json.loads(resp.read().decode())
        return body.get("data") if body.get("success", True) else None

    def get_profile(self, profile_url: str) -> Optional[dict]:
        return self._get(self.paths[0], {"url": profile_url})

    def get_company(self, slug: str) -> Optional[dict]:
        return self._get(self.paths[1], {"username": slug})

    def get_company_by_domain(self, domain: str) -> Optional[dict]:
        return self._get(self.paths[2], {"domain": domain})
