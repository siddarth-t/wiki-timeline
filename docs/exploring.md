# Using the timeline

[WikiTimeline](../README.md)

- **Step through periods**: the title above the timeline names the period you are in (Human history, 20th century, 1940s, 1942, June 1942…). The ◀ ▶ buttons, or the left and right arrow keys, go to the previous or next one. The breadcrumbs above the title go back out to any larger period.
- **Zoom one level at a time**: the zoom buttons are named after the level they go to (for example "− Decade" and "+ Month"). The up and down arrow keys do the same. The row of smaller periods under the title counts events starting in each period; click one to go into it.
- **Detail**: move the slider left to focus on major events or right to show more specific ones. The five levels are saved in the URL. Counts include records hidden at the current scale.
- Select a **title** to open details or a **date** to zoom to the range or center a single event among nearby events. A counter like **1/4** shows your position in a group. Select it to advance, wrapping back to the first event.
- The WikiTimeline logo resets the view to human history. Use **Clear all** to remove multiple filters while keeping your current dates.
- **Events** opens a panel with two views. Highlights groups selected events by date. All events lets you search and page through every stored record overlapping the visible period and matching the active filters, even when its marker is hidden. Records that started earlier appear last. Select an event to see its details.
- Drag the timeline to pan, or scroll or pinch to zoom. Double-click empty space to zoom in. Hold Shift while double-clicking empty space to zoom out. Shift with the left and right arrow keys pans a little.
- **Search** (press `/` to focus it) finds event titles across all stored dates. Select a result under Events to open its details and move to its date. You can also enter a date such as `today`, `1942`, `4 June 1942`, `1942-06-04`, `44 BCE`, or `66 million years ago`. Larger events, people, topics and periods apply filters. Filters combine, and choosing a larger event or period also zooms to it.
- **Overview**: the strip under the timeline counts event start dates across a wider stretch of time around the view, with the current view highlighted. Drag the middle of the highlighted window to pan; drag either edge handle to resize the visible range while keeping the opposite edge fixed. Clicking elsewhere recenters it. The arrow keys pan when the strip is focused and resize when a handle is focused.
- Timeline markers use compact labels based on event types, headings, linked articles and wording. An ellipsis marks a shortened excerpt. Hover for more text or select the event for the full entry and sources. Labels are generated locally and do not change search or ranking.
- **Details**: click an event to see its date or range, description, people, topics, the larger events it belongs to (and why), and links to its sources. Links in the details panel apply filters.
- The Explore sidebar moves from the universe to Earth & life, Human history and Modern history (1800 to today). On small screens, open the sidebar with the menu button.
- **History by country** combines with subject filters. For example, select American history and Science & technology to see their intersection. New countries appear as Wikidata links identify them. Text and larger events supplement these links. Coverage varies and some matches may be approximate.
- **Live search** shows saved matches first. After a pause, searches of 3–100 characters containing letters are sent to Wikidata for suggestions. Date jumps, email-like input and URLs with a scheme stay local to the app. Turn off live suggestions under **Sources & data** to keep all searches on the timeline server.
- Select **Load dates** to open a subject on its own. This clears earlier filters, fetches the selected item's dated statements and combines them with linked events already on the timeline. Results use the automatic cache. Some items have no usable dates.
- Calendar searches open the requested year, month or day. Dates in the current period run through today.
- Search offers spelling corrections based on saved names when nothing matches. Select a correction to search again.
- Focus Search for broad suggestions. Try `america`, `US` or `United States` for American history, then `american civ` for the American Civil War.
- Use the header buttons to switch between light and dark themes or open the navigation help. Sources & data in the footer shows attribution and sync information.
- The current view and filters are kept in the address bar, so a link reopens the same view.

## Organizing by periods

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

## Core milestones

`data/milestones.json` adds 53 sourced milestones, about 22 KB in total. It loads automatically into new and existing databases. Sources include NASA, the European Space Agency, the Natural History Museum, ASU's Institute of Human Origins, the US National Park Service, Getty, the Metropolitan Museum of Art, UNESCO, English Heritage and the British Library. Each entry links to its source. Descriptions are original summaries. Approximate dates are labeled accordingly and ages are positioned relative to 1950. A single marker can represent a gradual development. Known matching Wikidata point records are merged conservatively by explicit title aliases and compatible dates.

Each milestone has a `scope_years` display range. Local archaeological evidence recedes before broad evolutionary or planetary changes. Scores decline beyond that range, and markers disappear beyond eight times it, returning when zoomed in. Topic filters retain this visibility rule. Explicit subject filters bypass it. The records remain available in counts, density and details.

## Fetching as you zoom

For views up to 400 years wide from 800 BCE onward, the server downloads missing Wikipedia year pages for up to six decades nearest the center. The timeline refreshes while downloads run.

For earlier dates or wider views, `wikitimeline/chronologies.py` selects up to two overlapping Wikipedia pages near the visible center. The index covers cosmic history, early galaxies, open clusters, geology, evolution, prehistory, ancient and medieval history and modern centuries. The server caches dated entries with revision links and attribution. It skips unrecognized dates and leaves gaps where no source provides an event. Close views prefer available year pages over summary entries from the same year.

Ages use 1950 as the reference year. Cosmic elapsed times use the timeline’s 13.787-billion-year Big Bang estimate. Approximate early dates and ranges are labeled in the details. Exact title and date matches and selected aliases with compatible dates share a marker and retain their sources.

The server first downloads missing year pages in batches of up to ten, parses them, and makes their entries available. It then resolves their article links to Wikidata items and derives people, parent relationships, topics, and rankings. Up to 12 linked non-human items per decade with start or end dates and at least 20 Wikipedia language editions are imported for additional events. This is not restricted to wars and battles.

While the tab is visible, WikiTimeline loads nearby periods one batch at a time. It downloads the visible selection first, then works outward from the center, skipping saved pages. Wider and earlier views use overlapping or neighboring indexed timelines. Nearby year pages are ready to browse before their Wikidata links are processed. Linking starts when you visit those years. Changing the view replaces that tab’s nearby work. Tabs share downloads for the same dates. A batch already running can finish.

Turn off **Load nearby periods** in **Sources & data** to fetch only what you visit. This setting is saved in the browser. Background loading pauses when the automatic cache reaches 80% of its budget, after a fetch error, or when no nearby sources remain. Offline mode disables all downloads.

Visible downloads take priority between batches of up to 50 article links or linked items. Stored pages marked as unlinked are reused after an interruption.

Completed downloads use cached data on later visits. Automatic downloads have a 50 MiB retained-payload budget, adjustable with `serve --cache-mb 25`. Older automatically fetched sources and unused metadata are evicted and can be fetched again. The bundled foundation, existing databases and deliberate CLI imports are protected; importing an already cached year pins it. The budget includes source text and metadata estimates, but excludes SQLite indexes, free pages and saved imports. In-progress batches may temporarily exceed it; SQLite reuses freed space rather than shrinking the file on each eviction. Exporting a starter snapshot intentionally includes all retained content as permanent data. A failed download becomes eligible for retry after ten minutes when requested again. Fetching time depends on the amount of linking work and Wikimedia responses.

All views start with stored data. When the status changes to “linking to Wikidata”, downloaded events are already available while the app matches people, articles and topics. Live fetching uses indexed pages because earlier live Wikidata date-range searches took 30 to 60 seconds or timed out.

To serve only what is stored:

```text
py timeline.py serve --offline
```
