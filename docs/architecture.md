# Architecture

```mermaid
%%{init: {"htmlLabels": false, "flowchart": {"htmlLabels": false}}}%%
flowchart LR
    A["Contact<br/>record"] --> B["Get LinkedIn<br/>profile<br/>(RapidAPI)"]
    B --> D["Pick the<br/>real current<br/>job"]
    D --> E["Read title,<br/>seniority +<br/>history"]
    E --> F["Find the<br/>company"]
    F --> G["Note size,<br/>website + HQ"]
    G --> H{"Already<br/>classified?"}
    H -->|"yes"| J["Company<br/>type"]
    H -->|"no"| I["Classify the<br/>company<br/>(Claude)"]
    I --> K[("Save the<br/>verdict")]
    I --> J
    E --> L["Spot job<br/>changes, no<br/>lookups"]
    J --> M["Enriched<br/>contact"]
    L --> M
```

## Data flow

1. **Get LinkedIn profile (RapidAPI).** Profile records are fetched in a thread pool. Every call goes through
   `RateLimitedProvider`, which takes a token from one `TokenBucket` shared by all threads
   (the account's 300 requests per minute). `adapters/rapidapi_linkedin.py` calls the
   RapidAPI Professional Network Data API (profile by URL, company by username, company
   by domain; every request is billed, found or not) with `RAPIDAPI_KEY` from env. The
   default `adapters/mock.FixtureProvider` serves the synthetic records in `data/sample/`.
2. **Pick the real current job** (`roles.pick_current_role`). Only roles with no end date are
   "present". Precedence: operator pin, then a work-email domain that names the company,
   then the company we already store (unless it is a weak role and a real full-time job
   exists), then the longest-held role that is not a side role. The demo also prefers a
   role with a real company page at that last step, and treats volunteer, board, advisor
   and investor titles as side roles; production decides side roles by employment type
   only (freelance, self-employed, part-time).
3. **Read title, seniority + history** (`profile_mapping.map_profile`). Title, seniority rung, role start,
   company join date (earliest open role at that company), tenure in months, past positions
   with dates, other present roles, headshot URL, location.
4. **Find the company, note size, website + HQ** (`company.map_company`). Looked up by the role's company page.
   If there is none, by the work email's domain, but only when the company found has the
   same name as the role's company. A stale email domain would otherwise attach the
   person's old employer to their new job. (Production does not use the email domain here:
   when the company page gives no website, it searches Google for the company's domain.)
5. **Already classified? / Classify the company** (`company.CompanyClassifier`, Claude Haiku via
   `adapters/anthropic_claude.py`; mock by default). One verdict per company,
   batched, cached in SQLite and keyed by domain and prompt version. Two separate axes
   (industry and business model) plus B2B/B2C. Companies with no description and no domain
   are not sent to the model. In production the industry and business-model verdict is
   saved on each contact at that company in Supabase Postgres (later runs skip classified
   companies), and B2B/B2C is a separate call made during enrichment.
6. **Spot job changes, no lookups** (`change_detection.detect_change`). Runs at the end of onboarding. No API calls. It compares stored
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
