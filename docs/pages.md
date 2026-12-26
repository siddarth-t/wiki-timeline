# Static WikiTimeline

Python builds a snapshot from SQLite. A web worker searches, filters and ranks it in the browser. Event details load in compressed batches as needed. The same interface, calendar and period navigation run in both versions. The normal Python server and its database remain independent.

## Preview locally

Run from the repository root with Python 3.10 or newer. Use a new output directory outside the project for each build.

```sh
python -m wikitimeline.pages ../timeline-site --refresh
python -m http.server 8788 --bind 127.0.0.1 --directory ../timeline-site
```

Open [the preview](http://127.0.0.1:8788/). Serve the directory over HTTP, including when testing under a project subpath. Use a modern browser with Web Workers and DecompressionStream. Serve the .gz files as compressed bytes without adding a Content-Encoding header.

- Omit `--refresh` for a quick starter build without network access during generation.
- Add `--years 1969 1970` with `--refresh` to include specific Wikipedia year pages.
- Use `--database data/wikitimeline.db` to start from a read-only copy of a local collection. This includes discoveries from that database in the output. Review what you intend to share before publishing.
- Add `--offline` to disable runtime Wikimedia requests. The site still needs its static files.

The exporter limits the compressed index to 12 MiB and the complete data folder to 300 MiB. It stops before publishing an incomplete directory if either limit is exceeded. Build from the starter and reduce optional imports if necessary. Keep generated files outside Git.

## Live data

Python processes broad historical timelines at build time. At runtime, zooming into a period of up to 400 years loads English Wikipedia year pages. Search suggestions send the query directly to Wikidata when enabled. Loading a subject retrieves Wikidata statements. IndexedDB stores up to 50 MiB of additional records for 30 days. If unavailable, the tab keeps an in-memory cache. Background loading of adjacent years pauses at 80% of the budget.

The browser parser handles common dates and ranges. It resolves up to 50 additional article titles per year batch and uses existing people metadata. Unusual markup, linked people, indirect relationships, duplicate detection, spelling suggestions and ranking for newly discovered records can differ from the Python importer. Include important years in the Python build for full processing. Live requests depend on Wikimedia availability.

## Optional shared discoveries

By default, new discoveries stay in the browser. The example in `sharing/` accepts public Wikidata item IDs from visitors who enable sharing in Sources & data. Wikipedia browsing history and search strings are never sent to this service. Like any HTTP service, the host receives network metadata.

For a future deployment, bind a Cloudflare D1 database as `DB` using `sharing/schema.sql`, configure `SITE_ORIGIN` to the exact site origin without a path or trailing slash, and set a private `TIMELINE_QUEUE_TOKEN` secret for both the worker and the build. Configure a rate limit binding named `LIMITER` before public use. Origin checks alone cannot prevent automated submissions. The worker stores only IDs, counts and timestamps. It keeps at most 1,000 items and ignores entries older than 30 days.

Pass the worker's HTTPS base URL with `--queue`. The builder requests up to 100 popular recent IDs and independently imports their dates from Wikidata. Only the public URL enters the bundle. A fresh build from the starter replaces the previous selection. Sharing takes effect after a new snapshot is published. It is neither immediate nor permanent.

`automation/pages.yml.example` is an inactive example for manual and weekly builds. It uses the optional repository variable `TIMELINE_QUEUE_URL` and secret `TIMELINE_QUEUE_TOKEN`. It tests and packages a site artifact only. There is no deployment job.

## Tests

Run `python -m unittest discover -s tests -t .` and `node --test tests/*.cjs` with Node 24. Tests use local data and an in-memory SQLite database for the optional queue.
