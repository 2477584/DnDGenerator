---
id: "015"
title: "World map skeleton by program, content by model"
title_ru: "Скелет карты мира программой, содержание — нейронкой"
type: idea
status: backlog
priority: P2
complexity: complex
danger: none
component: core
filed_for: owner-request
created: 2026-12-03
updated: 2026-12-03
---
💡 идея · сложность: сложная · опасность: нет · P2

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
