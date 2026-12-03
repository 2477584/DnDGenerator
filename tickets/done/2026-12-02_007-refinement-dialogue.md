---
id: "007"
title: "Refinement dialogue: top-down depth, co-authorship, node modes, wishes, contradiction review"
title_ru: "Уточняющий диалог: сверху вниз, соавторство, режимы узлов, пожелания, разбор противоречий"
type: feature
status: done
priority: P1
complexity: complex
danger: none
component: core
created: 2026-12-02
updated: 2026-12-03
---
✨ фича · сложность: сложная · опасность: нет · P1

# Refinement dialogue: top-down depth, co-authorship, node modes, wishes, contradiction review

## Summary

After the primary survey the bot refines top-down with a depth choice at each place, asks about co-authorship per place, takes wishes, and before delivery shows unresolved contradictions with the attempts left.

## Context / Motivation

The owner started development: «Начинай разработку» (msg 14840). Owner words: contradictions before delivery msg 14626, canon warning msg 14622.

Retelling: card of leo-architect's start plan (brief by leo-architect, 2026-12-02); classified edit by leo-architect: every PRD node it touches is confirmed, no open questions.

## Proposed Solution

Per the architect's work packages.

## Requirements

- Functional: per Acceptance below.
- Non-functional: all tests offline; no model calls, no spending.
- Dependencies: card 2026-12-02_006-telegram-bot-base and card 2026-12-02_004-adventure-model-truth-cascade (waits in backlog until 006 is done).

Acceptance:
1. Top-down refinement with a choice of all / main lines / nothing at each place.
2. Co-authorship question per place before generation; node mode recorded.
3. Wishes collected as a separate layer, targeted to places, with a warning when a wish contradicts the master's own canon, and passed to generation; their pointwise application as exceptions is left to the wishes-and-deviations card (C5).
4. Before delivery, contradictions are shown with correction attempts left (regenerate); the remainder is marked in the document.
5. Offline tests.

## Open Questions

None yet.

## Priority Rationale

Critical path to the first working version (leo-architect).

## Related

PRD nodes: docs/prd/control-and-dialogue/input.md, docs/prd/control-and-dialogue/node-modes.md, docs/prd/control-and-dialogue/wishes.md, docs/prd/control-and-dialogue/editing.md, docs/prd/coherence-laws/critic.md, docs/prd/coherence-laws/deviations.md. Depends on: card 2026-12-02_006-telegram-bot-base and card 2026-12-02_004-adventure-model-truth-cascade (waits in backlog until 006 is done).

