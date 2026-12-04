import tempfile
import unittest
from pathlib import Path

from wikitimeline import database, derive, importer, server, wikidata_events, yearpages


def time_value(text, precision):
    return {"type": "time", "value": {"time": text, "precision": precision, "calendarmodel": "http://www.wikidata.org/entity/Q1985727"}}


def item_value(qid):
    return {"type": "wikibase-entityid", "value": {"id": qid}}


def statement(statement_id, datavalue, qualifiers=None, rank="normal"):
    return {
        "id": statement_id,
        "rank": rank,
        "mainsnak": {"datavalue": datavalue},
        "qualifiers": {key: [{"datavalue": value}] for key, value in (qualifiers or {}).items()},
    }


PERSON = {
    "id": "Q8016",
    "lastrevid": 10,
    "label": "Winston Churchill",
    "description": "British statesman",
    "sitelink_count": 200,
    "enwiki_title": "Winston Churchill",
    "claims": {
        "P31": [statement("Q8016$a", item_value("Q5"))],
        "P569": [statement("Q8016$b", time_value("+1874-11-30T00:00:00Z", 11))],
        "P39": [statement("Q8016$c", item_value("Q14211"), {"P580": time_value("+1940-05-10T00:00:00Z", 11), "P582": time_value("+1945-07-26T00:00:00Z", 11)})],
    },
}

WAR = {
    "id": "Q362",
    "lastrevid": 20,
    "label": "World War II",
    "description": "1939–1945 global conflict",
    "sitelink_count": 290,
    "enwiki_title": "World War II",
    "claims": {
        "P31": [statement("Q362$a", item_value("Q103495"))],
        "P580": [statement("Q362$b", time_value("+1939-09-01T00:00:00Z", 11))],
        "P582": [statement("Q362$c", time_value("+1945-09-02T00:00:00Z", 11))],
        "P585": [statement("Q362$d", time_value("+1945-00-00T00:00:00Z", 9), rank="deprecated")],
    },
}

BATTLE = {
    "id": "Q31136",
    "lastrevid": 30,
    "label": "Battle of Midway",
    "description": "naval battle",
    "sitelink_count": 60,
    "enwiki_title": "Battle of Midway",
    "claims": {
        "P31": [statement("Q31136$a", item_value("Q1261499"))],
        "P361": [statement("Q31136$b", item_value("Q362"))],
        "P580": [statement("Q31136$c", time_value("+1942-06-04T00:00:00Z", 11))],
        "P582": [statement("Q31136$d", time_value("+1942-06-07T00:00:00Z", 11))],
    },
}

PAGE = """==Events==
Below, the events of [[World War II]] have the "WWII" prefix.
===June===
* [[June 4]]–[[June 7|7]] &ndash; WWII: [[Battle of Midway]] &ndash; An American naval victory.
* [[June 10]] &ndash; [[Winston Churchill]] gives a speech.
==Births==
"""


class WikidataRuleTests(unittest.TestCase):
    def label_for(self, qid):
        return {"Q14211": "Prime Minister of the United Kingdom"}.get(qid)

    def test_position_held_start_means_taking_office(self):
        events = {event["kind"]: event for event in wikidata_events.extract_events(PERSON, self.label_for)}
        took_office = events["took_office"]
        self.assertEqual(took_office["title"], "Winston Churchill takes office as Prime Minister of the United Kingdom")
        self.assertEqual(took_office["id"], "wikidata:Q8016$c:P580")
        self.assertEqual(events["left_office"]["start"].year, 1945)
        self.assertEqual(events["birth"]["title"], "Winston Churchill is born")

    def test_start_and_end_make_a_span_and_deprecated_values_are_ignored(self):
        events = wikidata_events.extract_events(WAR, self.label_for)
        self.assertEqual([event["kind"] for event in events], ["span"])
        self.assertTrue(events[0]["is_span"])


class PipelineTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.connection = database.connect(Path(self.directory.name) / "test.db")
        with self.connection:
            for entity in (PERSON, WAR, BATTLE):
                database.upsert_entity(self.connection, wikidata_events.entity_metadata(entity))
            database.store_class_labels(self.connection, {"Q5": "human", "Q103495": "world war", "Q1261499": "naval battle"})

    def tearDown(self):
        self.connection.close()
        self.directory.cleanup()

    def load(self):
        label_for = {"Q14211": "Prime Minister of the United Kingdom"}.get
        for entity in (PERSON, WAR, BATTLE):
            events = wikidata_events.extract_events(entity, label_for)
            database.replace_source_events(self.connection, f"wikidata:{entity['id']}", "wikidata", entity["id"], entity["lastrevid"], events)
        entries, skipped = yearpages.parse_year_page("1942", PAGE)
        title_qids = {"Battle of Midway": "Q31136", "Winston Churchill": "Q8016", "World War II": "Q362"}
        events = [importer.year_entry_events(entry, 99, title_qids) for entry in entries]
        database.replace_source_events(self.connection, "enwiki:1942", "enwiki_year", "1942", 99, events, skipped=skipped)
        derive.rebuild_derived(self.connection, log=lambda message: None)

    def count(self, sql, *arguments):
        return self.connection.execute(sql, arguments).fetchone()[0]

    def test_reimport_does_not_duplicate(self):
        self.load()
        first = self.count("SELECT COUNT(*) FROM events")
        self.load()
        self.assertEqual(self.count("SELECT COUNT(*) FROM events"), first)
        self.assertEqual(self.count("SELECT COUNT(*) FROM event_links"), self.count("SELECT COUNT(*) FROM (SELECT DISTINCT event_id, qid, role FROM event_links)"))

    def test_matching_entry_is_merged_but_others_stay_separate(self):
        self.load()
        duplicate = self.connection.execute("SELECT duplicate_of FROM events WHERE id LIKE 'enwiki:1942:1942-06-04:%'").fetchone()[0]
        self.assertEqual(duplicate, "wikidata:Q31136:span")
        speech = self.connection.execute("SELECT duplicate_of FROM events WHERE id LIKE 'enwiki:1942:1942-06-10:%'").fetchone()[0]
        self.assertIsNone(speech)

    def test_parent_and_person_relationships(self):
        self.load()
        self.assertEqual(self.count("SELECT COUNT(*) FROM event_parents WHERE event_id = 'wikidata:Q31136:span' AND parent_qid = 'Q362'"), 1)
        self.assertEqual(self.count("SELECT COUNT(*) FROM event_people WHERE event_id = 'wikidata:Q8016$c:P580' AND person_qid = 'Q8016' AND role = 'subject'"), 1)
        self.assertEqual(self.count("SELECT COUNT(*) FROM event_people WHERE event_id LIKE 'enwiki:1942:1942-06-10:%' AND role = 'mentioned'"), 1)

    def parent_via(self, event_pattern):
        return self.connection.execute(
            "SELECT via FROM event_parents WHERE event_id LIKE ? AND parent_qid = 'Q362'", (event_pattern,),
        ).fetchone()[0]

    def reasons(self, event_pattern):
        event_id = self.connection.execute("SELECT id FROM events WHERE id LIKE ?", (event_pattern,)).fetchone()[0]
        return {parent["qid"]: parent["reason"] for parent in server.event_detail(self.connection, {"id": [event_id]})["parents"]}

    def test_a_linked_battle_outranks_the_page_tag(self):
        self.load()
        self.assertEqual(self.parent_via("enwiki:1942:1942-06-04:%"), "part of linked article")
        self.assertEqual(self.reasons("enwiki:1942:1942-06-04:%")["Q362"], "Links to Battle of Midway, which is part of World War II")

    def test_tag_only_entries_say_so(self):
        self.load()
        page = '==Events==\nBelow, events have the "WWII" prefix.\n===June===\n* [[June 11]] &ndash; WWII: [[Daylight saving time]] goes into effect.\n'
        entries, skipped = yearpages.parse_year_page("1943", page)
        events = [importer.year_entry_events(entry, 7, {"World War II": "Q362"}) for entry in entries]
        database.replace_source_events(self.connection, "enwiki:1943", "enwiki_year", "1943", 7, events, skipped=skipped)
        derive.rebuild_derived(self.connection, log=lambda message: None)
        self.assertEqual(self.parent_via("enwiki:1943:%"), derive.PAGE_PREFIX)
        self.assertEqual(self.reasons("enwiki:1943:%")["Q362"], "Only because Wikipedia's 1943 page tags this entry with World War II")

    def test_density_counts_events_per_bin_and_respects_filters(self):
        self.load()
        start, end = 1940 * 365 - 719162, 1944 * 365 - 719162
        everything = server.event_density(self.connection, {"start": [str(start)], "end": [str(end)], "bins": ["4"]})
        in_war = server.event_density(self.connection, {"start": [str(start)], "end": [str(end)], "bins": ["4"], "parent": ["Q362"]})
        self.assertEqual(len(everything["counts"]), 4)
        self.assertGreater(sum(everything["counts"]), 0)
        self.assertLessEqual(sum(in_war["counts"]), sum(everything["counts"]))

    def test_counts_split_events_by_the_given_edges(self):
        self.load()
        june, july = 1942 * 365 - 719162 + 152, 1942 * 365 - 719162 + 182
        result = server.event_counts(self.connection, {"edges": [f"{june - 400},{june},{july + 400}"]})
        self.assertEqual(len(result["counts"]), 2)
        self.assertGreater(result["counts"][1], 0)
        with self.assertRaises(server.BadRequest):
            server.event_counts(self.connection, {"edges": ["5,1"]})

    def test_removed_source_entries_are_deleted(self):
        self.load()
        shorter = PAGE.replace("* [[June 10]] &ndash; [[Winston Churchill]] gives a speech.\n", "")
        entries, skipped = yearpages.parse_year_page("1942", shorter)
        events = [importer.year_entry_events(entry, 100, {"Battle of Midway": "Q31136"}) for entry in entries]
        stored, removed = database.replace_source_events(self.connection, "enwiki:1942", "enwiki_year", "1942", 100, events)
        self.assertEqual((stored, removed), (1, 1))
        self.assertEqual(self.count("SELECT COUNT(*) FROM events WHERE source_key = 'enwiki:1942'"), 1)


if __name__ == "__main__":
    unittest.main()
