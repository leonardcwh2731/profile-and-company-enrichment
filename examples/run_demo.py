"""End-to-end demo on synthetic fixtures. No API keys, no network.

    python examples/run_demo.py
"""
from __future__ import annotations

from datetime import date
from pathlib import Path

from profile_enrichment import CompanyClassifier, Enricher, TokenBucket, move_label
from profile_enrichment.adapters.mock import FixtureProvider, MockLLM
from profile_enrichment.company import VerdictCache
from profile_enrichment.pipeline import EnrichedContact
from profile_enrichment.providers import RateLimitedProvider

SAMPLE = Path(__file__).resolve().parents[1] / "data" / "sample"
TODAY = date(2026, 11, 30)  # fixed so the output is stable


def _tenure(months):
    if months is None:
        return "tenure unknown"
    years, rest = divmod(months, 12)
    return f"{years}y {rest}m at company" if years else f"{rest}m at company"


def _print(e: EnrichedContact, rec: dict) -> None:
    print(f"\n{e.contact_id}  {rec['name']}  ({rec['story']})")
    p = e.profile
    if p is None:
        print(f"    {e.note}")
        return
    if p.unemployed:
        last = p.past_positions[0] if p.past_positions else {}
        print(f"    Role     no present role (last: {last.get('title')} @ "
              f"{last.get('company_name')}, ended {last.get('end_date', '')[:7]})")
        print("    Change   none: nothing to congratulate, nothing to call a move")
        return
    since = f"since {p.role_start:%Y-%m}" if p.role_start else "start date unknown"
    print(f"    Role     {p.job_title} @ {p.company_name}  [{p.seniority}]  {since}, "
          f"{_tenure(p.company_tenure_months)}")
    others = ", ".join(f"{o['title']} @ {o['company_name']}" for o in p.other_current_roles)
    print(f"    Picked   {p.pick_reason}" + (f"  (also present: {others})" if others else ""))
    if e.company:
        c, v = e.company, e.verdict
        size = f"{c.staff_count} staff ({c.staff_band})" if c.staff_count else "size unknown"
        cls = (f"{v.industry_label} | {v.model_label} | {v.audience or 'audience unknown'}"
               f"  [{v.source}]") if v else "not classified"
        print(f"    Company  {c.domain or 'no domain'} · {size} · {cls}")
    ch = e.change
    if ch is None or ch.signal is None:
        print("    Change   none" + (f"  (stale email domain on file: {ch.stale_email_domain}"
                                      " -> refresh the address, do NOT call it a move)"
                                      if ch and ch.stale_email_domain else ""))
        return
    s = ch.signal
    ok = "yes" if s.may_congratulate(TODAY) else "no"
    print(f"    Change   {move_label(s, TODAY)}: {s.summary}  "
          f"[{s.type}, basis: {s.basis}]  congratulate? {ok}")


def main() -> None:
    import json

    records = json.loads((SAMPLE / "contacts.json").read_text())
    fixtures = FixtureProvider.from_dir(SAMPLE)
    # production value: the account's limit is 300 requests/minute
    bucket = TokenBucket(rate=300, period=60.0)
    provider = RateLimitedProvider(fixtures, bucket)
    llm = MockLLM()
    classifier = CompanyClassifier(llm, VerdictCache(":memory:"))
    enricher = Enricher(provider, classifier, TODAY, workers=8)

    print(f"Enriching {len(records)} synthetic contacts (today = {TODAY})")
    results = enricher.run(records)
    by_id = {r["id"]: r for r in records}
    for e in results:
        _print(e, by_id[e.contact_id])

    first_calls = llm.calls
    Enricher(provider, classifier, TODAY).run(records)  # second pass: verdicts come from cache

    congrats = [e for e in results if e.change and e.change.signal
                and e.change.signal.may_congratulate(TODAY)]
    moved = [e for e in results if e.change and e.change.signal
             and not e.change.signal.may_congratulate(TODAY)]
    stale = [e for e in results if e.change and e.change.stale_email_domain]
    print("\nSummary (demo output)")
    print(f"  contacts enriched              {len(results)}")
    print(f"  'congrats on the new role' OK  {len(congrats)}")
    print(f"  moved, but not news            {len(moved)}")
    print(f"  stale email domains flagged    {len(stale)}")
    print(f"  provider calls (rate-limited)  {fixtures.calls}  "
          f"(tokens taken: {bucket.acquired}, waited {bucket.waited_seconds:.1f}s)")
    print(f"  LLM calls, first pass          {first_calls}")
    print(f"  LLM calls, second pass         {llm.calls - first_calls}  "
          f"(cache hits: {classifier.cache_hits})")


if __name__ == "__main__":
    main()
