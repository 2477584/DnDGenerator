---
id: "009"
title: "PRD update: unfinished work in 2026-12-02_004-adventure-model-truth-cascade"
title_ru: "Обновление свода: незавершённая работа в карточке 004 (модель приключения)"
type: idea
status: backlog
priority: P3
complexity: simple
danger: none
component: other
filed_for: separate-problem
created: 2026-12-02
updated: 2026-12-02
---
💡 идея · сложность: простая · опасность: нет · P3

# PRD update: unfinished work in 2026-12-02_004-adventure-model-truth-cascade

## Summary

Card 2026-12-02_004-adventure-model-truth-cascade is done. When its copies were removed, the removal saved files that were never committed in the card copy. Manifest: `tmp/2026-12-02_004-adventure-model-truth-cascade/manifest.json`.

| Repo key | Copy | Original path | Saved location |
|---|---|---|---|
| primary | sandboxes/2026-12-02-004-adventure-model-truth-cascade (base 6457ec7, removed) | logs/actor-calls.jsonl | tmp/2026-12-02_004-adventure-model-truth-cascade/primary/logs/actor-calls.jsonl |
| primary | sandboxes/2026-12-02-004-adventure-model-truth-cascade (base 6457ec7, removed) | logs/actor-calls.jsonl.lock | tmp/2026-12-02_004-adventure-model-truth-cascade/primary/logs/actor-calls.jsonl.lock |

## Trigger to promote

The architect judges whether these run logs call for any PRD or ignore-rule update.

## Why not now

The files are untracked run logs. The card's final report did not list them as results.

## Source

Contract §4 «Uncommitted files at the merge»; worktree-reap of card 004.

## Priority Rationale

P3: nothing is lost, the files are saved, and no active work depends on them.

## Related

2026-12-02_004-adventure-model-truth-cascade

## Activity Log
<!-- APPEND-ONLY. Newest entry at the BOTTOM. Never edit or delete past entries. -->
- 2026-12-02T16:41 UTC — created in `backlog` (filed via /setup-report)
