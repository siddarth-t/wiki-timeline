import unittest
from unittest.mock import patch

from wikitimeline import classify, database, derive, server, timescale


class EventBrowserTests(unittest.TestCase):
    def setUp(self):
        self.db = database.connect(":memory:")
        self.addCleanup(self.db.close)
        self.params = {"start": ["0"], "end": ["1"]}
        events = [
            dict(id=str(n), source_key="enwiki:1970", kind="year_entry", title=f"Test {n}",
                 start=timescale.HistoricalDate(1970, 1, 1, 11), description_license="CC-BY-SA-4.0",
                 source_url="https://en.wikipedia.org/wiki/1970", source_revision=10,
                 article_url="https://en.wikipedia.org/w/index.php?oldid=10")
            for n in range(60)
        ]
        events[0].update(title="100% accurate_test")
        events[1].update(title="Test", start=timescale.HistoricalDate(1970, 1, 2, 11))
        events[2].update(start=timescale.HistoricalDate(1969, 12, 31, 11), end=events[0]["start"], is_span=True)
        database.replace_source_events(self.db, "enwiki:1970", "enwiki_year", "1970", 10, events)
        self.db.execute("UPDATE events SET duplicate_of = '3' WHERE id = '4'")
        self.db.execute("INSERT INTO event_topics VALUES ('0', 'Science', 1)")

    def test_all_events_includes_hidden_entries_and_earlier_spans(self):
        first = server.event_list(self.db, self.params)
        second = server.event_list(self.db, dict(self.params, offset=["50"]))
        items = first["items"] + second["items"]
        self.assertEqual(len(first["items"]), 50)
        self.assertEqual(second["total"], 58)
        self.assertEqual({item["id"] for item in items}, {str(n) for n in range(60)} - {"1", "4"})
        self.assertEqual(items[-1]["id"], "2")
        self.assertEqual(first["total"], server.events_in_view(self.db, self.params)["inView"])
        self.assertEqual(server.event_list(self.db, dict(self.params, offset=["100"]))["total"], 58)

    def test_list_and_search_use_literal_terms_and_retain_sources(self):
        for q in ["%", "_", "ACCURATE"]:
            item, = server.event_list(self.db, dict(self.params, topic=["Science"], q=[q]))["items"]
            result, = server.facets(self.db, {"q": [q]})["events"]
            self.assertEqual(result["value"], item["id"])
            self.assertEqual(item["revision"], 10)
            self.assertEqual(result["permanentUrl"], item["permanentUrl"])
            self.assertIn("CC BY-SA", result["license"]["name"])
        self.assertEqual(server.facets(self.db, {"q": ["test"]})["events"][0]["label"], "Test")
        results = server.facets(self.db, {"q": ["Test 4"]})["events"]
        self.assertNotIn("4", [item["value"] for item in results])
        self.assertEqual(server.facets(self.db, {})["events"], [])

    def test_history_matches_aliases_and_combines_with_topics(self):
        self.db.execute("UPDATE events SET title = 'American Civil War' WHERE id = '0'")
        self.db.execute("UPDATE events SET title = 'U.S. presidential election' WHERE id = '3'")
        self.db.execute("UPDATE events SET title = 'The United States' WHERE id = '5'")
        self.db.execute("UPDATE events SET title = 'South American expedition' WHERE id = '6'")
        self.db.execute("UPDATE events SET title = 'United States geology', start_year = -9000000 WHERE id = '7'")
        derive.rebuild_derived(self.db, lambda _: None)
        for query in ["am", "america", "American h", "USA", "U.S.", "us history", "United States", "history of the US"]:
            first = server.facets(self.db, {"q": [query]})["topics"][0]
            self.assertEqual((first["type"], first["label"], first["count"]), ("history", "American history", 3))
        filters = dict(self.params, history=["American history"], topic=["War & conflict"])
        self.assertEqual(server.event_list(self.db, filters)["total"], 1)
        self.assertEqual(server.events_in_view(self.db, filters)["inView"], 1)
        detail = server.event_detail(self.db, {"id": ["0"]})
        self.assertEqual(detail["histories"], ["American history"])
        self.assertEqual(detail["topics"][0], "War & conflict")

    def test_history_uses_links_and_avoids_ambiguous_terms(self):
        self.db.execute("INSERT INTO entities(qid, label) VALUES ('Q30', 'United States')")
        self.db.execute("INSERT INTO event_links VALUES ('3', 'Q30', 'mentioned', 0)")
        derive.rebuild_derived(self.db, lambda _: None)
        self.assertIn("American history", server.event_detail(self.db, {"id": ["3"]})["histories"])
        self.assertEqual(classify.histories_for_text("American Indian Wars"), {"American history"})
        self.assertEqual(classify.histories_for_text("New Mexico and the Indian Ocean"), set())
        self.assertEqual(classify.histories_for_text("France and Britain"), {"British history", "French history"})

    def test_search_starts_broad_and_then_narrows(self):
        self.db.executemany("INSERT INTO event_topics VALUES (?, 'American history', 0)", [("0",), ("4",)])
        self.db.execute("UPDATE events SET title = 'American Civil War' WHERE id = '0'")
        self.db.execute("UPDATE events SET title = 'World War II' WHERE id = '1'")
        self.db.execute("UPDATE events SET title = 'Russian Civil War' WHERE id = '5'")
        for query in ["", "a", "am", "us"]:
            result = server.facets(self.db, {"q": [query]})
            self.assertEqual(result["events"], [])
            history, = [item for item in result["topics"] if item["type"] == "history"]
            self.assertEqual(history["count"], 1)
        for query in ["american c", "American   civil", "US Civil War"]:
            result = server.facets(self.db, {"q": [query]})
            self.assertEqual(result["topics"], [])
            self.assertEqual(result["events"][0]["label"], "American Civil War")
        self.assertEqual(server.facets(self.db, {"q": ["WW2"]})["events"][0]["label"], "World War II")

    def test_linked_countries_and_subjects_appear_without_a_catalog_entry(self):
        database.upsert_entity(self.db, {"qid": "Q123", "label": "Exampleland", "classes": ["Q6256"]})
        database.upsert_entity(self.db, {"qid": "Q124", "label": "Example mission"})
        self.db.executemany("INSERT INTO event_links VALUES (?, ?, 'mentioned', 0)",
                            [("3", "Q123"), ("5", "Q124"), ("6", "Q124")])
        derive.rebuild_derived(self.db, lambda _: None)
        history, = server.facets(self.db, {"q": ["Exampleland"]})["topics"]
        self.assertEqual(history["type"], "history")
        self.assertIn(history["value"], server.meta(self.db)["histories"])
        self.assertEqual(server.subject_result(self.db, "Q123")["event"], "3")
        mission, = server.facets(self.db, {"q": ["Example mission"]})["subjects"]
        self.assertEqual(mission["count"], 2)

    def test_bad_list_bounds(self):
        for end in ["0", "nan", "inf", "1e20"]:
            with self.assertRaises(server.BadRequest):
                server.event_list(self.db, dict(self.params, end=[end]))


class BucketGridTests(unittest.TestCase):
    def test_bucket_sizes_snap_to_powers_of_two(self):
        self.assertEqual(server.bucket_days(100), 128)
        self.assertEqual(server.bucket_days(90), 64)
        self.assertEqual(server.bucket_days(0.2), 1)

    def test_launcher_opens_the_bound_port(self):
        with patch.object(server, "ThreadingHTTPServer") as http, patch("webbrowser.open") as browser:
            http.return_value.server_port = 8765
            server.serve("example.db", "127.0.0.1", 0, open_browser=True, live_fetching=False)
            browser.assert_called_once_with("http://127.0.0.1:8765/")
            http.return_value.server_close.assert_called_once()

    def test_buckets_stay_put_when_the_view_moves(self):
        size = server.bucket_days(1000)
        self.assertEqual(server.BUCKET_ORIGIN_DAY % size, 0)
        bucket_of = lambda day: (day - server.BUCKET_ORIGIN_DAY) // size
        self.assertEqual(bucket_of(-5_000_000_000_000) + 1, bucket_of(-5_000_000_000_000 + size))
        self.assertEqual(bucket_of(-1) + 1, bucket_of(-1 + size))


if __name__ == "__main__":
    unittest.main()
