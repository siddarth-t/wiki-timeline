import unittest

from wikitimeline import database, labels, server, timescale


class MarkerLabelTests(unittest.TestCase):
    def test_structured_events_keep_the_action(self):
        cases = [
            ("birth", "Jane Doe is born", "Birth of Jane Doe"),
            ("death", "Jane Doe dies", "Death of Jane Doe"),
            ("launch", "Apollo 11 is launched", "Launch of Apollo 11"),
            ("point", "Apollo 11", "Apollo 11"),
            ("span", "World War II", "World War II"),
        ]
        for kind, title, expected in cases:
            self.assertEqual(labels.marker_label(kind, title), expected)

    def test_timed_entries_keep_the_event_and_uncertainty(self):
        entry = ("Apollo program Moon landing: At 3:17 pm ET (20:17 UTC) Apollo 11's Lunar Module Eagle "
                 "lands on the Moon's surface. The crew reports back.")
        self.assertEqual(labels.marker_label("year_entry", entry), "Apollo 11's Lunar Module Eagle lands on the Moon")
        self.assertEqual(labels.marker_label("year_entry", "At 14:30 UTC, Voyager was launched."), "Launch of Voyager")
        self.assertIn("reportedly", labels.marker_label("year_entry", "At 14:30 UTC, Voyager reportedly lands."))

    def test_named_events_and_actions(self):
        cases = [
            ("WWII: Battle of Midway: American forces defend Midway.", "Battle of Midway"),
            ("The 2026 Bosnian general election is held.", "2026 Bosnian general election"),
            ("The treaty is signed in Paris.", "Signing of the treaty"),
            ("NASA launches the James Webb Space Telescope.", "Launch of James Webb Space Telescope"),
            ("G7 leaders hold an emergency meeting to discuss fuel prices.", "Emergency meeting of G7 leaders"),
            ("A magnitude 7.8 earthquake strikes Turkey and Syria, causing damage.", "Earthquake in Turkey and Syria"),
        ]
        for text, expected in cases:
            self.assertEqual(labels.marker_label("year_entry", text), expected)
        self.assertEqual(labels.marker_label("timeline_entry", "Apollo 11 is launched."), "Launch of Apollo 11")

    def test_long_sentences_keep_the_specific_incident(self):
        cases = [
            ("A shipwreck off the coast of Turkey which dates back several centuries is reported.", "Shipwreck off Turkey"),
            ("The 2026 Asian Games are held around Aichi Prefecture in Japan.", "2026 Asian Games"),
            ("The council votes to establish a museum and approve its operating budget.", "Vote to establish a museum"),
            ("Several people are injured in a series of attacks on airports perpetrated by armed groups.", "Attacks on airports"),
        ]
        for text, expected in cases:
            self.assertEqual(labels.marker_label("year_entry", text), expected)
        ending = "The Battle of Teruel ends in a Nationalist victory with heavy losses."
        self.assertIn("ends", labels.marker_label("year_entry", ending))

    def test_article_must_match_the_action_and_year(self):
        text = "The Latvian parliamentary election is held in October."
        links = ("Latvia", "1995 Latvian parliamentary election", "2026 Latvian parliamentary election")
        self.assertEqual(labels.marker_label("year_entry", text, links, 2026), links[2])
        self.assertNotIn("1995", labels.marker_label("year_entry", text, links[:2], 2026))
        later = "A memorial to those killed in the Battle of Midway is unveiled."
        self.assertNotEqual(labels.marker_label("year_entry", later, ("Battle of Midway",)), "Battle of Midway")
        text = "Queen Elizabeth II of the United Kingdom and 14 other Commonwealth realms dies at Balmoral."
        self.assertEqual(labels.marker_label("year_entry", text, ("Elizabeth II",)), "Death of Elizabeth II")

    def test_uncertainty_and_endings_survive(self):
        for text in ("John F. Kennedy visits the U.S. Senate", "A treaty is not signed", "The mayor reportedly dies",
                     "The launch is scheduled to take place", "The Battle of Midway ends", "The general election is held in Venice"):
            self.assertEqual(labels.marker_label("year_entry", text), text)
        text = "The commission releases its findings on diplomatic cooperation between the two countries."
        short = labels.marker_label("year_entry", text)
        self.assertLessEqual(len(short), labels.LIMIT)
        self.assertTrue(short.endswith("…"))
        self.assertTrue(text.startswith(short[:-1] + " "))

    def test_only_timeline_markers_change(self):
        db = database.connect(":memory:")
        self.addCleanup(db.close)
        text = "The Latvian parliamentary election is held in October, with voting taking place across the country."
        title = text[:82] + "…"
        start = timescale.HistoricalDate(1970, 1, 1, 11)
        event = dict(id="vote", kind="year_entry", source_key="enwiki:1970", title=title, description=text,
                     start=start, links=[("Q123", "mentioned")], description_license="CC-BY-SA-4.0",
                     source_url="https://en.wikipedia.org/wiki/1970")
        database.replace_source_events(db, "enwiki:1970", "enwiki_year", "1970", 10, [event])
        db.execute("INSERT INTO entities(qid, enwiki_title) VALUES ('Q123', '1970 Latvian parliamentary election')")
        params = {"start": ["0"], "end": ["2"]}
        marker, = server.events_in_view(db, params)["points"]
        self.assertEqual(marker["label"], "1970 Latvian parliamentary election")
        self.assertEqual(marker["preview"], text)
        self.assertEqual(marker["title"], title)
        self.assertIn("CC BY-SA", marker["license"]["name"])
        self.assertEqual(server.event_list(db, params)["items"][0]["title"], title)
        self.assertEqual(server.event_detail(db, {"id": ["vote"]})["description"], text)
