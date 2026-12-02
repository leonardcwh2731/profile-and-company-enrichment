"""Profile/company provider interface and the rate-limiting wrapper.

Adapters (RapidAPI Professional Network Data, fixtures) live in `profile_enrichment.adapters`.
"""
from __future__ import annotations

from typing import Optional, Protocol

from profile_enrichment.rate_limiter import TokenBucket


class ProfileProvider(Protocol):
    """Where profile and company records come from."""

    def get_profile(self, profile_url: str) -> Optional[dict]:  # pragma: no cover
        ...

    def get_company(self, slug: str) -> Optional[dict]:  # pragma: no cover
        ...

    def get_company_by_domain(self, domain: str) -> Optional[dict]:  # pragma: no cover
        ...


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
