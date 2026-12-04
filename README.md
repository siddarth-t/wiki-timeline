# WikiTimeline

WikiTimeline is a single, prepopulated timeline of history that you can explore straight away. You can zoom from the Big Bang down to a single day, drag to pan, jump to any date, and filter by topic, person, period, or a larger event such as World War II. Nobody has to build a timeline or write a query.

The data comes from Wikidata and from the Events sections of English Wikipedia year pages. Everything is processed with ordinary rule-based code and served by a small Python web server. When someone zooms into a period the site has not seen yet, the server fetches it from Wikipedia on the spot and keeps it in a SQLite cache, so no upfront import is needed. It needs no paid services, API keys, or third-party packages.

## Requirements

- Python 3.10 or newer (only the standard library is used)
- A web browser
- An internet connection for fetching new periods, importing and syncing. With `serve --offline`, browsing what is already stored works without one.

On Windows, `py` launches Python. On macOS and Linux, use `python3` in place of `py` in the commands below.

## Run the app

```bash
py timeline.py serve
```

Then open http://127.0.0.1:8000/ in your browser.

The first time the app starts, it loads the bundled starter dataset (`data/starter.json.gz`) into `data/wikitimeline.db`. You can also load or reset it on its own:

```bash
py timeline.py load-starter --replace
```

### Using the timeline

- **Step through periods**: the title above the timeline names the period you are in (Human history, 20th century, 1940s, 1942, June 1942…). The ◀ ▶ buttons, or the left and right arrow keys, go to the previous or next one. The breadcrumbs above the title go back out to any larger period.
- **Zoom one level at a time**: the zoom buttons are named after the level they go to (for example "− Decade" and "+ Month"). The up and down arrow keys do the same. The row of smaller periods under the title shows how many events each holds; click one to go into it.
- **List**: the panel beside the timeline lists the events in view in date order, grouped by the next smaller period. Click one to open it; hover to find it on the timeline. The List button shows or hides it.
- **Pan and zoom freely**: drag the timeline, or scroll or pinch over it. Zooming keeps the point under the pointer fixed. Shift with the left and right arrow keys pans a little.
- **Search** (press `/` to focus it): type a year or date to go there, for example `1942`, `4 June 1942`, `1942-06-04`, `44 BCE`, `66 million years ago`, or `13.8 billion years ago`. The same box finds larger events (World War II, Pacific War…), people, topics and periods to filter by. Filters combine, and choosing a larger event or a period also zooms to it.
- **Overview**: the strip under the timeline shows how many events fall in a wider stretch of time around the view, with the current view highlighted. Click it or drag the highlighted window to move.
- **Details**: click an event to see its date or range, description, people, topics, the larger events it belongs to (and why), and links to its sources. Links in the details panel apply filters.
- The era buttons switch between the whole universe, Earth's history, human history, and World War II.
- The current view and filters are kept in the address bar, so a link reopens the same view.

### Fetching as you zoom

When the view covers 400 years or less, the server checks which decades in view have no stored year pages and fetches them in the background, starting with the up to six decades nearest the centre of the view. While that runs, the status line shows "fetching N decades from Wikipedia…" and the page refreshes itself every few seconds.

Each decade is fetched in two passes:

1. All ten year pages are downloaded in one request, parsed, and shown, usually within about 15 seconds.
2. The articles those entries link to are resolved to Wikidata items. This adds people, larger events and ranking. Wars and battles linked from the decade with spans covering 20 or more Wikipedias (up to 12 per decade) are then imported from Wikidata, so they appear as spans. At the anonymous request rate this pass took about five minutes per decade in testing. With `WIKITIMELINE_USER_AGENT` set, requests are spaced 0.35 seconds apart instead of 6.5, so it should be much faster.

Downloading a decade you are looking at always goes ahead of linking work for decades viewed earlier, and linking runs in short steps, so a new decade appears within seconds even while older ones are still being linked. Everything fetched is stored, so each decade is downloaded once and is instant afterwards for every visitor. A decade that fails, for example because Wikimedia is unreachable, is retried after 10 minutes. A decade whose second pass was interrupted, for example by a restart, is fetched again the next time someone views it.

Wider views use only what is already stored: the starter dataset plus every decade fetched so far. Wikidata is not searched live by date, because date-range queries on the Wikidata Query Service took 30 to 60 seconds or timed out when tested.

To serve only what is stored:

```bash
py timeline.py serve --offline
```

## Import more events

