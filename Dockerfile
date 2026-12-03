FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    DND_DATA_DIR=/data

WORKDIR /app
COPY pyproject.toml README.md ./
COPY src/ ./src/
RUN pip install --no-cache-dir . \
    && useradd --system --uid 10001 --no-create-home bot \
    && mkdir -p /data \
    && chown bot:bot /data

USER bot
VOLUME ["/data"]

CMD ["python", "-m", "dnd_creator.bot"]
