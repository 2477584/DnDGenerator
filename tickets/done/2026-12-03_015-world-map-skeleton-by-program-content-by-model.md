---
id: "015"
title: "World map skeleton by program, content by model"
title_ru: "Скелет карты мира программой, содержание — нейронкой"
type: feature
status: done
priority: P2
complexity: complex
danger: none
component: core
filed_for: owner-request
created: 2026-12-03
updated: 2026-12-05
---
✨ фича · сложность: сложная · опасность: нет · P2

# World map skeleton by program, content by model

## Summary

The owner chose how the world map is built: «Выбрано: A: Скелет + нейронка» (Telegram msg 15953, button). A program builds the map skeleton (which regions and locations neighbour, which roads link them, direction and travel days); the model takes that skeleton as truth and writes the rest. Classified by leo-architect as a product card, big; starts after card 2026-12-03_013 is done.

## Requirements

Acceptance: (1) a skeleton generator (topology: neighbours, roads, direction, travel days) is deterministic per adventure and stored in the world map truth; (2) the planner and pipeline place regions and locations by the skeleton, and model requests carry only the relevant skeleton facts; (3) the master's canon and wishes override the skeleton; (4) offline tests cover all of it.

PRD nodes: what-is-generated/parts/world.md, coherence-laws/truth-cascade.md. PRD draft snapshot: tmp/map-skeleton/world.md (not yet confirmed by the owner).

## Trigger to promote

The owner confirms the PRD draft for world.md and the store write lands; then the card moves to `todo` as `type: feature`.

## Why not now

PRD-first flow: the PRD write is not confirmed yet, and the architect scheduled the work after card 013 is done.

## Source

Owner answer to the map question, msg 15953; leo-architect classification relayed 2026-12-03.

## Priority Rationale

P2: planned product work, queued behind the active card 013.

## Related

2026-12-03_013-build-and-launch-the-dev-bot-on-mw32-real-ports-li

## Activity Log
<!-- APPEND-ONLY. Newest entry at the BOTTOM. Never edit or delete past entries. -->
- 2026-12-03T08:03 UTC — created in `backlog` (filed via /setup-report)
- 2026-12-03T08:03 UTC — card classified:product by leo-architect: owner map choice A changes world generation; big
- 2026-12-03T08:06 UTC — card prd-draft→prd-written
- 2026-12-03T08:06 UTC — card prd-written→todo
- 2026-12-03T08:06 UTC — `backlog` → `todo`: PRD reviewed (PLAN_REVIEW-1796285038-3722960) and written (store commit 63f240d); type idea → feature on promotion. Waits for card 013 done (architect's schedule).
- 2026-12-03T12:55 UTC — card todo→plan
- 2026-12-03T12:59 UTC — copy created: /home/oneliner/mw32-serh-dnd-creator/sandboxes/2026-12-03-015-world-map-skeleton-by-program-content-by-model (2026-12-03-015-world-map-skeleton-by-program-content-by-model)
- 2026-12-03T13:01 UTC — card plan→waves
- 2026-12-03T13:01 UTC — skeleton-domain planned→assigned
- 2026-12-03T13:16 UTC — skeleton-domain assigned→ready
- 2026-12-03T13:16 UTC — skeleton-pipeline planned→assigned
- 2026-12-03T13:16 UTC — skeleton-render planned→assigned
- 2026-12-03T13:16 UTC — skeleton-domain ready→merged
- 2026-12-03T13:20 UTC — skeleton-render assigned→ready
- 2026-12-03T13:20 UTC — skeleton-render ready→merged
- 2026-12-03T13:26 UTC — skeleton-pipeline assigned→ready
- 2026-12-03T13:26 UTC — skeleton-pipeline ready→merged
- 2026-12-03T13:28 UTC — rework-card-review planned→assigned
- 2026-12-03T13:35 UTC — rework-card-review assigned→ready
- 2026-12-03T13:35 UTC — rework-card-review ready→merged
- 2026-12-03T13:40 UTC — copy created: /home/oneliner/mw32-serh-dnd-creator/sandboxes/2026-12-03-015-world-map-skeleton-by-program-content-by-model-rev (2026-12-03-015-world-map-skeleton-by-program-content-by-model-rev)
- 2026-12-03T13:40 UTC — copy created: /home/oneliner/mw32-serh-dnd-creator/sandboxes/2026-12-03-015-world-map-skeleton-by-program-content-by-model-qa (2026-12-03-015-world-map-skeleton-by-program-content-by-model-qa)
- 2026-12-03T13:40 UTC — card waves→review
- 2026-12-03T13:46 UTC — card review→waves
- 2026-12-03T13:46 UTC — rework-review1 planned→assigned
- 2026-12-03T13:53 UTC — rework-review1 assigned→ready
- 2026-12-03T13:53 UTC — rework-review1 ready→merged
- 2026-12-03T13:56 UTC — card waves→review
- 2026-12-03T13:56 UTC — copy moved: /home/oneliner/mw32-serh-dnd-creator/sandboxes/2026-12-03-015-world-map-skeleton-by-program-content-by-model-rev (0403360 → 6586b9a)
- 2026-12-03T13:57 UTC — copy moved: /home/oneliner/mw32-serh-dnd-creator/sandboxes/2026-12-03-015-world-map-skeleton-by-program-content-by-model-qa (60ae6c1 → 9b222b8)
- 2026-12-03T13:59 UTC — skeleton-domain merged→reviewed
- 2026-12-03T13:59 UTC — skeleton-pipeline merged→reviewed
- 2026-12-03T13:59 UTC — skeleton-render merged→reviewed
- 2026-12-03T13:59 UTC — rework-card-review merged→reviewed
- 2026-12-03T13:59 UTC — rework-review1 merged→reviewed
- 2026-12-03T13:59 UTC — card review→qa
- 2026-12-03T14:02 UTC — skeleton-domain reviewed→qa-passed
- 2026-12-03T14:02 UTC — skeleton-pipeline reviewed→qa-passed
- 2026-12-03T14:02 UTC — skeleton-render reviewed→qa-passed
- 2026-12-03T14:02 UTC — rework-card-review reviewed→qa-passed
- 2026-12-03T14:02 UTC — rework-review1 reviewed→qa-passed
- 2026-12-03T14:03 UTC — card qa→deploy-dev
- 2026-12-03T14:03 UTC — card deploy-dev→post-deploy-qa
- 2026-12-03T14:03 UTC — card post-deploy-qa→done
- 2026-12-03T14:03 UTC — copy removed: /home/oneliner/mw32-serh-dnd-creator/sandboxes/2026-12-03-015-world-map-skeleton-by-program-content-by-model
- 2026-12-03T14:03 UTC — copy removed: /home/oneliner/mw32-serh-dnd-creator/sandboxes/2026-12-03-015-world-map-skeleton-by-program-content-by-model-rev
- 2026-12-03T14:03 UTC — copy removed: /home/oneliner/mw32-serh-dnd-creator/sandboxes/2026-12-03-015-world-map-skeleton-by-program-content-by-model-qa
- 2026-12-03T14:03 UTC — copies saved: 2 item(s), manifest tmp/2026-12-03_015-world-map-skeleton-by-program-content-by-model/manifest.json
