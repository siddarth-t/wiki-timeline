# WikiTimeline

WikiTimeline displays historical events from Wikidata, English Wikipedia timelines and year pages. It supports zooming from the Big Bang to a single day, panning, date search, and filters for topics, people, periods, and larger events.

A small catalog of sourced milestones fills gaps in cosmic history, evolution, early technology and civilizations. Events from Wikimedia are extracted with rule-based code, stored in SQLite, and served by Python. The app uses only the Python standard library and plain HTML, CSS, and JavaScript. It needs no API keys or paid services. As visitors zoom in, the server fetches missing timelines and year pages in the background and caches them.

## Requirements

- Python 3.10 or newer (only the standard library is used)
- A web browser
- An internet connection for fetching new periods, importing and syncing. With `serve --offline`, browsing what is already stored works without one.

On Windows, `py` launches Python. On macOS and Linux, use `python3` in place of `py` in the commands below.

## Run the app

On Windows, double-click `Start WikiTimeline.cmd`. It opens the app in your default browser on an available local port. Keep the terminal open while browsing and press Ctrl+C to stop. For a fixed address, run the following command.

```text
py timeline.py serve
```

Then open http://127.0.0.1:8000/ in your browser.

On a fresh online start, the app loads the anchor items, milestones and linking index into `data/wikitimeline.db`. Opening the timeline brings in Wikipedia pages for the visible dates first. Existing databases keep their events. A fresh `serve --offline` uses the full bundled snapshot (`data/starter.json.gz`). To replace a database with the full snapshot:

```text
py timeline.py load-starter --replace
```

### Using the timeline

- **Step through periods**: the title above the timeline names the period you are in (Human history, 20th century, 1940s, 1942, June 1942…). The ◀ ▶ buttons, or the left and right arrow keys, go to the previous or next one. The breadcrumbs above the title go back out to any larger period.
- **Zoom one level at a time**: the zoom buttons are named after the level they go to (for example "− Decade" and "+ Month"). The up and down arrow keys do the same. The row of smaller periods under the title counts events starting in each period; click one to go into it.
- **Detail**: move the slider left to focus on major events or right to show more specific ones. The five levels are saved in the URL. Counts include records hidden at the current scale.
- **Events** opens a panel with two views. Highlights groups selected events by date. All events lets you search and page through every stored record overlapping the visible period and matching the active filters, even when its marker is hidden. Records that started earlier appear last. Select an event to see its details.
- **Pan and zoom freely**: drag the timeline, or scroll or pinch over it. Zooming keeps the point under the pointer fixed. Shift with the left and right arrow keys pans a little.
- **Search** (press `/` to focus it) finds event titles across all stored dates. Select a result under Events to open its details and move to its date. You can also enter a date such as `1942`, `4 June 1942`, `1942-06-04`, `44 BCE`, or `66 million years ago`. Larger events, people, topics and periods apply filters. Filters combine, and choosing a larger event or period also zooms to it.
- **Overview**: the strip under the timeline counts event start dates across a wider stretch of time around the view, with the current view highlighted. Drag the middle of the highlighted window to pan; drag either edge handle to resize the visible range while keeping the opposite edge fixed. Clicking elsewhere recenters it. The arrow keys pan when the strip is focused and resize when a handle is focused.
- **Details**: click an event to see its date or range, description, people, topics, the larger events it belongs to (and why), and links to its sources. Links in the details panel apply filters.
- The Explore sidebar moves from the universe to Earth & life, Human history and Modern history (1800 to today). On small screens, open the sidebar with the menu button.
- **History by country** combines with subject filters. For example, select American history and Science & technology to see their intersection. New countries appear as Wikidata links identify them. Text and larger events supplement these links. Coverage varies and some matches may be approximate.
- **Live search** shows saved matches first. After a pause, searches of 3–100 characters containing letters are sent to Wikidata for suggestions. Date jumps, email-like input and URLs with a scheme stay local to the app. Turn off live suggestions under **Sources & data** to keep all searches on the timeline server.
- Select **Load dates** to open a subject on its own. This clears earlier filters, fetches the selected item's dated statements and combines them with linked events already on the timeline. Results use the automatic cache. Some items have no usable dates.
- Focus Search for broad suggestions. Try `america`, `US` or `United States` for American history, then `american civ` for the American Civil War.
- Use the header buttons to switch between light and dark themes or open the navigation help. Sources & data in the footer shows attribution and sync information.
- The current view and filters are kept in the address bar, so a link reopens the same view.

