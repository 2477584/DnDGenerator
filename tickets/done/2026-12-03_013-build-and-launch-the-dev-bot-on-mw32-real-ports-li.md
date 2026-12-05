---
id: "013"
title: "Build and launch the dev bot on MW32: real ports, limited container, live end-to-end check"
title_ru: "Сборка и запуск dev-бота на MW32: реальные порты, контейнер с лимитами, живая сквозная проверка"
type: feature
status: done
priority: P1
complexity: complex
danger: sensitive
component: core
filed_for: owner-request
blocked-by: [2026-12-02_007-refinement-dialogue, 2026-12-02_012-telegram-user-mcp-not-available-to-qa-sessions-on]
created: 2026-12-03
updated: 2026-12-05
---
✨ фича · сложность: сложная · опасность: чувствительная · P1

# Build and launch the dev bot on MW32: real ports, limited container, live end-to-end check

## Summary

Wire the Telegram bot to the real generation pipeline, run it as a resource-limited container on MW32, and run the live Telegram end-to-end base set against it. Classified by leo-architect: edit + action, big; PRD nodes control-and-dialogue/channel.md, boundaries/costs.md, coherence-laws/critic.md. Starts after card 2026-12-02_007-refinement-dialogue.

Owner's words, message 15931:
«По поводу запуска бота единственное что а почему вообще до всех M32 [AM32] у нас же MW32 здесь а лучше запускать на MW32 главное чтобы он не занимал сильно много ресурсов на этой машине ещё много процессов так что скажи если это ну если это незатратно по ресурсам то на MW32 запускаем»

Retelling: the architect measured the bot at about 160 MB of 31 GB memory and near-idle CPU while waiting; the owner was told so in message 15937.

## Context / Motivation

The pipeline, critic gate, HTML document and bot base exist as separate done cards; nothing yet runs them together for a real user. The owner chose MW32 as the host on condition of low resource use.

## Proposed Solution

As judged by leo-architect; work packages come from the architect's plan.

## Requirements

Acceptance:
1. The bot runs on the real pipeline: critic gate with one ExecutionPolicy (max_repeats default 2), estimator with a PriceTable from config, render_html, session purge at start and daily with retention 90 days; real ports never swallow CancelledError.
2. A container on MW32 limited to 384 MB memory and 0.5 CPU, restart unless-stopped, a volume for sessions; the project profile switches deployment from none to dev on mw32 (done by devops under the integrator).
3. The live Telegram E2E base set passes, including the smoke withdrawn from card 006: survey → refinement → quote → document; contradiction review and exhaustion; nested table of contents; location image stub.

## Open Questions

None from the owner side; technical questions go to the architect.

## Priority Rationale

P1: first runnable product for the owner; depends on 007 and bug 012.

## Related

2026-12-02_006-telegram-bot-base, 2026-12-02_007-refinement-dialogue, 2026-12-02_012-telegram-user-mcp-not-available-to-qa-sessions-on

