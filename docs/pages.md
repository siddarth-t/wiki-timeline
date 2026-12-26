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

By default, new discoveries stay in the browser. On builds with `--queue`, visitors can enable sharing in Sources & data. Selecting Load dates then sends the public Wikidata item ID to Cloudflare. The ID can reveal the subject a visitor chose. The service receives network metadata, but the application sends no search strings, Wikipedia browsing history or visitor identifiers.

Bind a Cloudflare D1 database as `DB` using `sharing/schema.sql`, configure `SITE_ORIGIN` to the exact site origin without a path or trailing slash, and configure the `LIMITER` rate limit binding. Origin checks alone cannot prevent automated submissions. The worker stores only IDs, counts and timestamps. It keeps at most 1,000 items and ignores entries older than 30 days.

Pass the worker's HTTPS base URL with `--queue`. Visible tabs check the public feed after startup and every two minutes while below 80% of the cache budget. The feed lists 12 recent IDs and can be cached for one minute. Each check loads up to three missing subjects directly from Wikidata. Imported items stay in local storage under the normal expiration policy. Feed failures leave the existing timeline usable.

Optionally set a private `TIMELINE_QUEUE_TOKEN` on both the worker and builder to import up to 100 popular subjects at build time. The runtime feed needs no token.

## Publishing

The workflow in `.github/workflows/pages.yml` runs its build and deployment jobs only for a push to `github-pages` whose final commit message starts with `[publish-pages] ` including the trailing space. Reserve this prefix for approved deployments. Select GitHub Actions as the Pages source and allow the branch in the github-pages environment. The workflow packages the generated site, leaving the source and database out of the artifact.

`automation/pages.yml.example` is an inactive example for manual and weekly builds. It uses the optional repository variable `TIMELINE_QUEUE_URL` and secret `TIMELINE_QUEUE_TOKEN`. It tests and packages a site artifact only. There is no deployment job.

## Tests

Run `python -m unittest discover -s tests -t .` and `node --test tests/*.cjs` with Node 24. Tests use local data and an in-memory SQLite database for the optional queue.
