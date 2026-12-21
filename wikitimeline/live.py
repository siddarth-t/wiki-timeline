import threading
import time
from concurrent.futures import Future
from datetime import datetime, timezone

from . import cache, chronologies, database, derive, importer, timescale, wikimedia, yearpages
from .discovery import Discovery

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


def nearby_tiles(start_day, end_day, last_year):
    first, last = year_at(start_day), year_at(end_day)
    middle = (first + last) / 2
    earliest = timescale.astronomical_year(EARLIEST_YEAR_PAGE)
    if last >= earliest and first <= last_year and last - first <= WIDEST_VIEW_YEARS:
        decades = range(earliest // YEARS_PER_TILE * YEARS_PER_TILE, last_year + 1, YEARS_PER_TILE)
        return sorted(decades, key=lambda tile: abs(tile + (YEARS_PER_TILE - 1) / 2 - middle))
    first, last = timescale.historical_year(first), timescale.historical_year(last)
    width = max(1, last - first)
    return sorted(
        (title for title, (start, end) in chronologies.SOURCES.items()
         if start <= last + width and end >= first - width),
        key=lambda title: max(0, chronologies.SOURCES[title][0] - middle, middle - chronologies.SOURCES[title][1]),
    )


def next_missing(connection, tiles, last_year, skip):
    saved = {row[0] for row in connection.execute(
        "SELECT identifier FROM sources WHERE kind IN ('enwiki_year', 'enwiki_timeline')"
    )}
    return next((tile for tile in tiles if tile not in skip and
                 any(title not in saved for title in tile_titles(tile, last_year))), None)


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
    # Yield between network batches so new views can download first.
    if "resolved" not in job:
        links = set(importer.year_page_links(unlinked_pages(connection, titles)))
        job["resolved"] = database.cached_title_qids(connection, links)
        job["titles"] = iter(wikimedia.batched(sorted(links - job["resolved"].keys()), 50))
    batch = next(job["titles"], None)
    if batch:
        job["resolved"].update(importer.resolve_titles(client, connection, batch, ignore))
        return None
    if "linked" not in job:
        job["linked"] = {qid for qid in job["resolved"].values() if qid}
        missing = job["linked"] - importer.known_entity_ids(connection, job["linked"])
        job["metadata"] = iter(wikimedia.batched(sorted(missing), 50))
    batch = next(job["metadata"], None)
    if batch:
        importer.ensure_metadata(client, connection, batch, ignore)
        return None
    pages = unlinked_pages(connection, titles)
    title_qids = job.pop("resolved")
    for title, (revision, text) in pages.items():
        importer.store_year_page(connection, title, revision, text, title_qids, ignore)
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
    def __init__(self, database_path, log=print, client_factory=None, stages=STAGES, cache_bytes=cache.DEFAULT_BYTES):
        self.database_path = database_path
        self.log = log
        self.client_factory = client_factory
        self.stages = stages
        self.condition = threading.Condition()
        self.jobs = []
        self.discovery = Discovery()
        self.search_jobs = {}
        self.active = None
        self.downloading = False
        self.views = {}
        self.last_subject = False
        self.download_streak = 0
        self.failures = 0
        self.completed = 0
        self.prefetch_count = 0
        self.prefetch_blocked = None
        self.cache_bytes = cache_bytes
        self.capacity_lock = threading.Lock()
        self.capacity_checked = None
        self.accessed = {}
        self.failed_at = {}
        self.prefetch_resume = 0
        self.resume_downloads = 0
        self.thread = None

    def in_progress(self):
        return {job["tile"] for job in self.jobs} | ({self.active} if self.active is not None else set())

    @property
    def visible(self):
        return {tile for _, tiles in self.views.values() for tile in tiles}

    def request(self, connection, start_day, end_day, nearby=False, viewer=""):
        last_year = current_year()
        with self.condition:
            tiles = tiles_for_view(start_day, end_day, last_year)
            tiles.extend(chronologies.sources_for_view(year_at(start_day), year_at(end_day)))
            now = time.monotonic()
            self.views = {key: view for key, view in self.views.items() if now - view[0] < 45}
            previous = self.views.pop(viewer, None)
            if len(self.views) >= 64:
                del self.views[next(iter(self.views))]
            self.views[viewer] = (now, set(tiles))
            if not nearby or not previous or previous[1] != set(tiles):
                self.jobs = [job for job in self.jobs if not job.get("nearby")
                             or (job.get("viewer", "") in self.views and job.get("viewer", "") != viewer)]
                self.prefetch_blocked = None
            visible = self.visible
            self.jobs = [job for job in self.jobs if job["stage"] or job.get("nearby") or job["tile"] in visible]
            for job in self.jobs:
                if job["tile"] in tiles:
                    job.pop("nearby", None)
            self.accessed.update({f"enwiki:{title}": time.time() for tile in tiles for title in tile_titles(tile, last_year)})
            busy = self.in_progress()
        new_jobs = []
        for tile in tiles:
            if tile in busy:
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
            visible = self.visible
            new_jobs = [job for job in new_jobs if job["tile"] in visible and job["tile"] not in busy
                        and now - self.failed_at.get(job["tile"], -RETRY_AFTER_SECONDS) >= RETRY_AFTER_SECONDS]
            # Preserve earlier visitors' downloads. Polling retries any overflow.
            room = max(0, QUEUE_LIMIT - len(self.jobs))
            self.jobs[:0] = reversed(new_jobs[:room])
            if self.jobs:
                self.start()
                self.condition.notify()
            return len(set(tiles) & self.in_progress()) + max(0, len(new_jobs) - room)

    def linking_only(self, viewer):
        with self.condition:
            tiles = self.views.get(viewer, (0, set()))[1]
            if self.downloading and self.active in tiles:
                return False
            return bool(tiles & self.in_progress()) and not any(
                job["stage"] == 0 and job["tile"] in tiles for job in self.jobs
            )

    def retry_after(self, viewer):
        with self.condition:
            now = time.monotonic()
            tiles = self.views.get(viewer, (0, ()))[1]
            return max(0, max((int(self.failed_at[tile] + RETRY_AFTER_SECONDS - now) + 1
                               for tile in tiles if tile in self.failed_at), default=0))

    def has_prefetch_room(self, connection):
        with self.capacity_lock:
            now = time.monotonic()
            if self.capacity_checked is None or now - self.capacity_checked >= 12:
                self.room = cache.payload_bytes(connection) < self.cache_bytes * 0.8
                self.capacity_checked = now
            return self.room

    def prefetch(self, connection, start_day, end_day, viewer=""):
        last_year = current_year()
        with self.condition:
            if self.downloading or any(job["stage"] == 0 for job in self.jobs):
                return True
            current = self.views.get(viewer)
            visible = self.visible
            if visible == self.prefetch_blocked:
                return False
            if time.monotonic() < self.prefetch_resume:
                return False
            skip = visible | self.in_progress()
        tile = next_missing(connection, nearby_tiles(start_day, end_day, last_year), last_year, skip)
        if tile is None or not self.has_prefetch_room(connection):
            return False
        with self.condition:
            if current != self.views.get(viewer) or tile in self.in_progress() or tile in self.visible:
                return True
            if self.downloading or len(self.jobs) >= QUEUE_LIMIT or any(job["stage"] == 0 for job in self.jobs):
                return True
            self.jobs.insert(0, {"tile": tile, "stage": 0, "nearby": True, "viewer": viewer})
            self.start()
            self.condition.notify()
            return True

    def start(self):
        if self.thread is None:
            self.thread = threading.Thread(target=self.run, name="live-fetch", daemon=True)
            self.thread.start()

    def load_subject(self, qid):
        with self.condition:
            if qid not in self.search_jobs:
                if len(self.search_jobs) >= 4:
                    raise wikimedia.TransientFetchError("Search queue full")
                self.search_jobs[qid] = Future()
                self.start()
                self.condition.notify()
            pending = self.search_jobs[qid]
        pending.result(timeout=60)

    def next_job(self):
        with self.condition:
            while not self.search_jobs:
                delay = self.resume_downloads - time.monotonic()
                if self.jobs and delay <= 0:
                    break
                self.condition.wait(timeout=delay if self.jobs else None)
            if self.search_jobs and (not self.last_subject or not self.jobs or self.resume_downloads > time.monotonic()):
                self.last_subject = True
                return {"subject": next(iter(self.search_jobs))}
            self.last_subject = False
            downloads = [job for job in self.jobs if job["stage"] == 0 and not job.get("nearby")]
            linking = [job for job in self.jobs if job["stage"] > 0]
            if linking and self.download_streak >= 4:
                job = linking[-1]
            else:
                job = downloads[-1] if downloads else self.jobs[-1]
            self.download_streak = self.download_streak + 1 if job["stage"] == 0 else 0
            self.jobs.remove(job)
            self.active = job["tile"]
            self.downloading = job["stage"] == 0
            return job

    def run(self):
        connection = database.connect(self.database_path)
        connection.cache_fetch = True
        client = (self.client_factory(log=self.log) if self.client_factory else
                  wikimedia.WikimediaClient(log=self.log, timeout=18, max_attempts=1))
        while True:
            job = self.next_job()
            if "subject" in job:
                self.import_subject(connection, job["subject"])
                continue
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
                    if more is not None:
                        job["stage"] += 1
                    done = job.get("nearby") or more is False or job["stage"] >= len(self.stages)
                    if done and job["stage"] > 1:
                        self.log(f"Linked {label} to Wikidata")
            except Exception as error:
                self.log(f"Could not fetch {label}: {error}; will retry later")
                done = None
                wait = getattr(error, "wait_seconds", None)
                if wait:
                    self.resume_downloads = time.monotonic() + wait
            with self.condition:
                if done:
                    self.completed += 1
                    self.failed_at.pop(job["tile"], None)
                if done is None:
                    self.failures += 1
                    self.failed_at[job["tile"]] = time.monotonic()
                    if self.downloading:
                        self.prefetch_resume = self.failed_at[job["tile"]] + RETRY_AFTER_SECONDS
                elif job.get("nearby"):
                    self.prefetch_count += 1
                elif not done:
                    self.jobs.insert(0, job)
                accessed, self.accessed = self.accessed, {}
                protected = {f"enwiki:{title}" for queued in self.jobs for title in tile_titles(queued["tile"], current_year())}
                protected.update(f"enwiki:{title}" for tile in self.visible for title in tile_titles(tile, current_year()))
            try:
                with connection:
                    connection.executemany(
                        "UPDATE live_cache SET last_used = ? WHERE table_name = 'sources' AND record_key = ?",
                        [(at, key) for key, at in accessed.items()],
                    )
                if cache.prune(connection, self.cache_bytes, protected):
                    if job.get("nearby"):
                        with self.condition:
                            self.prefetch_blocked = self.visible.copy()
                    derive.rebuild_derived(connection, ignore)
            except Exception as error:
                self.log(f"Could not trim the live cache: {error}")
            with self.capacity_lock:
                self.capacity_checked = None
            with self.condition:
                self.active = None
                self.downloading = False

    def import_subject(self, connection, qid):
        pending = self.search_jobs[qid]
        try:
            self.discovery.load(connection, qid)
            with self.condition:
                protected = {f"enwiki:{title}" for tile in self.visible | self.in_progress()
                             for title in tile_titles(tile, current_year())}
            if cache.prune(connection, self.cache_bytes, protected | {"wikidata:" + qid}):
                derive.rebuild_derived(connection, ignore)
            self.completed += 1
            pending.set_result(None)
        except Exception as error:
            self.failures += 1
            pending.set_exception(error)
        finally:
            with self.capacity_lock:
                self.capacity_checked = None
            with self.condition:
                del self.search_jobs[qid]
