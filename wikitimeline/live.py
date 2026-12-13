import threading
import time
from datetime import datetime, timezone

from . import cache, chronologies, database, derive, importer, timescale, wikimedia, yearpages

YEARS_PER_TILE = 10
EARLIEST_YEAR_PAGE = -800
WIDEST_VIEW_YEARS = 400
TILES_PER_VIEW = 6
QUEUE_LIMIT = 24
RETRY_AFTER_SECONDS = 600
LINKED_EVENT_MIN_SITELINKS = 20
LINKED_EVENTS_PER_TILE = 12
UNLINKED = "unlinked"


def current_year():
    return datetime.now(timezone.utc).year


def year_at(day):
    return timescale.gregorian_from_days(int(day))[0]


def tiles_for_view(start_day, end_day, last_year):
    first, last = year_at(start_day), year_at(end_day)
    if last - first > WIDEST_VIEW_YEARS:
        return []
    first = max(first, timescale.astronomical_year(EARLIEST_YEAR_PAGE))
    last = min(last, last_year)
    if first > last:
        return []
    middle = (first + last) / 2
    starts = range(first // YEARS_PER_TILE * YEARS_PER_TILE, last + 1, YEARS_PER_TILE)
    return sorted(starts, key=lambda start: (abs(start + YEARS_PER_TILE / 2 - middle), start))[:TILES_PER_VIEW]


def tile_titles(tile, last_year):
    if isinstance(tile, str):
        return [tile]
    years = range(max(tile, timescale.astronomical_year(EARLIEST_YEAR_PAGE)), min(tile + YEARS_PER_TILE - 1, last_year) + 1)
    return [yearpages.year_page_title(timescale.historical_year(year)) for year in years]


def title_statuses(connection, titles):
    placeholders = ", ".join("?" for _ in titles)
    return {row[0]: row[1] for row in connection.execute(
        f"SELECT identifier, status FROM sources WHERE kind = 'enwiki_year' AND identifier IN ({placeholders})", titles,
    )}


def unlinked_pages(connection, titles):
    placeholders = ", ".join("?" for _ in titles)
    return {row[0]: (row[1], row[2]) for row in connection.execute(
        f"""SELECT sources.identifier, sources.revision, source_documents.content FROM sources
            JOIN source_documents ON source_documents.source_key = sources.source_key
            WHERE sources.kind = 'enwiki_year' AND sources.status = ? AND sources.identifier IN ({placeholders})""",
        (UNLINKED, *titles),
    )}


def ignore(*_):
    pass


def mark_pages(connection, titles, status):
    with connection:
        connection.executemany(
            "UPDATE sources SET status = ? WHERE source_key = ?", [(status, f"enwiki:{title}") for title in titles],
        )


def download_stage(client, connection, titles, job):
    statuses = title_statuses(connection, titles)
    pages = importer.fetch_year_pages(client, connection, [title for title in titles if title not in statuses], ignore)
    if pages:
        cached = database.cached_title_qids(connection, importer.year_page_links(pages))
        for title, (revision, wikitext) in pages.items():
            importer.store_year_page(connection, title, revision, wikitext, cached, ignore)
        mark_pages(connection, pages, UNLINKED)
        derive.rebuild_derived(connection, ignore)
    job["stored"] = len(pages)
    return bool(unlinked_pages(connection, titles))


def link_stage(client, connection, titles, job):
    pages = unlinked_pages(connection, titles)
    job["linked"] = importer.link_year_pages(client, connection, pages, ignore)
    mark_pages(connection, pages, UNLINKED)
    derive.rebuild_derived(connection, ignore)
    return True


def linked_events_stage(client, connection, titles, job):
    importer.import_linked_events(client, connection, job.get("linked", set()), LINKED_EVENT_MIN_SITELINKS, LINKED_EVENTS_PER_TILE, ignore)
    return True


def finish_stage(client, connection, titles, job):
    importer.ensure_ancestors(client, connection, ignore, rounds=2, starting=job.get("linked", set()))
    importer.ensure_class_labels(client, connection, ignore)
    derive.rebuild_derived(connection, ignore)
    mark_pages(connection, unlinked_pages(connection, titles), "active")
    return True


STAGES = (download_stage, link_stage, linked_events_stage, finish_stage)


class LiveFetcher:
    def __init__(self, database_path, log=print, client_factory=wikimedia.WikimediaClient, stages=STAGES, cache_bytes=cache.DEFAULT_BYTES):
        self.database_path = database_path
        self.log = log
        self.client_factory = client_factory
        self.stages = stages
        self.condition = threading.Condition()
        self.jobs = []
        self.active = None
        self.cache_bytes = cache_bytes
        self.accessed = {}
        self.failed_at = {}
        self.thread = None

    def in_progress(self):
        return {job["tile"] for job in self.jobs} | ({self.active} if self.active is not None else set())

    def request(self, connection, start_day, end_day):
        last_year = current_year()
        with self.condition:
            tiles = tiles_for_view(start_day, end_day, last_year)
            tiles.extend(chronologies.sources_for_view(year_at(start_day), year_at(end_day)))
            self.accessed.update({f"enwiki:{title}": time.time() for tile in tiles for title in tile_titles(tile, last_year)})
            busy = self.in_progress()
        pending = []
        new_jobs = []
        for tile in tiles:
            if tile in busy:
                pending.append(tile)
                continue
            if isinstance(tile, str):
                if not connection.execute("SELECT 1 FROM sources WHERE source_key = ?", ("enwiki:" + tile,)).fetchone():
                    new_jobs.append({"tile": tile, "stage": 0})
                continue
            titles = tile_titles(tile, last_year)
            statuses = title_statuses(connection, titles)
            if len(statuses) == len(titles) and UNLINKED not in statuses.values():
                continue
            else:
                new_jobs.append({"tile": tile, "stage": 0 if len(statuses) < len(titles) else 1})
        now = time.monotonic()
        with self.condition:
            busy = self.in_progress()
            new_jobs = [job for job in new_jobs if job["tile"] not in busy
                        and now - self.failed_at.get(job["tile"], -RETRY_AFTER_SECONDS) >= RETRY_AFTER_SECONDS]
            for tile in reversed(pending):
                queued = next((job for job in self.jobs if job["tile"] == tile), None)
                if queued:
                    self.jobs.remove(queued)
                    self.jobs.append(queued)
            self.jobs.extend(reversed(new_jobs))
            del self.jobs[:-QUEUE_LIMIT]
            if self.jobs:
                self.start()
                self.condition.notify()
            return len(set(tiles) & self.in_progress())

    def start(self):
        if self.thread is None:
            self.thread = threading.Thread(target=self.run, name="live-fetch", daemon=True)
            self.thread.start()

    def next_job(self):
        with self.condition:
            while not self.jobs:
                self.condition.wait()
            downloads = [job for job in self.jobs if job["stage"] == 0]
            job = downloads[-1] if downloads else self.jobs[-1]
            self.jobs.remove(job)
            self.active = job["tile"]
            return job

    def run(self):
        connection = database.connect(self.database_path)
        connection.cache_fetch = True
        client = self.client_factory(log=self.log)
        while True:
            job = self.next_job()
            titles = tile_titles(job["tile"], current_year())
            timeline = isinstance(job["tile"], str)
            label = titles[0] if timeline else f"{titles[0]} to {titles[-1]}"
            try:
                if timeline:
                    page = wikimedia.fetch_page_wikitext(client, titles).get(label)
                    if not page:
                        raise ValueError("Missing timeline page")
                    count = chronologies.store(connection, label, *page)
                    derive.rebuild_derived(connection, ignore)
                    self.log(f"Fetched {label} from Wikipedia ({count} entries)")
                    done = True
                else:
                    more = self.stages[job["stage"]](client, connection, titles, job)
                    if job["stage"] == 0:
                        self.log(f"Fetched {label} from Wikipedia ({job.get('stored', 0)} year pages)")
                    job["stage"] += 1
                    done = not more or job["stage"] >= len(self.stages)
                    if done and job["stage"] > 1:
                        self.log(f"Linked {label} to Wikidata")
            except Exception as error:
                self.log(f"Could not fetch {label}: {error}; will retry later")
                done = None
            with self.condition:
                if done is None:
                    self.failed_at[job["tile"]] = time.monotonic()
                elif not done:
                    self.jobs.append(job)
                accessed, self.accessed = self.accessed, {}
                protected = {f"enwiki:{title}" for queued in self.jobs for title in tile_titles(queued["tile"], current_year())}
            try:
                with connection:
                    connection.executemany(
                        "UPDATE live_cache SET last_used = ? WHERE table_name = 'sources' AND record_key = ?",
                        [(at, key) for key, at in accessed.items()],
                    )
                if cache.prune(connection, self.cache_bytes, protected):
                    derive.rebuild_derived(connection, ignore)
            except Exception as error:
                self.log(f"Could not trim the live cache: {error}")
            with self.condition:
                self.active = None