### Organizing by periods

The **Organize by** control switches between calendar sections, geological time, archaeology, historical eras, dynasties, and civilizations or empires. Switching modes or regions preserves the current view and event filters. Region selections affect navigation labels only; they do not geographically filter events. Selections are stored in the shareable URL.

Named periods appear above the event area. Overlapping periods occupy separate rows, including overlaps within one region. Click a section or use **Go to a period** to zoom to it. Geological navigation has parent breadcrumbs and selectable eon, era, period, and epoch levels. Calendar navigation remains available where the catalog has no matching sections. Recognized period records are omitted from event markers in named-period modes; event counts still include those database records.

The bundled catalog is a selected set of chronologies, not exhaustive coverage of every region or scholarly interpretation. Its boundaries are approximate, and sources sometimes use different dates for similarly named periods. Sources:

- Geological names and numerical boundaries: [International Chronostratigraphic Chart, 2026/06](https://stratigraphy.org/ICSchart/ChronostratChart2026-06.pdf), © International Commission on Stratigraphy, 2026. [Chart data](https://github.com/i-c-stratigraphy/chart) licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Cohen, K.M., Harper, D.A.T., Gibbard, P.L. & Car, N. (2025, updated). *The ICS international chronostratigraphic chart this decade*. Episodes 48, 105–115. Numerical uncertainties and stage-level subdivisions are omitted. Geological Ma boundaries are mapped to day numbers relative to 1950; the present-day boundary follows the current year.
- England: [Historic England's full archaeological and cultural period lists](https://historicengland.org.uk/listing/the-list/historic-periods). The detailed list is used where introductory ranges differ.
- China and Japan: The Metropolitan Museum of Art's [China chronology](https://www.metmuseum.org/it/toah/hd/chem/hd_chem.htm), [Japan chronology](https://www.metmuseum.org/es/toah/hd/jaru/hd_jaru.htm), and [Neolithic China](https://www.metmuseum.org/de/essays/neolithic-period-in-china). Dates follow these named sources, including their conventions for dynastic transitions; Japan's catalog currently stops at Showa.
- Western and central European archaeology: [The Met's regional chronology](https://www.metmuseum.org/toah/ht/04/euw.html).
- Selected European eras and civilizations/empires: the project's existing Wikidata records (CC0), with item links retained in the period catalog.

The historical dates were cross-checked against [PeriodO](https://perio.do/en/) ([public domain](https://perio.do/license/)), including Historic England Periods, CHGIS and Japanese and European chronologies. Boundaries follow the sources above where conventions differ. For example, The Met dates the Edo period from 1615, while [another chronology](https://n2t.net/ark:/99152/p09g7562t74) uses 1603.

The catalog and its overlap rules live in `web/periods.js`; adding a period requires a source, region, and date bounds. It does not modify imported events or the starter database.

Biological origin and range markers also depend on taxonomic breadth. When the stored Wikidata description identifies a rank, species and genera recede at closer zoom levels than orders, classes or domains. Very wide views omit narrow taxa even if there is spare screen space; zooming in restores them. Topic filters retain this rule, while explicit subject filters bypass it. These are display heuristics, not scientific measures of importance; unranked clades are not assigned an invented rank. Taxon records remain in counts, overview density and event details.

### Core milestones

`data/milestones.json` adds 53 sourced milestones, about 22 KB in total. It loads automatically into new and existing databases. Sources include NASA, the European Space Agency, the Natural History Museum, ASU's Institute of Human Origins, the US National Park Service, Getty, the Metropolitan Museum of Art, UNESCO, English Heritage and the British Library. Each entry links to its source. Descriptions are original summaries. Approximate dates are labeled accordingly and ages are positioned relative to 1950. A single marker can represent a gradual development. Known matching Wikidata point records are merged conservatively by explicit title aliases and compatible dates.

Each milestone has a `scope_years` display range. Local archaeological evidence recedes before broad evolutionary or planetary changes. Scores decline beyond that range, and markers disappear beyond eight times it, returning when zoomed in. Topic filters retain this visibility rule. Explicit subject filters bypass it. The records remain available in counts, density and details.

### Fetching as you zoom

For views up to 400 years wide from 800 BCE onward, the server downloads missing Wikipedia year pages for up to six decades nearest the center. The timeline refreshes while downloads run.

For earlier dates or wider views, `wikitimeline/chronologies.py` selects up to two overlapping Wikipedia pages near the visible center. The index covers cosmic history, early galaxies, open clusters, geology, evolution, prehistory, ancient and medieval history and modern centuries. The server caches dated entries with revision links and attribution. It skips unrecognized dates and leaves gaps where no source provides an event. Close views prefer available year pages over summary entries from the same year.

Ages use 1950 as the reference year. Cosmic elapsed times use the timeline’s 13.787-billion-year Big Bang estimate. Approximate early dates and ranges are labeled in the details. Exact title and date matches and selected aliases with compatible dates share a marker and retain their sources.

The server first downloads missing year pages in batches of up to ten, parses them, and makes their entries available. It then resolves their article links to Wikidata items and derives people, parent relationships, topics, and rankings. Up to 12 linked non-human items per decade with start or end dates and at least 20 Wikipedia language editions are imported for additional events. This is not restricted to wars and battles.

While the tab is visible, WikiTimeline loads nearby periods one batch at a time. It downloads the visible selection first, then works outward from the center, skipping saved pages. Wider and earlier views use overlapping or neighboring indexed timelines. Nearby year pages are ready to browse before their Wikidata links are processed. Linking starts when you visit those years. Changing the view replaces queued background work. A batch already running can finish.

Turn off **Load nearby periods** in **Sources & data** to fetch only what you visit. This setting is saved in the browser. Background loading pauses when the automatic cache reaches 80% of its budget, after a fetch error, or when no nearby sources remain. Offline mode disables all downloads.

Visible downloads take priority between batches of up to 50 article links or linked items. Stored pages marked as unlinked are reused after an interruption.

Completed downloads use cached data on later visits. Automatic downloads have a 50 MiB retained-payload budget, adjustable with `serve --cache-mb 25`. Older automatically fetched sources and unused metadata are evicted and can be fetched again. The bundled foundation, existing databases and deliberate CLI imports are protected; importing an already cached year pins it. The budget includes source text and metadata estimates, but excludes SQLite indexes, free pages and saved imports. In-progress batches may temporarily exceed it; SQLite reuses freed space rather than shrinking the file on each eviction. Exporting a starter snapshot intentionally includes all retained content as permanent data. A failed download becomes eligible for retry after ten minutes when requested again. Fetching time depends on the amount of linking work and Wikimedia responses.

All views start with stored data. Live fetching uses indexed pages because earlier live Wikidata date-range searches took 30 to 60 seconds or timed out.

To serve only what is stored:

```text
py timeline.py serve --offline
```

## Import more events

To save the 14 indexed Wikipedia timelines locally for offline browsing, run `py timeline.py import --timelines` while connected. This also protects previously cached timelines from eviction. Add `--refresh` to fetch them again. The command keeps the bundled starter file unchanged.

Use imports to fill periods ahead of time or add Wikidata items that year pages do not link to. Imports replace records by event ID. Already recorded year pages are skipped unless `--refresh` is passed; use `sync` to check active sources for edits.

```text
py timeline.py import --years 1914..1918 --parts-of Q361
```

This imports the English Wikipedia year pages for 1914 to 1918, World War I (`Q361`), and items linked as its parts up to three levels deep with at least 8 Wikimedia sitelinks. This query counts sitelinks across Wikimedia projects, not only Wikipedia editions.

Options:

| Option | Meaning |
| --- | --- |
| `--years 1914..1918 1066 "44 BC" "AD 79"` | Wikipedia year pages to parse. Ranges use `..`. |
| `--items Q8676 Q6534` | Individual Wikidata items to import (for example American Civil War, French Revolution). |
| `--parts-of Q361` | Import every item that is part of this event, up to three levels deep. |
| `--min-part-sitelinks 8` | Minimum total Wikimedia sitelinks for items found by `--parts-of`. |
| `--refresh` | Fetch requested timelines and year pages again, including year pages recorded as missing or redirected. |
| `--people-min-sitelinks 70` / `--max-people 100` | After importing, also import birth, death, office and award events for the most widely covered people linked from the new events. Use `--max-people 0` to skip this. |

Find a Wikidata ID by opening the item on wikidata.org. It is the `Q` number in the address.

To see what the database contains:

```text
py timeline.py stats
```

### Wikimedia requests

The default User-Agent links to the project and its maintainer. For a public deployment, set `WIKITIMELINE_USER_AGENT` to include your own contact URL following [Wikimedia’s policy](https://foundation.wikimedia.org/wiki/Policy:Wikimedia_Foundation_User-Agent_Policy). The client spaces requests 6.5 seconds apart by default. Setting `WIKITIMELINE_USER_AGENT` changes that interval to 0.35 seconds. A custom User-Agent does not guarantee a particular server quota or import speed.

In PowerShell:

```powershell
$env:WIKITIMELINE_USER_AGENT = 'WikiTimeline/0.1 (https://example.org/your-page)'
```

In a POSIX shell:

```sh
export WIKITIMELINE_USER_AGENT='WikiTimeline/0.1 (https://example.org/your-page)'
```

Transient failures are retried up to five attempts. The urllib client honors numeric `Retry-After` values; the curl fallback does not read that header. Without a supplied delay, HTTP 429 waits 65 seconds and other transient failures use exponential backoff capped at 60 seconds.

If Python cannot verify a TLS certificate, the client falls back to the system `curl` with certificate verification enabled. Its certificate store depends on the installed curl build.

### Maintenance commands

- `py timeline.py --database path/to/events.db stats` selects a database. Place the global `--database` option before the command.
- `py timeline.py rebuild` recomputes derived relationships, topics, scores, and duplicate merges from stored data without fetching sources.
- `py timeline.py reprocess` parses stored documents for active sources again. It can fetch missing linked metadata; it does not restore raw documents omitted from the starter dataset.
- `py timeline.py export-starter` writes the current database to `data/starter.json.gz`, replacing that file. Raw source documents and sync state are excluded.

Use `py timeline.py --help` or `py timeline.py <command> --help` for the available options.

## Keep it up to date

```text
py timeline.py sync
```

The sync:

1. Checks active Wikipedia timelines and year pages, active imported Wikidata items, and linked-item metadata for revision changes, in batches of up to 50.
2. Queues only the sources that changed, were deleted, or were redirected or merged.
3. Re-fetches and reprocesses each changed source. Events that disappeared from the source are deleted, and new ones are added under their stable IDs.
4. Refreshes metadata for linked items whose Wikidata entry changed, then recomputes rankings, topics, people, parent events and duplicate merges.

Progress is saved after each check batch and completed queue item. A later `sync` resumes an interrupted run. Its check offset is applied to a newly assembled source list, so changing the tracked sources between runs can affect what gets checked. Sources & data in the app footer shows the last successful sync.

### Scheduling the sync

On Windows, create a daily 03:00 task in Task Scheduler. Set the program to your Python executable, the arguments to `timeline.py sync`, and **Start in** to the absolute project directory.

On macOS or Linux, add a line like this with `crontab -e`:

```
0 3 * * * cd /path/to/wiki-timeline && python3 timeline.py sync >> data/sync.log 2>&1
```

The app can keep running while a sync is in progress. It reads the database in read-only mode, and SQLite's write-ahead log keeps the two out of each other's way.

## Deploy as a website

Deploy as a Python or Docker web service with persistent storage for SQLite. Static hosting such as GitHub Pages cannot run the database-backed API.

Server settings:

| Variable | Default | Meaning |
| --- | --- | --- |
| `PORT` | `8000` | Port to listen on |
| `HOST` | `127.0.0.1` (`0.0.0.0` in Docker) | Interface to listen on. Use `0.0.0.0` on a server. |
| `WIKITIMELINE_DATABASE` | `data/wikitimeline.db` (`/data/wikitimeline.db` in Docker) | Where the database lives. Point it at persistent storage. |
| `WIKITIMELINE_USER_AGENT` | Project and maintainer URLs | Identify your installation to Wikimedia, e.g. `WikiTimeline/0.1 (https://your-site.example)`. |

On first start, the server loads a small set of anchors. Opening a view starts the automatic downloads.

### With Docker

```text
docker build -t wikitimeline .
docker run -p 8000:8000 -v wikitimeline-data:/data wikitimeline
```

The `/data` volume keeps the database, including synced updates and extra imports, across restarts and redeploys. Without a persistent volume the site still works, but it falls back to the starter dataset each time the container is replaced.

Run imports and syncs against the same volume, for example nightly through your host's cron or scheduled-job feature:

```text
docker run --rm -v wikitimeline-data:/data wikitimeline python timeline.py sync
```

### Without Docker

```text
py timeline.py serve --host 0.0.0.0 --port 8000 --quiet
```

Put it behind your host's HTTPS proxy (most platforms provide one). The server uses gzip compression, ETags for static files, a strict Content Security Policy and health checks at `/healthz`. Offline API responses and individual event and label lookups are cacheable for 60 seconds. Live lists and counts refresh as data arrives. The page uses relative URLs. To host it beneath a URL prefix, configure the proxy to strip that prefix before forwarding static-file and API requests.

Web queries read from SQLite. A background worker handles live imports, including selected search results.

## What data is included

The full offline snapshot was built with `py timeline.py build-starter --force` and contains:

- **5,289 stored records** (5,150 distinct events after 139 merges in the snapshot), from **13.787 billion years ago** (the Big Bang) to **2023**.
- **2,123 entries from 10 English Wikipedia year pages:** 44 BC, 1066, 1939, 1940, 1941, 1942, 1943, 1944, 1945 and 1969. Six entries were skipped because their dates could not be resolved with confidence.
- **3,166 events from 878 Wikidata items:**
  - 74 hand-picked anchors across all of time: the Big Bang, recombination, the formation of Earth and the Moon, the geologic eons, eras and periods, mass extinctions, the Neolithic Revolution, the Bronze and Iron Ages, ancient empires and dynasties, the Middle Ages and Renaissance, major wars and revolutions, the Moon landing, the fall of the Berlin Wall, September 11 and COVID-19.
  - 704 items that are part of World War II (battles, campaigns, operations and theatres selected with a minimum of 8 Wikimedia sitelinks).
  - The 100 most widely covered people linked from those events, with their births, deaths, offices, marriages and awards.
- Topics range from War & conflict (about 1,950 events), Lives (about 1,400) and Politics & government (about 1,300) to Culture & arts, Empires & eras, Science & technology, Disasters & disease, Economy, Religion, Space & astronomy, Earth & life, and Sports.

The densest period is 1939–1945. Zooming into any month there reveals many more events than the overview shows.

To import year pages from 800 BC through 2025 ahead of time, run the command below. Coverage is uneven, and some titles redirect or lack a usable Events section. Recorded pages are skipped on subsequent runs unless `--refresh` is passed. Import duration depends on network responses, request pacing, and linked metadata; an interruption during linking may require a refresh.

```text
py timeline.py import --years 800BC..2025 --max-people 300
```

To rebuild the starter dataset from live data (this replaces your local database):

```text
py timeline.py build-starter --force
```

## How it works

### Pipeline

```
Wikipedia pages ───────► rule-based wikitext parser ─┐
                                                     ├─► SQLite (events, links, sources) ─► derived tables ─► web API ─► browser
Wikidata items ───────► rule-based statement mapper ─┘                                       (people, topics,
                                                                                              parents, scores,
                                                                                              duplicates)
```

| File | Role |
| --- | --- |
| `timeline.py` | Command line: `serve`, `import`, `sync`, `stats`, `load-starter`, `build-starter`, `export-starter`, `rebuild`, `reprocess` |
| `wikitimeline/wikimedia.py` | HTTP client for the Wikidata API, the Wikipedia API and the Wikidata Query Service, with pacing and retries |
| `wikitimeline/wikidata_events.py` | Rules that turn Wikidata statements into events |
| `wikitimeline/yearpages.py` and `wikitext.py` | Parser for the Events sections of Wikipedia year pages |
| `wikitimeline/timescale.py` | Day numbers, calendars, date precision and date formatting |
| `wikitimeline/database.py` | Schema and writes |
| `wikitimeline/importer.py` | Orchestrates imports |
| `wikitimeline/live.py` | Fetches timelines and decades in the background |
| `wikitimeline/chronologies.py` | Source index and parsers for timeline articles and astronomical tables |
| `wikitimeline/derive.py` and `classify.py` | People, parent events, topics, ranking and duplicate merging |
| `wikitimeline/sync.py` | Incremental, resumable sync |
| `wikitimeline/server.py` | JSON API and static file server |
| `web/` | The timeline interface (plain HTML, CSS and JavaScript) |
| `tests/` | Unit tests (`py -m unittest discover -s tests -t .`) |

### Representing time

Every date is stored as an integer **day number**: days since 1 January 1970 on the proleptic Gregorian calendar. A 64-bit integer covers the Big Bang (about -5 trillion) and the present with day precision, and JavaScript numbers hold such integers exactly, so the browser can position deep-time and modern events on the same axis. Calendar conversion uses integer arithmetic (Howard Hinnant's civil-date algorithms) and never uses JavaScript `Date` for historical dates.

Alongside the day numbers, each event keeps the original year, month, day, **precision** and **calendar**. The interface displays a date at the precision it was recorded with: `1942`, `June 1942`, `4 June 1942`, `17th century`, `10th millennium BCE`, or `66 million years ago`. Wikidata dates recorded in the Julian calendar are converted with the Julian calendar and labelled as such. BCE years follow the historical convention with no year zero.

Coarse dates are stored as windows: a year-precision date covers the whole year. Overlap counts include that window, but point selection uses its start day, so an entry recorded only as `1942` can be counted without appearing in a view confined to June 1942.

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

Relationships come from Wikidata properties: **part of** (P361) and **conflict** (P607) form the parent graph; **participant** (P710) and **participant in** (P1344) link people; and **instance of** (P31) supplies topic classifications. The parent graph does not distinguish P361 from P607, so these relationships can include items that are not events.

### Interpreting Wikipedia year pages

Only the level-2 `Events` section is read. For each bullet:

- The year comes from the page title (`1942`, `44 BC`, `AD 79`).
- The month comes from the entry's own date (`[[June 4]]`, `4 June`, `[[June 4]]–[[June 7|7]]`). If the entry has no date, it comes from the month heading.
- Nested bullets inherit the date of their parent bullet.
- An entry with no date and no month heading (for example under "Date unknown" or "By place") gets year precision.
- Entries are **skipped** when the date cannot be resolved with confidence: the entry date contradicts the month heading, the day does not exist (June 31), or the date is followed by something other than a separator (such as a list of several dates).
- The text, up to ten non-date article links, the section, the page revision and a link back to the page are kept. On pages that declare the convention, the `WWII:` prefix links the entry to World War II.
- Years before 1583 are interpreted in the Julian calendar, as Wikipedia does for those pages.

### Stable IDs and duplicates

- A Wikidata event's ID is the item plus the role (`wikidata:Q362:span`). A qualifier event uses the statement's own GUID plus the qualifier (`wikidata:Q8016$…:P580`), so one item can produce many events with stable IDs.
- A year-page entry's ID is the page, its date, its first linked article and an occurrence number (`enwiki:1942:1942-06-04:battle-of-midway:1`). Without a linked article, the anchor comes from the first six words. IDs can change when the date, first link, fallback text, or occurrence order changes. An article URL alone is not an event ID.
- When a source is fetched and processed again, rows are replaced by ID and entries missing from that source are deleted.
- Equivalent Wikidata statements with matching subjects, event kinds, linked objects, calendars, and exact day bounds share one canonical event. Significant-event references can merge into the referenced event; an explicitly matching birth or death can merge into the person’s lifecycle event. Other people’s deaths, funerals, different offices, conflicting dates, and coarse dates remain separate. Original records and source attribution stay available in “Also described”; old event links resolve to the canonical record. Existing databases refresh derived data once on the next server start.
- A year-page entry can merge into a Wikidata event when it links that item's article and both start dates match at day precision. Launches also require launch wording. A Wikipedia range requires a matching Wikidata range endpoint. A single-day entry does not check the candidate's endpoint, so it can merge into a longer span. Its text remains in the details panel under "Also described".

### Ranking: what is shown at each zoom level

Each event gets a deterministic base score:

- **Coverage**: `10 × log2(1 + number of Wikipedia language editions)` of the event's item. For a year-page entry, the item is the first linked article that is not a place (so linking "Germany" does not inflate an entry), minus 8 because an entry describes part of a topic rather than the whole.
- **Kind adjustment**: spans +2; formation −2; publication and similar −4; births and deaths −12; taking office −16; leaving office or receiving an award −20; marriages −22.

When a filter is active, a context bonus is added before choosing what to show:

- Larger event: +40 for the event itself, +12 for direct parts, +8 for parts of parts, +4 deeper. Relationships supported only by a year-page prefix receive −8 instead.
- Person: +14 if they are the subject, +8 if a participant, +2 if they are only linked from the text.
- Topic: +6 if it is the event's primary topic.

The query adjusts that base score to the **visible** time scale, independently of the extra area fetched for panning. This is a display heuristic, not an objective measure of importance:

- Each event has a maximum visible span. At Balanced, a world war can appear across 20,000 years, a battle across 500 and a personal award across one. Strong parent relationships narrow the range of nested events. Topic filters keep these thresholds. Person, parent and period filters bypass them.
- Detail scales these limits by 0.125, 0.35, 1, 3 or 8. For unfiltered views at or above one million years times that factor, the last 100,000 years share a **Recent history** zoom target.
- Ranking uses event type, duration, taxonomic breadth, curated ranges, direct ancestry and language coverage. Year-page scores use 55% of the linked score plus 12. Significant transitions receive a bonus. Repeated events of the same kind involving the same subject lose up to 36 points. Explicit subject filters disable this penalty.
- Scores decline by 22 points per factor of ten beyond the preferred range. Spans much longer than the view also lose priority. Focused filters bypass these score reductions.
- Calendar-year and century articles are omitted from event candidates. Counts still describe stored records.

After applying filters, the server selects points by start day and longer spans by overlap. The browser requests a margin for panning and two to ten point candidates per bucket depending on Detail, targeting about one bucket per 115 pixels. Bucket widths snap to powers of two days on an absolute grid. Each bucket prioritizes the best candidate from each of four subdivisions before taking additional candidates by score, giving different dates a chance to appear. Up to 60 longer spans are returned separately. Spans shorter than 1.2% of the visible interval become point markers.

The browser groups highlights within 12 pixels into clickable zoom targets (except at spans of 14 days or less). It places labels in priority order, reusing their previous lanes where possible. Markers without room appear on the axis. Labels rise from the axis on arrival and retract on departure. Layout changes glide between positions with attached stems; timeline coordinates follow panning and zooming directly. Reduced-motion settings skip these animations.

### Topics

Topics come from fixed keyword rules applied to the English labels of each item's "instance of" classes (for example a class label containing "battle" means War & conflict). Year-page entries take topics from their linked, non-place articles. Births, deaths, marriages and awards are grouped under Lives.

The **Go to a period…** button opens a searchable panel with date ranges, grouped by geological level or region. It respects the current organization and region selections.

## License and attribution

WikiTimeline’s original software and documentation are available under the [MIT License](LICENSE), © 2026 siddarth-t. Third-party content retains its own terms.

- **Wikidata** structured data is available under [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/). Each Wikidata event links to its item.
- **English Wikipedia** text and adapted titles from year pages and timelines are licensed under [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/). WikiTimeline removes wiki markup, extracts dates and sometimes shortens or rewrites titles. When sharing this text, credit the contributors through the article links, preserve the license and change notices, and share adaptations under CC BY-SA 4.0.
- **Geological boundaries** are adapted from the International Commission on Stratigraphy’s [CC BY 4.0 data](https://github.com/i-c-stratigraphy/chart). See [period sources and changes](#organizing-by-periods) for the full attribution and other historical references.
- **Milestones** are original factual summaries. [The catalog](data/milestones.json) identifies each reference. Rights in the linked material remain with its respective owners.

Starter files include an `attribution` section. When redistributing a snapshot or database, keep the source and license fields with the records, including merged entries. For Wikipedia events, `source_url` links to the article and its author history, `article_url` identifies the exact revision and `description_license` covers both the text and adapted title.

WikiTimeline is an independent project. It is not affiliated with or endorsed by the Wikimedia Foundation, and it does not use Wikipedia or Wikidata logos or branding.

## Tests

```text
py -m unittest discover -s tests -t .
```

The browser navigation tests use Node.js (development only, no packages):

```text
node --test tests/test_navigation.cjs
```

## Limitations

- **Coverage varies.** The index covers selected reference pages. Some periods have very few dated events, and many early year pages redirect to decade pages that are not parsed.
- **Uncached decades take time to fetch.** Entries appear before linking finishes, and subsequent linking can take several minutes. Request pacing and Wikimedia response times affect both stages.
- **Rule-based parsing is conservative.** Entries in unusual formats (several dates in one bullet, "circa" dates at the start, year pages that redirect to a decade page) are skipped or kept at month or year precision rather than guessed. Each import prints how many entries it skipped.
- **Relationships from links are approximate.** A dated parent may match with up to 366 days of slack on either side. Page prefixes can also supply relationships. An article mentioned in passing can therefore become a parent. People linked from entry text are labelled "linked", not "participant".
- **Duplicate matching depends on article links and dates.** Entries with different start dates or no shared item remain separate. Single-day entries can merge with longer spans sharing their start date, as described above.
- **Topics are keyword rules** over English class labels, so some events get no topic or an imperfect one.
- **Only English** labels, descriptions and Wikipedia pages are used.
- **Years before 1583 on year pages are read as Julian** dates, matching Wikipedia's convention. A page that uses Gregorian dates for those years would be off by a few days.
- **Sync time grows with the data.** Revision checks and changed-source processing share the client's request pacing. Linked metadata also adds to the number of checks.
- **The starter file has no raw source documents** (to stay small), so `reprocess` only covers sources imported or synced locally. `sync` refetches anything that changed.
- **The web server is Python's built-in threaded server.** It suits a personal or modest public site. For heavy traffic, put a caching proxy or CDN in front of it.
- **Not yet tested on a real touch device.** Two-finger pinch is implemented with pointer events but was checked only in a desktop browser.
