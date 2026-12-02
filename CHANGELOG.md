# Changelog

Anonymised notes on what changed in the production system and why.

## 2026-10-27
- Move labels are decided by the role's start date at read time. A signal stored as
  "recent" was still shown as "Job change" months later, dated by when it was detected.
  Old moves now read "Moved since you spoke".

## 2026-10-15
- An un-ended promotion (old and new title both "present" at one company) now picks the
  newest title, and company tenure counts from the earliest open role there. Before, a
  long-time employee looked like a brand-new joiner.

## 2026-10-14
- Company classification split into two verdicts, industry and business model, judged from
  the description. Industry strings were present on only about 19% of companies, so a
  filter built on them was mostly empty.

## 2026-10-12
- Added the operator pin. When the rules pick the wrong present role, the operator picks
  the right one once and it wins on every refresh until that role ends.

## 2026-07-17
- Role picking stops preferring the newest present role. A contact with a real job and a
  one-person side venture was shown as working at the side venture, because profiles list
  the newest role first. Added the "step up" rule for freelancers who take a full-time job.

## 2026-07-10
- Added the snapshot arm: compare the role held at the last interaction with the current
  role. It catches moves even when the profile has no start date.

## 2026-06-02
- Job changes are decided by the role start date, not the email domain. A COO in the role
  since 2022 was described as newly promoted because the email on file was at another
  domain. The domain now only flags a stale address for refresh.