Importing is optional, because the site fetches year pages as people zoom in. Use it to fill periods ahead of time, or to add Wikidata items that no year page links to. Every import is repeatable. Running the same import twice updates the existing records and never duplicates them.

```bash
py timeline.py import --years 1914..1918 --parts-of Q361
```

That imports the English Wikipedia year pages for 1914 to 1918, plus every Wikidata item that is part of World War I (`Q361`) and has at least 8 Wikipedia language editions.

Options:

| Option | Meaning |
| --- | --- |
| `--years 1914..1918 1066 "44 BC" "AD 79"` | Wikipedia year pages to parse. Ranges use `..`. |
| `--items Q8676 Q6534` | Individual Wikidata items to import (for example American Civil War, French Revolution). |
| `--parts-of Q361` | Import every item that is part of this event, up to three levels deep. |
| `--min-part-sitelinks 8` | Minimum number of Wikipedia editions for items found by `--parts-of`. |
| `--people-min-sitelinks 70` / `--max-people 100` | After importing, also import birth, death, office and award events for the most widely covered people linked from the new events. Use `--max-people 0` to skip this. |

Find a Wikidata ID by opening the item on wikidata.org. It is the `Q` number in the address.

To see what the database contains:

```bash
py timeline.py stats
```

### Being polite to Wikimedia

Wikimedia rate-limits API clients. Requests without contact information in the User-Agent are limited to about 10 per minute, so by default the importer waits 6.5 seconds between requests. A large import can take a while, and that is expected.

If you are comfortable identifying yourself to Wikimedia, set a User-Agent that includes a contact URL or email address. The importer then uses the higher limit for identified clients and runs about 20 times faster:

```bash
set WIKITIMELINE_USER_AGENT=WikiTimeline/0.1 (https://example.org/your-page; you@example.org)
```

(Use `export` in place of `set` on macOS or Linux.) When a server answers 429 or 503, the importer waits for the time given in its `Retry-After` header before retrying.

If Python cannot verify Wikimedia's TLS certificate chain (some Windows machines are missing the newer Let's Encrypt roots), the client automatically switches to the system `curl`, which validates the certificate with the operating system's own certificate store. Verification is never turned off.

## Keep it up to date

```bash
py timeline.py sync
```

The sync:

1. Compares the stored revision ID of every tracked Wikipedia year page and Wikidata item with its current revision (50 per request).
2. Queues only the sources that changed, were deleted, or were redirected or merged.
3. Re-fetches and reprocesses each changed source. Events that disappeared from the source are deleted, and new ones are added under their stable IDs.
4. Refreshes metadata for linked items whose Wikidata entry changed, then recomputes rankings, topics, people, parent events and duplicate merges.

Progress is saved to the database after every batch. If a sync is interrupted (Ctrl+C, network loss, a closed laptop), the next `sync` resumes the unfinished run where it stopped. The app footer shows the time of the last successful sync.

### Scheduling the sync

On Windows, run this once from the project folder to sync every night at 03:00:

```bash
schtasks /Create /SC DAILY /ST 03:00 /TN "WikiTimeline sync" /TR "cmd /c cd /d \"%CD%\" && py timeline.py sync >> data\sync.log 2>&1"
```

On macOS or Linux, add a line like this with `crontab -e`:

```
0 3 * * * cd /path/to/wiki-timeline && python3 timeline.py sync >> data/sync.log 2>&1
```

The app can keep running while a sync is in progress. It reads the database in read-only mode, and SQLite's write-ahead log keeps the two out of each other's way.

## Deploy as a website

WikiTimeline is a single Python process that serves both the page and its JSON API from one SQLite file, so any host that can run a Python or Docker web service can run it. (A static host such as GitHub Pages cannot, because every pan and zoom queries the database.)

The server reads its settings from environment variables, as most hosts expect:

| Variable | Default | Meaning |
| --- | --- | --- |
| `PORT` | `8000` | Port to listen on |
| `HOST` | `127.0.0.1` (`0.0.0.0` in Docker) | Interface to listen on. Use `0.0.0.0` on a server. |
| `WIKITIMELINE_DATABASE` | `data/wikitimeline.db` (`/data/wikitimeline.db` in Docker) | Where the database lives. Point it at persistent storage. |
| `WIKITIMELINE_USER_AGENT` | anonymous | User-Agent for Wikimedia requests. Once the site is public, its URL makes a good contact (for example `WikiTimeline/0.1 (https://your-site.example)`). |