## Activity Log
<!-- APPEND-ONLY. Newest entry at the BOTTOM. Never edit or delete past entries. -->
- 2026-12-03T06:32 UTC — created in `todo` (filed via /setup-report)
- 2026-12-03T07:42 UTC — card classified:edit by leo-architect: changes code; deploy steps are devops work inside the card
- 2026-12-03T07:42 UTC — card todo→plan
- 2026-12-03T07:45 UTC — copy created: /home/oneliner/mw32-serh-dnd-creator/sandboxes/2026-12-03-013-build-and-launch-the-dev-bot-on-mw32-real-ports-li (2026-12-03-013-build-and-launch-the-dev-bot-on-mw32-real-ports-li)
- 2026-12-03T07:45 UTC — card plan→waves
- 2026-12-03T07:46 UTC — wire-real-pipeline planned→assigned
- 2026-12-03T07:46 UTC — run-procedures planned→assigned
- 2026-12-03T07:49 UTC — run-procedures assigned→ready
- 2026-12-03T07:49 UTC — run-procedures ready→merged
- 2026-12-03T07:49 UTC — run-procedures merged→ready
- 2026-12-03T07:49 UTC — run-procedures ready→assigned
- 2026-12-03T07:50 UTC — run-procedures re-admitted
- 2026-12-03T07:50 UTC — run-procedures assigned→ready
- 2026-12-03T07:50 UTC — run-procedures ready→merged
- 2026-12-03T07:53 UTC — run-procedures merged→ready
- 2026-12-03T07:53 UTC — run-procedures ready→assigned
- 2026-12-03T07:53 UTC — run-procedures re-admitted
- 2026-12-03T07:55 UTC — run-procedures assigned→ready
- 2026-12-03T07:55 UTC — run-procedures ready→merged
- 2026-12-03T07:56 UTC — wire-real-pipeline assigned→ready
- 2026-12-03T07:56 UTC — wire-real-pipeline ready→merged
- 2026-12-03T07:58 UTC — run-procedures merged→ready
- 2026-12-03T07:58 UTC — run-procedures ready→assigned
- 2026-12-03T07:58 UTC — run-procedures re-admitted
- 2026-12-03T07:58 UTC — run-procedures assigned→ready
- 2026-12-03T07:58 UTC — run-procedures ready→merged
- 2026-12-03T07:59 UTC — card waves→review
- 2026-12-03T08:01 UTC — copy created: /home/oneliner/mw32-serh-dnd-creator/sandboxes/2026-12-03-013-build-and-launch-the-dev-bot-on-mw32-real-ports-li-rev (2026-12-03-013-build-and-launch-the-dev-bot-on-mw32-real-ports-li-rev)
- 2026-12-03T08:07 UTC — card review→waves
- 2026-12-03T08:07 UTC — rework-review1 planned→assigned
- 2026-12-03T08:11 UTC — rework-review1 assigned→ready
- 2026-12-03T08:11 UTC — rework-review1 ready→merged
- 2026-12-03T08:23 UTC — rework-e2e1 planned→assigned
- 2026-12-03T08:26 UTC — rework-e2e1 assigned→ready
- 2026-12-03T08:26 UTC — rework-e2e1 ready→merged
- 2026-12-03T08:36 UTC — rework-e2e2 planned→assigned
- 2026-12-03T08:40 UTC — rework-e2e2 assigned→ready
- 2026-12-03T08:40 UTC — rework-e2e2 ready→merged
- 2026-12-03T08:51 UTC — card waves→review
- 2026-12-03T08:51 UTC — copy moved: /home/oneliner/mw32-serh-dnd-creator/sandboxes/2026-12-03-013-build-and-launch-the-dev-bot-on-mw32-real-ports-li-rev (d017838 → b1ea4ac)
- 2026-12-03T08:54 UTC — wire-real-pipeline merged→reviewed
- 2026-12-03T08:54 UTC — run-procedures merged→reviewed
- 2026-12-03T08:54 UTC — rework-review1 merged→reviewed
- 2026-12-03T08:54 UTC — rework-e2e1 merged→reviewed
- 2026-12-03T08:54 UTC — rework-e2e2 merged→reviewed
- 2026-12-03T08:54 UTC — card review→qa
- 2026-12-03T08:55 UTC — copy created: /home/oneliner/mw32-serh-dnd-creator/sandboxes/2026-12-03-013-build-and-launch-the-dev-bot-on-mw32-real-ports-li-qa (2026-12-03-013-build-and-launch-the-dev-bot-on-mw32-real-ports-li-qa)
- 2026-12-03T08:57 UTC — card qa→parked
- 2026-12-05T17:00 UTC — card parked→qa
- 2026-12-05T17:11 UTC — wire-real-pipeline reviewed→qa-passed
- 2026-12-05T17:11 UTC — run-procedures reviewed→qa-passed
- 2026-12-05T17:11 UTC — rework-review1 reviewed→qa-passed
- 2026-12-05T17:11 UTC — rework-e2e1 reviewed→qa-passed
- 2026-12-05T17:11 UTC — rework-e2e2 reviewed→qa-passed
- 2026-12-05T17:11 UTC — card qa→deploy-dev
- 2026-12-05T17:11 UTC — card deploy-dev→post-deploy-qa
- 2026-12-05T17:13 UTC — card post-deploy-qa→done
- 2026-12-05T17:13 UTC — copy cleanup without a stop record: recorded tm-8 ended in an earlier session; card finished by tm-9 without task-manager change record; tm-9 STOPPED by LEO
- 2026-12-05T17:13 UTC — copy removed: /home/oneliner/mw32-serh-dnd-creator/sandboxes/2026-12-03-013-build-and-launch-the-dev-bot-on-mw32-real-ports-li
- 2026-12-05T17:13 UTC — copy removed: /home/oneliner/mw32-serh-dnd-creator/sandboxes/2026-12-03-013-build-and-launch-the-dev-bot-on-mw32-real-ports-li-rev
- 2026-12-05T17:13 UTC — copy removed: /home/oneliner/mw32-serh-dnd-creator/sandboxes/2026-12-03-013-build-and-launch-the-dev-bot-on-mw32-real-ports-li-qa
