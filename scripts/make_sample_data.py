"""Regenerate the synthetic fixtures in data/sample/.

Every person, company, email and URL here is fake. Names come from Faker with a fixed
seed; companies are invented; emails use example.com subdomains; profile slugs are
'demo-person-NN'. The scenarios are hand-picked to exercise the tricky rules.
"""
from __future__ import annotations

import json
from pathlib import Path

from faker import Faker

OUT = Path(__file__).resolve().parents[1] / "data" / "sample"
fake = Faker("en_US")
Faker.seed(2731)

COMPANIES = {
    "acme-studio": ("Acme Studio", "A video production company and film studio making brand "
                    "films and commercials for agencies.", 45, None),
    "northwind-skincare": ("Northwind Skincare", "Clean skincare brand that sells its products "
                           "online and through select retailers.", 320, "Personal Care"),
    "bluefin-software": ("Bluefin Software", "Subscription software platform for teams that "
                         "plan field operations.", 180, None),
    "copperleaf-agency": ("Copperleaf Agency", "Independent creative agency building campaigns "
                          "and brand identities.", 60, None),
    "harbor-market": ("Harbor Market", "Online marketplace that connects local makers with "
                      "shoppers.", 90, None),
    "tidewater-mfg": ("Tidewater Manufacturing", "We manufacture custom packaging and sell "
                      "wholesale to retailers.", 1400, "Packaging"),
    "quill-consulting": ("Quill Consulting", "Strategy consulting and research firm for "
                         "consumer brands.", 25, "Management Consulting"),
    "fernhill-coffee": ("Fernhill Coffee Co", "Specialty coffee roaster that sells beans "
                        "online to subscribers.", 30, None),
    "ridgeway-partners": ("Ridgeway Partners", None, 8, None),
}


def company_record(slug: str) -> dict:
    name, desc, staff, industry = COMPANIES[slug]
    return {
        "name": name,
        "universalName": slug,
        "website": None if desc is None else f"https://www.{slug}.example.com/about",
        "description": desc,
        "staffCount": staff,
        "industry": industry,
        "headquarter": {"city": fake.city(), "country": "US"},
    }


def pos(title, slug=None, start=None, end=None, etype="Full-time", name=None):
    """A position in the provider's shape. start/end are (year, month) or None."""
    rec = {
        "title": title,
        "companyName": name or (COMPANIES[slug][0] if slug else None),
        "employmentType": etype,
        "start": {"year": start[0], "month": start[1]} if start else {"year": 0, "month": 0},
        "end": {"year": end[0], "month": end[1]} if end else {"year": 0, "month": 0},
    }
    if slug:
        rec["companyURL"] = f"https://www.linkedin.com/company/{slug}"
        rec["companyUsername"] = slug
    return rec


def email(first: str, last: str, slug: str) -> str:
    return f"{first.lower()}.{last.lower()}@{slug}.example.com"


def personal(first: str, last: str) -> None:
    """Only a personal mailbox on file: no work domain to learn the employer from."""
    return None


