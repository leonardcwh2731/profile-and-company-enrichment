"""Pick the contact's real job when a profile lists several 'present' roles.

Profiles are messy: a full-time job sits next to a freelance gig, a board seat, an
advisory role or a weekend side project. LinkedIn lists the newest first, so naively
taking the first present role often picks the side project.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date
from typing import List, Optional

from profile_enrichment.text import (
    company_label,
    email_domain,
    is_free_mail,
    norm,
    norm_title,
    ym_to_date,
)

# These employment types mark a side venture, not the job. Production uses the first three;
# "volunteer" is added for this repo.
SIDE_EMPLOYMENT_TYPES = frozenset({"self-employed", "freelance", "part-time", "volunteer"})
REAL_JOB_EMPLOYMENT_TYPE = "full-time"

# Titles that describe a seat, not a job. Matched as whole words. Added for this repo.
_SIDE_TITLE_RX = re.compile(
    r"\b(advisor|adviser|advisory|board (member|director|of directors)|"
    r"board|investor|angel|mentor|volunteer|trustee)\b",
    re.I,
)


@dataclass(frozen=True)
class Position:
    """One role from a profile, with dates parsed to the first of the month."""

    title: Optional[str]
    company_name: Optional[str]
    company_url: Optional[str] = None
    company_slug: Optional[str] = None
    start: Optional[date] = None
    end: Optional[date] = None
    employment_type: Optional[str] = None

    @property
    def is_present(self) -> bool:
        return self.end is None

    @property
    def has_full_company_info(self) -> bool:
        """A named company with its own company page, so it can be enriched."""
        return bool((self.company_name or "").strip()) and bool(
            (self.company_url or "").strip() or (self.company_slug or "").strip()
        )

    @property
    def is_side_project(self) -> bool:
        """Freelance, part-time, self-employed, or a board/advisor/investor seat."""
        etype = (self.employment_type or "").strip().lower()
        return etype in SIDE_EMPLOYMENT_TYPES or bool(_SIDE_TITLE_RX.search(self.title or ""))

    @property
    def is_real_job(self) -> bool:
        etype = (self.employment_type or "").strip().lower()
        return (
            etype == REAL_JOB_EMPLOYMENT_TYPE
            and self.has_full_company_info
            and not self.is_side_project
        )

    @property
    def start_key(self) -> int:
        """Sortable start (YYYYMM). Undated roles sort last."""
        return self.start.year * 100 + self.start.month if self.start else 999999


def parse_position(raw: dict) -> Position:
    """Build a Position from a provider record shaped like {title, companyName, start:{}}."""
    start = raw.get("start") or {}
    end = raw.get("end") or {}
    return Position(
        title=raw.get("title") or None,
        company_name=raw.get("companyName") or raw.get("company") or None,
        company_url=raw.get("companyURL") or raw.get("company_url") or None,
        company_slug=raw.get("companyUsername") or raw.get("company_username") or None,
        start=ym_to_date(start.get("year"), start.get("month")),
        end=ym_to_date(end.get("year"), end.get("month")),
        employment_type=raw.get("employmentType") or raw.get("employment_type") or None,
    )


@dataclass
class RolePick:
    """The chosen current role, the other present roles, and why it was chosen."""

    role: Optional[Position]
    others: List[Position] = field(default_factory=list)
    reason: str = ""


def _pick(present: List[Position], chosen: Position, reason: str) -> RolePick:
    return RolePick(chosen, [p for p in present if p is not chosen], reason)


def pick_current_role(
    present: List[Position],
    work_email: Optional[str] = None,
    stored_company: Optional[str] = None,
    stored_title: Optional[str] = None,
    operator_pinned: bool = False,
) -> RolePick:
    """Choose the contact's real job among their present roles.

    Precedence:
      0. Operator pin: a role the operator chose by hand wins while it is still present.
      1. Email-domain match: the work email's company label matches a role's company.
      2. Incumbent: the company we already store keeps the slot, unless it is a weak role
         (side project or no company page) and a real full-time job exists ("step up").
         Several open roles at the incumbent = an un-ended promotion; the newest wins.
      3. Otherwise: not a side project, then has full company info, then longest tenure.
    """
    if not present:
        return RolePick(None, [], "no present role")
    if len(present) == 1:
        return RolePick(present[0], [], "only present role")

    if operator_pinned and stored_company:
        same_co = [p for p in present if norm(p.company_name) == norm(stored_company)]
        if same_co:
            title_n = norm_title(stored_title)
            hit = next((p for p in same_co if title_n and norm_title(p.title) == title_n),
                       same_co[0])
            return _pick(present, hit, "operator pin")

    host = email_domain(work_email)
    label = norm(company_label(host))
    if host and not is_free_mail(host) and len(label) >= 3:
        for p in present:
            cn = norm(p.company_name)
            if cn and (label in cn or cn in label):
                return _pick(present, p, "work email domain matches company")

    stored_n = norm(stored_company)
    if stored_n:
        incumbents = [p for p in present if norm(p.company_name) == stored_n]
        if incumbents:
            incumbent = max(incumbents, key=lambda p: p.start_key if p.start else -1)
            weak = incumbent.is_side_project or not incumbent.has_full_company_info
            step_ups = [p for p in present if p is not incumbent and p.is_real_job]
            if weak and step_ups:
                best = min(step_ups, key=lambda p: p.start_key)
                return _pick(present, best, "stepped up from a side role to a full-time job")
            reason = "newest open role at stored company" if len(incumbents) > 1 else (
                "stored company keeps the slot")
            return _pick(present, incumbent, reason)

    ranked = sorted(
        present,
        key=lambda p: (p.is_side_project, not p.has_full_company_info, p.start_key),
    )
    return _pick(present, ranked[0], "skipped side roles; longest-held real role")
