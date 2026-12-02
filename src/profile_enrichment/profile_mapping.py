"""Map a raw profile record into clean, typed fields: role, seniority, tenure, history."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date
from typing import List, Optional, Tuple

from profile_enrichment.roles import Position, parse_position, pick_current_role
from profile_enrichment.text import norm

# Ordered: the first matching rung wins, so "Founder & CEO" is Founder and
# "Managing Director" is Director. Example values, simplified.
_SENIORITY_RULES: Tuple[Tuple[str, str], ...] = (
    ("Founder", r"\b(co-?founder|founder|owner)\b"),
    ("C-suite", r"\b(chief|ceo|cfo|coo|cmo|cto|cro|cco|president)\b"),
    ("Partner", r"\b(partner|principal)\b"),
    ("VP", r"\b(vp|svp|evp|vice president)\b"),
    ("Head", r"\bhead of\b"),
    ("Director", r"\bdirector\b"),
    ("Manager", r"\b(manager|lead|supervisor)\b"),
    ("Intern", r"\b(intern|internship|trainee)\b"),
)


def seniority_from_title(title: Optional[str]) -> str:
    """Bucket a job title into a seniority rung. Unknown or empty -> 'IC' / 'Unknown'."""
    if not (title or "").strip():
        return "Unknown"
    for rung, pattern in _SENIORITY_RULES:
        if re.search(pattern, title or "", re.I):
            return rung
    return "IC"


def months_between(start: Optional[date], end: date) -> Optional[int]:
    """Whole months from start to end; None when start is unknown."""
    if start is None:
        return None
    return max(0, (end.year - start.year) * 12 + (end.month - start.month))


@dataclass
class MappedProfile:
    """Clean profile fields ready to store."""

    full_name: Optional[str]
    image_url: Optional[str]
    city: Optional[str]
    country: Optional[str]
    job_title: Optional[str] = None
    company_name: Optional[str] = None
    company_slug: Optional[str] = None
    employment_type: Optional[str] = None
    seniority: str = "Unknown"
    role_start: Optional[date] = None
    company_join: Optional[date] = None
    company_tenure_months: Optional[int] = None
    past_positions: List[dict] = field(default_factory=list)
    other_current_roles: List[dict] = field(default_factory=list)
    unemployed: bool = False
    pick_reason: str = ""


def _position_dict(p: Position, today: date) -> dict:
    return {
        "title": p.title,
        "company_name": p.company_name,
        "start_date": p.start.isoformat() if p.start else None,
        "end_date": p.end.isoformat() if p.end else None,
        "months": months_between(p.start, p.end or today),
        "employment_type": p.employment_type,
        "side_project": p.is_side_project,
    }


def map_profile(
    raw: dict,
    today: date,
    work_email: Optional[str] = None,
    stored_company: Optional[str] = None,
    stored_title: Optional[str] = None,
    operator_pinned: bool = False,
) -> MappedProfile:
    """Turn a provider profile record into a MappedProfile.

    Company tenure is measured from the EARLIEST open role at the chosen company, so an
    un-ended promotion (old and new title both 'present') does not make a long-time
    employee look like a new joiner. `role_start` is the chosen role's own start.
    """
    first, last = raw.get("firstName") or "", raw.get("lastName") or ""
    geo = raw.get("geo") or {}
    city = (geo.get("city") or "").split(",")[0].strip() or None
    out = MappedProfile(
        full_name=f"{first} {last}".strip() or None,
        image_url=raw.get("profilePicture") or raw.get("profile_picture") or None,
        city=city,
        country=geo.get("country") or None,
    )
    positions = [parse_position(p) for p in (raw.get("position") or raw.get("experience") or [])]
    present = [p for p in positions if p.is_present]
    past = sorted((p for p in positions if not p.is_present), key=lambda p: -p.start_key
                  if p.start else 0)
    out.past_positions = [_position_dict(p, today) for p in past]

    pick = pick_current_role(present, work_email, stored_company, stored_title, operator_pinned)
    out.pick_reason = pick.reason
    out.unemployed = pick.role is None
    out.other_current_roles = [_position_dict(p, today) for p in pick.others]
    role = pick.role
    if role is None:
        return out

    same_company_starts = [
        p.start for p in [role, *pick.others]
        if p.start and norm(p.company_name) == norm(role.company_name)
    ]
    out.job_title = role.title
    out.company_name = role.company_name
    out.company_slug = role.company_slug
    out.employment_type = role.employment_type
    out.seniority = seniority_from_title(role.title)
    out.role_start = role.start
    out.company_join = min(same_company_starts) if same_company_starts else None
    out.company_tenure_months = months_between(out.company_join, today)
    return out
