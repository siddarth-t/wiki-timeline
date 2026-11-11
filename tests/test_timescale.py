import unittest

from wikitimeline import timescale
from wikitimeline.timescale import HistoricalDate


class DayNumberTests(unittest.TestCase):
    def test_unix_epoch_is_day_zero(self):
        self.assertEqual(timescale.days_from_gregorian(1970, 1, 1), 0)

    def test_gregorian_round_trip_across_eras(self):
        for year, month, day in [(1942, 6, 4), (2000, 2, 29), (-43, 3, 15), (1, 1, 1), (-13787000000, 1, 1)]:
            days = timescale.days_from_gregorian(year, month, day)
            self.assertEqual(timescale.gregorian_from_days(days), (year, month, day))

    def test_julian_and_gregorian_differ_by_ten_days_in_1582(self):
        julian = timescale.days_from_julian(1582, 10, 5)
        gregorian = timescale.days_from_gregorian(1582, 10, 15)
        self.assertEqual(julian, gregorian)

    def test_bce_years_use_no_year_zero(self):
        one_bce = timescale.day_number(-1, 12, 31)
        one_ce = timescale.day_number(1, 1, 1)
        self.assertEqual(one_ce - one_bce, 1)


class WikidataTimeTests(unittest.TestCase):
    def test_deep_time_value_keeps_precision(self):
        date = timescale.parse_wikidata_time({"time": "-13787000000-00-00T00:00:00Z", "precision": 3, "calendarmodel": ""})
        self.assertEqual(date.year, -13787000000)
        self.assertEqual(date.precision, timescale.PRECISION_MILLION_YEARS)
        self.assertEqual(timescale.format_date(date), "13.787 billion years ago")

    def test_year_precision_displays_as_year(self):
        date = timescale.parse_wikidata_time({"time": "+1520-00-00T00:00:00Z", "precision": 9, "calendarmodel": "http://www.wikidata.org/entity/Q1985786"})
        self.assertEqual(timescale.format_date(date), "1520")
        first, last = timescale.date_window(date)
        self.assertEqual(last - first, 365)

    def test_julian_calendar_is_recorded(self):
        date = timescale.parse_wikidata_time({"time": "+1336-04-09T00:00:00Z", "precision": 11, "calendarmodel": "http://www.wikidata.org/entity/Q1985786"})
        self.assertEqual(date.calendar, timescale.JULIAN)
        self.assertEqual(timescale.format_date(date), "9 April 1336 (Julian calendar)")

    def test_missing_day_lowers_precision(self):
        date = timescale.parse_wikidata_time({"time": "+2001-07-00T00:00:00Z", "precision": 11, "calendarmodel": ""})
        self.assertEqual(date.precision, timescale.PRECISION_MONTH)

    def test_century_and_millennium_formatting(self):
        self.assertEqual(timescale.format_date(HistoricalDate(1650, None, None, timescale.PRECISION_CENTURY)), "17th century")
        self.assertEqual(timescale.format_date(HistoricalDate(-9999, None, None, timescale.PRECISION_MILLENNIUM)), "10th millennium BCE")


if __name__ == "__main__":
    unittest.main()
