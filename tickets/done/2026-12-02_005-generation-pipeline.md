---
id: "005"
title: "Generation pipeline"
title_ru: "Конвейер генерации"
type: feature
status: done
priority: P1
complexity: complex
danger: none
component: core
created: 2026-12-02
updated: 2026-12-02
---
✨ фича · сложность: сложная · опасность: нет · P1

# Generation pipeline

## Summary

Build the adventure part by part through a model seam with stub models, recording each part as truth through a check seam, and estimate cost before the run.

## Context / Motivation

The owner started development: «Начинай разработку» (msg 14840). Owner words on models and stubs: msgs 14743, 14783; cost decisions dated in costs.md.

Retelling: card of leo-architect's start plan (brief by leo-architect, 2026-12-02); classified edit by leo-architect: every PRD node it touches is confirmed, no open questions.

## Proposed Solution

Per the architect's work packages.

## Requirements

- Functional: per Acceptance below.
- Non-functional: all tests offline; no model calls, no spending.
- Dependencies: card 2026-12-02_004-adventure-model-truth-cascade.

Acceptance:
1. Generator implementation of the contract's generate/regenerate: parts are produced top-down (world map → regions → locations → sub-locations → quests → characters, combats, items, events), each from its spec input and the nearest level's truth.
2. Text and image generation go through a model seam; only stub models in this card (no network, no spend).
3. Every part passes a check seam before it is recorded as truth; the default check accepts as is (card 003 plugs the critic in here).
4. Images: location image by default, others only on the master's request.
5. Cost estimate before the run, per costs.md (advance estimate, rounding up, markup; a ceiling per generation, not a hard runtime cut). Prices are configuration; no invented price values.
6. Narrow offline tests green.

## Open Questions

None yet.

## Priority Rationale

Critical path to the first working version (leo-architect).

## Related

PRD nodes: docs/prd/what-is-generated/adventure.md, docs/prd/coherence-laws/truth-cascade.md, docs/prd/boundaries/costs.md, docs/prd/user-and-value/money.md, docs/prd/coherence-laws/critic.md. Depends on: card 2026-12-02_004-adventure-model-truth-cascade.

