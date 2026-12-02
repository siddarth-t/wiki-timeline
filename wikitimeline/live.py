import threading
import time
from datetime import datetime, timezone

from . import database, derive, importer, timescale, wikimedia, yearpages

YEARS_PER_TILE = 10
EARLIEST_YEAR_PAGE = -800
WIDEST_VIEW_YEARS = 400
TILES_PER_VIEW = 6
QUEUE_LIMIT = 24
RETRY_AFTER_SECONDS = 600
LINKED_EVENT_MIN_SITELINKS = 20
LINKED_EVENTS_PER_TILE = 12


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
    years = range(max(tile, timescale.astronomical_year(EARLIEST_YEAR_PAGE)), min(tile + YEARS_PER_TILE - 1, last_year) + 1)
    return [yearpages.year_page_title(timescale.historical_year(year)) for year in years]


def stored_titles(connection, titles):
    placeholders = ", ".join("?" for _ in titles)
    return {row[0] for row in connection.execute(
        f"SELECT identifier FROM sources WHERE kind = 'enwiki_year' AND status != 'unlinked' AND identifier IN ({placeholders})",
        titles,
    )}


def ignore(*_):
    pass


def fill_tile(client, connection, titles):
    pages = importer.fetch_year_pages(client, connection, titles, ignore)
    if not pages:
        return 0
    cached = database.cached_title_qids(connection, importer.year_page_links(pages))
    for title, (revision, wikitext) in pages.items():
        importer.store_year_page(connection, title, revision, wikitext, cached, ignore)
    mark_pages(connection, pages, "unlinked")
    derive.rebuild_derived(connection, ignore)
    linked = importer.link_year_pages(client, connection, pages, ignore)
    mark_pages(connection, pages, "unlinked")
    importer.import_linked_events(client, connection, linked, LINKED_EVENT_MIN_SITELINKS, LINKED_EVENTS_PER_TILE, ignore)
    importer.ensure_ancestors(client, connection, ignore, rounds=2, starting=linked)
    importer.ensure_class_labels(client, connection, ignore)
    derive.rebuild_derived(connection, ignore)
    mark_pages(connection, pages, "active")
    return len(pages)


def mark_pages(connection, pages, status):
    with connection:
        connection.executemany(
            "UPDATE sources SET status = ? WHERE source_key = ?", [(status, f"enwiki:{title}") for title in pages],
        )


class LiveFetcher:
    def __init__(self, database_path, log=print, client_factory=wikimedia.WikimediaClient, fill=fill_tile):
        self.database_path = database_path
        self.log = log
        self.client_factory = client_factory
        self.fill = fill
        self.condition = threading.Condition()
        self.queue = []
        self.active = None
        self.finished = set()
        self.failed_at = {}
        self.thread = None

    def request(self, connection, start_day, end_day):
        last_year = current_year()
        with self.condition:
            tiles = [tile for tile in tiles_for_view(start_day, end_day, last_year) if tile not in self.finished]
            in_progress = {self.active, *self.queue}
        missing = []
        for tile in tiles:
            titles = tile_titles(tile, last_year)
            if tile not in in_progress and len(stored_titles(connection, titles)) == len(titles):
                with self.condition:
                    self.finished.add(tile)
            else:
                missing.append(tile)
        now = time.monotonic()
        with self.condition:
            wanted = [tile for tile in missing if now - self.failed_at.get(tile, -RETRY_AFTER_SECONDS) >= RETRY_AFTER_SECONDS]
            for tile in reversed(wanted):
                if tile in self.queue:
                    self.queue.remove(tile)
                if tile != self.active:
                    self.queue.append(tile)
            del self.queue[:-QUEUE_LIMIT]
            if self.queue:
                self.start()
                self.condition.notify()
            return len(wanted)

    def start(self):
        if self.thread is None:
            self.thread = threading.Thread(target=self.run, name="live-fetch", daemon=True)
            self.thread.start()

    def next_tile(self):
        with self.condition:
            while not self.queue:
                self.condition.wait()
            self.active = self.queue.pop()
            return self.active

    def run(self):
        connection = database.connect(self.database_path)
        client = self.client_factory(log=self.log)
        while True:
            tile = self.next_tile()
            last_year = current_year()
            titles = tile_titles(tile, last_year)
            label = f"{titles[0]} to {titles[-1]}"
            succeeded = False
            try:
                waiting = [title for title in titles if title not in stored_titles(connection, titles)]
                stored = self.fill(client, connection, waiting)
                self.log(f"Fetched {label} from Wikipedia ({stored} year pages)")
                succeeded = True
            except Exception as error:
                self.log(f"Could not fetch {label}: {error}; will retry later")
            with self.condition:
                if succeeded:
                    self.finished.add(tile)
                else:
                    self.failed_at[tile] = time.monotonic()
                self.active = None
