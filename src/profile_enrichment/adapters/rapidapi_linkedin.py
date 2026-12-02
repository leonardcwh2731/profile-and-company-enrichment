"""Real adapter for the RapidAPI Professional Network Data API (LinkedIn profile + company).

Three endpoints are used, each one request per lookup:
  * profile by URL     GET /data-connection-count?username=<profile slug>
  * company by slug    GET /get-company-details?username=<company slug>
  * company by domain  GET /get-company-by-domain?domain=<domain>
Billing model: every request counts against the plan, found or not, so every call goes
through the shared token bucket (see `providers.RateLimitedProvider`).
Keys come from env vars only: RAPIDAPI_KEY (required), RAPIDAPI_HOST (optional).
Never called in tests: they inject `fetch` or use the fixture adapter.
"""
from __future__ import annotations

import json
import os
import re
import urllib.parse
import urllib.request
from typing import Callable, Optional

DEFAULT_HOST = "professional-network-data.p.rapidapi.com"
Fetch = Callable[[str, dict], dict]


def profile_slug(profile_url: str) -> str:
    """'https://www.linkedin.com/in/some-slug/' -> 'some-slug'."""
    m = re.search(r"/in/([^/?#]+)", profile_url or "")
    return urllib.parse.unquote(m.group(1)) if m else ""


class RapidAPIProfessionalNetwork:
    """Profile and company lookups against RapidAPI's Professional Network Data API."""

    def __init__(self, fetch: Optional[Fetch] = None, timeout: float = 15.0) -> None:
        self.host = os.environ.get("RAPIDAPI_HOST") or DEFAULT_HOST
        self.timeout = timeout
        self._fetch = fetch or self._http_get

    def _http_get(self, url: str, headers: dict) -> dict:  # pragma: no cover - network
        req = urllib.request.Request(url, headers=headers)
        with urllib.request.urlopen(req, timeout=self.timeout) as resp:
            return json.loads(resp.read().decode())

    def _get(self, path: str, params: dict) -> Optional[dict]:
        url = f"https://{self.host}{path}?{urllib.parse.urlencode(params)}"
        headers = {"X-RapidAPI-Key": os.environ["RAPIDAPI_KEY"], "X-RapidAPI-Host": self.host}
        body = self._fetch(url, headers) or {}
        if body.get("success") is False or not body.get("data"):
            return None  # a genuine not-found
        return body["data"]

    def get_profile(self, profile_url: str) -> Optional[dict]:
        slug = profile_slug(profile_url)
        return self._get("/data-connection-count", {"username": slug}) if slug else None

    def get_company(self, slug: str) -> Optional[dict]:
        return self._get("/get-company-details", {"username": slug}) if slug else None

    def get_company_by_domain(self, domain: str) -> Optional[dict]:
        return self._get("/get-company-by-domain", {"domain": domain}) if domain else None
