# Deploy as a website

[WikiTimeline](../README.md)

Deploy as a Python or Docker web service with persistent storage for SQLite. Static hosting such as GitHub Pages cannot run the database-backed API.

Server settings:

| Variable | Default | Meaning |
| --- | --- | --- |
| `PORT` | `8000` | Port to listen on |
| `HOST` | `127.0.0.1` (`0.0.0.0` in Docker) | Interface to listen on. Use `0.0.0.0` on a server. |
| `WIKITIMELINE_DATABASE` | `data/wikitimeline.db` (`/data/wikitimeline.db` in Docker) | Where the database lives. Point it at persistent storage. |
| `WIKITIMELINE_USER_AGENT` | Project and maintainer URLs | Identify your installation to Wikimedia, e.g. `WikiTimeline/0.1 (https://your-site.example)`. |

On first start, the server loads a small set of anchors. Opening a view starts the automatic downloads.

## With Docker

```text
docker build -t wikitimeline .
docker run -p 8000:8000 -v wikitimeline-data:/data wikitimeline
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

Put it behind your host's HTTPS proxy (most platforms provide one). The server uses gzip compression, ETags for static files, a strict Content Security Policy and health checks at `/healthz`. Offline API responses and individual event and label lookups are cacheable for 60 seconds. Live lists and counts refresh as data arrives. The page uses relative URLs. To host it beneath a URL prefix, configure the proxy to strip that prefix before forwarding static-file and API requests.

Web queries read from SQLite. A background worker handles live imports, including selected search results.