## Activity Log
- 2026-12-02T15:40 UTC — filed in `todo` from leo-architect's intake brief; classified edit by leo-architect.
- 2026-12-02T15:39 UTC — card classified:edit by leo-architect: edit: every PRD node it touches is confirmed, no open questions
- 2026-12-02T15:39 UTC — card todo→plan
- 2026-12-02T15:44 UTC — copy created: /home/oneliner/mw32-serh-dnd-creator/sandboxes/2026-12-02-005-generation-pipeline (2026-12-02-005-generation-pipeline)
- 2026-12-02T15:44 UTC — card plan→waves
- 2026-12-02T15:45 UTC — seams planned→assigned
- 2026-12-02T15:51 UTC — seams assigned→ready
- 2026-12-02T15:51 UTC — seams ready→merged
- 2026-12-02T15:51 UTC — planner planned→assigned
- 2026-12-02T15:54 UTC — planner assigned→ready
- 2026-12-02T15:54 UTC — planner ready→merged
- 2026-12-02T15:56 UTC — estimate planned→assigned
- 2026-12-02T16:00 UTC — estimate assigned→ready
- 2026-12-02T16:00 UTC — estimate ready→merged
- 2026-12-02T16:00 UTC — pipeline planned→assigned
- 2026-12-02T16:25 UTC — c1-sync planned→assigned
- 2026-12-02T16:31 UTC — c1-sync assigned→ready
- 2026-12-02T16:31 UTC — c1-sync ready→merged
- 2026-12-02T16:31 UTC — pipeline re-admitted
- 2026-12-02T16:38 UTC — pipeline assigned→ready
- 2026-12-02T16:38 UTC — pipeline ready→merged
- 2026-12-02T16:42 UTC — rework-card-end planned→assigned
- 2026-12-02T16:45 UTC — rework-card-end assigned→ready
- 2026-12-02T16:45 UTC — rework-card-end ready→merged
- 2026-12-02T16:46 UTC — card waves→review
- 2026-12-02T16:48 UTC — copy created: /home/oneliner/mw32-serh-dnd-creator/sandboxes/2026-12-02-005-generation-pipeline-rev (2026-12-02-005-generation-pipeline-rev)
- 2026-12-02T16:54 UTC — card review→waves
- 2026-12-02T16:55 UTC — rework-sprint-review planned→assigned
- 2026-12-02T17:03 UTC — rework-sprint-review assigned→ready
- 2026-12-02T17:03 UTC — rework-sprint-review ready→merged
- 2026-12-02T17:04 UTC — rework-sprint-review merged→ready
- 2026-12-02T17:04 UTC — rework-sprint-review ready→assigned
- 2026-12-02T17:04 UTC — rework-sprint-review re-admitted
- 2026-12-02T17:08 UTC — rework-sprint-review assigned→ready
- 2026-12-02T17:08 UTC — rework-sprint-review ready→merged
- 2026-12-02T17:09 UTC — card waves→review
- 2026-12-02T17:11 UTC — copy moved: /home/oneliner/mw32-serh-dnd-creator/sandboxes/2026-12-02-005-generation-pipeline-rev (aa5a6a5 → d7e864b)
- 2026-12-02T17:16 UTC — card review→waves
- 2026-12-02T17:16 UTC — card redesign: 005 redesign: derived-field exceptions (kind/weight) normalised over all locations after every commit; all other exceptions untouched (plan rework-sprint-review item 1, architect ruling after sprint-review2 + card review 2)
- 2026-12-02T17:16 UTC — rework-sprint-review merged→ready
- 2026-12-02T17:16 UTC — rework-sprint-review ready→assigned
- 2026-12-02T17:18 UTC — card redesign: 005 redesign: no automatic exceptions; corrected target revises its own kind/weight exception; inheriting dependents follow parent kind/weight (plan rework-sprint-review REDESIGN, d002da8)
- 2026-12-02T17:18 UTC — rework-sprint-review re-admitted
- 2026-12-02T17:23 UTC — rework-sprint-review assigned→ready
- 2026-12-02T17:23 UTC — rework-sprint-review ready→merged
- 2026-12-02T17:23 UTC — card waves→review
- 2026-12-02T17:25 UTC — copy moved: /home/oneliner/mw32-serh-dnd-creator/sandboxes/2026-12-02-005-generation-pipeline-rev (d7e864b → b008cbd)
- 2026-12-02T17:30 UTC — card review→waves
- 2026-12-02T17:31 UTC — rework-sprint-review merged→ready
- 2026-12-02T17:31 UTC — rework-sprint-review ready→assigned
- 2026-12-02T17:31 UTC — rework-sprint-review re-admitted
- 2026-12-02T17:34 UTC — rework-sprint-review assigned→ready
- 2026-12-02T17:34 UTC — rework-sprint-review ready→merged
- 2026-12-02T17:34 UTC — card waves→review
- 2026-12-02T17:35 UTC — copy moved: /home/oneliner/mw32-serh-dnd-creator/sandboxes/2026-12-02-005-generation-pipeline-rev (b008cbd → 45be90b)
- 2026-12-02T17:37 UTC — copy moved: /home/oneliner/mw32-serh-dnd-creator/sandboxes/2026-12-02-005-generation-pipeline-rev (45be90b → 1947dfb)
- 2026-12-02T17:41 UTC — seams merged→reviewed
- 2026-12-02T17:41 UTC — planner merged→reviewed
- 2026-12-02T17:41 UTC — estimate merged→reviewed
- 2026-12-02T17:41 UTC — c1-sync merged→reviewed
- 2026-12-02T17:41 UTC — pipeline merged→reviewed
- 2026-12-02T17:41 UTC — rework-card-end merged→reviewed
- 2026-12-02T17:41 UTC — rework-sprint-review merged→reviewed
- 2026-12-02T17:41 UTC — card review→qa
- 2026-12-02T17:41 UTC — copy created: /home/oneliner/mw32-serh-dnd-creator/sandboxes/2026-12-02-005-generation-pipeline-qa (2026-12-02-005-generation-pipeline-qa)
- 2026-12-02T17:43 UTC — seams reviewed→qa-passed
- 2026-12-02T17:43 UTC — planner reviewed→qa-passed
- 2026-12-02T17:43 UTC — estimate reviewed→qa-passed
- 2026-12-02T17:43 UTC — c1-sync reviewed→qa-passed
- 2026-12-02T17:43 UTC — pipeline reviewed→qa-passed
- 2026-12-02T17:43 UTC — rework-card-end reviewed→qa-passed
- 2026-12-02T17:43 UTC — rework-sprint-review reviewed→qa-passed
- 2026-12-02T17:43 UTC — card qa→deploy-dev
- 2026-12-02T17:44 UTC — card deploy-dev→post-deploy-qa
- 2026-12-02T17:44 UTC — card post-deploy-qa→done
- 2026-12-02T17:44 UTC — copy removed: /home/oneliner/mw32-serh-dnd-creator/sandboxes/2026-12-02-005-generation-pipeline
- 2026-12-02T17:44 UTC — copy removed: /home/oneliner/mw32-serh-dnd-creator/sandboxes/2026-12-02-005-generation-pipeline-rev
- 2026-12-02T17:44 UTC — copy removed: /home/oneliner/mw32-serh-dnd-creator/sandboxes/2026-12-02-005-generation-pipeline-qa
