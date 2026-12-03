---
id: "012"
title: "telegram-user MCP not available to QA sessions on mw32 (blocks C6 live Telegram E2E)"
title_ru: "Инструмент тестового Telegram-аккаунта недоступен сессиям тестирования на mw32"
type: bug
status: done
priority: P1
complexity: simple
danger: sensitive
severity: high
component: mcp
filed_for: separate-problem
created: 2026-12-02
updated: 2026-12-03
tags: [tech-debt]
origin: unknown
---
🐛 баг · сложность: простая · опасность: чувствительная · P1

# telegram-user MCP not available to QA sessions on mw32 (blocks C6 live Telegram E2E)

## Summary

QA sessions on this machine have no `mcp__telegram-user__*` tools, so no live Telegram run against the dev bot can be driven from the user side. Card 2026-12-02_006-telegram-bot-base had its live smoke check withdrawn for this reason; the live run moved into the app-assembly card (C6) E2E base set, which needs this capability before it can run. Repairer: devops.

## Steps to Reproduce

1. Start a QA subagent in this topic's session and ask it to drive the dev bot through the test Telegram account.
2. List its tools: no `mcp__telegram-user__*` tool is present.

## Expected vs Actual

**Expected:** QA sessions on mw32 can use the telegram-user MCP for E2E runs.

**Actual:** the tools are absent; the live check stops before starting the bot.

Acceptance: a QA subagent session on MW32 lists the telegram-user tools and can read and send in a fresh test topic; evidence recorded; no other session's config changed (shared Telegram user session: one session file, never parallel connections).

## Evidence

- `tmp/2026-12-02_006-telegram-bot-base/qa/partA-mapping.txt`: "Part B: BLOCKED - telegram-user MCP not available in QA session (no mcp__telegram-user__* tools); bot never started." (card 006 QA run, around 2026-12-02T22:49 UTC)
- The integrator's session reports the same tools absent (relayed by the architect, 2026-12-02T22:49 UTC).

## Root Cause Hypothesis

Unknown. Guess: the telegram-user MCP server is not configured or not exposed to sessions on this machine.

## Environment

| Field | Value |
|-------|-------|
| When (UTC) | 2026-12-02T22:49 |
| Machine | mw32 |
| Claude model | claude-sonnet-5-5 |
| OS | Linux 6.8.0-139-generic |
| Setup repo version | 39cf40472 |

## Severity Rationale

Blocks every live Telegram check in this topic, including the C6 E2E base set.

## Priority Rationale

P1: blocks C6 end-to-end testing.

## Related

2026-12-02_006-telegram-bot-base

## Activity Log
<!-- APPEND-ONLY. Newest entry at the BOTTOM. Never edit or delete past entries. -->
- 2026-12-02T22:50 UTC — created in `backlog` (filed via /setup-report)
- 2026-12-03T07:46 UTC — `backlog` → `todo`: leo-architect classified it as a compact action card (makes telegram-user MCP reachable from QA sessions on MW32; blocks live E2E of card 2026-12-03_013); started now in parallel with 013.
- 2026-12-03T07:46 UTC — card classified:action by leo-architect: changes no product code; makes telegram-user MCP reachable from QA sessions on MW32 (devops config)
- 2026-12-03T07:46 UTC — card todo→plan
- 2026-12-03T07:47 UTC — card plan→waves
- 2026-12-03T07:47 UTC — telegram-user-reachable planned→assigned
- 2026-12-03T07:51 UTC — telegram-user-reachable assigned→ready
- 2026-12-03T07:51 UTC — telegram-user-reachable ready→merged
- 2026-12-03T07:52 UTC — card waves→done