On first start, if the database is empty, the server loads the bundled starter dataset, so a fresh deploy shows a populated timeline immediately.

### With Docker (Render, Fly.io, Railway, a VPS…)

```bash
docker build -t wikitimeline .
docker run -p 8000:8000 -v wikitimeline-data:/data wikitimeline
```

The `/data` volume keeps the database, including synced updates and extra imports, across restarts and redeploys. Without a persistent volume the site still works, but it falls back to the starter dataset each time the container is replaced.

Run imports and syncs against the same volume, for example nightly through your host's cron or scheduled-job feature:

```bash
docker run --rm -v wikitimeline-data:/data wikitimeline python timeline.py sync
```

### Without Docker

```bash
py timeline.py serve --host 0.0.0.0 --port 8000 --quiet
```

Put it behind your host's HTTPS proxy (most platforms provide one). The server already sends gzip-compressed, briefly cacheable API responses (60 seconds), static files that revalidate with ETags so a redeploy shows up immediately, a strict Content Security Policy and other security headers, and answers health checks at `/healthz`. The page uses relative URLs, so it also works when served under a subpath.

The database is opened read-only for every web request, so the site keeps serving while a sync or import writes to it.

## What data is included

The bundled starter dataset was built with `py timeline.py build-starter --force` and contains:

- **5,150 events** (plus 139 Wikipedia entries merged into matching Wikidata events), from **13.787 billion years ago** (the Big Bang) to **2023**.
- **1,951 entries from 10 English Wikipedia year pages:** 44 BC, 1066, 1939, 1940, 1941, 1942, 1943, 1944, 1945 and 1969. Six entries were skipped because their dates could not be resolved with confidence.
- **About 3,200 events from 878 Wikidata items:**
  - 74 hand-picked anchors across all of time: the Big Bang, recombination, the formation of Earth and the Moon, the geologic eons, eras and periods, mass extinctions, the Neolithic Revolution, the Bronze and Iron Ages, ancient empires and dynasties, the Middle Ages and Renaissance, major wars and revolutions, the Moon landing, the fall of the Berlin Wall, September 11 and COVID-19.
  - 704 items that are part of World War II (battles, campaigns, operations and theatres covered by at least 8 Wikipedias).
  - The 100 most widely covered people linked from those events, with their births, deaths, offices, marriages and awards.
- Topics range from War & conflict (about 1,950 events), Lives (about 1,400) and Politics & government (about 1,300) to Culture & arts, Empires & eras, Science & technology, Disasters & disease, Economy, Religion, Space & astronomy, Earth & life, and Sports.

The densest period is 1939–1945. Zooming into any month there reveals many more events than the overview shows.

The bundled starter stays deliberately small so a fresh deploy starts quickly, and the rest is fetched as people zoom in. To fill every English year page with an Events section ahead of time (about 2,800 pages, 800 BC to 2025), run the command below. It takes roughly a day at the anonymous request rate (an hour or two with an identified User-Agent). It can be stopped and restarted at any time, because pages that are already imported are skipped.

```bash
py timeline.py import --years 800BC..2025 --max-people 300
```

To rebuild the starter dataset from live data (this replaces your local database):

```bash
py timeline.py build-starter --force
```

## How it works

### Pipeline

```
Wikipedia year pages ──► rule-based wikitext parser ─┐
                                                     ├─► SQLite (events, links, sources) ─► derived tables ─► web API ─► browser
Wikidata items ───────► rule-based statement mapper ─┘                                       (people, topics,
                                                                                              parents, scores,
                                                                                              duplicates)
```

| File | Role |
| --- | --- |
| `timeline.py` | Command line: `serve`, `import`, `sync`, `stats`, `load-starter`, `build-starter`, `export-starter`, `rebuild` |
| `wikitimeline/wikimedia.py` | HTTP client for the Wikidata API, the Wikipedia API and the Wikidata Query Service, with pacing and retries |
| `wikitimeline/wikidata_events.py` | Rules that turn Wikidata statements into events |
| `wikitimeline/yearpages.py` and `wikitext.py` | Parser for the Events sections of Wikipedia year pages |
| `wikitimeline/timescale.py` | Day numbers, calendars, date precision and date formatting |
| `wikitimeline/database.py` | Schema and writes |
| `wikitimeline/importer.py` | Orchestrates imports |
| `wikitimeline/live.py` | Fetches the decades visitors zoom into, in the background |
| `wikitimeline/derive.py` and `classify.py` | People, parent events, topics, ranking and duplicate merging |
| `wikitimeline/sync.py` | Incremental, resumable sync |
| `wikitimeline/server.py` | JSON API and static file server |
| `web/` | The timeline interface (plain HTML, CSS and JavaScript) |
| `tests/` | Unit tests (`py -m unittest discover -s tests -t .`) |

