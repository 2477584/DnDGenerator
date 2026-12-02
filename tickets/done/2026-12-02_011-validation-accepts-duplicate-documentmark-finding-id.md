---
id: "011"
title: "Validation accepts duplicate DocumentMark.finding_id, so one critic finding renders twice in the document"
title_ru: "Проверка пропускает повторный номер замечания критика — замечание показывается в документе дважды"
type: bug
status: done
priority: P3
complexity: simple
danger: none
severity: low
component: core
filed_for: separate-problem
created: 2026-12-02
updated: 2026-12-02
tags: [tech-debt]
origin: unknown
---
🐛 баг · сложность: простая · опасность: нет · P3

# Validation accepts duplicate DocumentMark.finding_id, so one critic finding renders twice in the document

## Summary

The document validation (`validate._uniqueness`, validate.py:121) does not check that `DocumentMark.finding_id` values are unique. Two marks pointing at the same critic finding pass validation, and the HTML renderer then shows that finding twice.

## Steps to Reproduce

1. Build a document whose marks hold two `DocumentMark` entries with the same `finding_id`.
2. Run the validation step on it.
3. Render it with the HTML renderer.

## Expected vs Actual

**Expected:** validation rejects two DocumentMarks with the same finding_id.

**Actual:** validation accepts them; the renderer shows the finding twice.

## Evidence

Found by code reading in card 008's review at commit 5bce1bb, not by a runtime event; no run log applies. Review notes: `tmp/2026-12-02_008/review-5bce1bb.md`, line 9: "validate._uniqueness (validate.py:121) does not check DocumentMark.finding_id uniqueness — duplicate marks render twice."

## Root Cause Hypothesis

Guess: `_uniqueness` covers part ids but was not extended to mark finding ids.

## Environment

| Field | Value |
|-------|-------|
| When (UTC) | 2026-12-02T21:50 (review) |
| Machine | dev box of this project |
| Claude model | n/a (code reading) |
| OS | Linux |
| Setup repo version | main 5bce1bb (project repo) |

## Severity Rationale

Low: duplicate marks are not produced by any current path; the effect is a repeated note in the document.

## Priority Rationale

P3: no active card depends on it; grouped with similar reports by the architect.

## Related

2026-12-02_004-adventure-model-truth-cascade (done; owns validate), 2026-12-02_008-html-adventure-document (review that found it).

## Activity Log
<!-- APPEND-ONLY. Newest entry at the BOTTOM. Never edit or delete past entries. -->
- 2026-12-02T21:54 UTC — created in `backlog` (filed via /setup-report)
- 2026-12-02T22:53 UTC — `backlog` → `todo`: classified edit/compact by the architect, stands alone; owner «Начинай разработку» (14840)
- 2026-12-02T22:53 UTC — card classified:edit by leo-architect: critic marks behaviour unchanged; validation rejects an inconsistent model
- 2026-12-02T22:53 UTC — card todo→plan
- 2026-12-02T22:58 UTC — copy created: /home/oneliner/mw32-serh-dnd-creator/sandboxes/2026-12-02-011-validation-accepts-duplicate-documentmark-finding-id (2026-12-02-011-validation-accepts-duplicate-documentmark-finding-id)
- 2026-12-02T22:58 UTC — card plan→waves
- 2026-12-02T22:59 UTC — unique-mark planned→assigned
- 2026-12-02T23:02 UTC — unique-mark assigned→ready
- 2026-12-02T23:02 UTC — unique-mark ready→merged
- 2026-12-02T23:05 UTC — card waves→review
- 2026-12-02T23:05 UTC — copy created: /home/oneliner/mw32-serh-dnd-creator/sandboxes/2026-12-02-011-validation-accepts-duplicate-documentmark-finding-id-rev (2026-12-02-011-validation-accepts-duplicate-documentmark-finding-id-rev)
- 2026-12-02T23:06 UTC — unique-mark merged→reviewed
- 2026-12-02T23:06 UTC — card review→qa
- 2026-12-02T23:07 UTC — copy created: /home/oneliner/mw32-serh-dnd-creator/sandboxes/2026-12-02-011-validation-accepts-duplicate-documentmark-finding-id-qa (2026-12-02-011-validation-accepts-duplicate-documentmark-finding-id-qa)
- 2026-12-02T23:08 UTC — unique-mark reviewed→qa-passed
- 2026-12-02T23:08 UTC — card qa→deploy-dev
- 2026-12-02T23:08 UTC — card deploy-dev→post-deploy-qa
- 2026-12-02T23:08 UTC — card post-deploy-qa→done
- 2026-12-02T23:08 UTC — copy removed: /home/oneliner/mw32-serh-dnd-creator/sandboxes/2026-12-02-011-validation-accepts-duplicate-documentmark-finding-id
- 2026-12-02T23:08 UTC — copy removed: /home/oneliner/mw32-serh-dnd-creator/sandboxes/2026-12-02-011-validation-accepts-duplicate-documentmark-finding-id-rev
- 2026-12-02T23:08 UTC — copy removed: /home/oneliner/mw32-serh-dnd-creator/sandboxes/2026-12-02-011-validation-accepts-duplicate-documentmark-finding-id-qa