## Activity Log
- 2026-12-02T15:40 UTC — filed in `backlog` from leo-architect's intake brief; classified edit by leo-architect.
- 2026-12-02T16:55 UTC — Note from card 005 review: the FROZEN node mode is not honoured by regenerate and re-check; this card must honour it.
- 2026-12-02T22:52 UTC — `backlog` → `todo`: classified edit/big by the architect; owner «Начинай разработку» (14840) starts the planned cards
- 2026-12-02T22:52 UTC — card classified:edit by leo-architect: behaviour already described in PRD; no PRD change
- 2026-12-02T22:52 UTC — card todo→plan
- 2026-12-02T22:57 UTC — acceptance 3 narrowed by the architect (plan ebd7106): pointwise application of wishes as exceptions moves to C5
- 2026-12-02T22:58 UTC — copy created: /home/oneliner/mw32-serh-dnd-creator/sandboxes/2026-12-02-007-refinement-dialogue (2026-12-02-007-refinement-dialogue)
- 2026-12-02T23:24 UTC — card plan→parked
- 2026-12-03T06:33 UTC — card parked→plan
- 2026-12-03T06:33 UTC — card plan→waves
- 2026-12-03T06:35 UTC — frozen-and-marks planned→assigned
- 2026-12-03T06:35 UTC — adventure-codec planned→assigned
- 2026-12-03T06:35 UTC — refine-dialogue planned→assigned
- 2026-12-03T06:38 UTC — frozen-and-marks assigned→ready
- 2026-12-03T06:38 UTC — frozen-and-marks ready→merged
- 2026-12-03T06:39 UTC — adventure-codec assigned→ready
- 2026-12-03T06:39 UTC — adventure-codec ready→merged
- 2026-12-03T06:43 UTC — refine-dialogue assigned→ready
- 2026-12-03T06:43 UTC — refine-dialogue ready→merged
- 2026-12-03T06:44 UTC — review-before-delivery planned→assigned
- 2026-12-03T06:53 UTC — review-before-delivery assigned→ready
- 2026-12-03T06:53 UTC — review-before-delivery ready→merged
- 2026-12-03T06:55 UTC — card waves→review
- 2026-12-03T06:58 UTC — copy created: /home/oneliner/mw32-serh-dnd-creator/sandboxes/2026-12-02-007-refinement-dialogue-rev (2026-12-02-007-refinement-dialogue-rev)
- 2026-12-03T07:03 UTC — card review→waves
- 2026-12-03T07:04 UTC — rework-sprint-review planned→assigned
- 2026-12-03T07:14 UTC — rework-sprint-review assigned→ready
- 2026-12-03T07:14 UTC — rework-sprint-review ready→merged
- 2026-12-03T07:19 UTC — card waves→review
- 2026-12-03T07:21 UTC — copy moved: /home/oneliner/mw32-serh-dnd-creator/sandboxes/2026-12-02-007-refinement-dialogue-rev (844efd2 → b23dfdd)
- 2026-12-03T07:26 UTC — card review→waves
- 2026-12-03T07:27 UTC — rework-sprint-review merged→ready
- 2026-12-03T07:27 UTC — rework-sprint-review ready→assigned
- 2026-12-03T07:27 UTC — card redesign: 007: frozen_conflict consumes the attempt (work spent); refusal before work stays free — plan rework-sprint-review, f057f88
- 2026-12-03T07:27 UTC — rework-sprint-review re-admitted
- 2026-12-03T07:30 UTC — rework-sprint-review assigned→ready
- 2026-12-03T07:30 UTC — rework-sprint-review ready→merged
- 2026-12-03T07:31 UTC — card waves→review
- 2026-12-03T07:34 UTC — copy moved: /home/oneliner/mw32-serh-dnd-creator/sandboxes/2026-12-02-007-refinement-dialogue-rev (b23dfdd → eee03c4)
- 2026-12-03T07:36 UTC — frozen-and-marks merged→reviewed
- 2026-12-03T07:36 UTC — adventure-codec merged→reviewed
- 2026-12-03T07:36 UTC — refine-dialogue merged→reviewed
- 2026-12-03T07:36 UTC — review-before-delivery merged→reviewed
- 2026-12-03T07:36 UTC — rework-sprint-review merged→reviewed
- 2026-12-03T07:36 UTC — card review→qa
- 2026-12-03T07:36 UTC — copy created: /home/oneliner/mw32-serh-dnd-creator/sandboxes/2026-12-02-007-refinement-dialogue-qa (2026-12-02-007-refinement-dialogue-qa)
- 2026-12-03T07:40 UTC — frozen-and-marks reviewed→qa-passed
- 2026-12-03T07:40 UTC — adventure-codec reviewed→qa-passed
- 2026-12-03T07:40 UTC — refine-dialogue reviewed→qa-passed
- 2026-12-03T07:40 UTC — review-before-delivery reviewed→qa-passed
- 2026-12-03T07:40 UTC — rework-sprint-review reviewed→qa-passed
- 2026-12-03T07:40 UTC — card qa→deploy-dev
- 2026-12-03T07:40 UTC — card deploy-dev→post-deploy-qa
- 2026-12-03T07:40 UTC — card post-deploy-qa→done
- 2026-12-03T07:40 UTC — copy removed: /home/oneliner/mw32-serh-dnd-creator/sandboxes/2026-12-02-007-refinement-dialogue
- 2026-12-03T07:40 UTC — copy removed: /home/oneliner/mw32-serh-dnd-creator/sandboxes/2026-12-02-007-refinement-dialogue-rev
- 2026-12-03T07:40 UTC — copy removed: /home/oneliner/mw32-serh-dnd-creator/sandboxes/2026-12-02-007-refinement-dialogue-qa
