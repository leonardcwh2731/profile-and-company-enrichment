from __future__ import annotations

from conftest import raw_pos

from profile_enrichment.roles import parse_position, pick_current_role

FREE_HOST = "gmail.com"


def present(*raws):
    return [parse_position(r) for r in raws]


def test_single_present_role_is_taken():
    pick = pick_current_role(present(raw_pos("Producer", "Acme Studio", (2020, 1))))
    assert pick.role.company_name == "Acme Studio"
    assert pick.others == []


def test_no_present_role_means_unemployed():
    assert pick_current_role([]).role is None


def test_freelance_side_project_listed_first_is_skipped():
    roles = present(
        raw_pos("Ceramicist", "Kiln Shop", (2025, 6), etype="Self-employed", slug=False),
        raw_pos("Head of Production", "Acme Studio", (2021, 3)),
    )
    assert pick_current_role(roles).role.company_name == "Acme Studio"


def test_board_and_advisor_titles_are_side_roles():
    roles = present(
        raw_pos("Board Member", "Arts Collective", (2024, 1), etype=None),
        raw_pos("Advisor", "Seed Startup", (2023, 1), etype=None),
        raw_pos("VP Marketing", "Northwind Skincare", (2019, 2)),
    )
    assert pick_current_role(roles).role.title == "VP Marketing"


def test_full_company_info_beats_bare_company_name():
    roles = present(
        raw_pos("Director", "Personal Brand", (2010, 1), slug=False),
        raw_pos("Director", "Bluefin Software", (2018, 1)),
    )
    assert pick_current_role(roles).role.company_name == "Bluefin Software"


def test_work_email_domain_match_wins_over_tenure():
    roles = present(
        raw_pos("Partner", "Quill Consulting", (2010, 1)),
        raw_pos("Director of Brand", "Fernhill Coffee Co", (2024, 1)),
    )
    pick = pick_current_role(roles, work_email="ann@fernhill-coffee.example.com")
    assert pick.role.company_name == "Fernhill Coffee Co"
    assert "email" in pick.reason


def test_free_mail_domain_never_matches_a_company():
    roles = present(
        raw_pos("Owner", "Gmail Art Prints", (2025, 1)),
        raw_pos("Producer", "Acme Studio", (2015, 1)),
    )
    pick = pick_current_role(roles, work_email="ann@" + FREE_HOST, stored_company="Acme Studio")
    assert pick.role.company_name == "Acme Studio"


def test_operator_pin_beats_email_and_tenure():
    roles = present(
        raw_pos("Consultant", "Quill Consulting", (2015, 9)),
        raw_pos("Creative Director", "Copperleaf Agency", (2020, 4)),
    )
    pick = pick_current_role(
        roles, work_email="ann@quill-consulting.example.com",
        stored_company="Copperleaf Agency", operator_pinned=True,
    )
    assert pick.role.company_name == "Copperleaf Agency"
    assert pick.reason == "operator pin"


def test_pin_matches_title_when_two_open_roles_at_one_company():
    roles = present(
        raw_pos("Senior Director", "Northwind", (2026, 8)),
        raw_pos("Director", "Northwind", (2023, 5)),
    )
    pick = pick_current_role(roles, stored_company="Northwind", stored_title="Director",
                             operator_pinned=True)
    assert pick.role.title == "Director"


def test_stored_company_keeps_slot_against_new_side_venture():
    roles = present(
        raw_pos("Founder", "Weekend Venture", (2026, 5), etype="Part-time"),
        raw_pos("Head of Ops", "Bluefin Software", (2019, 1)),
    )
    pick = pick_current_role(roles, stored_company="Bluefin Software")
    assert pick.role.company_name == "Bluefin Software"


def test_step_up_from_weak_incumbent_to_real_full_time_job():
    roles = present(
        raw_pos("Freelance Editor", "Self", (2018, 1), etype="Freelance", slug=False),
        raw_pos("Post Supervisor", "Acme Studio", (2026, 2)),
    )
    pick = pick_current_role(roles, stored_company="Self")
    assert pick.role.company_name == "Acme Studio"
    assert "stepped up" in pick.reason


def test_unended_promotion_at_stored_company_takes_newest_title():
    roles = present(
        raw_pos("Director, Marketing", "Northwind", (2023, 5)),
        raw_pos("Senior Director, Marketing", "Northwind", (2026, 8)),
    )
    assert pick_current_role(roles, stored_company="Northwind").role.title.startswith("Senior")