# Each scenario: (story, positions, contact fields). Email lambdas get (first, last).
SCENARIOS = [
    ("Freelance side project listed first",
     [pos("Ceramicist", None, (2025, 6), etype="Self-employed", name="Kiln & Clay"),
      pos("Head of Production", "acme-studio", (2021, 3)),
      pos("Producer", "copperleaf-agency", (2016, 2), (2021, 2))],
     {"work_email": personal, "last_interaction_date": "2020-05-14"}),
    ("Board seat next to the real job",
     [pos("Board Member", None, (2024, 1), etype=None, name="Lumen Arts Collective"),
      pos("VP Marketing", "northwind-skincare", (2019, 2))],
     {"work_email": personal, "last_interaction_date": "2023-09-02"}),
    ("Two real jobs; the work email decides",
     [pos("Partner", "quill-consulting", (2018, 5)),
      pos("Director of Brand", "fernhill-coffee", (2024, 1))],
     {"work_email": lambda f, n: email(f, n, "fernhill-coffee"),
      "last_interaction_date": "2022-11-20"}),
    ("Operator pinned the role by hand",
     [pos("Consultant", "quill-consulting", (2015, 9)),
      pos("Creative Director", "copperleaf-agency", (2020, 4))],
     {"work_email": personal, "stored_company": "Copperleaf Agency",
      "stored_title": "Creative Director", "operator_pinned": True,
      "last_interaction_date": "2024-03-11"}),
    ("COO since 2022, old email domain on file",
     [pos("Chief Operating Officer", "bluefin-software", (2022, 4)),
      pos("VP Operations", "tidewater-mfg", (2017, 1), (2022, 3))],
     {"work_email": lambda f, n: email(f, n, "tidewater-mfg"),
      "last_interaction_date": "2024-06-18"}),
    ("Joined a new company two months ago",
     [pos("Head of Growth", "harbor-market", (2026, 9)),
      pos("Growth Lead", "northwind-skincare", (2021, 6), (2026, 8))],
     {"work_email": lambda f, n: email(f, n, "northwind-skincare"),
      "last_interaction_date": "2025-04-30"}),
    ("Promoted; old title never ended on the profile",
     [pos("Senior Director, Marketing", "northwind-skincare", (2026, 8)),
      pos("Director, Marketing", "northwind-skincare", (2023, 5))],
     {"work_email": personal, "stored_company": "Northwind Skincare",
      "last_interaction_date": "2025-12-01"}),
    ("Added a second role at another company",
     [pos("Partner", "quill-consulting", (2026, 7)),
      pos("Managing Director", "acme-studio", (2019, 10))],
     {"work_email": lambda f, n: email(f, n, "quill-consulting"),
      "last_interaction_date": "2025-02-10"}),
    ("Undated role; title changed since last contact",
     [pos("Executive Producer", "acme-studio", None)],
     {"work_email": lambda f, n: email(f, n, "acme-studio"),
      "last_touch_company": "Acme Studio", "last_touch_title": "Senior Producer",
      "last_interaction_date": "2023-01-15"}),
    ("Undated role; work email moved to a new domain",
     [pos("Account Director", "copperleaf-agency", None)],
     {"work_email": lambda f, n: email(f, n, "copperleaf-agency"),
      "previous_work_email": lambda f, n: email(f, n, "harbor-market"),
      "last_interaction_date": "2024-08-08"}),
    ("Principal at a firm with no public description",
     [pos("Principal", "ridgeway-partners", (2012, 1))],
     {"work_email": lambda f, n: email(f, n, "ridgeway-partners"),
      "last_interaction_date": "2025-06-01"}),
    ("Between jobs",
     [pos("Marketing Manager", "fernhill-coffee", (2020, 2), (2026, 6))],
     {"work_email": personal, "last_interaction_date": "2024-02-02"}),
]


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    contacts, profiles = [], {}
    for n, (story, positions, fields) in enumerate(SCENARIOS, start=1):
        first, last = fake.first_name(), fake.last_name()
        url = f"https://www.linkedin.com/in/demo-person-{n:02d}"
        rec = {"id": f"c{n:02d}", "story": story, "name": f"{first} {last}", "profile_url": url}
        for key, value in fields.items():
            value = value(first, last) if callable(value) else value
            if value is not None:
                rec[key] = value
        contacts.append(rec)
        profiles[url] = {
            "firstName": first,
            "lastName": last,
            "profilePicture": f"https://images.example.com/headshots/demo-{n:02d}.jpg",
            "geo": {"city": f"{fake.city()}, {fake.state()}", "country": "United States"},
            "position": positions,
        }
    companies = {slug: company_record(slug) for slug in COMPANIES}
    for name, data in (("contacts", contacts), ("profiles", profiles),
                       ("companies", companies)):
        (OUT / f"{name}.json").write_text(json.dumps(data, indent=2) + "\n")
    print(f"Wrote {len(contacts)} contacts, {len(profiles)} profiles, "
          f"{len(companies)} companies to {OUT}")


if __name__ == "__main__":
    main()
