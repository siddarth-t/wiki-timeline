import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

from tests.test_pipeline import PERSON
from wikitimeline import chronologies, database, live, server, timescale, wikimedia


def day(year, month=1, dom=1):
    return timescale.days_from_gregorian(year, month, dom)


class TileSelectionTests(unittest.TestCase):
    def test_adjacent_decades_expand_outward_and_stop_at_bounds(self):
        tiles = live.nearby_tiles(day(1941), day(1943), 2026)
        self.assertEqual(tiles[:5], [1940, 1930, 1950, 1920, 1960])
        self.assertEqual(live.nearby_tiles(day(2024), day(2026), 2026)[:3], [2020, 2010, 2000])
        early = live.nearby_tiles(day(-799), day(-797), 2026)
        self.assertEqual(early[:2], [-800, -790])
        self.assertEqual(live.tile_titles(early[0], 2026)[0], "800 BC")

    def test_deep_time_loads_nearby_chronologies_only(self):
        tiles = live.nearby_tiles(day(-600000), day(-350000), 2026)
        self.assertEqual(set(tiles), {chronologies.LIFE, chronologies.EARTH, chronologies.PREHISTORY})
        self.assertNotIn(chronologies.COSMOS, live.nearby_tiles(day(1000), day(1600), 2026))

    def test_narrow_view_needs_its_decade(self):
        self.assertEqual(live.tiles_for_view(day(1941, 6), day(1943, 2), 2026), [1940])

    def test_wide_view_fetches_nothing(self):
        self.assertEqual(live.tiles_for_view(day(1000), day(1500), 2026), [])

    def test_tiles_closest_to_the_middle_come_first_and_are_capped(self):
        tiles = live.tiles_for_view(day(1800), day(1900), 2026)
        self.assertEqual(tiles[:2], [1840, 1850])
        self.assertEqual(len(tiles), live.TILES_PER_VIEW)

    def test_future_and_too_early_years_are_left_out(self):
        self.assertEqual(live.tiles_for_view(day(2030), day(2040), 2026), [])
        self.assertEqual(live.tiles_for_view(day(-2000), day(-1990), 2026), [])
        self.assertEqual(live.tile_titles(2020, 2026), [str(year) for year in range(2020, 2027)])

    def test_titles_cross_the_era_boundary_without_a_year_zero(self):
        self.assertEqual(live.tile_titles(0, 2026)[:3], ["1 BC", "AD 1", "AD 2"])
        self.assertEqual(live.tile_titles(-10, 2026)[0], "11 BC")


class LiveFetcherTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.path = str(Path(self.directory.name) / "live.db")
        self.connection = database.connect(self.path)
        self.calls = []
        self.started = threading.Event()
        self.release = threading.Event()
        self.release.set()

    def tearDown(self):
        self.connection.close()
        self.directory.cleanup()

    def download(self, client, connection, titles, job):
        self.calls.append(("download", titles[0]))
        store_titles(connection, titles, "unlinked")
        return True

    def link(self, client, connection, titles, job):
        self.calls.append(("link", titles[0]))
        self.started.set()
        self.release.wait(5)
        return True

    def finish(self, client, connection, titles, job):
        self.calls.append(("finish", titles[0]))
        store_titles(connection, titles, "active")
        return True

    def fetcher(self):
        return live.LiveFetcher(
            self.path, log=live.ignore, client_factory=lambda log: None, stages=(self.download, self.link, self.finish),
        )

    def wait_until_idle(self, fetcher):
        for _ in range(200):
            with fetcher.condition:
                if fetcher.active is None and not fetcher.jobs and fetcher.thread:
                    return
            threading.Event().wait(0.02)
        self.fail("the live fetcher did not finish")

    def test_selecting_a_search_hit_builds_once_and_uses_the_normal_cache(self):
        fetcher = self.fetcher()
        person = dict(PERSON, labels={"en": {"value": PERSON["label"]}})
        with patch.object(wikimedia, "fetch_full_entities", return_value={"Q8016": person}) as lookup, \
             patch.object(wikimedia, "fetch_labels", return_value={"Q14211": "Prime Minister", "Q5": "human"}):
            fetcher.load_subject("Q8016")
            fetcher.load_subject("Q8016")
        self.assertEqual(lookup.call_count, 1)
        result = server.subject_result(self.connection, "Q8016")
        self.assertEqual(result["count"], 3)
        self.assertIsNone(result["event"])
        params = {"start": [str(result["start"])], "end": [str(result["end"] + 1)], "subject": ["Q8016"]}
        self.assertEqual(server.events_in_view(self.connection, params)["inView"], 3)
        self.assertEqual(server.event_list(self.connection, params)["total"], 3)
        self.assertTrue(self.connection.execute("SELECT 1 FROM live_cache WHERE record_key='wikidata:Q8016'").fetchone())

    def test_ranked_live_matches_keep_distinct_namesakes_and_aliases(self):
        search = self.fetcher().discovery
        hits = [{"id": "Q101", "label": "Other Johnson"}, {"id": "Q102", "label": "Katherine Johnson"},
                {"id": "Q103", "label": "Katherine Johnson", "description": "mathematician"},
                {"id": "Q104", "label": "Katherine Johnson", "description": "writer"},
                {"id": "Q105", "label": "Katherine Johnson", "description": "writer"}]
        with patch.object(search.client, "get_json", return_value={"search": hits}):
            self.assertEqual([item["value"] for item in search.suggest("Katherine Johnson")], ["Q103", "Q104"])
            self.assertEqual(search.suggest("alias")[0]["value"], "Q101")

    def test_suggestions_do_not_import_and_missing_dates_do_not_create_events(self):
        fetcher = self.fetcher()
        hits = [{"label": "Example", "id": "Q120"}, {"id": "invalid", "label": "Other"}]
        with patch.object(fetcher.discovery.client, "get_json", return_value={"search": hits}):
            match, = fetcher.discovery.suggest("Exam")
            self.assertEqual(match["value"], "Q120")
        self.assertFalse(self.connection.execute("SELECT 1 FROM sources").fetchone())
        raw = {"Q120": {"id": "Q120", "labels": {"en": {"value": "Example"}}}}
        with patch.object(wikimedia, "fetch_full_entities", return_value=raw):
            fetcher.load_subject("Q120")
        self.assertEqual(server.subject_result(self.connection, "Q120")["count"], 0)
        self.assertFalse(self.connection.execute("SELECT 1 FROM sources").fetchone())

    def test_missing_decade_is_downloaded_linked_and_then_left_alone(self):
        fetcher = self.fetcher()
        self.assertEqual(fetcher.request(self.connection, day(1941), day(1943)), 1)
        self.wait_until_idle(fetcher)
        self.assertEqual(self.calls, [("download", "1940"), ("link", "1940"), ("finish", "1940")])
        self.assertEqual(fetcher.request(self.connection, day(1941), day(1943)), 0)

    def test_decade_stays_pending_until_linking_finishes(self):
        self.release.clear()
        fetcher = self.fetcher()
        fetcher.request(self.connection, day(1941), day(1943))
        self.assertTrue(self.started.wait(5))
        self.assertEqual(fetcher.request(self.connection, day(1941), day(1943)), 1)
        self.release.set()
        self.wait_until_idle(fetcher)
        self.assertEqual(fetcher.request(self.connection, day(1941), day(1943)), 0)

    def test_a_new_decade_downloads_before_older_linking_continues(self):
        self.release.clear()
        fetcher = self.fetcher()
        fetcher.request(self.connection, day(1941), day(1943))
        self.assertTrue(self.started.wait(5))
        fetcher.request(self.connection, day(1861), day(1863))
        self.release.set()
        self.wait_until_idle(fetcher)
        self.assertEqual(self.calls[:3], [("download", "1940"), ("link", "1940"), ("download", "1860")])
        self.assertIn(("finish", "1940"), self.calls)
        self.assertIn(("finish", "1860"), self.calls)

    def test_stored_decade_is_not_fetched(self):
        store_titles(self.connection, DECADE, "active")
        fetcher = self.fetcher()
        self.assertEqual(fetcher.request(self.connection, day(1941), day(1943)), 0)
        self.assertIsNone(fetcher.thread)

    def test_prefetch_reuses_year_pages_and_defers_linking_until_visited(self):
        fetcher = self.fetcher()
        store_titles(self.connection, DECADE, "active")
        for _ in range(2):
            self.assertEqual(fetcher.request(self.connection, day(1941), day(1943), True), 0)
            self.assertTrue(fetcher.prefetch(self.connection, day(1941), day(1943)))
            self.wait_until_idle(fetcher)
        self.assertEqual(self.calls, [("download", "1930"), ("download", "1950")])
        self.assertEqual(fetcher.prefetch_count, 2)
        self.assertEqual(fetcher.request(self.connection, day(1933), day(1934)), 1)
        self.wait_until_idle(fetcher)
        self.assertEqual(self.calls[2:], [("link", "1930"), ("finish", "1930")])

    def test_visible_downloads_win_and_panning_replaces_pending_prefetch(self):
        fetcher = self.fetcher()
        with patch.object(fetcher, "start"):
            fetcher.request(self.connection, day(1941), day(1943), True)
            fetcher.prefetch(self.connection, day(1941), day(1943))
            self.assertEqual(fetcher.jobs, [{"tile": 1940, "stage": 0}])
            fetcher.jobs.clear()
            store_titles(self.connection, DECADE, "unlinked")
            for _ in range(2):
                self.assertEqual(fetcher.request(self.connection, day(1941), day(1943), True), 1)
                fetcher.prefetch(self.connection, day(1941), day(1943))
            self.assertEqual([job["tile"] for job in fetcher.jobs], [1930, 1940])
            fetcher.request(self.connection, day(1870), day(1872), True)
            self.assertEqual(fetcher.next_job()["tile"], 1870)
            self.assertNotIn(1930, fetcher.in_progress())

    def test_cache_reserve_and_failure_cooldown_pause_prefetch(self):
        fetcher = self.fetcher()
        with patch.object(live.cache, "payload_bytes", return_value=fetcher.cache_bytes * 0.8):
            self.assertFalse(fetcher.prefetch(self.connection, day(1941), day(1943)))
        fetcher.prefetch_resume = live.time.monotonic() + live.RETRY_AFTER_SECONDS
        self.assertFalse(fetcher.prefetch(self.connection, day(1941), day(1943)))
        self.assertIsNone(fetcher.thread)

    def test_linking_failure_does_not_block_nearby_downloads(self):
        fetcher = self.fetcher()
        store_titles(self.connection, DECADE, "unlinked")
        fetcher.failed_at[1940] = live.time.monotonic()
        self.assertEqual(fetcher.request(self.connection, day(1941), day(1943), True), 0)
        self.assertTrue(fetcher.prefetch(self.connection, day(1941), day(1943)))
        self.wait_until_idle(fetcher)
        self.assertEqual(self.calls, [("download", "1930")])

    def test_link_stage_yields_and_finishes_without_repeating_batches(self):
        job = {}
        links = [f"Article {n}" for n in range(56)]
        def resolve(client, titles):
            return {title: "Q" + title.split()[1] for title in titles}
        with patch.object(live.importer, "year_page_links", return_value=links), \
                patch.object(live.wikimedia, "resolve_titles_to_qids", side_effect=resolve) as fetch, \
                patch.object(live.importer, "ensure_metadata") as metadata:
            for _ in range(4):
                self.assertIsNone(live.link_stage(None, self.connection, DECADE, job))
            self.assertTrue(live.link_stage(None, self.connection, DECADE, job))
        self.assertEqual([len(call.args[1]) for call in fetch.call_args_list], [50, 6])
        self.assertEqual([len(call.args[2]) for call in metadata.call_args_list], [50, 6])
        self.assertEqual(len(job["linked"]), 56)

    def test_decade_left_unlinked_is_linked_without_downloading_again(self):
        store_titles(self.connection, DECADE, "unlinked")
        fetcher = self.fetcher()
        self.assertEqual(fetcher.request(self.connection, day(1941), day(1943)), 1)
        self.wait_until_idle(fetcher)
        self.assertEqual(self.calls, [("link", "1940"), ("finish", "1940")])


DECADE = [str(year) for year in range(1940, 1950)]


def store_titles(connection, titles, status):
    with connection:
        connection.executemany(
            "INSERT INTO sources(source_key, kind, identifier, status) VALUES (?, 'enwiki_year', ?, ?) "
            "ON CONFLICT(source_key) DO UPDATE SET status = excluded.status",
            [(f"enwiki:{title}", title, status) for title in titles],
        )


if __name__ == "__main__":
    unittest.main()
