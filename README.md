# dnd-creator

A Telegram bot that generates Dungeons & Dragons adventures for the game master. This repository holds the bot, its test harness and the container image. While the models are stubs, quotes are a free demo.

## Development

```bash
python3 -m venv .venv && . .venv/bin/activate
pip install -e .[dev]
python3 -m pytest -q
```

## Container

```bash
docker build -t dnd-creator .
docker run --rm --env-file <env-file> -v dnd-data:/data dnd-creator
```

The image runs `python -m dnd_creator.bot`. `<env-file>` sets at least `TELEGRAM_BOT_TOKEN`, `DND_DATA_DIR=/data` and
`SESSION_RETENTION_DAYS`; keep it outside the repository. All variables and the deploy steps: [docs/dev.md](docs/dev.md).
