# E2E tests

Manual scenarios against the running dev bot (`dnd-bot-dev`). The procedure, test account,
zombie check and evidence location are in `docs/dev.md#e2e`.

## Base set

The models are stubs, so every quote is a free demo. Each scenario starts with no open session
(`docs/dev.md#e2e`, step 2), unless it says otherwise.

### 1. Survey to delivered document

Steps: `/start` → answer every survey question → answer the refinement questions → accept the
quote → wait for generation.

Expected: the bot asks the survey, then the refinement questions, then shows a quote labelled
free demo, then confirms generation and sends an HTML document.

Pass: the document arrives, opens in a browser, and reflects the survey answers.

### 2. Contradiction review through the stub trigger

Setting: `DND_MASTER_ATTEMPTS=1` and `DND_MAX_REPEATS=0`, so no automatic repeat removes the marker
before the review (see `docs/dev.md#e2e`).

Steps: run the survey. Put `!противоречие` into the wishes of **two** different places → accept the
quote → at the review, choose the correction for one of the two findings.

Expected: the review lists one finding at each marked place. The correction fixes its place,
because the regenerated text no longer has the marker. That uses up the adventure's single master
attempt, so the bot delivers the document straight away with the other finding still in it.

Pass: the delivered document has no mark at the corrected place and a visible contradiction mark
at the other place.

### 3. Document structure

Steps: take the document from scenario 1, or run scenario 1 again.

Expected: the table of contents is nested world → region → location → sub-location, and each
location has an image placeholder.

Pass: all four TOC levels are present and link to their sections, and every location shows the
placeholder.

### 4. /start resumes an abandoned survey

Steps: `/start` → answer some survey questions → stop replying → later, in the same chat, send
`/start`.

Expected: the bot repeats the first unanswered question of the stored survey. It does not start
from scratch, and this holds across a container restart too, because the session lives in the
volume.

Pass: answers given earlier are kept and the survey continues from where it stopped.

Cleanup: the survey is still open, so send `/cancel` and press «Да, удалить» before the next run.
