# Data and ranking

[WikiTimeline](../README.md)

A small catalog of sourced milestones fills gaps in cosmic history, evolution, early technology and civilizations. Events from Wikimedia are extracted with rule-based code, stored in SQLite, and served by Python. The app uses only the Python standard library and plain HTML, CSS, and JavaScript. It needs no API keys or paid services. As visitors zoom in, the server fetches missing timelines and year pages in the background and caches them.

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
- Ranking uses event type, duration, taxonomic breadth, curated ranges, direct ancestry and language coverage. Year-page scores use 55% of the linked score plus 12. Foundings, declarations and breakthroughs receive a bonus. Generic beginnings, tournaments and individual life events lose prominence in wider views. Points dated only to a decade or century appear at that scale or wider. Repeated events of the same kind involving the same subject lose up to 36 points. Explicit subject filters disable this penalty.
- Scores decline by 22 points per factor of ten beyond the preferred range. Spans much longer than the view also lose priority. Focused filters bypass these score reductions.
- Calendar-year and century articles are omitted from event candidates. Counts still describe stored records.

After applying filters, the server selects points by start day and longer spans by overlap. Events in view take priority over those in the margin. The browser requests a margin for panning and two to ten point candidates per bucket depending on Detail, targeting about one bucket per 115 pixels. Bucket widths snap to powers of two days on an absolute grid. Each bucket prioritizes the best candidate from each of four subdivisions before taking additional candidates by score, giving different dates a chance to appear. Up to 60 longer spans are returned separately. Spans shorter than 1.2% of the visible interval become point markers.

The browser groups highlights within 12 pixels into clickable zoom targets (except at spans of 14 days or less). It places labels in priority order, reusing their previous lanes where possible. Markers without room appear on the axis. Labels rise from the axis on arrival and retract on departure. Layout changes glide between positions with attached stems; timeline coordinates follow panning and zooming directly. Reduced-motion settings skip these animations.

### Topics

Topics come from fixed keyword rules applied to the English labels of each item's "instance of" classes (for example a class label containing "battle" means War & conflict). Matches start at word boundaries, so “revolution” does not match “evolution”. Space missions also appear under Science & technology. Aircraft incidents and newspaper classification conflicts are handled separately. Year-page entries take topics from their linked, non-place articles. Births, deaths, marriages and awards are grouped under Lives.

The **Go to a period…** button opens a searchable panel with date ranges, grouped by geological level or region. It respects the current organization and region selections.

## Limitations

- **Coverage varies.** The index covers selected reference pages. Some periods have very few dated events, and many early year pages redirect to decade pages that are not parsed.
- **Uncached decades take time to fetch.** Entries appear before linking finishes, and subsequent linking can take several minutes. Request pacing and Wikimedia response times affect both stages.
- **Rule-based parsing is conservative.** Entries in unusual formats (several dates in one bullet, "circa" dates at the start, year pages that redirect to a decade page) are skipped or kept at month or year precision rather than guessed. Each import prints how many entries it skipped.
- **Relationships from links are approximate.** A dated parent may match with up to 366 days of slack on either side. Page prefixes can also supply relationships. An article mentioned in passing can therefore become a parent. People linked from entry text are labelled "linked", not "participant".
- **Duplicate matching depends on article links, dates and text.** Year-page entries with matching full text and dates can merge without a shared item. Different accounts of the same event can still appear separately. Single-day entries can merge with longer spans sharing their start date, as described above.
- **Topics are keyword rules** over English class labels, so some events get no topic or an imperfect one.
- **Only English** labels, descriptions and Wikipedia pages are used.
- **Years before 1583 on year pages are read as Julian** dates, matching Wikipedia's convention. A page that uses Gregorian dates for those years would be off by a few days.
- **Sync time grows with the data.** Revision checks and changed-source processing share the client's request pacing. Linked metadata also adds to the number of checks.
- **The starter file has no raw source documents** (to stay small), so `reprocess` only covers sources imported or synced locally. `sync` refetches anything that changed.
- **The web server is Python's built-in threaded server.** It suits a personal or modest public site. For heavy traffic, put a caching proxy or CDN in front of it.
- **Not yet tested on a real touch device.** Two-finger pinch is implemented with pointer events but was checked only in a desktop browser.

## License and attribution

WikiTimeline’s original software and documentation are available under the [MIT License](../LICENSE), © 2026 siddarth-t. Third-party content retains its own terms.

- **Wikidata** structured data is available under [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/). Each Wikidata event links to its item.
- **English Wikipedia** text and adapted titles from year pages and timelines are licensed under [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/). WikiTimeline removes wiki markup, extracts dates and sometimes shortens or rewrites titles. When sharing this text, credit the contributors through the article links, preserve the license and change notices, and share adaptations under CC BY-SA 4.0.
- **Geological boundaries** are adapted from the International Commission on Stratigraphy’s [CC BY 4.0 data](https://github.com/i-c-stratigraphy/chart). See [period sources and changes](exploring.md#organizing-by-periods) for the full attribution and other historical references.
- **Milestones** are original factual summaries. [The catalog](../data/milestones.json) identifies each reference. Rights in the linked material remain with its respective owners.

Starter files include an `attribution` section. When redistributing a snapshot or database, keep the source and license fields with the records, including merged entries. For Wikipedia events, `source_url` links to the article and its author history, `article_url` identifies the exact revision and `description_license` covers both the text and adapted title.

WikiTimeline is an independent project. It is not affiliated with or endorsed by the Wikimedia Foundation, and it does not use Wikipedia or Wikidata logos or branding.
