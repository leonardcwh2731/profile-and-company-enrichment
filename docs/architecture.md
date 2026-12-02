# Architecture

```mermaid
flowchart LR
    A["Contact record<br/>name, email, profile<br/>URL,<br/>last interaction,<br/>last-touch role"] --> B["RapidAPI<br/>Professional Network<br/>Data<br/>token bucket shared<br/>by all threads, 300<br/>req/min"]
    B --> C[Profile record]
    C --> D["Pick current role<br/>pin > email domain ><br/>incumbent > real job"]
    D --> E["Map profile<br/>title, seniority,<br/>tenure,<br/>past positions,<br/>headshot"]
    E --> F["Company record<br/>by company page, or<br/>by<br/>email domain if<br/>names agree"]
    F --> G["Map company<br/>domain, staff count,<br/>HQ"]
    G --> H{Verdict in cache?}
    H -- yes --> J[Company verdict]
    H -- no --> I["Claude Haiku batch<br/>classification<br/>industry + business<br/>model + B2B/B2C"]
    I --> K[("Verdict cache<br/>Supabase Postgres in<br/>prod, SQLite here")]
    I --> J
    E --> L["Change detection<br/>stored data only, no<br/>API calls"]
    J --> M[Enriched contact]
    L --> M
```

## Data flow

1. **Fetch.** Profile records are fetched in a thread pool. Every call goes through
   `RateLimitedProvider`, which takes a token from one `TokenBucket` shared by all threads
   (the account's 300 requests per minute). `adapters/rapidapi_linkedin.py` calls the
   RapidAPI Professional Network Data API (profile by URL, company by username, company
   by domain; every request is billed, found or not) with `RAPIDAPI_KEY` from env. The
   default `adapters/mock.FixtureProvider` serves the synthetic records in `data/sample/`.
2. **Pick the current role** (`roles.pick_current_role`). Only roles with no end date are
   "present". Precedence: operator pin, then a work-email domain that names the company,
   then the company we already store (unless it is a weak role and a real full-time job
   exists), then the longest-held role that is not a side role and has a real company page.
3. **Map the profile** (`profile_mapping.map_profile`). Title, seniority rung, role start,
   company join date (earliest open role at that company), tenure in months, past positions
   with dates, other present roles, headshot URL, location.
4. **Enrich the company** (`company.map_company`). Looked up by the role's company page.
   If there is none, by the work email's domain, but only when the company found has the
   same name as the role's company. A stale email domain would otherwise attach the
   person's old employer to their new job.
5. **Classify the company** (`company.CompanyClassifier`, Claude Haiku via
   `adapters/anthropic_claude.py`; mock by default). One verdict per company,
   batched, cached (Supabase Postgres in production, SQLite here) and keyed by domain and prompt version. Two separate axes
   (industry and business model) plus B2B/B2C. Companies with no description and no domain
   are not sent to the model.
6. **Detect change** (`change_detection.detect_change`). No API calls. It compares stored
   columns: the current role's start date, the role held at the last interaction, the last
   interaction date, and the email stack. Output: one of six signal types, or none, plus a
   stale-email flag for the email refresh step.

## The six change signals

| Type | When | Label shown | "Congrats" allowed |
|---|---|---|---|
| `recent_job_change` | role started ≤183 days ago, new company | Job change | yes, if dated |
| `recent_promotion` | role started ≤183 days ago, same company | Promotion | yes, if dated |
| `recent_new_role` | role started ≤183 days ago, kept another job | New role | yes, if dated |
| `moved_since_last_contact` | older move, after the last interaction | Moved since you spoke | never |
| `promoted_since_last_contact` | title changed at the same company since last touch | Promoted since you spoke | never |
| `added_new_role_since_last_contact` | added a role since last touch | New role since you spoke | never |

The label is recomputed from the role date every time it is read, so a "recent" signal
stored in January reads "Moved since you spoke" by November.
