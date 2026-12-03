---
id: 020
title: Map facts grow quadratically with location count
title_ru: «Сведения о карте растут квадратично с числом локаций»
type: idea
status: backlog
priority: P3
complexity: medium
danger: none
component: core
filed_for: separate-problem
created: 2026-12-03
updated: 2026-12-03
---
💡 идея · сложность: средняя · опасность: нет · P3

# Map facts grow quadratically with location count

## Summary
`map.*` facts are materialized at every truth level, and each part scans the roads again, so the work grows O(L²) with the number of locations.

Second instance, added on leo-architect's ruling: world-recheck scheduling rebuilds the dependency graph and rescans all parts at every step, so its cost is quadratic in the number of parts. It was accepted for tens of parts (card 015, rework-review1).

## Trigger to promote
Adventures with more than about 50 locations, or a measured slowdown or memory growth in generation.

## Why not now
leo-architect accepted the current cost for adventures with tens of locations. The survey caps each type at 50.

## Source
Card 2026-12-03_015-world-map-skeleton-by-program-content-by-model: tm-7 hand-off and Codex card-end review. Codex's suggestion: an index of roads by their ends, and one shared immutable copy of the map facts.

## Priority Rationale
P3: no impact at the current sizes.

## Related
- 2026-12-03_015-world-map-skeleton-by-program-content-by-model

## Activity Log
- 2026-12-03T13:45 UTC — created in `backlog` (filed via /setup-report)
- 2026-12-03T14:00 UTC — added the recheck-scheduling cost as a second instance (leo-architect: same class, same trigger)
