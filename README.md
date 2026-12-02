# Profile and Company Enrichment: a clean current role, a classified company, and job-change signals that never congratulate an old role
> Part of Relationship Digest, a system I built and run in production for B2B creative agencies. See the [hub repo](https://github.com/leonardcwh2731/relationship-digest).

## The problem
A name and an email say nothing about seniority, employer, company size or company type, so you cannot decide who is worth a reconnect. Profile data is messy: several "current" roles, side projects, freelance gigs and board seats. Worst, "job change" often gets claimed from a stale email domain instead of a real role start date, which leads to embarrassing "congrats on the new role" emails to people who have held the role for years.

## What this does
- **Picks** the real current role among several present roles: lets an operator pin win, honours a work-email domain match, keeps the employer already on file unless a freelancer has stepped up to a full-time job, and otherwise skips side projects (freelance, self-employed, part-time) for the longest-held role.
- **Maps** the profile into clean fields: title, seniority rung, role start, company tenure, past positions with dates, headshot.
- **Enriches** the company (domain, staff count, HQ) and **classifies** it once per company on two separate axes: industry (the market) and business model (Agency, DTC brand, Marketplace, SaaS, Services firm...), plus B2B/B2C.
- **Detects** moves from stored data only and names them honestly: a dated move in the last 183 days is a "Job change" / "Promotion" / "New role"; an older move after the last conversation is "Moved since you spoke", never news.
- **Throttles** every RapidAPI call through one token bucket shared by all worker threads, set to the account's 300 requests/minute.

## How it works
```mermaid
%%{init: {"htmlLabels": false, "flowchart": {"htmlLabels": false}}}%%
flowchart LR
    A["Contact"] --> B["Get LinkedIn<br/>profile<br/>(RapidAPI)"]
    B --> C["Pick the<br/>real current<br/>job"]
    C --> D["Read title,<br/>seniority +<br/>history"]
    D --> E["Find the<br/>company"]
    E --> F{"Already<br/>classified?"}
    F -->|"no"| G["Classify the<br/>company<br/>(Claude)"]
    G --> H[("Save the<br/>verdict")]
    F -->|"yes"| I["Enriched<br/>contact"]
    G --> I
    D --> J["Spot job<br/>changes"] --> I
```
1. **Get LinkedIn profile (RapidAPI).** Profiles and company pages come from RapidAPI, several at a time. Every lookup waits its turn under one shared limit of 300 a minute.
2. **Pick the real current job.** Among the roles with no end date, ordered rules choose one and record **why** it was chosen.
3. **Read title, seniority + history.** The chosen role becomes clean fields: title, seniority, start date, time at the company, past jobs with dates.
4. **Find the company.** By the role's LinkedIn company page (RapidAPI). If that page gives no website, Google is searched for the company's domain (Serper). The demo instead falls back to the email address's domain, and only if the names agree (an old email domain must not attach a former employer to a new job).
5. **Already classified? / Classify the company (Claude).** Claude Haiku sorts each company once, from its name, website and description, into an industry and a business model; unknown values become "other". The verdict is saved on every contact at that company, so later runs skip it. B2B or B2C is a separate Claude call made during enrichment, and is skipped when there is no description and no website. The demo combines the three into one call, keeps a small cache keyed by company and prompt version, and also skips companies with no description and no website.
6. **Spot job changes.** Compares the role's start date, the role held at the last conversation, and the email addresses on file. An old email domain alone only marks the address as out of date.

More in [docs/architecture.md](docs/architecture.md).

## Results in production
- Fixed the failure that started this: a COO in the role since 2022 had been described as newly promoted because of an email-domain difference. With the role start date deciding, that case produces no signal at all, and the old domain is flagged for an email refresh instead.
- Industry strings were present on only about 19% of companies, against about 86% for descriptions, so classification reads descriptions. That moved the industry and business-model filters from mostly empty to usable.
- Change detection runs over the whole roster at the end of onboarding with zero API calls, because it only reads stored fields. The nightly profile refresh re-checks recent moves as it fetches each profile.

## Run it in 2 minutes
```bash
pip install -e .
python scripts/make_sample_data.py   # optional: regenerates the synthetic fixtures
python examples/run_demo.py
```
Sample output (synthetic data, trimmed):
```
Enriching 12 synthetic contacts (today = 2026-11-30)

c01  Diane Grant  (Freelance side project listed first)
    Role     Head of Production @ Acme Studio  [Head]  since 2021-03, 5y 8m at company
    Picked   skipped side roles; longest-held real role  (also present: Ceramicist @ Kiln & Clay)
    Company  acme-studio.example.com · 45 staff (11-50) · Media, film & entertainment | Services firm | B2B  [llm]
    Change   Moved since you spoke: Joined Acme Studio (2021-03)  [moved_since_last_contact, basis: role_start_after_last_contact]  congratulate? no

c05  Jeremy Hernandez  (COO since 2022, old email domain on file)
    Role     Chief Operating Officer @ Bluefin Software  [C-suite]  since 2022-04, 4y 7m at company
    Picked   only present role
    Company  bluefin-software.example.com · 180 staff (51-200) · Technology | SaaS | B2B  [llm]
    Change   none  (stale email domain on file: tidewater-mfg.example.com -> refresh the address, do NOT call it a move)

c06  Jennifer Young  (Joined a new company two months ago)
    Role     Head of Growth @ Harbor Market  [Head]  since 2026-09, 2m at company
    Picked   only present role
    Company  harbor-market.example.com · 90 staff (51-200) · Technology | Marketplace / platform | B2C  [llm]
    Change   Job change: Joined Harbor Market (2026-09)  [recent_job_change, basis: role_start_date]  congratulate? yes

c09  Taylor Collins  (Undated role; title changed since last contact)
    Role     Executive Producer @ Acme Studio  [IC]  start date unknown, tenure unknown
    Picked   only present role
    Company  acme-studio.example.com · 45 staff (11-50) · Media, film & entertainment | Services firm | B2B  [llm]
    Change   Promoted since you spoke: Promoted to Executive Producer at Acme Studio  [promoted_since_last_contact, basis: snapshot]  congratulate? no

c11  Barbara Mcintyre  (Principal at a firm with no public description)
    Role     Principal @ Ridgeway Partners  [Partner]  since 2012-01, 14y 10m at company
    Picked   only present role
    Company  no domain · 8 staff (1-10) · Other / unknown | Other / unknown | audience unknown  [thin-evidence]
    Change   none

Summary (demo output)
  contacts enriched              12
  'congrats on the new role' OK  3
  moved, but not news            4
  stale email domains flagged    3
  provider calls (rate-limited)  46  (tokens taken: 46, waited 0.0s)
  LLM calls, first pass          1
  LLM calls, second pass         0  (cache hits: 7)
```
Tests: `pip install -e ".[dev]" && pytest -q`. The demo and tests use mock adapters (no network, no keys). Real adapters: `adapters/rapidapi_linkedin.py` (set `RAPIDAPI_KEY`) and `adapters/anthropic_claude.py` (set `ANTHROPIC_API_KEY`, install `anthropic`).

## Design decisions
- **The role start date decides a job change, not the email domain.** A missed undated move costs less than congratulating someone on a five-year-old role. [More](docs/decisions.md#1-the-role-start-date-decides-a-job-change-not-the-email-domain)
- **Two signal families: "moved recently" vs "moved since you spoke".** More types downstream, but an old move can never be framed as news. [More](docs/decisions.md#2-two-questions-two-signal-families)
- **Two classification axes, description first, cached per company.** An LLM call per company instead of rules, bounded by a cache, a fixed slug list and an "other" fallback. [More](docs/decisions.md#5-classification-two-axes-description-first-cached-per-company)

## What I'd do next
- Store every fetched profile as a dated snapshot, so moves can be detected by diffing snapshots instead of relying on the profile's own start dates.
- Measure classifier agreement against a hand-labelled sample per business model, and route low-confidence companies to a review queue.
- Move the token bucket to a shared store so several worker processes can share one plan limit.

## Stack
Python 3.9+ (standard library only at runtime: sqlite3, threading, urllib). RapidAPI Professional Network Data API for LinkedIn profile and company data. Claude Haiku (Anthropic API) for company type, industry and business model. Supabase Postgres in production; SQLite here. Pytest, Ruff, Faker for fixtures.
