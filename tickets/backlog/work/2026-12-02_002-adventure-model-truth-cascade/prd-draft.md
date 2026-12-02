# PRD draft — card 002 «Adventure domain model and truth cascade» (C1)

Store: `repo/docs/prd/` at repo HEAD (last store commit 434d864).
Verdict: **no PRD change needed.** Every acceptance item of the card is already covered by
owner-confirmed text («Подтверждено владельцем» sections) in the nodes below; none of those nodes has
an open question. The one unsettled item there, «награда» (paused, no fields), is out of C1's scope. Items that the PRD does not state are engineering choices of the card (contract
shape, ownership of the contract, test scope), not product behaviour, and belong to the plan.

## Coverage map (acceptance item → confirmed PRD text)

1. Shared contract published first; later cards build against it; changed only via C1's owner —
   engineering/process, no PRD text needed.
2. Every confirmed part type with its confirmed fields; quest and location weight 1–5 —
   `what-is-generated/adventure.md` (composition confirmed 2026-08-03),
   `what-is-generated/parts/{world,locations,quests,characters,events,combat,items-and-rewards}.md`
   (location fields confirmed 2026-08-20, other parts' fields 2026-11-30); quest weight 1–5 — `parts/quests.md`; location weight on the
   same 1–5 scale — `parts/locations.md` (2026-11-30, option A). «награда» stays paused, no fields —
   glossary «На обсуждении» and `parts/items-and-rewards.md`; the model keeps rewards' place in the
   composition but carries no reward fields.
3. Truth levels world > region > location; part checks against its nearest level, which holds all
   upper truths — `coherence-laws/truth-cascade.md` (region level 2026-08-03; inheritance from all
   upper levels 2026-08-04; cluster «package + exception» 2026-08-20; region structural package
   2026-08-21; through-quest inherits from all its locations 2026-12-01) and
   `coherence-laws/critic.md` (nearest level 2026-10-21). «By reference, never a copied truth» is the
   model's way of honouring «one cluster declared on one level» — engineering. «Nearest level» of a
   through-quest is ALL its locations (truth-cascade.md, 2026-12-01), so the model allows several.
4. Inside a part the master record is the single truth; other pieces may omit, not contradict —
   `coherence-laws/critic.md` (2026-12-01, option «Мастерская запись — правда»).
5. Model carries:
   - critic result, unresolved contradictions, master correction attempts left —
     `coherence-laws/critic.md` (2026-12-01, msg 14626: shown to the master before delivery, limited
     attempts with the count shown; exhausted limit does not block delivery);
   - contradiction marks in the document — same node, same decision;
   - wish/exception fields — `coherence-laws/deviations.md` (exception vs anomaly 2026-08-20; wish
     beats generated truth, pointwise as an exception; wish beats the master's canon with a warning);
   - image slot: location image on by default, others on request — `boundaries/costs.md`
     (2026-10-21) and `parts/locations.md` (default on, 2026-08-20).
6. `generate(spec) -> Adventure` stub returning a fixture; no model calls — `what-is-generated/adventure.md`
   (2026-12-01, msg 14743: generation by models, stubs at first).
7. Narrow offline tests — engineering.

## Pending owner matters that do NOT block this card

- The owner's new critic rule (no complaints → deliver; else one automatic retry with the places to
  fix, at most once) and the open clarification whether «once» also limits the master's own attempts
  (journal lines 513, 521). The rule is more than a number: it adds conditional delivery and a
  targeted automatic correction, absent from confirmed text in `coherence-laws/critic.md`. C1 therefore
  models only what msg 14626 confirms (unresolved contradictions, master attempts left, marks) and no
  automatic-retry state. LEO routes the rule as its own small card; its PRD change lands there.

## Owner questions

None.
