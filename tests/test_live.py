import tempfile
import threading
import unittest
from pathlib import Path

from wikitimeline import database, live, timescale


def day(year, month=1, dom=1):
    return timescale.days_from_gregorian(year, month, dom)


class TileSelectionTests(unittest.TestCase):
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
