import sqlite3
import unittest
from unittest.mock import patch

from wikitimeline import database, derive, server, timescale, wikidata_events
from tests.test_pipeline import item_value, statement, time_value


class DuplicateTests(unittest.TestCase):
    def setUp(self):
        self.connection = sqlite3.connect(":memory:")
        self.connection.row_factory = sqlite3.Row
        self.connection.executescript(database.SCHEMA)
        self.labels = {"Q900": "Alex Example", "Q901": "death of Alex Example", "Q902": "death of Someone Else",
                       "Q903": "funeral of Alex Example", "Q904": "An event", "Q905": "An office", "Q906": "Another office"}
        for qid, label in self.labels.items():
            database.upsert_entity(self.connection, {"qid": qid, "label": label})
        self.person = {"id": "Q900", "label": "Alex Example", "sitelink_count": 20, "claims": {
            "P31": [statement("human", item_value("Q5"))],
            "P570": [statement("death", self.date())],
            "P793": [self.significant("first", "Q901")],
        }}

    def tearDown(self):
        self.connection.close()

    def date(self, year=2022, precision=11):
        return time_value(f"+{year}-09-08T00:00:00Z", precision)

    def significant(self, guid, qid, date=None):
        return statement(f"Q900${guid}", item_value(qid), {"P585": date or self.date()})

    def save(self, entity):
        database.upsert_entity(self.connection, wikidata_events.entity_metadata(entity))
        events = wikidata_events.extract_events(entity, self.labels.get)
        database.replace_source_events(self.connection, f"wikidata:{entity['id']}", "wikidata", entity["id"], 1, events)

    def rebuild(self):
        self.save(self.person)
        derive.rebuild_derived(self.connection, log=lambda _: None)

    def aliases(self):
        return dict(self.connection.execute("SELECT id, duplicate_of FROM events WHERE duplicate_of IS NOT NULL"))

    def test_lifecycle_duplicate_keeps_sources_and_old_links_resolve(self):
        self.rebuild()
        self.assertEqual(self.aliases()["wikidata:Q900$first:P585"], "wikidata:Q900:death")
        detail = server.event_detail(self.connection, {"id": ["wikidata:Q900$first:P585"]})
        self.assertEqual(detail["id"], "wikidata:Q900:death")
        self.assertEqual(detail["alsoDescribed"][0]["sourceName"], "Wikidata: Q900")
        self.assertEqual(detail["alsoDescribed"][0]["license"], "CC0-1.0")
        self.assertIn("Q901", [item["qid"] for item in detail["related"]])
        self.assertEqual(self.connection.execute("SELECT COUNT(*) FROM events").fetchone()[0], 2)
        result = server.events_in_view(self.connection, {"start": [str(detail["start"])], "end": [str(detail["end"]+1)]})
        self.assertEqual([item["id"] for item in result["points"]], ["wikidata:Q900:death"])

    def test_other_deaths_funerals_dates_and_imprecise_dates_stay_separate(self):
        self.person["claims"]["P793"] += [self.significant("other", "Q902"), self.significant("funeral", "Q903"),
            self.significant("different_date", "Q901", self.date(2021)), self.significant("imprecise", "Q901", self.date(precision=9))]
        self.rebuild()
        self.assertEqual(len(self.aliases()), 1)

    def test_repeated_statement_chains_resolve_to_one_canonical_event(self):
        self.person["claims"]["P793"].append(self.significant("second", "Q901"))
        self.rebuild()
        self.assertEqual(set(self.aliases().values()), {"wikidata:Q900:death"})
        self.assertEqual(len(self.aliases()), 2)
        first = self.aliases()
        derive.rebuild_derived(self.connection, log=lambda _: None)
        self.assertEqual(first, self.aliases())

    def test_distinct_offices_on_the_same_day_are_not_deaths_or_duplicates(self):
        self.person["claims"]["P39"] = [statement(f"Q900${name}", item_value(qid), {"P582": self.date()})
            for name, qid in [("office", "Q905"), ("repeat", "Q905"), ("other_office", "Q906")]]
        self.rebuild()
        self.assertEqual(self.aliases()["wikidata:Q900$repeat:P582"], "wikidata:Q900$office:P582")
        self.assertNotIn("wikidata:Q900$other_office:P582", self.aliases())
        self.assertNotIn("wikidata:Q900$office:P582", self.aliases())

    def test_significant_event_reference_preserves_person_filter(self):
        self.person["claims"]["P793"] = [self.significant("event", "Q904")]
        self.save({"id": "Q904", "label": "An event", "claims": {"P585": [statement("date", self.date())]}})
        self.rebuild()
        canonical = "wikidata:Q904:point"
        self.assertEqual(self.aliases()["wikidata:Q900$event:P585"], canonical)
        detail = server.event_detail(self.connection, {"id": [canonical]})
        self.assertEqual(detail["people"][0]["role"], "mentioned")
        result = server.events_in_view(self.connection, {"start": [str(detail["start"])], "end": [str(detail["end"]+1)], "person": ["Q900"]})
        self.assertIn(canonical, [item["id"] for item in result["points"]])

    def test_launch_merges_same_day_descriptions_and_keeps_other_mission_events(self):
        self.labels["Q797476"] = "rocket launch"
        self.save({"id": "Q900", "label": "Example Mission", "claims": {
            "P619": [statement("launch", self.date())],
            "P793": [self.significant("rocket", "Q797476"), self.significant("other", "Q904")],
        }})
        events = [dict(id=f"enwiki:{i}", source_key="enwiki:2022", kind="year_entry", title=title,
                       start=timescale.HistoricalDate(2022, 9, 8, 11), links=[("Q900", "mentioned")])
                  for i, title in enumerate(["Example Mission lifts off", "Example Mission sends a signal"])]
        database.replace_source_events(self.connection, "enwiki:2022", "enwiki_year", "2022", 7, events)
        derive.rebuild_derived(self.connection, log=lambda _: None)
        self.assertEqual(self.aliases(), {"enwiki:0": "wikidata:Q900:launch", "wikidata:Q900$rocket:P585": "wikidata:Q900:launch"})

    def test_existing_databases_upgrade_only_once(self):
        self.save(self.person)
        with patch.object(derive, "rebuild_derived", wraps=derive.rebuild_derived) as rebuild:
            derive.ensure_derived(self.connection, log=lambda _: None)
            derive.ensure_derived(self.connection, log=lambda _: None)
            self.assertEqual(rebuild.call_count, 1)
        self.assertEqual(database.get_setting(self.connection, "derived_version"), derive.DERIVED_VERSION)
