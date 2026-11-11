import re
from dataclasses import dataclass

UNIX_EPOCH_JULIAN_DAY_NUMBER = 2440588
GREGORIAN = "gregorian"
JULIAN = "julian"

PRECISION_BILLION_YEARS = 0
PRECISION_MILLION_YEARS = 3
PRECISION_TEN_THOUSAND_YEARS = 5
PRECISION_MILLENNIUM = 6
PRECISION_CENTURY = 7
PRECISION_DECADE = 8
PRECISION_YEAR = 9
PRECISION_MONTH = 10
PRECISION_DAY = 11

MONTH_NAMES = [
    "January", "February", "March", "April", "May", "June",
    "July", "August", "September", "October", "November", "December",
]

WIKIDATA_CALENDAR_MODELS = {
    "http://www.wikidata.org/entity/Q1985727": GREGORIAN,
    "http://www.wikidata.org/entity/Q1985786": JULIAN,
}

WIKIDATA_TIME_PATTERN = re.compile(r"^([+-])(\d+)-(\d{2})-(\d{2})T")


@dataclass(frozen=True)
class HistoricalDate:
    year: int
    month: int | None
    day: int | None
    precision: int
    calendar: str = GREGORIAN


def astronomical_year(historical_year):
    if historical_year < 0:
        return historical_year + 1
    return historical_year


def historical_year(astronomical):
    if astronomical <= 0:
        return astronomical - 1
    return astronomical


def days_from_gregorian(year, month, day):
    shifted_year = year - 1 if month <= 2 else year
    era = shifted_year // 400
    year_of_era = shifted_year - era * 400
    shifted_month = (month + 9) % 12
    day_of_year = (153 * shifted_month + 2) // 5 + day - 1
    day_of_era = year_of_era * 365 + year_of_era // 4 - year_of_era // 100 + day_of_year
    return era * 146097 + day_of_era - 719468


