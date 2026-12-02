from __future__ import annotations

from datetime import date

import pytest

TODAY = date(2026, 11, 30)


@pytest.fixture
def today() -> date:
    return TODAY


def raw_pos(title, company=None, start=None, end=None, etype="Full-time", slug=True):
    """A provider-shaped position. start/end are (year, month) tuples or None."""
    rec = {
        "title": title,
        "companyName": company,
        "employmentType": etype,
        "start": {"year": start[0], "month": start[1]} if start else {"year": 0},
        "end": {"year": end[0], "month": end[1]} if end else {"year": 0},
    }
    if company and slug:
        rec["companyUsername"] = company.lower().replace(" ", "-")
    return rec
