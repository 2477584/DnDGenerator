---
id: "006"
title: "Telegram bot: transport, sessions, primary survey, document delivery"
title_ru: "Телеграм-бот: связь, сессии, первичный опрос, выдача документа"
type: feature
status: done
priority: P1
complexity: complex
danger: sensitive
component: core
created: 2026-12-02
updated: 2026-12-02
---
✨ фича · сложность: сложная · опасность: чувствительная · P1

# Telegram bot: transport, sessions, primary survey, document delivery

## Summary

The master talks to the bot, answers the primary survey, and receives the adventure document as a file.

## Context / Motivation

The owner started development: «Начинай разработку» (msg 14840). Owner words on the channel: msgs 14788, 14791 (Telegram bot).

Retelling: card of leo-architect's start plan (brief by leo-architect, 2026-12-02); classified edit by leo-architect: every PRD node it touches is confirmed, no open questions.

## Proposed Solution

Per the architect's work packages.

## Requirements

- Functional: per Acceptance below.
- Non-functional: all tests offline; no model calls, no spending.
- Dependencies: card 2026-12-02_004-adventure-model-truth-cascade.

Acceptance:
1. Bot over the Telegram Bot API (dev token in creds/.env.telegram-dev-bot via cred.sh; never in the repo).
2. Per-user session with save of an abandoned survey (input.md) and bounded retention. Reuse the legacy session/dedup/cancel ideas only (materials/legacy/serj-dnd-creator/repo/bot).
3. The primary survey collects the volume parameters derived from the adventure's composition (no reward-level question) into the contract's AdventureSpec.
4. Calls generate (C2 or the stub) and sends the rendered document as a file through a render seam (stub until C4).
5. Offline tests with the Telegram API stubbed.

## Open Questions

None yet.

## Priority Rationale

Critical path to the first working version (leo-architect).

## Related

PRD nodes: docs/prd/control-and-dialogue/channel.md, docs/prd/control-and-dialogue/input.md, docs/prd/what-is-generated/document.md. Depends on: card 2026-12-02_004-adventure-model-truth-cascade.

