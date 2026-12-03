---
id: "017"
title: "Adventure document is sent as a generic file, not as HTML"
title_ru: "Документ приключения уходит как файл неизвестного типа, а не как HTML"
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

# Adventure document is sent as a generic file, not as HTML

## Summary

The bot sends `adventure.html` without a declared content type, so Telegram labels it `application/octet-stream`. This may make the document harder to open on a phone. The PRD sets no rule on the file type; leo-architect judged it outside card 2026-12-03_013's spec, a separate bug report.

## Steps to Reproduce

1. Finish the survey with the dev bot on MW32 and receive `adventure.html`.
2. Inspect the received document's MIME type → `application/octet-stream`.

## Expected vs Actual

Expected: the document is marked as HTML (`text/html`).
Actual: it arrives as a generic binary file.

Acceptance: the delivered adventure document carries the HTML content type.

## Evidence

`repo/src/dnd_creator/bot/telegram.py:155-157` (main d7b3b9d):

```
case Document():
    file = BufferedInputFile(item.html.encode(), filename=item.filename)
    await self._bot.send_document(chat_id, file)
```

Observed in live E2E of card 013, 2026-12-03 ~08:17 UTC; journal `tmp/2026-12-03_013/e2e/journal.md`.

## Root Cause Hypothesis

Guess: the document is attached without a content type, so Telegram falls back to the generic type.

## Environment

| Field | Value |
|---|---|
| When (UTC) | 2026-12-03 08:17 |
| Machine | MW32 (dev) |
| Product commit | d7b3b9d |

## Severity Rationale

Low: the file is delivered and opens as HTML once saved; only the label is wrong.

## Priority Rationale

P3: cosmetic until a phone shows it cannot open the file.

## Related

2026-12-03_013-build-and-launch-the-dev-bot-on-mw32-real-ports-li (where found).

## Activity Log
<!-- APPEND-ONLY. Newest entry at the BOTTOM. Never edit or delete past entries. -->
- 2026-12-03T08:20 UTC — created in `backlog` (filed via /setup-report)
