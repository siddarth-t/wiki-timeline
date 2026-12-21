FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    HOST=0.0.0.0 \
    PORT=8000 \
    WIKITIMELINE_DATABASE=/data/wikitimeline.db

RUN apt-get update \
    && apt-get install -y --no-install-recommends curl ca-certificates \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --create-home --uid 10001 timeline \
    && mkdir -p /data \
    && chown timeline /data

WORKDIR /app
COPY --chown=timeline . /app
USER timeline

EXPOSE 8000
VOLUME ["/data"]
HEALTHCHECK --interval=30s --timeout=5s --start-period=90s CMD curl --fail --silent http://127.0.0.1:${PORT}/readyz || exit 1

CMD ["python", "timeline.py", "serve", "--quiet"]
