---
id: "003"
title: "Critic gate before delivery and before truth"
title_ru: "Критик до выдачи и до записи в истину"
type: feature
status: done
priority: P1
complexity: simple
danger: none
component: core
created: 2026-12-02
updated: 2026-12-02
---
✨ фича · сложность: простая · опасность: нет · P1

# Critic gate before delivery and before truth

## Summary

The critic stands before delivery and before truth. Every generated part (candidate truth) is checked by the critic with its full context before the master sees it and before it is recorded as truth. Objections → automatic repeat naming the places to fix → the critic checks again. This loop is truth forming during generation, separate from the master's own correction attempts (critic.md, 14626). Owner words: 15394, 15420, 15429, 15436, 15444. This card also builds the critic gate in code.

## Context / Motivation

Owner, msg 15394: «А у нас вообще есть критик? То есть, нужно текста, который нам даются, чтобы они сначала вместе с контекстом проходили через критика. И как минимум мазок [разок] им обрабатывать. Если критик говорит, что всё хорошо, то как бы текст сразу выдаётся. Если у критика есть претензии, то модель должна, ну, идёт повторный запрос с местами, которые надо подправить, согласно критике. Но чтобы это тоже не происходило всё время. То есть, например, ну не более одного раза на данный момент.»

Owner, msg 15420: «По поводу критики и вызова, это не только вызов, а как бы до выдачи. То есть идёт сообщение на выдачу, мы это сообщение сначала погоняем через критика, и если нас устраивает, ну или после того, как он скорректирует, только после этого мы выдаём пользователю. Ну и записываем это как истину. То есть нельзя сразу записывать. Как минимум через одну титч проверку она должна»

Retelling: the first part of msg 15394 (model choice) is not in this card. «титч» is undecoded; the architect reads it as «a check». The scope of «every message» is asked of the owner.

## Proposed Solution

Store-writer drafts the PRD change on coherence-laws/critic.md and coherence-laws/truth-cascade.md, per leo-architect's brief:
1. Every generated text is checked with its context by the critic before it reaches the user; at least one critic check.
2. Automatic repeats per part: at most N, then the critic checks the result; N pending owner answer 15444 (A: 2, B: 1). N is a setting. What still fails after N goes the existing road: shown to the master before delivery, then marks in the document.
3. A text becomes truth only after the critic's pass; nothing is recorded as truth straight from the model.
4. Whatever is still contradictory goes the existing road in critic.md (shown to the master before delivery, then marked in the document).

## Requirements

Acceptance: the PRD states these four rules as owner-confirmed (msgs 15394, 15420), with no contradiction left in coherence-laws/critic.md or coherence-laws/truth-cascade.md (done: store 9907d51, 14375c7). The critic gate is built on card 005's CheckGate: every generated part passes the critic before it becomes truth; on objections the part is redone automatically up to max_repeats times (a setting, default 2, owner msg 15444); the pipeline honours ExecutionPolicy.critic_enabled and max_repeats.

## Open Questions

Closed: the critic checks generated content only, not the bot's service phrases (15429, ruling by leo-architect). Open: repeat count N (15444).

## Priority Rationale

The critic gate is built in this card, on card 005's CheckGate.

## Related

PRD nodes: docs/prd/coherence-laws/critic.md, docs/prd/coherence-laws/truth-cascade.md. Code: this card (plan a4c8d32, WP critic-gate).

## Activity Log
- 2026-12-02T15:35 UTC — PRD written (store 9907d51, review PLAN_REVIEW-1796225547-2176117); summary, rule 2 and open questions updated to leo-architect's wording.
- 2026-12-02T15:25 UTC — filed in `backlog` on the owner's words (msgs 15394, 15420); classified product/compact by leo-architect.
- 2026-12-02T15:23 UTC — card classified:product by leo-architect: Adds the owner's critic-before-delivery and one-repeat rules to the PRD
- 2026-12-02T15:34 UTC — card prd-draft→prd-written
- 2026-12-02T16:55 UTC — Note from card 005 review: the generation pipeline currently ignores ExecutionPolicy.critic_enabled and max_repeats; this card must wire them.
- 2026-12-02T21:32 UTC — card prd-written→todo
- 2026-12-02T21:32 UTC — card todo→plan
- 2026-12-02T21:35 UTC — copy created: /home/oneliner/mw32-serh-dnd-creator/sandboxes/2026-12-02-003-critic-gate-before-delivery (2026-12-02-003-critic-gate-before-delivery)
- 2026-12-02T21:40 UTC — scope text updated on leo-architect's word: the code part moved from C2 into this card (plan a4c8d32, one WP critic-gate on card 005's CheckGate); owner answer 15444 (up to two redos) recorded.
- 2026-12-02T21:35 UTC — card plan→waves
- 2026-12-02T21:36 UTC — critic-gate planned→assigned
- 2026-12-02T21:40 UTC — critic-gate assigned→ready
- 2026-12-02T21:40 UTC — critic-gate ready→merged
- 2026-12-02T21:40 UTC — card waves→review
- 2026-12-02T21:42 UTC — copy created: /home/oneliner/mw32-serh-dnd-creator/sandboxes/2026-12-02-003-critic-gate-before-delivery-rev (2026-12-02-003-critic-gate-before-delivery-rev)
- 2026-12-02T21:45 UTC — card review→waves
- 2026-12-02T21:46 UTC — rework-review1 planned→assigned
- 2026-12-02T21:48 UTC — rework-review1 assigned→ready
- 2026-12-02T21:48 UTC — rework-review1 ready→merged
- 2026-12-02T21:49 UTC — card waves→review
- 2026-12-02T21:52 UTC — copy moved: /home/oneliner/mw32-serh-dnd-creator/sandboxes/2026-12-02-003-critic-gate-before-delivery-rev (e656bc2 → ede7bc5)
- 2026-12-02T21:54 UTC — critic-gate merged→reviewed
- 2026-12-02T21:54 UTC — rework-review1 merged→reviewed
- 2026-12-02T21:54 UTC — card review→qa
- 2026-12-02T21:55 UTC — copy created: /home/oneliner/mw32-serh-dnd-creator/sandboxes/2026-12-02-003-critic-gate-before-delivery-qa (2026-12-02-003-critic-gate-before-delivery-qa)
- 2026-12-02T21:57 UTC — critic-gate reviewed→qa-passed
- 2026-12-02T21:57 UTC — rework-review1 reviewed→qa-passed
- 2026-12-02T21:57 UTC — card qa→deploy-dev
- 2026-12-02T21:57 UTC — card deploy-dev→post-deploy-qa
- 2026-12-02T21:57 UTC — card post-deploy-qa→done
- 2026-12-02T21:57 UTC — copy removed: /home/oneliner/mw32-serh-dnd-creator/sandboxes/2026-12-02-003-critic-gate-before-delivery
- 2026-12-02T21:57 UTC — copy removed: /home/oneliner/mw32-serh-dnd-creator/sandboxes/2026-12-02-003-critic-gate-before-delivery-rev
- 2026-12-02T21:57 UTC — copy removed: /home/oneliner/mw32-serh-dnd-creator/sandboxes/2026-12-02-003-critic-gate-before-delivery-qa
