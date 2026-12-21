import json
import tempfile
import threading
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from http.client import HTTPConnection
from pathlib import Path
from unittest.mock import Mock, patch

from wikitimeline import database, derive, discovery, labels, live, ranking, server, timescale, wikimedia, yearpages


def day(year):
    return timescale.days_from_gregorian(year, 1, 1)


def store(db, texts):
    entries = [dict(id=str(i), kind="year_entry", source_key="enwiki:1970", title=yearpages.make_title(text),
                    description=text, start=timescale.HistoricalDate(1970, 1, 1, 11),
                    description_license="CC-BY-SA-4.0", source_url="https://en.wikipedia.org/wiki/1970")
               for i, text in enumerate(texts)]
    with db:
        database.replace_source_events(db, "enwiki:1970", "enwiki_year", "1970", 12, entries)


class ContentTests(unittest.TestCase):
    def test_incomplete_captions_and_duplicate_bullets_keep_the_source(self):
        db = database.connect(":memory:")
        self.addCleanup(db.close)
        lead = "The delegates convene at the conference and discuss the preliminary draft of a treaty for "
        store(db, ["An agreement is signed.", "An agreement is signed", "[[File:photo|thumb|image", "WWII:",
                   lead + "London.", lead + "Paris."])
        derive.rebuild_derived(db, live.ignore)
        params = {"start": ["0"], "end": ["1"]}
        self.assertEqual(server.events_in_view(db, params)["inView"], 3)
        self.assertEqual(server.event_list(db, params)["total"], 3)
        self.assertEqual(db.execute("SELECT COUNT(*) FROM events").fetchone()[0], 6)
        self.assertEqual(server.event_detail(db, {"id": ["1"]})["id"], "0")

    def test_nested_bullets_inherit_the_date_but_not_a_heading(self):
        entries, _ = yearpages.parse_year_page("1970", """== Events ==
* January 1 – A summit:
** The meeting begins.<ref>{{cite news
* January 2 – A treaty is signed. [[File:photo.jpg|thumb|[[Paris]]]]
""")
        self.assertEqual([e.text for e in entries], ["The meeting begins.", "A treaty is signed."])

    def test_misspellings_and_reordered_words(self):
        names = [(name, discovery.normalize(name)) for name in
                 ("World War II", "Albert Einstein", "São Paulo", "New York")]
        for query, expected in (("war world 2", "World War II"), ("einsten", "Albert Einstein"),
                                ("sao paulo", "São Paulo"), ("new yrok", "New York")):
            self.assertEqual(discovery.alternatives(query, names)[0], expected)
        self.assertFalse(discovery.alternatives("1970", names))

    def test_labels_preserve_qualifications(self):
        text = "France officially signs the Paris Agreement at a ceremony in New York City."
        self.assertEqual(labels.marker_label("year_entry", text), "France signs the Paris Agreement")
        tentative = "A proposed treaty is signed by the first delegate."
        self.assertIn("proposed", labels.marker_label("year_entry", tentative))
        self.assertFalse(labels.marker_label("year_entry", tentative).startswith("Signing"))

    def test_a_century_is_not_an_exact_year(self):
        db = database.connect(":memory:")
        self.addCleanup(db.close)
        store(db, ["A century-level estimate"])
        db.execute("UPDATE events SET start_precision = ?, kind = 'point'", (timescale.PRECISION_CENTURY,))
        self.assertFalse(server.events_in_view(db, {"start": [0], "end": [365]})["points"])
        self.assertTrue(server.events_in_view(db, {"start": [0], "end": [36524]})["points"])

    def test_actions_outrank_incidental_mentions(self):
        def score(title):
            return ranking.score(74, "year_entry", title, "", 1945, "enwiki:1945", 1)
        founding = score("The United Nations is founded by ratification of its Charter")
        self.assertGreater(founding, score("Iraq joins the United Nations"))
        self.assertGreater(founding, ranking.score(67, "death", "A leader dies", "", 1945, "wikidata:Q1", 1))

    def test_scope_and_focus(self):
        def visible(kind, title, years):
            return ranking.visible_at_scale(kind, "", 1990, "wikidata:Q1", years, title=title, base=80)
        self.assertFalse(visible("beginning", "Beginning of a currency", 5500))
        self.assertFalse(visible("point", "1990 World Cup", 220))
        self.assertTrue(visible("point", "1990 World Cup", 10))
        self.assertTrue(visible("point", "First Moon landing", 5500))
        args = (80, "birth", "Example is born", "", 1950, "wikidata:Q1")
        self.assertLess(ranking.score(*args, 60), ranking.score(*args, 1))
        self.assertEqual(ranking.score(*args, 60, focused=True), 80)