### Representing time

Every date is stored as an integer **day number**: days since 1 January 1970 on the proleptic Gregorian calendar. A 64-bit integer covers the Big Bang (about -5 trillion) and the present with day precision, and JavaScript numbers hold such integers exactly, so the browser can position deep-time and modern events on the same axis. Calendar conversion uses integer arithmetic (Howard Hinnant's civil-date algorithms) and never uses JavaScript `Date` for historical dates.

Alongside the day numbers, each event keeps the original year, month, day, **precision** and **calendar**. The interface displays a date at the precision it was recorded with: `1942`, `June 1942`, `4 June 1942`, `17th century`, `10th millennium BCE`, or `66 million years ago`. Wikidata dates recorded in the Julian calendar are converted with the Julian calendar and labelled as such. BCE years follow the historical convention with no year zero.

A date with coarse precision covers a window. For example, a year-precision date covers the whole year, so an event recorded only as `1942` overlaps any view inside 1942.

### Interpreting Wikidata

Each rule depends on the property and the statement it belongs to:

| Statement | Event |
| --- | --- |
| start time (P580) and end time (P582) on the item | A span: the item itself (a war, period, or reign) |
| point in time (P585) | A point event: the item itself |
| inception (P571) and dissolved (P576) | A span if both exist, otherwise "Formation of …" / "Dissolution of …" |
| date of birth (P569) / death (P570) | "… is born" / "… dies" |
| position held (P39) with qualifier start time (P580) | "… takes office as …" |
| position held (P39) with qualifier end time (P582) | "… leaves office as …" |
| spouse (P26) with qualifier start time | "… marries …" |
| award received (P166) with qualifier point in time (P585) | "… receives the …" |
| significant event (P793) with qualifier point in time | "…: …" |
| publication (P577), launch (P619), first performance (P1191), discovery (P575), official opening (P1619) | "… is published", "… is launched", and so on |

Preferred-rank values win over normal-rank values, and deprecated values are ignored. Dates attached to references or other qualifiers (for example "retrieved" dates) are never turned into events.

Relationships also come from Wikidata: **part of** (P361) and **conflict** (P607) give the larger events an event belongs to (followed transitively), **participant** (P710) and **participant in** (P1344) link people to events, and **instance of** (P31) drives the topic rules.

### Interpreting Wikipedia year pages

Only the level-2 `Events` section is read. For each bullet:

- The year comes from the page title (`1942`, `44 BC`, `AD 79`).
- The month comes from the entry's own date (`[[June 4]]`, `4 June`, `[[June 4]]–[[June 7|7]]`). If the entry has no date, it comes from the month heading.
- Nested bullets inherit the date of their parent bullet.
- An entry with no date and no month heading (for example under "Date unknown" or "By place") gets year precision.
- Entries are **skipped** when the date cannot be resolved with confidence: the entry date contradicts the month heading, the day does not exist (June 31), or the date is followed by something other than a separator (such as a list of several dates).
- The text, every linked article, the section, the page revision and a link back to the page are kept. On pages that declare the convention, the `WWII:` prefix links the entry to World War II.
- Years before 1583 are interpreted in the Julian calendar, as Wikipedia does for those pages.

### Stable IDs and duplicates

- A Wikidata event's ID is the item plus the role (`wikidata:Q362:span`). A qualifier event uses the statement's own GUID plus the qualifier (`wikidata:Q8016$…:P580`), so one item can produce many events with stable IDs.
- A year-page entry's ID is the page, its date, its first linked article and an occurrence number (`enwiki:1942:1942-06-04:battle-of-midway:1`). Rewording an entry keeps its ID. An article URL alone is never used as an event ID.
- Re-imports update rows in place by ID, and entries that disappeared from the source are deleted.
- A year-page entry is merged into a Wikidata event only when it links that event's article **and** both dates are known to the day **and** they match exactly (both start and end for ranges). Anything less certain stays a separate event. A merged entry's text is still shown in the details panel under "Also described".

### Ranking: what is shown at each zoom level

Each event gets a deterministic base score:

- **Coverage**: `10 × log2(1 + number of Wikipedia language editions)` of the event's item. For a year-page entry, the item is the first linked article that is not a place (so linking "Germany" does not inflate an entry), minus 8 because an entry describes part of a topic rather than the whole.
- **Kind adjustment**: spans +2; formation −2; publication and similar −4; births and deaths −12; taking office −16; leaving office or receiving an award −20; marriages −22.

When a filter is active, a context bonus is added before choosing what to show:

- Larger event: +40 for the event itself, +12 for direct parts, +8 for parts of parts, +4 deeper.
- Person: +14 if they are the subject, +8 if a participant, +2 if they are only linked from the text.
- Topic: +6 if it is the event's primary topic.

For each view, the server asks SQLite for events overlapping the visible interval (plus a margin for smooth panning), **after** applying the filters. It splits the interval into equal time buckets (about one per 115 pixels) and returns the top 5 events in each bucket using a window function, plus the highest-ranked spans that overlap the view. This spreads labels across the whole visible period, so one busy decade cannot crowd out the rest.

The browser then places labels greedily: first the best event in each bucket, then everything else by score, into the first free lane. Events that do not fit appear as small marks on the axis and become labels as you zoom in. Spans narrower than about 1% of the view are treated as points. Spans wider than that are drawn as bars and stay visible when you zoom into the middle of them, so a war remains visible while you look at a single year inside it.

### Topics

Topics come from fixed keyword rules applied to the English labels of each item's "instance of" classes (for example a class label containing "battle" means War & conflict). Year-page entries take topics from their linked, non-place articles. Births, deaths, marriages and awards are grouped under Lives.

## Attribution and licenses

- **Wikidata** data is available under [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/). Every Wikidata event links to its item.
- **Wikipedia** text from year pages is available under [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/). WikiTimeline reuses entry text after removing wiki markup. Each such event shows the page it came from, the exact revision used, a link to the page history (the list of authors), and the license. If you redistribute the database or the starter file, the Wikipedia-derived text in it stays under CC BY-SA 4.0 with the same attribution.
- WikiTimeline is an independent project. It is not affiliated with or endorsed by the Wikimedia Foundation, and it does not use Wikipedia or Wikidata logos or branding.

## Tests

```bash
py -m unittest discover -s tests -t .
```

## Limitations

- **Zoomed-out views show only what is stored.** Decades are fetched only once a view of 400 years or less reaches them, so a wide view stays sparse in periods nobody has zoomed into yet. Years before about 500 BC mostly redirect to decade pages, which are not parsed, so live fetching adds little there.
- **The first visit to a decade is slow without an identified User-Agent.** Entries appear in about 15 seconds, but linking and ranking take a few minutes at the anonymous rate of 10 requests a minute. Set `WIKITIMELINE_USER_AGENT` on a public site.
- **Rule-based parsing is conservative.** Entries in unusual formats (several dates in one bullet, "circa" dates at the start, year pages that redirect to a decade page) are skipped or kept at month or year precision rather than guessed. Each import prints how many entries it skipped.
- **Relationships from links are approximate.** A year-page entry counts as part of a larger event when it links that event's article and its date falls inside the event's dates, or when the page marks it with the `WWII:` prefix. An entry that only mentions a battle in passing can therefore appear under that battle. People linked from an entry are labelled "linked", not "participant".
- **Duplicate merging is strict.** Only exact same-day matches with a shared article are merged. A Wikipedia entry and a Wikidata event that differ by a day, or describe the same thing without linking it, both appear.
- **Topics are keyword rules** over English class labels, so some events get no topic or an imperfect one.
- **Only English** labels, descriptions and year pages are used.
- **Years before 1583 on year pages are read as Julian** dates, matching Wikipedia's convention. A page that uses Gregorian dates for those years would be off by a few days.
- **Sync time grows with the data.** Each sync checks every tracked page and item (50 per request). At the anonymous rate of 10 requests a minute, a large database takes a long time to check. Set `WIKITIMELINE_USER_AGENT` to speed it up.
- **The starter file has no raw source documents** (to stay small), so `reprocess` only covers sources imported or synced locally. `sync` refetches anything that changed.
- **The web server is Python's built-in threaded server.** It suits a personal or modest public site. For heavy traffic, put a caching proxy or CDN in front of it (API responses are already marked cacheable for 60 seconds).
- **Not yet tested on a real touch device.** Two-finger pinch is implemented with pointer events but was checked only in a desktop browser.
