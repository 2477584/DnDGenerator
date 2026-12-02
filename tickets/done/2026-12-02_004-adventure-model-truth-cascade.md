---
id: "004"
title: "Adventure domain model and truth cascade"
title_ru: "Модель приключения и каскад истины"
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

# Adventure domain model and truth cascade

## Summary

Shared typed Adventure model with the truth cascade (world > region > location), fixtures and a stub generator entry point; the contract every later card builds against.

## Context / Motivation

The owner started development: «Начинай разработку» (msg 14840). The project architect's start plan (tmp/start-plan/plan-start-dev.md) puts C1 next after card 001; C2, C3a, C3b and C4 build on its contract.

Retelling: C1 of the architect's start plan, classified by leo-architect as an edit card (behaviour already in confirmed PRD text), nothing to show.

## Proposed Solution

Per the architect's work packages; the first WP publishes the shared domain contract.

## Requirements

- Functional: per Acceptance below.
- Non-functional: all tests offline; no model calls, no spending.
- Dependencies: card 001 (done).

Acceptance:
1. The first WP publishes the shared domain contract (typed Adventure model + fixtures); C2, C3a, C3b and C4 build only against it, and it is changed only through C1's owner.
2. Adventure holds every confirmed part type with its confirmed fields; quest weight and location weight are 1–5.
3. Truth levels world > region > location; a part references the truth of its nearest level (by reference, never a copied ancestor truth), and that level carries the truth inherited from all upper levels.
4. Within a part the master record is the single truth; other pieces may omit but not contradict it; this is representable and checkable in the model.
5. The model carries: critic review result (unresolved contradictions, master correction attempts left), document annotation fields (contradiction marks), wish/exception fields, an image slot (location image on by default, others on request).
6. Generator entry point `generate(spec) -> Adventure` defined as a contract with a stub returning a fixture adventure; no model calls, no spend.
7. Narrow tests green for the model, cascade resolution and fixtures; offline.

## Open Questions

None yet.

## Priority Rationale

Critical path: unblocks C2, C3a, C3b, C4.

## Related

PRD nodes: docs/prd/what-is-generated/adventure.md, docs/prd/what-is-generated/parts/{INDEX,world,locations,quests,characters,events,combat,items-and-rewards}.md, docs/prd/coherence-laws/truth-cascade.md, docs/prd/coherence-laws/critic.md, docs/prd/coherence-laws/deviations.md, docs/prd/boundaries/costs.md. Depends on: 2026-12-01_001-project-skeleton.

## Activity Log
- 2026-12-02T15:30 UTC — filed in `todo`, refiling declined card 2026-12-02_002-adventure-model-truth-cascade (owner msg 15422, «Да, закрыть и завести»); classified edit by leo-architect.
- 2026-12-02T15:25 UTC — card classified:edit by leo-architect: implements adventure model, parts and truth cascade already described in confirmed PRD text; no PRD behaviour changes
- 2026-12-02T15:25 UTC — card todo→plan
- 2026-12-02T15:26 UTC — copy created: /home/oneliner/mw32-serh-dnd-creator/sandboxes/2026-12-02-004-adventure-model-truth-cascade (2026-12-02-004-adventure-model-truth-cascade)
- 2026-12-02T15:31 UTC — card plan→waves
- 2026-12-02T15:31 UTC — contract planned→assigned
- 2026-12-02T15:37 UTC — contract assigned→ready
- 2026-12-02T15:37 UTC — contract ready→merged
- 2026-12-02T15:37 UTC — cascade planned→assigned
- 2026-12-02T15:42 UTC — cascade assigned→ready
- 2026-12-02T15:42 UTC — cascade ready→merged
- 2026-12-02T15:42 UTC — validate planned→assigned
- 2026-12-02T15:47 UTC — validate assigned→ready
- 2026-12-02T15:47 UTC — validate ready→merged
- 2026-12-02T15:49 UTC — validate merged→ready
- 2026-12-02T15:50 UTC — validate ready→assigned
- 2026-12-02T15:50 UTC — validate re-admitted
- 2026-12-02T15:50 UTC — validate assigned→ready
- 2026-12-02T15:50 UTC — validate ready→merged
- 2026-12-02T15:50 UTC — cascade merged→ready
- 2026-12-02T15:50 UTC — cascade ready→assigned
- 2026-12-02T15:50 UTC — cascade re-admitted
- 2026-12-02T15:52 UTC — cascade assigned→ready
- 2026-12-02T15:52 UTC — cascade ready→merged
- 2026-12-02T15:54 UTC — card waves→review
- 2026-12-02T15:56 UTC — copy created: /home/oneliner/mw32-serh-dnd-creator/sandboxes/2026-12-02-004-adventure-model-truth-cascade-rev (2026-12-02-004-adventure-model-truth-cascade-rev)
- 2026-12-02T16:15 UTC — card review→waves
- 2026-12-02T16:17 UTC — rework-review1 planned→assigned
- 2026-12-02T16:22 UTC — rework-review1 assigned→ready
- 2026-12-02T16:22 UTC — rework-review1 ready→merged
- 2026-12-02T16:22 UTC — card waves→review
- 2026-12-02T16:25 UTC — copy moved: /home/oneliner/mw32-serh-dnd-creator/sandboxes/2026-12-02-004-adventure-model-truth-cascade-rev (1904daf → 0dc3276)
- 2026-12-02T16:27 UTC — contract merged→reviewed
- 2026-12-02T16:27 UTC — cascade merged→reviewed
- 2026-12-02T16:27 UTC — validate merged→reviewed
- 2026-12-02T16:27 UTC — rework-review1 merged→reviewed
- 2026-12-02T16:28 UTC — card review→qa
- 2026-12-02T16:28 UTC — copy created: /home/oneliner/mw32-serh-dnd-creator/sandboxes/2026-12-02-004-adventure-model-truth-cascade-qa (2026-12-02-004-adventure-model-truth-cascade-qa)
- 2026-12-02T16:29 UTC — contract reviewed→qa-passed
- 2026-12-02T16:29 UTC — cascade reviewed→qa-passed
- 2026-12-02T16:29 UTC — validate reviewed→qa-passed
- 2026-12-02T16:29 UTC — rework-review1 reviewed→qa-passed
- 2026-12-02T16:30 UTC — card qa→deploy-dev
- 2026-12-02T16:30 UTC — card deploy-dev→post-deploy-qa
- 2026-12-02T16:30 UTC — card post-deploy-qa→done
- 2026-12-02T16:41 UTC — copy removed: /home/oneliner/mw32-serh-dnd-creator/sandboxes/2026-12-02-004-adventure-model-truth-cascade
- 2026-12-02T16:41 UTC — copy removed: /home/oneliner/mw32-serh-dnd-creator/sandboxes/2026-12-02-004-adventure-model-truth-cascade-rev
- 2026-12-02T16:41 UTC — copy removed: /home/oneliner/mw32-serh-dnd-creator/sandboxes/2026-12-02-004-adventure-model-truth-cascade-qa
- 2026-12-02T16:41 UTC — copies saved: 2 item(s), manifest tmp/2026-12-02_004-adventure-model-truth-cascade/manifest.json