## Activity Log
- 2026-12-02T15:40 UTC — filed in `todo` from leo-architect's intake brief; classified edit by leo-architect.
- 2026-12-02T15:39 UTC — card classified:edit by leo-architect: edit: every PRD node it touches is confirmed, no open questions
- 2026-12-02T15:39 UTC — card todo→plan
- 2026-12-02T15:48 UTC — copy created: /home/oneliner/mw32-serh-dnd-creator/sandboxes/2026-12-02-006-telegram-bot-base (2026-12-02-006-telegram-bot-base)
- 2026-12-02T16:10 UTC — card plan→parked
- 2026-12-02T21:38 UTC — card parked→plan
- 2026-12-02T21:39 UTC — card plan→waves
- 2026-12-02T21:40 UTC — survey-flow planned→assigned
- 2026-12-02T21:50 UTC — survey-flow assigned→ready
- 2026-12-02T21:50 UTC — survey-flow ready→merged
- 2026-12-02T21:53 UTC — survey-flow merged→ready
- 2026-12-02T21:53 UTC — survey-flow ready→assigned
- 2026-12-02T21:53 UTC — survey-flow re-admitted
- 2026-12-02T21:55 UTC — survey-flow assigned→ready
- 2026-12-02T21:55 UTC — survey-flow ready→merged
- 2026-12-02T21:55 UTC — survey-flow merged→ready
- 2026-12-02T21:55 UTC — survey-flow ready→assigned
- 2026-12-02T21:55 UTC — survey-flow re-admitted
- 2026-12-02T21:55 UTC — survey-flow assigned→ready
- 2026-12-02T21:55 UTC — survey-flow ready→merged
- 2026-12-02T21:55 UTC — sessions planned→assigned
- 2026-12-02T21:59 UTC — sessions assigned→ready
- 2026-12-02T21:59 UTC — sessions ready→merged
- 2026-12-02T21:59 UTC — telegram planned→assigned
- 2026-12-02T22:06 UTC — telegram assigned→ready
- 2026-12-02T22:06 UTC — telegram ready→merged
- 2026-12-02T22:07 UTC — rework-card-end planned→assigned
- 2026-12-02T22:10 UTC — rework-card-end assigned→ready
- 2026-12-02T22:10 UTC — rework-card-end ready→merged
- 2026-12-02T22:13 UTC — card waves→review
- 2026-12-02T22:15 UTC — copy created: /home/oneliner/mw32-serh-dnd-creator/sandboxes/2026-12-02-006-telegram-bot-base-rev (2026-12-02-006-telegram-bot-base-rev)
- 2026-12-02T22:20 UTC — card review→waves
- 2026-12-02T22:21 UTC — rework-sprint-review planned→assigned
- 2026-12-02T22:31 UTC — rework-sprint-review assigned→ready
- 2026-12-02T22:31 UTC — rework-sprint-review ready→merged
- 2026-12-02T22:34 UTC — card waves→review
- 2026-12-02T22:36 UTC — copy moved: /home/oneliner/mw32-serh-dnd-creator/sandboxes/2026-12-02-006-telegram-bot-base-rev (ab08286 → 76c01df)
- 2026-12-02T22:40 UTC — card review→waves
- 2026-12-02T22:40 UTC — card redesign: 006: generation start split from handle (StartGeneration marker, adapter-run task with bounded shutdown drain) — plan rework-sprint-review, 471fac3
- 2026-12-02T22:40 UTC — rework-sprint-review merged→ready
- 2026-12-02T22:40 UTC — rework-sprint-review ready→assigned
- 2026-12-02T22:40 UTC — rework-sprint-review re-admitted
- 2026-12-02T22:43 UTC — rework-sprint-review assigned→ready
- 2026-12-02T22:43 UTC — rework-sprint-review ready→merged
- 2026-12-02T22:43 UTC — card waves→review
- 2026-12-02T22:45 UTC — copy moved: /home/oneliner/mw32-serh-dnd-creator/sandboxes/2026-12-02-006-telegram-bot-base-rev (76c01df → 25d21b5)
- 2026-12-02T22:47 UTC — survey-flow merged→reviewed
- 2026-12-02T22:47 UTC — sessions merged→reviewed
- 2026-12-02T22:47 UTC — telegram merged→reviewed
- 2026-12-02T22:47 UTC — rework-card-end merged→reviewed
- 2026-12-02T22:47 UTC — rework-sprint-review merged→reviewed
- 2026-12-02T22:48 UTC — card review→qa
- 2026-12-02T22:48 UTC — copy created: /home/oneliner/mw32-serh-dnd-creator/sandboxes/2026-12-02-006-telegram-bot-base-qa (2026-12-02-006-telegram-bot-base-qa)
- 2026-12-02T22:49 UTC — survey-flow reviewed→qa-passed
- 2026-12-02T22:49 UTC — sessions reviewed→qa-passed
- 2026-12-02T22:49 UTC — telegram reviewed→qa-passed
- 2026-12-02T22:49 UTC — rework-card-end reviewed→qa-passed
- 2026-12-02T22:49 UTC — rework-sprint-review reviewed→qa-passed
- 2026-12-02T22:50 UTC — card qa→deploy-dev
- 2026-12-02T22:50 UTC — card deploy-dev→post-deploy-qa
- 2026-12-02T22:50 UTC — card post-deploy-qa→done
- 2026-12-02T22:50 UTC — copy removed: /home/oneliner/mw32-serh-dnd-creator/sandboxes/2026-12-02-006-telegram-bot-base
- 2026-12-02T22:50 UTC — copy removed: /home/oneliner/mw32-serh-dnd-creator/sandboxes/2026-12-02-006-telegram-bot-base-rev
- 2026-12-02T22:50 UTC — copy removed: /home/oneliner/mw32-serh-dnd-creator/sandboxes/2026-12-02-006-telegram-bot-base-qa
