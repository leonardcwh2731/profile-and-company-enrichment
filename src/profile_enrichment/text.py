"""Small text and date helpers shared by the modules."""
from __future__ import annotations

import re
from datetime import date
from typing import Optional

FREE_MAIL_DOMAINS = frozenset({
    "gmail.com", "googlemail.com", "yahoo.com", "ymail.com", "hotmail.com", "outlook.com",
    "live.com", "msn.com", "icloud.com", "me.com", "mac.com", "aol.com", "proton.me",
    "protonmail.com", "gmx.com", "mail.com", "fastmail.com", "zoho.com",
})

# Leading host labels that never name the company ("mail.acme.com" is Acme).
_NOISE_LABELS = frozenset({"www", "mail", "email", "m", "smtp", "en", "us", "uk"})


def norm(text: Optional[str]) -> str:
    """Lowercase and keep only letters and digits, for loose name comparison."""
    return re.sub(r"[^a-z0-9]", "", (text or "").lower())


def norm_title(title: Optional[str]) -> str:
    """Compare titles loosely: '&' equals 'and', case and punctuation ignored."""
    return norm((title or "").replace("&", " and "))


def email_domain(email: Optional[str]) -> str:
    """Return the lowercased host part of an email address, or ''."""
    if not email or "@" not in email:
        return ""
    return email.rsplit("@", 1)[1].strip().lower()


def is_free_mail(email_or_domain: Optional[str]) -> bool:
    """True for personal mailbox providers, which say nothing about an employer."""
    host = email_domain(email_or_domain) if "@" in (email_or_domain or "") else (
        (email_or_domain or "").lower()
    )
    return host in FREE_MAIL_DOMAINS


def company_label(host: Optional[str]) -> str:
    """The host label that most likely names the company.

    Takes the first label that is not routing noise, so 'mail.acme.co.uk' -> 'acme'
    and 'northwind.example.com' -> 'northwind'.
    """
    labels = [x for x in (host or "").lower().split(".") if x]
    for label in labels[:-1] or labels:
        if label not in _NOISE_LABELS:
            return label
    return ""


def clean_domain(raw: Optional[str]) -> str:
    """Normalise a website URL or domain to a bare host ('https://www.a.io/x' -> 'a.io')."""
    d = (raw or "").strip().lower()
    d = re.sub(r"^[a-z]+://", "", d)
    d = d.split("/")[0].split("?")[0].split("#")[0]
    if d.startswith("www."):
        d = d[4:]
    return d if "." in d else ""


def ym_to_date(year: Optional[int], month: Optional[int] = None) -> Optional[date]:
    """Convert a {year, month} pair to the first of that month. Missing year -> None."""
    if not year:
        return None
    try:
        return date(int(year), int(month or 1), 1)
    except (TypeError, ValueError):
        return None


def parse_date(value: object) -> Optional[date]:
    """Parse 'YYYY-MM-DD' (or a longer ISO timestamp) into a date; None on failure."""
    if isinstance(value, date):
        return value
    try:
        return date.fromisoformat(str(value)[:10])
    except (TypeError, ValueError):
        return None
