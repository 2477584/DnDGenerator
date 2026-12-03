---
id: "018"
title: "Adventure document title is the session ID, not an adventure name"
title_ru: "Заголовок документа приключения — служебный номер сессии, а не название приключения"
type: bug
status: backlog
priority: P3
complexity: simple
danger: none
component: core
severity: low
tags: [tech-debt]
origin: unknown
filed_for: separate-problem
created: 2026-12-03
updated: 2026-12-03
---
🐛 баг · сложность: простая · опасность: нет · P3

# Adventure document title is the session ID, not an adventure name

## Summary

The generated `adventure.html` has the session UUID as its `<title>`. The PRD defines no title; leo-architect judged it outside card 2026-12-03_013's spec, a separate bug report.

## Steps to Reproduce

1. Finish the survey with the dev bot on MW32 and receive `adventure.html`.
2. Open the file and read its `<title>` → the session UUID.

## Expected vs Actual

Expected: a human-readable adventure name as the page title.
Actual: the internal session ID.

Acceptance: the delivered document's title names the adventure, not an internal ID.

## Evidence

`tmp/2026-12-03_013/e2e/s1-adventure.html` (live E2E of card 013, 2026-12-03 ~08:17 UTC, main d7b3b9d): `<title><session-uuid></title>` (UUID masked here).

## Root Cause Hypothesis

Unknown.

## Environment

| Field | Value |
|---|---|
| When (UTC) | 2026-12-03 08:17 |
| Machine | MW32 (dev) |
| Product commit | d7b3b9d |

## Severity Rationale

Low: content is intact; only the browser tab/file title is wrong.

## Priority Rationale

P3: cosmetic; no requirement breached.

## Related

2026-12-03_013-build-and-launch-the-dev-bot-on-mw32-real-ports-li (where found).

## Activity Log
<!-- APPEND-ONLY. Newest entry at the BOTTOM. Never edit or delete past entries. -->
- 2026-12-03T08:21 UTC — created in `backlog` (filed via /setup-report)
