---
id: "019"
title: "Package __main__ module only prints the version and is no longer the image entry point"
title_ru: "Модуль __main__ пакета только печатает версию и больше не точка входа образа"
type: bug
status: backlog
priority: P3
complexity: trivial
danger: none
component: core
severity: low
origin: unknown
filed_for: separate-problem
tags: [tech-debt]
created: 2026-12-03
updated: 2026-12-03
---
🐛 баг · сложность: тривиальная · опасность: нет · P3

# Package __main__ module only prints the version and is no longer the image entry point

## Summary

`src/dnd_creator/__main__.py` only prints the package version. The container image no longer runs it: its CMD runs `dnd_creator.bot`. The module looks like leftover scaffolding from the project skeleton.

## Steps to Reproduce

1. Read `src/dnd_creator/__main__.py` at main b1ea4ac.
2. Read the Dockerfile CMD at the same commit.

## Expected vs Actual

Expected: every module in the package has a live purpose; `python -m dnd_creator` either starts the bot or is removed.
Actual: `python -m dnd_creator` prints the version only, and nothing uses it as an entry point.

Acceptance: `__main__.py` is removed, or its purpose is stated and covered by a test.

## Hypothesis

Left over from card 2026-12-01_001-project-skeleton, when it was the image entry point; card 013 moved the entry point to `dnd_creator.bot`.

## Environment

| Field | Value |
|---|---|
| When (UTC) | 2026-12-03T08:52 |
| Machine | MW32, repo main b1ea4ac |

## Evidence

Found by the one-off code re-review of card 2026-12-03_013 at b1ea4ac; review notes `tmp/2026-12-03_013/review/code-review-b1ea4ac.md`. Static code finding: no runtime log applies.

## Related

2026-12-03_013-build-and-launch-the-dev-bot-on-mw32-real-ports-li, 2026-12-01_001-project-skeleton

## Activity Log
<!-- APPEND-ONLY. Newest entry at the BOTTOM. Never edit or delete past entries. -->
- 2026-12-03T08:53 UTC — created in `backlog` (bug report from card 013 code re-review)
