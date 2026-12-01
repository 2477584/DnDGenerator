# tickets/ — how this folder works

One card = one markdown file. **The folder a card sits in IS its status** — the folder is authoritative,
the `status:` field in the frontmatter only mirrors it.

## The six status folders

```
tickets/
├── backlog/       saved idea, not planned — the ONLY landing spot for `type: idea` cards
├── todo/          actionable, planned — intake folder for `bug`/`feature` cards
├── in-progress/   ACTIVE work only — empty at rest except active LEO cards
├── partly-done/   work started, then DELIBERATELY parked
├── done/          applied + implemented (terminal)
└── declined/      won't-do / rejected outright (terminal)
```

- **`backlog`** — a saved idea, not planned. This is the ONLY folder a `type: idea` card can land in
  (`/setup-report --type=idea` writes here and nowhere else). Nothing has been scoped or scheduled yet —
  that is exactly what distinguishes it from `todo`.
- **`todo`** — actionable, planned work. This is the intake folder for `bug`/`feature` cards: new cards of
  those two types are always written here. A `backlog` card also arrives here on promotion (see Lifecycle).
- **`in-progress`** — contains active work. A LEO card may remain there while its state is `plan` through
  `post-deploy-qa`; any other card left there is interrupted work: resume it, park it in `partly-done`, or finish it.
- **`partly-done`** — work started and then **deliberately parked**: part of it is done and we *chose* not to
  finish now (too expensive right now, blocked, not worth it yet). Genuinely not expected to be implemented
  in the near term. This IS a resting state.
- **`done`** — fully applied and implemented. Terminal.
- **`declined`** — won't-do / rejected outright. Terminal.

## Lifecycle

```
backlog → todo → in-progress → done
                            ├→ partly-done → (resume) → in-progress
                            └→ declined
```

**Promotion (`backlog` → `todo`)** is a normal move: same four-part move contract below, same
Activity-Log entry. It MUST also rewrite `type: idea` to `type: feature` (occasionally `bug`) — a
promoted card cannot keep `type: idea`, since `todo` holds only `bug`/`feature` and `backlog` is
`idea`'s only lane; record that field change in the same Activity-Log entry, and re-render the meta
line to match (move-contract item 4).

**Parking vs splitting:** park the whole card by default; split it (original → `done/`, a fresh card in
`todo/` for the remainder) only when the leftover would make sense to a stranger as its own ticket.

## The move contract

A status change is **four things together, never a bare `mv`**:

1. `git mv tickets/<from>/<card>.md tickets/<to>/<card>.md`
2. an appended `## Activity Log` entry naming both folders and the reason —
   `` - YYYY-MM-DDTHH:MM UTC — `<from>` → `<to>`: <why> ``
3. a `status:` bump in the frontmatter to match the new folder (and `updated:` bumped too)
4. the first-line META header re-rendered to match the frontmatter (§ Meta line) — if the move changed
   `type`/`priority` (promotion) it MUST change; even when unchanged the line must still agree with the
   frontmatter that ships in this same commit

The Activity Log is **append-only, newest entry at the bottom**; past entries are never edited or deleted —
the log IS the card's history. Partial progress is a first-class entry and needs no folder move. Entries
read as ordinary engineering notes.

## Filenames

`YYYY-MM-DD_NNN-short-slug.md` — date the card was filed, then a simple counter and a slug.

`NNN` is a plain counter of three or more digits (`max + 1` over the whole ticket tree at creation time), **not** an identifier.
Duplicate numbers across machines are TOLERATED: two stale clones can legitimately produce the same `NNN`,
and the date prefix plus the slug keep the filenames distinct. **Always key on the filename, never on `NNN`
alone** — a bare "#NNN" is ambiguous and must be disambiguated by asking, never guessed.

## Card shape

Use `templates/ticket.md.template` (repo root) — one template for `type: bug`, `type: feature` and
`type: idea`.

**Frontmatter core** (every card, every type): `id, title, type, status, priority, complexity, danger,
component, created, updated`.

| Field | Enum (stored, English — machine-stable) | Rendered (Russian, owner-facing) |
|---|---|---|
| `type` | `bug` \| `feature` \| `idea` | 🐛 баг · ✨ фича · 💡 идея |
| `priority` | `P0` \| `P1` \| `P2` \| `P3` | `P1` (as is) |
| `complexity` | `trivial` \| `simple` \| `medium` \| `complex` | тривиальная · простая · средняя · сложная |
| `danger` | `destructive` \| `spending` \| `sensitive` \| `none` — verbatim the `action_class` enum | разрушительная · траты · чувствительная · нет |
| `status` | `backlog` \| `todo` \| `in-progress` \| `partly-done` \| `done` \| `declined` (mirrors the folder) | — |

Stored values are English enums; the Russian words live ONLY in the render table above — one mapping,
mirrored byte-for-byte by the bot's status-card renderer.

**Optional frontmatter** (any card, any type — absent on legacy cards):

| Field | Enum / shape | Required? |
|---|---|---|
| `executor` | `opus` \| `sonnet` | OPTIONAL — which model tier should execute the card. Absent is allowed; present-but-outside-the-enum FAILS the commit. |
| `blocked-by` | filename(s) of blocking card(s) | OPTIONAL — free-form, never enum-validated. |

## Executor

`executor` names the model tier a card should be executed with — `opus` for heavier work, `sonnet` for
lighter. It is **OPTIONAL**: a card may omit it entirely (all legacy cards do), and the move-contract
enforcer only checks that a *present* value is one of `opus` \| `sonnet` — an out-of-enum value FAILS the
commit, an absent field does not.

**Auto-derivation is NOT enabled.** A rule that would derive `executor` from the card's own fields
(`opus` iff `complexity: complex` or `danger` ∈ {`destructive`, `sensitive`}, else `sonnet`) exists in the
enforcer behind the `TICKET_EXECUTOR_DERIVE` flag, but it is **OFF by default and not owner-confirmed** — an
absent `executor` is never derived and never blocks. Do not rely on derivation; set `executor` explicitly
when you want it, or leave it unset.

## Meta line

The FIRST line of the body (immediately after the closing `---`, BEFORE `# <title>`) is a **derived
mirror** of the frontmatter — like `status:` mirrors the folder. Exactly:

```
🐛 баг · сложность: средняя · опасность: разрушительная · P1
```

Grammar: `<type-emoji> <type-ru> · сложность: <complexity-ru> · опасность: <danger-ru> · <priority>` — four
segments, ` · ` separator, no trailing text. The frontmatter is authoritative; the meta line only mirrors
it — the move-contract's enforcer script FAILS the commit when the line is missing, malformed, or disagrees
with the four fields on any moved/changed card.

## Type blocks

`bug` and `feature` blocks are as shown in the template. `idea` block — three fields:

- **Trigger to promote** — what condition/signal would turn this into an actionable `todo` card.
- **Why not now** — why it is not planned yet.
- **Source** — where the idea came from.

## Parking block (optional)

An OPTIONAL `## Parking` section, YAML-in-fence, on ANY card type — parks an autonomous-run action that
fell in the OUTSIDE tier of the Execution Manifest (see the project's runbook § Execution Manifest, if
present). Fields: `question, options, asked_via, class, assumption, ceiling, consumed, blocked_branches,
morning_disposition, run_id, missing_manifest_entry`.
