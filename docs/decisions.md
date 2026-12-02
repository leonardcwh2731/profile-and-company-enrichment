# Design decisions

## 1. The role start date decides a job change, not the email domain
**Choice.** "Job change" is claimed only when the current role started within 183 days
(the production value). An email domain that differs from the current company only flags the
address as stale, so the email step can refresh it.
**Why.** A different domain usually means the address on file is old. Treating it as news
produced "congrats on the new role" for someone who had held the role for years.
**Trade-off.** A real move whose profile has no start date can be missed. We accept one
exception: an undated role counts as a move when the work email itself moved to a new work
domain, and even then the signal is never allowed to congratulate.

## 2. Two questions, two signal families
**Choice.** "Moved recently" (`recent_*`) and "somewhere new since you last spoke"
(`*_since_last_contact`) are separate types with separate labels. Only a dated recent move
may be framed as news.
**Why.** An old move is still a good reason to reconnect, but it is not news. Merging the
two is exactly how an old role gets congratulated.
**Trade-off.** Downstream copy has to handle six types instead of one. The label helper
hides most of that.

## 3. Change detection reads stored data only
**Choice.** No API calls in `detect_change`. It compares columns that enrichment already
wrote, including a snapshot of the role at the last interaction.
**Why.** It can re-run over the whole roster at zero cost, and its verdict is
reproducible.
**Trade-off.** It is only as fresh as the last profile fetch. The snapshot arm stays quiet
until the last-touch role has been recorded, by design (no anchor, no claim).

## 4. Role picking is ordered rules, with an operator pin on top
**Choice.** Pin, then email-domain match, then incumbent with a "step up" exception, then
real-job ranking. In production side roles are freelance, part-time or self-employed by
employment type; this repo also treats titles like board member, advisor and investor as
side roles.
**Why.** Profiles list the newest role first, which is often a side project. Ordered rules
are easy to explain to an operator and easy to test case by case. When the rules are wrong
for one person, a human pin fixes it permanently.
**Trade-off.** Rules miss odd cases (a "Founder" side venture that is full-time on the
profile). The pin is the escape hatch rather than more rules.

## 5. Classification: two axes, description first, cached per company
**Choice.** Industry (the market) and business model (how they sell) are separate
verdicts, plus B2B/B2C. The model reads the description; the provider's industry string is
only a hint. Verdicts are saved per company (this repo also keys its cache by prompt
version).
**Why.** "Agency" is not a market and "Dental" is not a model, so one mixed list makes
filters useless. Industry strings were present on about 19% of companies in production,
descriptions on about 86%. One verdict per company, not per contact, keeps cost flat as the
roster grows.
**Trade-off.** An LLM can be wrong. Unknown slugs fall back to "other". In this repo thin
evidence is not sent at all and a prompt change bumps the cache version so old verdicts
are redone; production skips thin evidence only for the B2B/B2C call.

## 6. One token bucket shared by every thread
**Choice.** A thread-safe token bucket wraps the provider. Workers block until a token is
free.
**Why.** The plan limit is per account, not per worker. Per-thread limits multiply with
the worker count and hit 429s.
**Trade-off.** One process only. Several processes would need a shared store (for example
Redis) for the bucket.
