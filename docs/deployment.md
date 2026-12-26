# Deploy as a website

[WikiTimeline](../README.md)

For static hosting such as GitHub Pages, see the [static build guide](pages.md). The following instructions run the Python API with persistent storage for SQLite.

Server settings:

| Variable | Default | Meaning |
| --- | --- | --- |
| `PORT` | `8000` | Port to listen on |
| `HOST` | `127.0.0.1` (`0.0.0.0` in Docker) | Interface to listen on. Use `0.0.0.0` on a server. |
| `WIKITIMELINE_DATABASE` | `data/wikitimeline.db` (`/data/wikitimeline.db` in Docker) | Where the database lives. Point it at persistent storage. |
| `WIKITIMELINE_USER_AGENT` | Project and maintainer URLs | Identify your installation to Wikimedia, e.g. `WikiTimeline/0.1 (https://your-site.example)`. |

On first start, the server loads a small set of anchors. Opening a view starts the automatic downloads.

## With Docker

Run `docker compose up -d --build` for a single service with persistent storage on `127.0.0.1:8000`. Use `docker compose exec timeline python timeline.py sync` to update its data. To run the image directly instead:

```text
docker build -t wikitimeline .
docker run -p 127.0.0.1:8000:8000 -v wikitimeline-data:/data wikitimeline
```

The `/data` volume keeps the database, including synced updates and extra imports, across restarts and redeploys. Without a persistent volume the site still works, but it falls back to the starter dataset each time the container is replaced.

Run imports and syncs against the same volume, for example nightly through your host's cron or scheduled-job feature:

```text
docker run --rm -v wikitimeline-data:/data wikitimeline python timeline.py sync
```

## Without Docker

```text
py timeline.py serve --host 0.0.0.0 --port 8000 --quiet
```

## Public beta

Run one app process per database on local persistent storage. Put an HTTPS reverse proxy in front of it, restrict direct access to the app port, and rate-limit requests per client, especially `/api/suggest` and `/api/discover`. Allow 70 seconds for date imports. Exclude query strings from proxy logs. Live suggestions go to Wikidata and downloaded events are shared across visitors.

Use `/healthz` for liveness and `/readyz` for database and worker readiness. Readiness reports queued work, searches, completions and failures when live mode is enabled. Watch queue growth, failures, disk space and response times. The server accepts up to 24 simultaneous requests, including up to six live searches. Excess requests receive a retry delay. The first startup after an update can rebuild indexes.

Before inviting testers, check a new and a returning visit over HTTPS, search for a subject, open its source, reload a shared link and verify that a restart retains downloaded dates. Try pinch, pan and the overview handles on a phone.

The server uses gzip compression, ETags for static files and a strict Content Security Policy. Search responses use `no-store`. Other offline API responses and individual event and label lookups are cacheable for 60 seconds. Live lists and counts refresh as data arrives. The page uses relative URLs. To host it beneath a URL prefix, configure the proxy to strip that prefix before forwarding static-file and API requests.

Web queries read from SQLite. A background worker handles live imports, including selected search results.
