"""Detect profile moves from STORED data only, and name them honestly.

Two questions that must never be confused:
  * "Did they move RECENTLY?"  - the current role started within RECENT_DAYS.
    Only this licenses "congrats on the new role".
  * "Are they somewhere new since you last spoke?" - an older move that happened after
    the last interaction. A good reason to reconnect ("saw you're at X now"), never news.

An email domain that differs from the current company is NOT a job change. It usually
means the address on file is stale. It is recorded so the email can be refreshed, and
nothing else.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from typing import List, Optional

from profile_enrichment.text import email_domain, is_free_mail, norm, parse_date

RECENT_DAYS = 183  # production value: about six months

RECENT_TYPE = {"job_change": "recent_job_change", "promotion": "recent_promotion",
               "new_role": "recent_new_role"}
SINCE_TYPE = {"job_change": "moved_since_last_contact",
              "promotion": "promoted_since_last_contact",
              "new_role": "added_new_role_since_last_contact"}
_KIND_OF_TYPE = {**{v: k for k, v in RECENT_TYPE.items()},
                 **{v: k for k, v in SINCE_TYPE.items()}}

RECENT_LABEL = {"job_change": "Job change", "promotion": "Promotion", "new_role": "New role"}
OLD_LABEL = {"job_change": "Moved since you spoke", "promotion": "Promoted since you spoke",
             "new_role": "New role since you spoke"}


@dataclass
class StoredContact:
    """What we already hold for a contact. Change detection never calls an API."""

    company_name: Optional[str]
    job_title: Optional[str]
    role_start: Optional[date] = None
    company_domain: Optional[str] = None
    other_current_roles: List[dict] = field(default_factory=list)
    past_positions: List[dict] = field(default_factory=list)
    work_email: Optional[str] = None
    previous_work_email: Optional[str] = None
    last_interaction_date: Optional[date] = None
    last_touch_company: Optional[str] = None
    last_touch_title: Optional[str] = None


@dataclass
class ChangeSignal:
    """One move signal. `type` is one of the six RECENT_TYPE / SINCE_TYPE values."""

    type: str
    kind: str
    basis: str
    role_start_date: Optional[str]
    summary: str

    def may_congratulate(self, today: date) -> bool:
        """True only for a DATED role that started within RECENT_DAYS of `today`."""
        start = parse_date(self.role_start_date)
        return start is not None and (today - start).days <= RECENT_DAYS


@dataclass
class ChangeResult:
    """The verdict for one contact."""

    signal: Optional[ChangeSignal]
    job_changed: bool
    stale_email_domain: Optional[str]


def classify_move(c: StoredContact) -> str:
    """'promotion' | 'new_role' | 'job_change' for a contact whose current role is a move.

    promotion: the current company also appears in past or other present roles.
    new_role:  another present role at a DIFFERENT company (they added a role).
    job_change: otherwise. Promotion wins, as the most specific claim.
    Side roles (freelance, board seats, advisory) are ignored: keeping a board seat is
    not "adding a role" at a new employer.
    """
    primary = norm(c.company_name)
    if not primary:
        return "job_change"
    others = [p for p in c.other_current_roles if not p.get("side_project")]
    history = others + list(c.past_positions)
    if any(norm(p.get("company_name")) == primary for p in history):
        return "promotion"
    if any(norm(p.get("company_name")) not in ("", primary) for p in others):
        return "new_role"
    return "job_change"


def snapshot_change(c: StoredContact) -> Optional[str]:
    """Compare the role held at the last interaction with the current role.

    Different company -> 'job_change'; same company, different title -> 'promotion'.
    A missing anchor returns None: never invent a move from absent data.
    """
    then_co, now_co = norm(c.last_touch_company), norm(c.company_name)
    if not then_co or not now_co:
        return None
    if then_co != now_co:
        return "job_change"
    then_t, now_t = norm(c.last_touch_title), norm(c.job_title)
    if then_t and now_t and then_t != now_t:
        return "promotion"
    return None


def email_rotated(c: StoredContact) -> bool:
    """True when the stored work email moved to a DIFFERENT work domain.

    This is the one email fact that corroborates a move, and it is only used when the
    role has no start date. Free mail to free mail is noise.
    """
    new, old = email_domain(c.work_email), email_domain(c.previous_work_email)
    if not new or not old or new == old:
        return False
    return not (is_free_mail(new) and is_free_mail(old))


def stale_email_domain(c: StoredContact) -> Optional[str]:
    """The domain to refresh the email from, if the address looks out of date."""
    new, old = email_domain(c.work_email), email_domain(c.previous_work_email)
    if not new:
        return None
    if old and old != new:
        return old
    company = (c.company_domain or "").lower()
    if (company and new == company) or is_free_mail(new):
        return None
    return new if company else None


def _summary(c: StoredContact, kind: str) -> str:
    when = f" ({c.role_start:%Y-%m})" if c.role_start else ""
    co = c.company_name or "a new company"
    if kind == "promotion":
        return f"Promoted to {c.job_title} at {co}{when}"
    if kind == "new_role":
        return f"Added role: {c.job_title} at {co}{when}"
    return f"Joined {co}{when}"


def detect_change(c: StoredContact, today: date) -> ChangeResult:
    """Decide whether the contact moved, and which of six signal types applies.

    Position first: the current role's START DATE decides recency. The email domain
    only ever feeds `stale_email_domain`.
    """
    stale = stale_email_domain(c)
    start_iso = c.role_start.isoformat() if c.role_start else None
    fresh = None if c.role_start is None else (today - c.role_start).days <= RECENT_DAYS

    if fresh or (fresh is None and email_rotated(c)):
        kind = classify_move(c)
        basis = "role_start_date" if fresh else "email_rotation (role undated)"
        sig = ChangeSignal(RECENT_TYPE[kind], kind, basis, start_iso, _summary(c, kind))
        return ChangeResult(sig, True, stale)

    snap = snapshot_change(c)
    dated_after_contact = (
        c.role_start is not None and c.last_interaction_date is not None
        and c.role_start > c.last_interaction_date
    )
    if not snap and not dated_after_contact:
        return ChangeResult(None, False, stale)

    inferred = classify_move(c)
    if snap == "promotion":
        kind = "promotion"  # direct evidence: same company, new title
    elif snap == "job_change":
        kind = "new_role" if inferred == "new_role" else "job_change"
    else:
        kind = inferred
    basis = "snapshot" if snap else "role_start_after_last_contact"
    sig = ChangeSignal(SINCE_TYPE[kind], kind, basis, start_iso, _summary(c, kind))
    return ChangeResult(sig, False, stale)


def move_label(signal: ChangeSignal, today: date) -> str:
    """The label a reader sees. Decided by the ROLE DATE at read time, not the type.

    A signal stored as 'recent' keeps ageing; once its role start is older than
    RECENT_DAYS it reads 'Moved since you spoke', never 'Job change'.
    """
    kind = _KIND_OF_TYPE.get(signal.type, signal.kind)
    start = parse_date(signal.role_start_date)
    if start is not None and (today - start).days > RECENT_DAYS:
        return OLD_LABEL[kind]
    if signal.type in SINCE_TYPE.values():
        return OLD_LABEL[kind]
    return RECENT_LABEL[kind]