def gregorian_from_days(days):
    shifted = days + 719468
    era = shifted // 146097
    day_of_era = shifted - era * 146097
    year_of_era = (day_of_era - day_of_era // 1460 + day_of_era // 36524 - day_of_era // 146096) // 365
    day_of_year = day_of_era - (365 * year_of_era + year_of_era // 4 - year_of_era // 100)
    shifted_month = (5 * day_of_year + 2) // 153
    day = day_of_year - (153 * shifted_month + 2) // 5 + 1
    month = shifted_month + 3 if shifted_month < 10 else shifted_month - 9
    year = year_of_era + era * 400 + (1 if month <= 2 else 0)
    return year, month, day


def days_from_julian(year, month, day):
    adjustment = (14 - month) // 12
    shifted_year = year + 4800 - adjustment
    shifted_month = month + 12 * adjustment - 3
    julian_day_number = day + (153 * shifted_month + 2) // 5 + 365 * shifted_year + shifted_year // 4 - 32083
    return julian_day_number - UNIX_EPOCH_JULIAN_DAY_NUMBER


def is_leap_year(astronomical, calendar):
    if calendar == JULIAN:
        return astronomical % 4 == 0
    return astronomical % 4 == 0 and (astronomical % 100 != 0 or astronomical % 400 == 0)


def days_in_month(astronomical, month, calendar=GREGORIAN):
    if month == 2:
        return 29 if is_leap_year(astronomical, calendar) else 28
    if month in (4, 6, 9, 11):
        return 30
    return 31


def day_number(historical, month, day, calendar=GREGORIAN):
    astronomical = astronomical_year(historical)
    if calendar == JULIAN:
        return days_from_julian(astronomical, month, day)
    return days_from_gregorian(astronomical, month, day)


def is_valid_calendar_date(historical, month, day, calendar=GREGORIAN):
    if historical == 0 or month < 1 or month > 12 or day < 1:
        return False
    return day <= days_in_month(astronomical_year(historical), month, calendar)


def ordinal_suffix(number):
    if 10 <= number % 100 <= 20:
        return "th"
    return {1: "st", 2: "nd", 3: "rd"}.get(number % 10, "th")


def ordinal_period_years(date):
    unit = 100 if date.precision == PRECISION_CENTURY else 1000
    if date.year > 0:
        ordinal = (date.year - 1) // unit + 1
        return ordinal, (ordinal - 1) * unit + 1, ordinal * unit
    ordinal = (-date.year - 1) // unit + 1
    return ordinal, -(ordinal * unit), -((ordinal - 1) * unit + 1)


def date_window(date):
    if date.precision >= PRECISION_DAY and date.month and date.day:
        point = day_number(date.year, date.month, date.day, date.calendar)
        return point, point
    if date.precision >= PRECISION_MONTH and date.month:
        first = day_number(date.year, date.month, 1, date.calendar)
        length = days_in_month(astronomical_year(date.year), date.month, date.calendar)
        return first, first + length - 1
    if date.precision >= PRECISION_YEAR:
        return year_window(date.year, date.year, date.calendar)
    if date.precision == PRECISION_DECADE:
        decade_start = (astronomical_year(date.year) // 10) * 10
        return year_window(historical_year(decade_start), historical_year(decade_start + 9), date.calendar)
    if date.precision in (PRECISION_CENTURY, PRECISION_MILLENNIUM):
        _, first_year, last_year = ordinal_period_years(date)
        return year_window(first_year, last_year, date.calendar)
    point = day_number(date.year, 1, 1, GREGORIAN)
    return point, point


def year_window(first_year, last_year, calendar):
    return day_number(first_year, 1, 1, calendar), day_number(last_year, 12, 31, calendar)


def parse_wikidata_time(value):
    match = WIKIDATA_TIME_PATTERN.match(value.get("time", ""))
    if not match:
        return None
    sign, year_text, month_text, day_text = match.groups()
    year = int(year_text) * (-1 if sign == "-" else 1)
    if year == 0:
        return None
    month = int(month_text) or None
    day = int(day_text) or None
    precision = int(value.get("precision", PRECISION_YEAR))
    calendar = WIKIDATA_CALENDAR_MODELS.get(value.get("calendarmodel"), GREGORIAN)
    if precision >= PRECISION_MONTH and month is None:
        precision = PRECISION_YEAR
    if precision >= PRECISION_DAY and day is None:
        precision = PRECISION_MONTH
    if precision > PRECISION_DAY:
        precision = PRECISION_DAY
    if month and day and precision >= PRECISION_DAY and not is_valid_calendar_date(year, month, day, calendar):
        return None
    return HistoricalDate(year, month, day, precision, calendar)


def trimmed_number(value):
    text = f"{value:.4f}".rstrip("0").rstrip(".")
    return text


def format_year(year):
    if year < 0:
        magnitude = -year
        return f"{magnitude:,} BCE" if magnitude >= 10000 else f"{magnitude} BCE"
    if year < 1000:
        return f"{year} CE"
    return str(year)


def format_years_ago(year):
    years_ago = -year if year < 0 else 0
    if years_ago >= 1_000_000_000:
        return f"{trimmed_number(years_ago / 1_000_000_000)} billion years ago"
    if years_ago >= 1_000_000:
        return f"{trimmed_number(years_ago / 1_000_000)} million years ago"
    return f"{years_ago:,} years ago"


def format_date(date):
    if date is None:
        return ""
    if date.precision <= PRECISION_TEN_THOUSAND_YEARS:
        if date.year < 0:
            return format_years_ago(date.year)
        return format_year(date.year)
    if date.precision in (PRECISION_CENTURY, PRECISION_MILLENNIUM):
        ordinal, _, _ = ordinal_period_years(date)
        unit_name = "century" if date.precision == PRECISION_CENTURY else "millennium"
        era = " BCE" if date.year < 0 else ""
        return f"{ordinal}{ordinal_suffix(ordinal)} {unit_name}{era}"
    if date.precision == PRECISION_DECADE:
        decade_start = (abs(date.year) // 10) * 10
        return f"{decade_start}s BCE" if date.year < 0 else f"{decade_start}s"
    year_text = format_year(date.year)
    if date.precision == PRECISION_YEAR or not date.month:
        return year_text
    month_name = MONTH_NAMES[date.month - 1]
    if date.precision == PRECISION_MONTH or not date.day:
        return f"{month_name} {year_text}"
    calendar_note = " (Julian calendar)" if date.calendar == JULIAN else ""
    return f"{date.day} {month_name} {year_text}{calendar_note}"


def format_range(start, end):
    if end is None or end == start:
        return format_date(start)
    return f"{format_date(start)} – {format_date(end)}"


def date_key(date):
    year_part = f"{date.year:+05d}" if date.year < 0 else f"{date.year:04d}"
    if date.precision >= PRECISION_DAY and date.month and date.day:
        return f"{year_part}-{date.month:02d}-{date.day:02d}"
    if date.precision >= PRECISION_MONTH and date.month:
        return f"{year_part}-{date.month:02d}"
    return year_part
