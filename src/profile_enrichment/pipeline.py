"""End-to-end enrichment: fetch profiles in parallel, map, enrich companies, classify, detect."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import date
from typing import Dict, List, Optional

from profile_enrichment.change_detection import ChangeResult, StoredContact, detect_change
from profile_enrichment.company import (
    CompanyClassifier,
    CompanyProfile,
    CompanyVerdict,
    map_company,
)
from profile_enrichment.profile_mapping import MappedProfile, map_profile
from profile_enrichment.providers import ProfileProvider
from profile_enrichment.text import email_domain, is_free_mail, norm, parse_date


@dataclass
class EnrichedContact:
    """Everything we learned about one contact."""

    contact_id: str
    profile: Optional[MappedProfile]
    company: Optional[CompanyProfile]
    verdict: Optional[CompanyVerdict]
    change: Optional[ChangeResult]
    note: str = ""


class Enricher:
    """Run the enrichment flow for a list of contact records."""

    def __init__(self, provider: ProfileProvider, classifier: CompanyClassifier,
                 today: date, workers: int = 8) -> None:
        self.provider = provider
        self.classifier = classifier
        self.today = today
        self.workers = workers

    def _company_for(self, profile: MappedProfile, work_email: Optional[str]) -> Optional[dict]:
        if profile.company_slug:
            return self.provider.get_company(profile.company_slug)
        host = email_domain(work_email)
        if not host or is_free_mail(host) or not profile.company_name:
            return None
        found = self.provider.get_company_by_domain(host)
        # Only trust a domain lookup that names the same company: a stale email domain
        # would otherwise attach the person's OLD employer to their new role.
        found_n, role_n = norm((found or {}).get("name")), norm(profile.company_name)
        if found_n and role_n and (found_n in role_n or role_n in found_n):
            return found
        return None

    def _fetch_one(self, rec: dict) -> EnrichedContact:
        raw = self.provider.get_profile(rec["profile_url"])
        if raw is None:
            return EnrichedContact(rec["id"], None, None, None, None, "profile not found")
        profile = map_profile(
            raw, self.today, work_email=rec.get("work_email"),
            stored_company=rec.get("stored_company"), stored_title=rec.get("stored_title"),
            operator_pinned=bool(rec.get("operator_pinned")),
        )
        company = map_company(self._company_for(profile, rec.get("work_email")))
        return EnrichedContact(rec["id"], profile, company, None, None)

    def _stored(self, rec: dict, e: EnrichedContact) -> StoredContact:
        p = e.profile
        assert p is not None
        return StoredContact(
            company_name=p.company_name, job_title=p.job_title, role_start=p.role_start,
            company_domain=e.company.domain if e.company else None,
            other_current_roles=p.other_current_roles, past_positions=p.past_positions,
            work_email=rec.get("work_email"), previous_work_email=rec.get("previous_work_email"),
            last_interaction_date=parse_date(rec.get("last_interaction_date")),
            last_touch_company=rec.get("last_touch_company"),
            last_touch_title=rec.get("last_touch_title"),
        )

    def run(self, records: List[dict]) -> List[EnrichedContact]:
        """Enrich every record. Profile fetches run in a thread pool behind the provider."""
        with ThreadPoolExecutor(max_workers=self.workers) as pool:
            results = list(pool.map(self._fetch_one, records))
        verdicts: Dict[str, CompanyVerdict] = self.classifier.classify(
            e.company for e in results if e.company
        )
        by_id = {r["id"]: r for r in records}
        for e in results:
            if e.company:
                e.verdict = verdicts.get(e.company.key)
            if e.profile and not e.profile.unemployed:
                e.change = detect_change(self._stored(by_id[e.contact_id], e), self.today)
        return results
