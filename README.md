# dnd-creator

A Telegram bot that generates Dungeons & Dragons adventures for the game master. This repository currently holds the Python package skeleton, its test harness and the container image.

## Development

```bash
python3 -m venv .venv && . .venv/bin/activate
pip install -e .[dev]
python3 -m pytest -q
```

## Container

```bash
docker build -t dnd-creator .
docker run --rm dnd-creator
```
