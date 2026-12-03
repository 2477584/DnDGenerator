---
id: "016"
title: "Live E2E cannot read documents the bot sends: telegram-user download_media has no host-visible writable folder"
title_ru: "Живая проверка не может прочитать документ от бота: тестовому Telegram-инструменту некуда его сохранить"
type: bug
status: backlog
priority: P2
complexity: simple
danger: none
component: mcp
severity: medium
tags: [tech-debt]
origin: unknown
filed_for: separate-problem
created: 2026-12-03
updated: 2026-12-03
---
🐛 баг · сложность: простая · опасность: нет · P2

# Live E2E cannot read documents the bot sends: telegram-user download_media has no host-visible writable folder

## Summary

During the live E2E of card 2026-12-03_013, QA could not save the bot's `adventure.html` anywhere it can read. `download_media` of the telegram-user MCP refuses the topic `tmp/` folder and the session scratchpad; its own `/tmp` is private to the shared telegram-user container. QA can check a delivered document only through an extra read-only `docker cp` hop out of the container.

## Steps to Reproduce

1. In a QA session, receive a document from the bot under test.
2. Call `download_media` with a target in the topic `tmp/` or the session scratchpad → refused «Directory not writable».
3. Call it with a target in `/tmp` → reported downloaded, but the file is invisible to the QA shell (container-private `/tmp`).

## Expected vs Actual

Expected: QA saves a received document into a folder it can read and checks it.
Actual: no writable folder is visible to QA; scenarios that check a document's content block without a `docker cp` hop.

Acceptance: a QA session saves a document received through telegram-user into a folder it can read, with no manual copy out of the container.

## Evidence

From `tmp/2026-12-03_013/e2e/journal.md` (lines 26, 57–58, 2026-12-03 08:17–08:3x UTC):

```
| 08:17:xx | download_media 6749 → tmp/2026-12-03_013/e2e/run-0803/ | MCP refusal «Directory not writable: …/e2e/run-0803»; same for scratchpad and topic tmp/; /tmp/e2e013-s1-doc.html «downloaded» but invisible to this shell (MCP private /tmp) | BLOCKED |
| ~08:3x | download_media 6749 → /tmp/e2e-013/adventure.html (MCP) | refused «Directory not writable: /tmp/e2e-013» |
| ~08:3x | extra hop: `docker cp telegram-user:/tmp/e2e013-s1-doc.html → e2e/s1-adventure.html` | 23320 B = Telegram size of 6749 |
```

## Root Cause Hypothesis

Unknown. Per leo-architect: the shared telegram-user container mounts only its sessions folder from the host; changing its mounts affects other projects and needs the owner's approval.

## Environment

| Field | Value |
|---|---|
| When (UTC) | 2026-12-03 08:17 |
| Machine | MW32 (dev) |
| Setup commit | 39cf40472 |
| Model | claude-sonnet-5-5 |
| OS | Linux 6.8.0-139-generic |

## Severity Rationale

Medium: a workaround exists (read-only `docker cp`), but every live check of a delivered document needs it.

## Priority Rationale

P2: it slows live E2E of every document-producing card; nothing is lost.

## Related

2026-12-03_013-build-and-launch-the-dev-bot-on-mw32-real-ports-li (where found); 2026-12-02_012-telegram-user-mcp-not-available-to-qa-sessions-on (earlier, different telegram-user problem).

## Activity Log
<!-- APPEND-ONLY. Newest entry at the BOTTOM. Never edit or delete past entries. -->
- 2026-12-03T08:19 UTC — created in `backlog` (filed via /setup-report)
