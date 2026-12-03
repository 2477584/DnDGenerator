# Development stand

The dev bot runs as one Docker container, `dnd-bot-dev`, on MW32. It uses the stub models,
so it costs nothing to run and every quote is labelled as a free demo.

## Configuration

All configuration comes from environment variables. An invalid value stops the bot at start with
an error that names the variable.

| Variable | Required | Default | Meaning |
|---|---|---|---|
| `TELEGRAM_BOT_TOKEN` | yes | — | Bot token. Passed only through the env file, never committed |
| `DND_DATA_DIR` | yes | `/data` in the image | Session store directory (the named volume) |
| `SESSION_RETENTION_DAYS` | yes | — | How many days an abandoned session is kept |
| `DND_CRITIC_ENABLED` | no | `true` | Critic check before delivery |
| `DND_MAX_REPEATS` | no | `2` | Automatic regenerations after a critic finding |
| `DND_MASTER_ATTEMPTS` | no | `3` | Master corrections allowed per adventure |
| `DND_PRICE_PART_CALL` | no | `0` | Price of one part-model call |
| `DND_PRICE_IMAGE_CALL` | no | `0` | Price of one image-model call |
| `DND_PRICE_CHECK_CALL` | no | `0` | Price of one critic call |
| `DND_PRICE_ROUNDING_STEP` | no | `1` | The quote is rounded up to this step (must be positive) |
| `DND_PRICE_MARKUP` | no | `0` | Markup on the rounded estimate |

## Deploy

Run these commands on MW32. `<topic>` is the topic folder on the host.

**1. Env file (once).** Create `<topic>/creds/.env.dnd-bot-dev` with mode 600:

```
TELEGRAM_BOT_TOKEN=<token>
SESSION_RETENTION_DAYS=90
```

`chmod 600 <topic>/creds/.env.dnd-bot-dev`. The file stays in `creds/`. Never copy it into the
repo or into evidence.

**2. Build at a given commit.** Use a clean checkout of that commit:

```
git -C <checkout> checkout --detach <commit>
docker build -t dnd-bot-dev:<commit> <checkout>
docker image inspect --format '{{.Id}}' dnd-bot-dev:<commit>
```

The artifact identity is the local image ID (`sha256:…`). Record it along with the commit in the
rollout evidence. Nothing is pushed to a registry.

**3. Replace the running container.** Only one container may poll a given token, so stop the old
one before starting the new one:

```
docker stop dnd-bot-dev || true; docker rm dnd-bot-dev || true
docker run -d --name dnd-bot-dev \
  --memory 384m --cpus 0.5 \
  --restart unless-stopped --stop-timeout 70 \
  --log-opt max-size=10m --log-opt max-file=3 \
  --env-file <topic>/creds/.env.dnd-bot-dev \
  -v dnd-bot-dev-data:/data \
  <image-id>
```

`--stop-timeout 70` covers the bot's full shutdown: up to 30 s for running handlers, then up to 30 s to drain, plus a margin. The named
volume `dnd-bot-dev-data` is mounted at `DND_DATA_DIR`. It inherits ownership of `/data` from the
image, where the non-root `bot` user owns it.

**4. Health.** The deploy is healthy when the container is running and logs `bot started` within
60 s:

```
timeout 60 sh -c 'until docker logs dnd-bot-dev 2>&1 | grep "bot started" >/dev/null; do sleep 2; done' \
  && [ "$(docker inspect --format '{{.State.Running}}' dnd-bot-dev)" = true ]
```

A `configuration error:` line means the env file is wrong. Fix it and repeat step 3.

**Rollback.** Run the previously recorded image `<prev-id>` with the same options:

```
docker stop dnd-bot-dev || true; docker rm dnd-bot-dev || true; docker run -d --name dnd-bot-dev --memory 384m --cpus 0.5 --restart unless-stopped --stop-timeout 70 --log-opt max-size=10m --log-opt max-file=3 --env-file <topic>/creds/.env.dnd-bot-dev -v dnd-bot-dev-data:/data <prev-id>
```

**Old images.** After a healthy deploy keep only the running image and the recorded rollback
image; remove older `dnd-bot-dev:<commit>` tags with `docker rmi` so disk use does not grow
with every deploy.

## E2E

QA runs the base set (`tests/e2e/README.md`) against the running `dnd-bot-dev` with the Telegram
test account:

1. **Zombie check.** Confirm that exactly one `dnd-bot-dev` container is up and nothing else polls
   the token: `docker ps --filter name=dnd-bot` shows one row, and the logs have no
   `TelegramConflictError`.
2. **New topic per run, clean session per scenario.** Every run gets a new topic in the machine's
   group for its evidence and messages. The bot keys sessions by chat, not by topic, so a new topic
   does not reset bot state. A scenario therefore starts only when the previous one has reached a
   point where a fresh start is possible:
   - **After a delivered document**, `/start` begins a new survey straight away.
   - **During the survey, refinement or quote**, send `/cancel`, then press «Да, удалить». The
     session is deleted, and `/start` begins anew.
   - **While the bot is generating, reviewing, correcting or holding a document to send**,
     `/cancel` is refused with «Сейчас удалить нельзя…». Let the scenario run on until the
     document is delivered.
   - **After a render failure** («Не получилось собрать документ…»), `/cancel` is refused too, and
     the bot does not retry on its own. Only pressing «Собрать документ ещё раз» renders again. Any
     other message just repeats the failure notice with that button. A render failure in the base
     set is a defect to record.
3. **Scenario 2 settings.** Scenario 2 needs `DND_MASTER_ATTEMPTS=1` and `DND_MAX_REPEATS=0`.
   With the default automatic repeats, the stub regeneration drops the `!противоречие` marker
   before the master ever sees the finding. Redeploy (step 3) with
   `-e DND_MASTER_ATTEMPTS=1 -e DND_MAX_REPEATS=0` added to `docker run`, which overrides the env
   file, and leave the creds file untouched. Afterwards redeploy with the plain step 3.
4. **Peak memory.** While the set runs, sample `docker stats --no-stream --format '{{.MemUsage}}' dnd-bot-dev`
   every 5 s and record the peak in the evidence. It must stay below the 384 MiB limit.
5. **Evidence.** Write it to `<topic>/tmp/<card>/e2e/` and never into the repo. Include the commit,
   the image ID, each scenario's verdict with message excerpts, and the peak memory. Do not
   include the token or the env file.
