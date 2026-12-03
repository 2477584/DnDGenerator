---
id: "014"
title: "Price estimate ignores refinement depth and wishes"
title_ru: "Оценка цены не учитывает глубину уточнения и пожелания"
type: bug
status: backlog
priority: P3
complexity: simple
danger: none
component: core
filed_for: separate-problem
created: 2026-12-03
updated: 2026-12-03
severity: low
tags: [tech-debt]
origin: unknown
---
🐛 баг · сложность: простая · опасность: нет · P3

# Price estimate ignores refinement depth and wishes

## Summary

The stub price estimator gives the same quote regardless of how deep the master refines and how many wishes he adds, while the PRD (input.md, point 4) says more direction costs more. Found by the card reviewer of 2026-12-02_007-refinement-dialogue; leo-architect triaged it as a separate bug for the real pricing card.

## Steps to Reproduce

1. Run the bot flow through the survey and refinement with no deep refinement and no wishes; note the quote.
2. Repeat with deep refinement on several places and several kept wishes; note the quote.

## Expected vs Actual

Acceptance: the quote grows with refinement depth and the number of wishes, as input.md (4) states.

**Expected:** more direction gives a higher quote.

**Actual:** StubEstimator ignores depth and wishes; the quote is unchanged.

## Evidence

- `tmp/007/review/review-844efd2.md` line 3 (card 007 reviewer on 844efd2, 2026-12-03 ~07:03 UTC): "price ignores depth (StubEstimator, input.md (4))."
- Triage relayed by leo-architect, 2026-12-03 ~07:04 UTC: bug, P3, for the real pricing card.

## Root Cause Hypothesis

The estimator is still a stub (by design until a pricing card); no runtime logs apply — found by code review.

## Environment

| Field | Value |
|-------|-------|
| When (UTC) | 2026-12-03T07:03 |
| Machine | mw32 |
| Claude model | claude-sonnet-5-5 |
| OS | Linux 6.8.0-139-generic |
| Setup repo version | 39cf40472 |

## Severity Rationale

Low: the stub price is not shown to real users yet; no deployment exists.

## Priority Rationale

P3: belongs to the real pricing work, not urgent.

## Related

2026-12-02_007-refinement-dialogue

## Activity Log
<!-- APPEND-ONLY. Newest entry at the BOTTOM. Never edit or delete past entries. -->
- 2026-12-03T07:04 UTC — created in `backlog` (filed via /setup-report)
