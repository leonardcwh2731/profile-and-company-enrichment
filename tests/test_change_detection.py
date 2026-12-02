from __future__ import annotations

from datetime import date

from profile_enrichment.change_detection import (
    ChangeSignal,
    StoredContact,
    classify_move,
    detect_change,
    move_label,
)


def contact(**kw):
    base = dict(company_name="Bluefin Software", job_title="COO")
    base.update(kw)
    return StoredContact(**base)


def test_long_held_role_with_stale_email_domain_is_not_a_job_change(today):
    # The production lesson: a COO in role since 2022 was called "newly promoted"
    # because the email on file was at a different domain.
    c = contact(role_start=date(2022, 4, 1), company_domain="bluefin.example.com",
                work_email="ann@oldco.example.com", last_interaction_date=date(2024, 6, 1))
    r = detect_change(c, today)
    assert r.signal is None
    assert r.job_changed is False
    assert r.stale_email_domain == "oldco.example.com"


def test_recent_role_start_is_a_job_change(today):
    c = contact(role_start=date(2026, 9, 1), past_positions=[{"company_name": "Northwind"}])
    r = detect_change(c, today)
    assert r.signal.type == "recent_job_change"
    assert r.signal.may_congratulate(today)
    assert move_label(r.signal, today) == "Job change"


def test_recent_same_company_move_is_a_promotion(today):
    c = contact(role_start=date(2026, 8, 1),
                other_current_roles=[{"company_name": "Bluefin Software"}])
    assert detect_change(c, today).signal.type == "recent_promotion"


def test_concurrent_role_elsewhere_is_a_new_role():
    c = contact(other_current_roles=[{"company_name": "Acme Studio"}])
    assert classify_move(c) == "new_role"


def test_side_roles_do_not_make_a_new_role():
    c = contact(other_current_roles=[{"company_name": "Arts Board", "side_project": True}])
    assert classify_move(c) == "job_change"


def test_old_move_after_last_contact_is_moved_since_you_spoke_never_congrats(today):
    c = contact(role_start=date(2023, 2, 1), last_interaction_date=date(2021, 5, 1))
    r = detect_change(c, today)
    assert r.signal.type == "moved_since_last_contact"
    assert not r.signal.may_congratulate(today)
    assert move_label(r.signal, today) == "Moved since you spoke"


def test_old_role_before_last_contact_is_no_signal(today):
    c = contact(role_start=date(2019, 1, 1), last_interaction_date=date(2024, 1, 1))
    assert detect_change(c, today).signal is None


def test_snapshot_title_change_is_promoted_since_you_spoke(today):
    c = contact(job_title="Executive Producer", company_name="Acme Studio",
                last_touch_company="Acme Studio", last_touch_title="Senior Producer")
    r = detect_change(c, today)
    assert r.signal.type == "promoted_since_last_contact"
    assert r.signal.basis == "snapshot"


def test_snapshot_company_change_beats_boomerang_promotion_guess(today):
    # Moved back to a former employer: still a move, not a promotion.
    c = contact(role_start=date(2020, 1, 1), last_touch_company="Acme Studio",
                past_positions=[{"company_name": "Bluefin Software"}])
    assert detect_change(c, today).signal.type == "moved_since_last_contact"


def test_missing_snapshot_anchor_never_invents_a_move(today):
    c = contact(last_touch_company=None)
    assert detect_change(c, today).signal is None


def test_undated_role_needs_a_real_email_rotation(today):
    no_rotation = contact(work_email="ann@bluefin.example.com")
    assert detect_change(no_rotation, today).signal is None
    rotated = contact(work_email="ann@bluefin.example.com",
                      previous_work_email="ann@oldco.example.com")
    r = detect_change(rotated, today)
    assert r.signal.type == "recent_job_change"
    assert not r.signal.may_congratulate(today)  # undated: never congratulate


def test_label_ages_with_the_role_date_not_the_stored_type():
    sig = ChangeSignal("recent_job_change", "job_change", "role_start_date", "2026-01-10", "")
    assert move_label(sig, date(2026, 3, 1)) == "Job change"
    assert move_label(sig, date(2026, 11, 30)) == "Moved since you spoke"
    assert not sig.may_congratulate(date(2026, 11, 30))
