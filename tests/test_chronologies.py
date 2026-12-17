import unittest
from unittest.mock import patch

from wikitimeline import cache, chronologies, database, derive, live, server, sync, timescale


class ChronologyTests(unittest.TestCase):
    def setUp(self):
        self.db = database.connect(":memory:")
        self.addCleanup(self.db.close)

    def test_pages_follow_visible_scale_and_do_not_replace_years(self):
        pages = chronologies.sources_for_view
        self.assertIn(chronologies.COSMOS, pages(-13787000000, 2026))
        self.assertIn(chronologies.GALAXIES, pages(-13600000000, -13200000000))
        self.assertIn(chronologies.CLUSTERS, pages(-9000000000, -6000000000))
        self.assertEqual(set(pages(-190000000, -150000000)), {chronologies.EARTH, chronologies.LIFE})
        self.assertIn(chronologies.PREHISTORY, pages(-6500, -4000))
        self.assertIn(chronologies.ANCIENT, pages(-1800, -1500))
        self.assertIn(chronologies.MEDIEVAL, pages(500, 1200))
        self.assertLessEqual(len(pages(-13787000000, 2026)), 2)
        self.assertEqual(pages(1901, 1910), [])
        self.assertIn(chronologies.ANCIENT, pages(-799, -790))

    def test_ages_ranges_and_historical_eras(self):
        parse = chronologies.parse_dates
        start, end = parse("4,560–4,550 Ma", chronologies.EARTH)
        self.assertEqual(start.year, timescale.historical_year(1950 - 4560000000))
        self.assertEqual(end.year - start.year, 10000000)
        start, end = parse("100 BC – 100 AD", chronologies.ANCIENT)
        self.assertEqual((start.year, end.year), (-100, 100))
        self.assertEqual(parse("67.8 kya", chronologies.PREHISTORY)[0].year, -65851)
        for invalid in ("0 BC", "200", "100–200 BC", "300 BC or 400 BC", "3200.4 BC", "2 Ma"):
            self.assertIsNone(parse(invalid, chronologies.ANCIENT))
        self.assertIsNone(parse("3.5 Ga", chronologies.PREHISTORY))

    def test_cosmic_time_counts_forward_and_dates_remain_approximate(self):
        text = """== Tabular summary ==
|----
| [[#Dark Ages|Dark Ages]]
| {{nowrap|370 ka – 150 Ma?}}<br/>(uncertain)
| 100
| 10 K
| The interval before the first stars.
|}"""
        chronologies.store(self.db, chronologies.COSMOS, 81, text)
        derive.rebuild_derived(self.db, live.ignore)
        row = self.db.execute("SELECT * FROM events").fetchone()
        self.assertEqual(row["title"], "Dark Ages")
        self.assertTrue(row["end_day"] > row["start_day"])
        info = server.event_detail(self.db, {"id": [row["id"]]})
        self.assertEqual(info["topics"], ["Space & astronomy"])
        self.assertIn("c. 13.7866 billion years ago", info["date"])
        self.assertIn("oldid=81", info["permanentUrl"])
        self.assertIn("CC BY-SA", info["license"]["name"])
        self.assertEqual(info["authorsUrl"], "https://en.wikipedia.org/wiki/Chronology_of_the_universe?action=history")
        self.assertIn("shortened", info["license"]["changes"])
        view = server.events_in_view(self.db, {"start": [str(row["start_day"])], "end": [str(row["end_day"])]})
        for key in ("sourceName", "sourceUrl", "authorsUrl", "revision", "permanentUrl", "license"):
            self.assertEqual(view["spans"][0][key], info[key])

    def test_bullet_and_table_parsing_skip_unresolved_dates(self):
        text = """==Jurassic Period==
* c. 170 Ma – [[Fossil]] record expands.<ref>citation</ref>
* c. 120 ±3 Ma – Unclear uncertainty.
* 50 Ma or earlier – Unclear timing.
* 120 Ma – A second event.
"""
        events = list(chronologies.parse(chronologies.EARTH, 1, text))
        self.assertEqual([e["title"] for e in events], ["Fossil record expands", "A second event"])
        table = '|-\n| align="RIGHT" nowrap | 170 Ma\n| Fossil record expands.\n|}'
        chronologies.store(self.db, chronologies.LIFE, 2, table)
        chronologies.store(self.db, chronologies.EARTH, 1, text)
        derive.rebuild_derived(self.db, live.ignore)
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM events WHERE duplicate_of IS NULL").fetchone()[0], 2)
        detail = server.event_detail(self.db, {"id": [events[0]["id"]]})
        duplicate, = detail["alsoDescribed"]
        self.assertEqual(duplicate["changes"], detail["license"]["changes"])
        self.assertEqual(duplicate["licenseUrl"], detail["license"]["url"])
        self.assertEqual(duplicate["authorsUrl"], "https://en.wikipedia.org/wiki/Timeline_of_life?action=history")

    def test_modern_heading_does_not_leak_into_references(self):
        text = "===[[1970]]===\n* [[April 11]]: A spacecraft launches.\n==References==\n* Another item"
        events = list(chronologies.parse("Timeline of the 20th century", 30, text))
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0]["start"], timescale.HistoricalDate(1970, 4, 11, 11))

    def test_nested_dates_ranges_and_invalid_entries(self):
        text = """===[[1970]]===
* [[April 11]]:
** A spacecraft launches.
** Another event is reported.
* January 25–February 5: A winter festival.
* February 28–30: Impossible date.
* December 31–January 1: Ambiguous year.
* March 15:
* A separate event."""
        page = "Timeline of the 20th century"
        self.assertEqual(chronologies.store(self.db, page, 31, text), 4)
        rows = self.db.execute("SELECT * FROM events ORDER BY rowid").fetchall()
        self.assertEqual([server.date_label(r) for r in rows], [
            "11 April 1970", "11 April 1970", "25 January 1970 – 5 February 1970", "1970"
        ])
        self.assertTrue(rows[2]["is_span"])
        self.assertTrue(all(r["title"] for r in rows))

    def test_saved_timelines_skip_existing_pages_and_survive_failed_refresh(self):
        page = chronologies.ANCIENT
        with patch.object(chronologies, "SOURCES", {page: (-3200, 399)}), patch.object(
            chronologies.wikimedia, "fetch_page_wikitext", return_value={page: (17, "* 2300 BC: An early settlement.")}
        ) as fetch:
            chronologies.import_timelines(self.db, None, log=live.ignore)
            chronologies.import_timelines(self.db, None, log=live.ignore)
            self.assertEqual(fetch.call_args.args[1], [])
            fetch.return_value = {page: (18, "#REDIRECT [[Other title]]")}
            chronologies.import_timelines(self.db, None, refresh=True, log=live.ignore)
            self.assertEqual(fetch.call_args.args[1], [page])
        self.assertEqual(server.meta(self.db)["timelinePages"], 1)
        self.assertEqual(self.db.execute("SELECT source_revision FROM events").fetchone()[0], 17)

    def test_cached_pages_are_reused_syncable_and_evictable(self):
        self.db.cache_fetch = True
        fetcher = live.LiveFetcher(":memory:")
        first, last = [timescale.days_from_gregorian(year, 1, 1) for year in (-2400, -2000)]
        with patch.object(fetcher, "start"):
            self.assertEqual(fetcher.request(self.db, first, last), 1)
            self.assertEqual(fetcher.request(self.db, first, last), 1)
            self.assertEqual(len(fetcher.jobs), 1)
            page = fetcher.jobs.pop()["tile"]
            self.assertEqual(page, chronologies.ANCIENT)
            chronologies.store(self.db, page, 17, "* {{c.|2300}} BC: An early settlement.")
            self.assertIn(("page", page, 17), sync.check_targets(self.db))
            self.assertEqual(fetcher.request(self.db, first, last), 0)
            with self.assertRaises(ValueError):
                chronologies.store(self.db, page, 18, "#REDIRECT [[New title]]")
            self.assertEqual(self.db.execute("SELECT COUNT(*) FROM events").fetchone()[0], 1)
            self.assertEqual(cache.prune(self.db, 0), 1)
            self.assertEqual(fetcher.request(self.db, first, last), 1)
