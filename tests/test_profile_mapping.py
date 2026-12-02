from __future__ import annotations

import pytest
from conftest import raw_pos

from profile_enrichment.profile_mapping import map_profile, seniority_from_title


@pytest.mark.parametrize("title,rung", [
    ("Founder & CEO", "Founder"),
    ("Chief Operating Officer", "C-suite"),
    ("Managing Director", "Director"),
    ("SVP, Growth", "VP"),
    ("Head of Production", "Head"),
    ("Account Manager", "Manager"),
    ("Producer", "IC"),
    ("", "Unknown"),
])
def test_seniority_from_title(title, rung):
    assert seniority_from_title(title) == rung


def profile(*positions):
    return {"firstName": "Ann", "lastName": "Example", "profilePicture": "https://img.example.com/a.jpg",
            "geo": {"city": "Austin, Texas", "country": "United States"},
            "position": list(positions)}


def test_maps_identity_headshot_and_location(today):
    p = map_profile(profile(raw_pos("Producer", "Acme Studio", (2020, 1))), today)
    assert p.full_name == "Ann Example"
    assert p.image_url.endswith("a.jpg")
    assert p.city == "Austin"


def test_past_positions_keep_dates_and_duration(today):
    p = map_profile(profile(
        raw_pos("Producer", "Acme Studio", (2020, 1)),
        raw_pos("Coordinator", "Copperleaf Agency", (2016, 3), (2019, 12)),
    ), today)
    past = p.past_positions[0]
    assert past["start_date"] == "2016-03-01"
    assert past["end_date"] == "2019-12-01"
    assert past["months"] == 45


def test_company_tenure_counts_from_earliest_open_role_at_same_company(today):
    p = map_profile(profile(
        raw_pos("Senior Director", "Northwind", (2026, 8)),
        raw_pos("Director", "Northwind", (2023, 5)),
    ), today, stored_company="Northwind")
    assert p.role_start.isoformat() == "2026-08-01"
    assert p.company_join.isoformat() == "2023-05-01"
    assert p.company_tenure_months == 42


def test_no_present_role_marks_unemployed(today):
    p = map_profile(profile(raw_pos("Producer", "Acme Studio", (2020, 1), (2026, 6))), today)
    assert p.unemployed and p.job_title is None
