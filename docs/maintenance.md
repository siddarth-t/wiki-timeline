# Imports and updates

[WikiTimeline](../README.md)

Run commands from the project folder. Use `python3` in place of `py` on macOS and Linux.

## Offline snapshots

On a fresh online start, the app loads the anchor items, milestones and linking index into `data/wikitimeline.db`. Opening the timeline brings in Wikipedia pages for the visible dates first. Existing databases keep their events. A fresh `serve --offline` uses the full bundled snapshot (`data/starter.json.gz`). The following command replaces the current database with the full snapshot.

```text
py timeline.py load-starter --replace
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

## Tests

```text
py -m unittest discover -s tests -t .
```

The browser navigation tests use Node.js (development only, no packages):

```text
node --test tests/test_navigation.cjs
```
