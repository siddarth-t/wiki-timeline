import unittest

from wikitimeline import timescale, yearpages

SAMPLE_PAGE = """{{Year article header|1942}}
==Events==
Below, the events of [[World War II]] have the "WWII" prefix.

===January===
* [[January 1]] &ndash; WWII: The [[Declaration by United Nations]] is signed.
* [[January 7]] &ndash; WWII:
** [[Battle of Slim River]]: Japanese forces sweep through British defenses.
** [[Operation Typhoon]] ends in failure.
* [[January 13]]
** [[Henry Ford]] patents a plastic automobile.
* [[February 3]] &ndash; This date belongs to another month.
* [[January 5]], [[January 9]] &ndash; Ambiguous list of dates.
* An undated entry in January.

===June===
* [[June 4]]–[[June 7|7]] &ndash; WWII: [[Battle of Midway]] &ndash; An American naval victory.
* [[June 31]] &ndash; Impossible date.

===Date unknown===
* [[DDT]] is first used as a [[pesticide]].

==Births==
* [[January 2]] &ndash; Someone is born.
"""

BCE_PAGE = """==Events==
=== By place ===
==== Roman Republic ====
* February &ndash; Rome celebrates the [[Lupercal]].
* March 15 (the ''[[Ides of March]]'') &ndash; [[Julius Caesar]] is assassinated.
== Births ==
"""


class YearPageParserTests(unittest.TestCase):
    def setUp(self):
        self.entries, self.skipped = yearpages.parse_year_page("1942", SAMPLE_PAGE)
        self.by_title = {entry.title: entry for entry in self.entries}

    def test_only_events_section_is_parsed(self):
        self.assertFalse(any("born" in entry.text for entry in self.entries))

    def test_day_entries_use_page_year_and_heading_month(self):
        entry = self.entries[0]
        self.assertEqual(entry.start, timescale.HistoricalDate(1942, 1, 1, timescale.PRECISION_DAY))
        self.assertTrue(entry.world_war_two)
        self.assertIn("Declaration by United Nations", entry.links)

    def test_sub_entries_inherit_date_and_prefix(self):
        entry = next(entry for entry in self.entries if "Battle of Slim River" in entry.links)
        self.assertEqual(entry.start.day, 7)
        self.assertTrue(entry.world_war_two)
        henry_ford = next(entry for entry in self.entries if "Henry Ford" in entry.text)
        self.assertEqual(henry_ford.start.day, 13)
        self.assertFalse(henry_ford.world_war_two)

    def test_uncertain_dates_are_skipped(self):
        texts = " ".join(entry.text for entry in self.entries)
        self.assertNotIn("another month", texts)
        self.assertNotIn("Ambiguous", texts)
        self.assertNotIn("Impossible", texts)
        self.assertEqual(self.skipped, 3)

    def test_undated_entry_under_month_gets_month_precision(self):
        entry = next(entry for entry in self.entries if entry.text.startswith("An undated entry"))
        self.assertEqual(entry.start.precision, timescale.PRECISION_MONTH)
        self.assertEqual(entry.start.month, 1)

    def test_ranges_become_spans(self):
        entry = next(entry for entry in self.entries if "Battle of Midway" in entry.links)
        self.assertEqual((entry.start.day, entry.end.day), (4, 7))

    def test_date_unknown_entries_get_year_precision(self):
        entry = next(entry for entry in self.entries if entry.text.startswith("DDT"))
        self.assertEqual(entry.start.precision, timescale.PRECISION_YEAR)

    def test_ids_are_stable_and_unique(self):
        ids = [entry.entry_id for entry in self.entries]
        self.assertEqual(len(ids), len(set(ids)))
        again, _ = yearpages.parse_year_page("1942", SAMPLE_PAGE)
        self.assertEqual(ids, [entry.entry_id for entry in again])
        edited, _ = yearpages.parse_year_page("1942", SAMPLE_PAGE.replace("is signed", "is signed in Washington"))
        self.assertEqual(ids, [entry.entry_id for entry in edited])

    def test_bce_page_with_month_only_and_parenthetical(self):
        entries, skipped = yearpages.parse_year_page("44 BC", BCE_PAGE)
        self.assertEqual(skipped, 0)
        self.assertEqual(entries[0].start.precision, timescale.PRECISION_MONTH)
        ides = entries[1]
        self.assertEqual((ides.start.year, ides.start.month, ides.start.day), (-44, 3, 15))
        self.assertEqual(ides.start.calendar, timescale.JULIAN)
        self.assertIn("Julius Caesar", ides.links)


if __name__ == "__main__":
    unittest.main()
