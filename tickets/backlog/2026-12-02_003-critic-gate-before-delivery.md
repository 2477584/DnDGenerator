---
id: "003"
title: "Critic gate before delivery and before truth"
title_ru: "Критик до выдачи и до записи в истину"
type: feature
status: backlog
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

PRD change: every generated text passes the critic before delivery and before it becomes truth; at most one automatic repeat. Code goes into C2.

## Context / Motivation

Owner, msg 15394: «А у нас вообще есть критик? То есть, нужно текста, который нам даются, чтобы они сначала вместе с контекстом проходили через критика. И как минимум мазок [разок] им обрабатывать. Если критик говорит, что всё хорошо, то как бы текст сразу выдаётся. Если у критика есть претензии, то модель должна, ну, идёт повторный запрос с местами, которые надо подправить, согласно критике. Но чтобы это тоже не происходило всё время. То есть, например, ну не более одного раза на данный момент.»

Owner, msg 15420: «По поводу критики и вызова, это не только вызов, а как бы до выдачи. То есть идёт сообщение на выдачу, мы это сообщение сначала погоняем через критика, и если нас устраивает, ну или после того, как он скорректирует, только после этого мы выдаём пользователю. Ну и записываем это как истину. То есть нельзя сразу записывать. Как минимум через одну титч проверку она должна»

Retelling: the first part of msg 15394 (model choice) is not in this card. «титч» is undecoded; the architect reads it as «a check». The scope of «every message» is asked of the owner.

## Proposed Solution

Store-writer drafts the PRD change on coherence-laws/critic.md and coherence-laws/truth-cascade.md, per leo-architect's brief:
1. Every generated text is checked with its context by the critic before it reaches the user; at least one critic check.
2. Critic accepts → delivered as is; critic objects → one repeat request naming the places to fix → critic checks once more → no further automatic repeats (limit 1 for now; automatic repeat only, the master's own attempts unchanged).
3. A text becomes truth only after the critic's pass; nothing is recorded as truth straight from the model.
4. Whatever is still contradictory goes the existing road in critic.md (shown to the master before delivery, then marked in the document).

## Requirements

Acceptance: the PRD states these four rules as owner-confirmed (msgs 15394, 15420), with no contradiction left in coherence-laws/critic.md or coherence-laws/truth-cascade.md. Code is in C2, not this card.

## Open Questions

Scope of «every message to the user»: only generated adventure content, or also the bot's own dialogue (asked of the owner).

## Priority Rationale

C2 builds the critic against this rule.

## Related

PRD nodes: docs/prd/coherence-laws/critic.md, docs/prd/coherence-laws/truth-cascade.md. Code: C2.

## Activity Log
- 2026-12-02T15:25 UTC — filed in `backlog` on the owner's words (msgs 15394, 15420); classified product/compact by leo-architect.
- 2026-12-02T15:23 UTC — card classified:product by leo-architect: Adds the owner's critic-before-delivery and one-repeat rules to the PRD
- 2026-12-02T15:34 UTC — card prd-draft→prd-written