class SharedLoaderTests(unittest.TestCase):
    def test_linking_status_follows_the_visible_view(self):
        worker = live.LiveFetcher(":memory:")
        worker.views = {"a": (0, {1960}), "b": (0, {1900})}
        worker.jobs = [{"tile": 1960, "stage": 1}, {"tile": 1900, "stage": 0}]
        self.assertTrue(worker.linking_only("a"))
        self.assertFalse(worker.linking_only("b"))
        self.assertFalse(worker.linking_only("unknown"))
        worker.jobs.clear()
        worker.active = 1960
        worker.downloading = True
        self.assertFalse(worker.linking_only("a"))
        worker.downloading = False
        self.assertTrue(worker.linking_only("a"))

    def test_tabs_share_downloads_and_protect_each_others_views(self):
        db = database.connect(":memory:")
        self.addCleanup(db.close)
        worker = live.LiveFetcher(":memory:")
        with patch.object(worker, "start"):
            for viewer in ("a", "b"):
                worker.request(db, day(1941), day(1942), True, viewer)
            self.assertEqual(len(worker.jobs), 1)
            worker.jobs.append({"tile": 1930, "stage": 0, "nearby": True, "viewer": "a"})
            worker.request(db, day(1871), day(1872), True, "b")
            self.assertEqual(worker.visible, {1870, 1940})
            self.assertIn(1930, worker.in_progress())
            self.assertEqual(worker.next_job()["tile"], 1940)
            worker.request(db, day(1931), day(1932), False, "b")
            self.assertFalse(any(j.get("nearby") for j in worker.jobs))
            worker.failed_at[1930] = time.monotonic()
            self.assertGreater(worker.retry_after("b"), 0)
            self.assertEqual(worker.retry_after("a"), 0)

    def test_rapid_panning_replaces_only_unshared_pending_downloads(self):
        db = database.connect(":memory:")
        self.addCleanup(db.close)
        worker = live.LiveFetcher(":memory:")
        with patch.object(worker, "start"):
            worker.request(db, day(1951), day(1952), viewer="b")
            for year in (1920, 1930, 1940):
                worker.request(db, day(year), day(year + 1), viewer="a")
            self.assertEqual(worker.in_progress(), {1940, 1950})

    def test_internal_records_are_filtered_and_suggestions_are_reused(self):
        search = discovery.Discovery()
        hits = [{"id": "Q1", "label": "Mercury", "description": "Wikimedia permanent duplicate item"},
                {"id": "Q2", "label": "Mercury", "description": "planet"}]
        with patch.object(search.client, "get_json", return_value={"search": hits}) as query:
            for term in ("Mercury", "mercury"):
                self.assertEqual([item["value"] for item in search.suggest(term)], ["Q2"])
            self.assertEqual(query.call_count, 1)

    def test_rate_limit_survives_the_final_attempt(self):
        client = wikimedia.WikimediaClient(max_attempts=1, pause_seconds=0)
        with patch.object(client, "download", side_effect=wikimedia.TransientFetchError("busy", 40)):
            with self.assertRaises(wikimedia.TransientFetchError) as caught:
                client.get_json("https://example.org", {})
        self.assertEqual(caught.exception.wait_seconds, 40)


class HttpTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        path = Path(directory.name, "test #1.db")
        self.db = database.connect(path)
        self.addCleanup(self.db.close)

        class Handler(server.TimelineRequestHandler):
            database_path = path.as_posix()
            quiet = True
            live_fetcher = None

        self.http = server.TimelineServer(("127.0.0.1", 0), Handler)
        self.addCleanup(self.http.server_close)
        thread = threading.Thread(target=self.http.serve_forever, args=(0.02,), daemon=True)
        thread.start()
        self.addCleanup(self.http.shutdown)

    def get(self, path, expected=200):
        conn = HTTPConnection(*self.http.server_address, timeout=5)
        try:
            conn.request("GET", path)
            response = conn.getresponse()
            self.assertEqual(response.status, expected)
            if path.startswith(("/readyz", "/api/facets?q=")):
                self.assertEqual(response.getheader("Cache-Control"), "no-store")
            return json.loads(response.read())
        finally:
            conn.close()

    def test_disconnect_during_response_closes_connection(self):
        handler = Mock(headers={}, extra_headers={}, include_body=True, close_connection=False)
        handler.wfile.write.side_effect = ConnectionAbortedError
        server.TimelineRequestHandler.send_body(handler, b"ok", "text/plain", "no-store")
        self.assertTrue(handler.close_connection)

    def test_readiness_invalid_input_and_query_privacy(self):
        self.assertFalse(self.get("/readyz", 503)["ready"])
        store(self.db, ["An event"])
        self.assertTrue(self.get("/readyz")["ready"])
        self.assertIn("error", self.get("/api/events?start=nan&end=2", 400))
        self.assertIn("error", self.get("/api/facets?q=" + "x" * 101, 400))
        self.assertIn("events", self.get("/api/facets?q=event"))

    def test_concurrent_view_is_shared_until_a_write(self):
        store(self.db, ["One event"])
        url = "/api/events?start=0&end=3"
        with patch.object(server, "events_in_view", wraps=server.events_in_view) as read:
            with ThreadPoolExecutor(6) as pool:
                results = list(pool.map(self.get, [url] * 6))
            self.assertEqual([r["inView"] for r in results], [1] * 6)
            self.assertEqual(read.call_count, 1)
            store(self.db, ["One event", "Another event"])
            self.assertEqual(self.get(url)["inView"], 2)
            self.assertEqual(read.call_count, 2)
