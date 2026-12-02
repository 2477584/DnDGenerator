---
id: "001"
title: "Project skeleton: profile, code skeleton, test harness, Dockerfile"
title_ru: "Каркас проекта: профиль, скелет кода, тесты, Dockerfile"
type: feature
status: done
priority: P1
complexity: medium
danger: none
component: core
created: 2026-12-01
updated: 2026-12-02
---
✨ фича · сложность: средняя · опасность: нет · P1

# Project skeleton: profile, code skeleton, test harness, Dockerfile

## Summary

Lay down the code skeleton of the adventure generator: Python 3.12 package layout (no runtime dependencies; aiogram is deferred to the bot card, per leo-architect), pytest harness with offline stubs, Dockerfile. No product behaviour described in the PRD is implemented here; later cards build on this skeleton.

## Context / Motivation

The owner started development: «Начинай разработку» (msg 14840). The project architect's start plan (topic tmp/start-plan/plan-start-dev.md, section «Revision») puts this card first on the critical path: C1 (adventure model and shared contract) and everything after it need a skeleton and a test harness.

## Proposed Solution

Per the architect's work packages.

## Requirements

- Functional: package skeleton, test command `python3 -m pytest -q` runs green offline, Dockerfile builds.
- Non-functional: all tests offline; no model calls, no spending.
- Dependencies: none.

Acceptance: `python3 -m pytest -q` passes offline on a fresh checkout and the Docker image builds; no PRD-described behaviour is added.

## Open Questions

None yet.

## Priority Rationale

First card on the critical path; every other card depends on it.

## Related

PRD nodes: docs/prd/boundaries/costs.md, docs/prd/control-and-dialogue/channel.md. Next: C1 adventure model and shared contract.

## Activity Log
- 2026-12-01T23:15 UTC — filed in `todo` on the owner's start word (msg 14840); classified edit/compact by the project architect.
- 2026-12-01T23:13 UTC — card classified:edit by leo-architect: Code skeleton, test harness, Dockerfile: changes code but no PRD-described behaviour
- 2026-12-01T23:13 UTC — card todo→plan
- 2026-12-01T23:20 UTC — component set to core (in enum).
- 2026-12-01T23:20 UTC — owner authorized a one-time bootstrap push of current main/dev to the new private GitHub repo (msg 14852, «Выбрано: 1: Да, один раз»); afterwards only the regular publish path.
- 2026-12-01T23:30 UTC — owner authorized overwriting the existing history of the GitHub repo DnDGenerator without a backup copy (msg 14865, «Выбрано: 3: Затереть без копии»).
- 2026-12-01T23:57 UTC — card plan→parked
- 2026-12-02T06:35 UTC — card parked→plan
- 2026-12-02T06:35 UTC — copy created: /home/oneliner/mw32-serh-dnd-creator/sandboxes/2026-12-01-001-project-skeleton (2026-12-01-001-project-skeleton)
- 2026-12-02T06:36 UTC — card plan→waves
- 2026-12-02T06:36 UTC — skeleton planned→assigned
- 2026-12-02T06:38 UTC — skeleton assigned→ready
- 2026-12-02T06:38 UTC — skeleton ready→merged
- 2026-12-02T06:38 UTC — skeleton merged→ready
- 2026-12-02T06:39 UTC — skeleton ready→merged
- 2026-12-02T06:39 UTC — card waves→review
- 2026-12-02T06:52 UTC — card review→parked
- 2026-12-02T06:55 UTC — card parked→review
- 2026-12-02T07:00 UTC — main-merge authorization (contract §11): owner msg 15045, «Выбрано: Да, все проверенные карточки» — covers this card and all later verified cards; deployment none, target = profile remote main.
- 2026-12-02T06:55 UTC — copy created: /home/oneliner/mw32-serh-dnd-creator/sandboxes/2026-12-01-001-project-skeleton-rev (2026-12-01-001-project-skeleton-rev)
- 2026-12-02T06:58 UTC — card review→waves
- 2026-12-02T06:59 UTC — rework-identity-dockerignore planned→assigned
- 2026-12-02T07:00 UTC — rework-identity-dockerignore assigned→ready
- 2026-12-02T07:00 UTC — rework-identity-dockerignore ready→merged
- 2026-12-02T07:01 UTC — card waves→review
- 2026-12-02T07:03 UTC — copy created: /home/oneliner/mw32-serh-dnd-creator/sandboxes/2026-12-01-001-project-skeleton-rev (2026-12-01-001-project-skeleton-rev)
- 2026-12-02T07:06 UTC — skeleton merged→reviewed
- 2026-12-02T07:06 UTC — rework-identity-dockerignore merged→reviewed
- 2026-12-02T07:06 UTC — card review→qa
- 2026-12-02T07:06 UTC — copy created: /home/oneliner/mw32-serh-dnd-creator/sandboxes/2026-12-01-001-project-skeleton-qa (2026-12-01-001-project-skeleton-qa)
- 2026-12-02T07:07 UTC — skeleton reviewed→qa-passed
- 2026-12-02T07:07 UTC — rework-identity-dockerignore reviewed→qa-passed
- 2026-12-02T07:08 UTC — card qa→deploy-dev
- 2026-12-02T07:08 UTC — card deploy-dev→post-deploy-qa
- 2026-12-02T07:08 UTC — card post-deploy-qa→done
- 2026-12-02T07:08 UTC — copy removed: /home/oneliner/mw32-serh-dnd-creator/sandboxes/2026-12-01-001-project-skeleton
- 2026-12-02T07:08 UTC — copy removed: /home/oneliner/mw32-serh-dnd-creator/sandboxes/2026-12-01-001-project-skeleton-rev
- 2026-12-02T07:08 UTC — copy removed: /home/oneliner/mw32-serh-dnd-creator/sandboxes/2026-12-01-001-project-skeleton-qa
