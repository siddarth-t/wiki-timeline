import sqlite3
import unittest

from wikitimeline import database, derive, ranking, server, timescale


class RankingTests(unittest.TestCase):
    def setUp(self):
        self.connection = sqlite3.connect(":memory:")
        self.connection.row_factory = sqlite3.Row
        self.connection.executescript(database.SCHEMA)

    def tearDown(self):
        self.connection.close()

    def add(self, title, year, score=80, kind="point", topic=None, end=None, source="wikidata:test", description=None):
        event = {"id": title, "source_key": source, "kind": kind, "title": title,
                 "start": timescale.HistoricalDate(year, 1, 1, 11), "is_span": end is not None, "description": description}
        if end is not None:
            event["end"] = timescale.HistoricalDate(end, 1, 1, 11)
        row = database.event_row(event, "test")
        row.update(base_score=score, primary_topic=topic)
        self.connection.execute(f"INSERT INTO events ({', '.join(row)}) VALUES ({', '.join('?' for _ in row)})", list(row.values()))
        if topic:
            self.connection.execute("INSERT INTO event_topics VALUES (?, ?, 1)", (title, topic))

    def view(self, first, last, **extra):
        params = dict(start=timescale.days_from_gregorian(first, 1, 1), end=timescale.days_from_gregorian(last, 1, 1), buckets=1, per=5)
        params.update(extra)
        return server.events_in_view(self.connection, {key: [str(value)] for key, value in params.items()})

    def test_deep_time_milestones_survive_modern_popularity(self):
        self.add("Great Oxygenation Event", -2450000000, 52)
        self.add("Cambrian explosion", -543000000, 56)
        self.add("Cretaceous-Paleogene mass extinction", -66000000, 60)
        for i in range(20):
            self.add(f"Recent event {i}", 1900+i, 90)
        result = self.view(-4600000000, 2030)
        titles = {event["title"] for event in result["points"]}
        self.assertTrue({"Great Oxygenation Event", "Cambrian explosion", "Cretaceous-Paleogene mass extinction"} <= titles)
        recent = next(event for event in result["points"] if event["kind"] == "cluster")
        self.assertEqual(recent["count"], 20)
        self.assertFalse(any(title.startswith("Recent event") for title in titles))
        self.assertEqual(result["inView"], 23)

    def test_topic_keeps_scale_limits_while_explicit_period_preserves_its_subject(self):
        self.add("World War II", 1939, kind="span", end=1945, topic="War & conflict")
        result = self.view(-4600000000, 2030, topic="War & conflict")
        self.assertEqual(result["points"], [])
        result = self.view(-4600000000, 2030, period="World War II")
        self.assertEqual([event["title"] for event in result["points"]], ["World War II"])

    def test_historical_zoom_restores_wars_and_excludes_calendar_articles(self):
        self.add("World War II", 1939, kind="span", end=1945)
        self.add("1989", 1989, 99, kind="span", end=1989)
        result = self.view(1900, 2000)
        self.assertEqual([event["title"] for event in result["spans"]], ["World War II"])
        self.assertFalse(any(event["title"] == "1989" for event in result["points"]))
        self.assertFalse(ranking.calendar_container("1984", "publication"))

    def test_visible_scale_not_prefetch_margin_controls_ranking_and_spans(self):
        self.add("World War II", 1939, kind="span", end=1945)
        self.add("A speech", 1940, 80, source="enwiki:1940")
        tight = self.view(1900, 2000)
        padded = self.view(1700, 2200, count_start=timescale.days_from_gregorian(1900, 1, 1), count_end=timescale.days_from_gregorian(2000, 1, 1))
        self.assertEqual(tight, padded)

    def test_padded_results_prioritize_visible_points_and_overlapping_spans(self):
        self.add("Inside", 2001, 45)
        self.add("Outside", 2002, 100)
        self.add("In progress", 1998, 45, kind="span", end=2001)
        for i in range(server.MAX_SPANS):
            self.add(f"Later {i}", 2002, 90, kind="span", end=2003)
        result = self.view(1998, 2004, per=1, count_start=timescale.days_from_gregorian(2001, 1, 1),
                           count_end=timescale.days_from_gregorian(2002, 1, 1))
        self.assertEqual(result["inView"], 2)
        self.assertIn("Inside", {event["title"] for event in result["points"]})
        self.assertEqual(result["spans"][0]["title"], "In progress")

    def test_end_of_requested_range_is_exclusive(self):
        self.add("Tomorrow", 2001)
        self.add("Next period", 2001, kind="span", end=2003)
        result = self.view(2000, 2001)
        self.assertEqual(result, {"points": [], "spans": [], "inView": 0})

    def test_temporal_spread_prevents_one_dense_patch_taking_every_slot(self):
        for i in range(10):
            self.add(f"Popular {i}", 1900+i, 90)
        self.add("Earlier event", 1100, 30)
        result = self.view(1000, 2000, per=2)
        self.assertIn("Earlier event", [event["title"] for event in result["points"]])

    def test_scope_changes_smoothly_and_linked_article_fame_is_discounted(self):
        args = (80, "point", "A speech", "", 1940, "enwiki:1940")
        close = ranking.score(*args, 10)
        wide = ranking.score(*args, 10000)
        self.assertLess(wide, close)
        self.assertLess(close, ranking.score(75, "point", "A treaty", "", 1940, "wikidata:test", 10))
        near = ranking.score(*args, 10001)
        self.assertLess(abs(near-wide), 0.01)
        self.assertEqual(ranking.score(*args, 1e9, focused=True), close)

    def test_long_species_ranges_and_personal_awards_do_not_dominate_historical_views(self):
        species = ranking.score(75, "span", "A fossil species", "extinct species", -23000000, "wikidata:test", 100, duration_years=23000000)
        war = ranking.score(80, "span", "World War II", "global conflict", 1939, "wikidata:test", 100, duration_years=6)
        award = ranking.score(65, "award", "A leader receives a medal", "", 1944, "wikidata:test", 10)
        battle = ranking.score(60, "span", "A battle", "", 1944, "wikidata:test", 10)
        self.assertGreater(war, species)
        self.assertGreater(battle, award)

    def test_taxonomic_breadth_controls_overview_eligibility_not_popularity(self):
        self.add("Beaver", -24_000_000, 95, kind="beginning", topic="Earth & life", description="genus of mammals")
        self.add("Primate", -55_000_000, 65, kind="beginning", topic="Earth & life", description="order of mammals")
        self.add("Dodo", -23_030_000, 95, kind="span", end=1662, description="species of extinct bird")
        wide = self.view(-800_000_000, 2030)
        self.assertEqual([item["title"] for item in wide["points"]], ["Primate"])
        self.assertEqual(wide["spans"], [])
        self.assertEqual(wide["inView"], 3)
        topic = self.view(-800_000_000, 2030, topic="Earth & life")
        self.assertEqual([item["title"] for item in topic["points"]], ["Primate"])
        close = self.view(-30_000_000, -20_000_000)
        self.assertIn("Beaver", [item["title"] for item in close["points"]])
        self.assertIn("Dodo", [item["title"] for item in close["spans"]])
        self.assertEqual(self.view(-4_600_000_000, 2030)["points"], [])

    def test_taxon_eligibility_uses_visible_range_not_fetch_padding(self):
        self.add("Beaver", -24_000_000, description="genus of mammals")
        tight = self.view(-30_000_000, -20_000_000)
        padded = self.view(-800_000_000, 2030,
                           count_start=timescale.days_from_gregorian(-30_000_000, 1, 1),
                           count_end=timescale.days_from_gregorian(-20_000_000, 1, 1))
        self.assertEqual(tight, padded)
        self.assertEqual(len(tight["points"]), 1)

    def test_taxon_scope_does_not_hide_discoveries_or_curated_milestones(self):
        self.assertTrue(ranking.visible_at_scale("discovery", "species of bird", -24_000_000, "wikidata:Q1", 1e9))
        self.assertTrue(ranking.visible_at_scale("milestone", "genus of humans", -2_800_000, "milestone:homo", 1e9))
        self.assertTrue(ranking.visible_at_scale("beginning", "genus of mammals", -24_000_000, "wikidata:Q1", 1e9, True))
        self.assertIsNone(ranking.taxon_scope("beginning", "clade of reptiles", -233_000_000, "wikidata:Q1"))
        genus = ranking.score(70, "beginning", "Example", "genus of mammals", -24_000_000, "wikidata:Q1", 60e6)
        order = ranking.score(70, "beginning", "Example", "order of mammals", -55_000_000, "wikidata:Q2", 60e6)
        self.assertLess(genus, order)

    def test_milestone_scope_is_independent_of_age_and_popularity(self):
        self.add("Local evidence", -162_000, 95, kind="milestone", topic="Earth & life", source="milestone:coastal-foraging")
        self.add("Biosphere change", -162_000, 60, kind="milestone", topic="Earth & life", source="milestone:chloroplasts")
        wide = self.view(-10_000_000, -100_000)
        self.assertEqual([item["title"] for item in wide["points"]], ["Biosphere change"])
        self.assertEqual(wide["inView"], 2)
        topic = self.view(-10_000_000, -100_000, topic="Earth & life")
        self.assertEqual([item["title"] for item in topic["points"]], ["Biosphere change"])
        close = self.view(-180_000, -150_000)
        self.assertEqual({item["title"] for item in close["points"]}, {"Local evidence", "Biosphere change"})
        padded = self.view(-10_000_000, -100_000,
                           count_start=timescale.days_from_gregorian(-180_000, 1, 1),
                           count_end=timescale.days_from_gregorian(-150_000, 1, 1))
        self.assertEqual(close, padded)
        self.add("Selected period", -10_000_000, kind="span", end=-100_000)
        focused = self.view(-10_000_000, -100_000, period="Selected period")
        self.assertIn("Local evidence", [item["title"] for item in focused["points"]])

    def test_milestone_scores_decline_before_visibility_cutoff(self):
        args = (75, "milestone", "Example", "", -162_000)
        local = ranking.score(*args, "milestone:coastal-foraging", 500_000)
        broad = ranking.score(*args, "milestone:chloroplasts", 500_000)
        self.assertLess(local, broad)
        self.assertEqual(ranking.score(*args, "milestone:coastal-foraging", 10_000), broad)
        self.assertEqual(ranking.score(*args, "milestone:coastal-foraging", 500_000, focused=True), broad)
        self.assertTrue(ranking.visible_at_scale("milestone", "", -162_000, "milestone:coastal-foraging", 800_000))
        self.assertFalse(ranking.visible_at_scale("milestone", "", -162_000, "milestone:coastal-foraging", 800_001))

    def test_taxon_classification_includes_extinct_taxa(self):
        self.add("Beaver", -24_000_000, kind="beginning")
        database.upsert_entity(self.connection, {"qid": "Q1", "label": "Beaver", "classes": ["Q16521"]})
        database.store_class_labels(self.connection, {"Q16521": "taxon"})
        self.connection.execute("UPDATE events SET subject_qid = 'Q1'")
        derive.rebuild_derived(self.connection, lambda _: None)
        self.assertEqual(self.connection.execute("SELECT primary_topic FROM events").fetchone()[0], "Earth & life")
        database.store_class_labels(self.connection, {"Q16521": "extinct taxon"})
        derive.rebuild_derived(self.connection, lambda _: None)
        self.assertEqual(self.connection.execute("SELECT primary_topic FROM events").fetchone()[0], "Earth & life")

    def test_major_only_keeps_universe_landmarks_and_excludes_local_details(self):
        self.add("Big Bang", -13_787_000_000)
        self.add("Formation of Earth", -4_540_000_000, kind="formation", description="third planet from the Sun")
        self.add("A fossil", -400_000_000, 99, description="species of fish")
        result = self.view(-13_787_000_000, 2026, detail=0)
        self.assertEqual({e["title"] for e in result["points"]}, {"Big Bang", "Formation of Earth"})

    def test_zoom_and_detail_control_eligibility_even_without_competition(self):
        self.add("World War II", 1939, 90, kind="span", end=1945)
        self.add("Battle of Midway", 1942, 96)
        self.add("A medal", 1942, 99, kind="award")
        self.assertFalse(self.view(-200000, 2026)["points"])
        wide = self.view(-100, 2026)
        self.assertEqual([e["title"] for e in wide["points"]], ["World War II"])
        detailed = self.view(-100, 2026, detail=4)
        self.assertEqual({e["title"] for e in detailed["points"]}, {"World War II", "Battle of Midway"})
        self.assertEqual(wide["inView"], detailed["inView"])
        self.assertEqual(self.view(-5000, 2026, detail=0)["points"], [])
        self.assertEqual(self.view(1942, 1943, detail=4)["inView"], 3)

    def test_strong_parent_relationships_reveal_nested_events_progressively(self):
        for depth, title in enumerate(("Conflict", "Campaign", "Operation"), 0):
            self.add(title, 1942)
            self.connection.execute("UPDATE events SET subject_qid = ? WHERE id = ?", (f"Q{depth}", title))
            if depth:
                self.connection.execute("INSERT INTO event_parents VALUES (?, 'Q0', ?, 'part of')", (title, depth))
        self.assertEqual([e["title"] for e in self.view(-1000, 2000)["points"]], ["Conflict"])
        self.assertEqual([e["title"] for e in self.view(1000, 2000)["points"]], ["Conflict", "Campaign"])
        self.assertEqual(len(self.view(1900, 2000)["points"]), 3)
        self.assertEqual(len(self.view(-1000, 2000, parent="Q0")["points"]), 3)

    def test_repeated_subjects_yield_to_other_events(self):
        for title in ("A medal", "B medal", "C medal"):
            self.add(title, 1970, 68, "award")
        self.connection.execute("UPDATE events SET subject_qid = 'Q1'")
        self.add("Independence of a country", 1970, 64, "year_entry", source="enwiki:1970")
        self.add("Space mission", 1970, 61, "year_entry", source="enwiki:1970")
        events = self.view(1970, 1971, per=3)["points"]
        self.assertEqual([e["title"] for e in events], ["Independence of a country", "A medal", "Space mission"])

    def test_recent_cluster_respects_visible_bounds(self):
        self.add("A recent event", 1940)
        result = self.view(-1_000_000_000, 2030, count_start=timescale.days_from_gregorian(-1_000_000_000, 1, 1), count_end=timescale.days_from_gregorian(-10_000_000, 1, 1))
        self.assertEqual(result["points"], [])

    def test_personal_and_battle_summaries_yield_at_wide_scales(self):
        self.add("A royal visit", 1942, 90, "significant_event")
        self.add("Battle of Midway", 1942, 52, "timeline_entry", source="enwiki:Timeline of the 20th century")
        self.add("World War II", 1939, 80, "span", end=1945)
        self.assertEqual([e["title"] for e in self.view(1000, 2000)["points"]], ["World War II"])
        self.assertEqual(len(self.view(1940, 1945)["points"]), 2)


if __name__ == "__main__":
    unittest.main()
