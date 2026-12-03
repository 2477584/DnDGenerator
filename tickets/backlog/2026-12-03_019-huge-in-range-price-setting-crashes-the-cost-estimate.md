---
id: "019"
title: "Huge in-range price setting passes config and crashes the cost estimate"
title_ru: "Огромная цена в настройках проходит проверку и роняет расчёт стоимости"
type: bug
status: backlog
priority: P3
complexity: simple
danger: none
component: core
severity: low
origin: unknown
filed_for: separate-problem
tags: [tech-debt]
created: 2026-12-03
updated: 2026-12-03
---
🐛 баг · сложность: простая · опасность: нет · P3

# Huge in-range price setting passes config and crashes the cost estimate

## Summary

A price setting that is a valid decimal but enormous (for example `DND_PRICE_PART_CALL=9e999999`) passes the config check; the cost estimate then raises `decimal.Overflow` (`src/dnd_creator/generation/estimate.py`, the cost and rounding lines near 153). Only the operator who sets the bot's environment can trigger it.

## Steps to Reproduce

1. Set `DND_PRICE_PART_CALL=9e999999` in the bot's environment.
2. Start the bot; config loads without error.
3. Reach the point where the bot computes the cost estimate.

## Expected vs Actual

Expected: the config check rejects an out-of-range price (and repeats, attempts) with an error naming the setting.
Actual: config accepts it and the estimate raises `decimal.Overflow`.

Acceptance: config parse enforces upper bounds on prices, repeats and attempts; an out-of-range value returns an error naming the setting; a test covers it.

## Hypothesis

Card 013's config rework covered parse errors only, not magnitude.

## Environment

| Field | Value |
|---|---|
| When (UTC) | 2026-12-03T08:54 |
| Machine | MW32, repo main b1ea4ac |

## Evidence

Found by the one-off code re-review of card 2026-12-03_013 at b1ea4ac; notes `tmp/2026-12-03_013/review/code-review-b1ea4ac.md`. Static code finding; no runtime log, the live bot runs default prices.

## Related

2026-12-03_013-build-and-launch-the-dev-bot-on-mw32-real-ports-li

## Activity Log
<!-- APPEND-ONLY. Newest entry at the BOTTOM. Never edit or delete past entries. -->
- 2026-12-03T08:55 UTC — created in `backlog` (bug report from card 013 code re-review, architect triage)
