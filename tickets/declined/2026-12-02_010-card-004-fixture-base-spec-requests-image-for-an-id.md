---
id: "010"
title: "Card 004 fixture base_spec requests image for an id the planner never produces"
title_ru: "Тестовая заготовка карточки 004 просит картинку для id, который планировщик не создаёт"
type: bug
status: declined
priority: P3
complexity: simple
danger: none
component: core
severity: low
tags: [tech-debt]
origin: unknown
filed_for: separate-problem
created: 2026-12-02
updated: 2026-12-02
---
🐛 баг · сложность: простая · опасность: нет · P3

# Card 004 fixture base_spec requests image for an id the planner never produces

## Summary

The test fixture `base_spec()` from card 004 requests an image for the id `char-archmage`. The generation planner from card 005 assigns ids by the rule `<type>-<n>` and never produces that id. As a result `generate(base_spec())` returns a plan error, and the tests work around it.

## Steps to Reproduce

1. On main at aa5a6a5, build the fixture `base_spec()`.
2. Call `generate(base_spec())`.
3. Observe the plan error for the image request naming `char-archmage`.

## Expected vs Actual

**Acceptance:** `generate(base_spec())` plans without error; the fixture's image requests name only ids the planner's `<type>-<n>` rule produces.

- Expected: the fixture is consistent with the planner id rule.
- Actual: the fixture names `char-archmage`; the plan fails; tests work around the failure.

## Evidence

- `tmp/2026-12-02_005/review/verdict.md` line 16 (card 005 code review, ~16:50 UTC): "Bug-report candidate outside this card: card 004's base_spec image request names 'char-archmage', which the <type>-<n> id rule never produces."
- Probe output: `tmp/2026-12-02_005/review/probe-fixture-regenerate.txt`.

## Root Cause Hypothesis

Guess (unverified): the fixture was written before the planner's id rule existed.

## Environment

| Field | Value |
|---|---|
| When (UTC) | 2026-12-02 ~16:50 |
| Machine | this dev box (mw32), Linux 6.8.0-139-generic |
| Commit | main aa5a6a5 |

## Severity Rationale

Low: test-only inconsistency; tests pass via a workaround.

## Priority Rationale

P3: no user-facing effect.

## Related

2026-12-02_004-adventure-model-truth-cascade (done), 2026-12-02_005-generation-pipeline.

## Activity Log
<!-- APPEND-ONLY. Newest entry at the BOTTOM. Never edit or delete past entries. -->
- 2026-12-02T16:55 UTC — created in `backlog` (filed via /setup-report)
- 2026-12-02T16:56 UTC — `backlog` → `declined`: not a defect; base_spec describes hand-made base_adventure; handled in 005 rework-sprint-review item 13 (leo-architect).
