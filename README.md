<p align="center"><img src="web/icon.svg" width="78" height="78" alt=""></p>

# WikiTimeline

**Zoom from the Big Bang to a single day.** WikiTimeline builds an interactive timeline from Wikipedia and Wikidata. Search for a date, person or event, then open a marker to see its sources.

[Run locally](#run-locally) · [Exploring the timeline](docs/exploring.md) · [How it works](docs/data.md#how-it-works) · [Deployment](docs/deployment.md)

![Six spaceflights in 1969, from Soyuz 4 and 5 docking in January to the Apollo 12 Moon landing in November](docs/spaceflight.svg)

*Illustrated timeline adapted from [1969](https://en.wikipedia.org/w/index.php?title=1969&oldid=1384159437) by English Wikipedia contributors. Event labels shortened under [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/).*

## Run locally

You need Python 3.10 or newer and a web browser. No packages or API keys are required.

On Windows, double-click `Start WikiTimeline.cmd` to open the app in your browser. Keep the terminal open while you browse. Press Ctrl+C to stop the server.

On macOS or Linux, run these commands and open [127.0.0.1:8000](http://127.0.0.1:8000/).

```sh
git clone https://github.com/siddarth-t/wiki-timeline.git
cd wiki-timeline
python3 timeline.py serve
```

The server fetches pages for the dates you’re viewing first, then loads nearby periods in the background. It saves events in SQLite for later visits. To browse offline, start with `python3 timeline.py serve --offline` (`py` on Windows). In offline mode, an empty database starts with the bundled snapshot. Existing databases keep their events.

## Try it

- Press `/` and enter `1969`. Scroll over July to zoom in, or drag either edge of the overview below the timeline.
- Search for `Apollo 11` and choose **Load dates** on a live result to follow that subject. Open an event to check the original article.
- Jump to `44 BCE` or `66 million years ago`. Move **Detail** to the right to show more events.

Live suggestions send eligible searches to Wikidata after a pause. Turn them off in **Sources & data** to keep searches on your server.

## Guides

- [Using the timeline](docs/exploring.md) covers navigation, filters and overlapping periods.
- [Data and ranking](docs/data.md) explains where events come from, how duplicates are merged and which events appear at each scale.
- [Imports and updates](docs/maintenance.md) covers offline snapshots, scheduled syncs and [running tests](docs/maintenance.md#tests).
- [Deployment](docs/deployment.md) covers Docker and Python hosting with persistent storage.

## License and attribution

WikiTimeline’s original software and documentation are available under the [MIT License](LICENSE), © 2026 siddarth-t.

Wikidata uses CC0. English Wikipedia text and adapted titles use CC BY-SA 4.0. Geological boundaries use CC BY 4.0. See [sources, credits and redistribution terms](docs/data.md#license-and-attribution).
