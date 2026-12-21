import re
import urllib.parse
from dataclasses import dataclass

from . import timescale
from .timescale import HistoricalDate
from .wikitext import COMMENT_PATTERN, extract_links, to_plain_text

MONTH_ALTERNATION = "|".join(timescale.MONTH_NAMES)
MONTH_NUMBERS = {name.lower(): index + 1 for index, name in enumerate(timescale.MONTH_NAMES)}
SEPARATOR = r"\s*(?:–|—|-|:)\s*"

LEVEL_TWO_HEADING = re.compile(r"^==(?!=)\s*(.*?)\s*==\s*$")
DEEPER_HEADING = re.compile(r"^(={3,6})\s*(.*?)\s*\1\s*$")
BULLET = re.compile(r"^(\*+)\s*(.*)$")

def month_day_pattern(month_group, day_group):
    return rf"(?:\[\[)?(?P<{month_group}>{MONTH_ALTERNATION})\s+(?P<{day_group}>\d{{1,2}})(?!\d)(?:\|[^\]]*)?(?:\]\])?"


def day_month_pattern(month_group, day_group):
    return rf"(?:\[\[)?(?P<{day_group}>\d{{1,2}})\s+(?P<{month_group}>{MONTH_ALTERNATION})(?:\|[^\]]*)?(?:\]\])?"


START_DATE_PATTERNS = [
    re.compile("^" + month_day_pattern("start_month", "start_day")),
    re.compile("^" + day_month_pattern("start_month", "start_day")),
]
END_DATE_PATTERNS = [
    re.compile(r"^\s*(?:–|—|-)\s*" + month_day_pattern("end_month", "end_day")),
    re.compile(r"^\s*(?:–|—|-)\s*" + day_month_pattern("end_month", "end_day")),
    re.compile(r"^\s*(?:–|—|-)\s*\[\[[^\]|]*\|(?P<end_day>\d{1,2})\]\]"),
    re.compile(r"^(?:–|-)(?P<end_day>\d{1,2})(?!\d)"),
]
MONTH_ONLY_PATTERN = re.compile(rf"^(?:\[\[)?(?P<month>{MONTH_ALTERNATION})(?:\]\])?(?=\s*(?:–|—|-|:))")
PARENTHETICAL_PATTERN = re.compile(r"^\s*\((?:[^()]|\([^()]*\))*\)")
SEPARATOR_PATTERN = re.compile("^" + SEPARATOR)
WORLD_WAR_TWO_PREFIX = re.compile(r"^(?:\[\[World War II\|)?WWII(?:\]\])?\s*:\s*")
DATE_TITLE_PATTERN = re.compile(
    rf"^(?:(?:{MONTH_ALTERNATION})(?: \d{{1,2}})?|\d{{1,2}} (?:{MONTH_ALTERNATION})|\d{{1,4}}(?: BC)?|AD \d{{1,4}}|\d{{1,4}}s(?: BC)?|\d{{1,4}} in .+)$"
)
SLUG_PATTERN = re.compile(r"[^a-z0-9]+")

WORLD_WAR_TWO_QID = "Q362"
MAX_LINKS_PER_ENTRY = 10


@dataclass
class YearPageEntry:
    page_title: str
    start: HistoricalDate
    end: HistoricalDate | None
    text: str
    title: str
    links: list
    section: str
    month_heading: str | None
    world_war_two: bool
    entry_id: str = ""


@dataclass
class ParsedDate:
    start_month: int | None
    start_day: int | None
    end_month: int | None
    end_day: int | None
    remainder: str
    month_only: bool = False


def parse_year_title(title):
    plain = re.fullmatch(r"(\d{1,4})", title)
    if plain:
        return int(plain.group(1)) or None
    anno_domini = re.fullmatch(r"AD (\d{1,4})", title)
    if anno_domini:
        return int(anno_domini.group(1)) or None
    before_christ = re.fullmatch(r"(\d{1,4}) BC", title)
    if before_christ:
        return -int(before_christ.group(1))
    return None


def year_page_title(year):
    if year < 0:
        return f"{-year} BC"
    if year < 100:
        return f"AD {year}"
    return str(year)


def normalize_dashes(text):
    replacements = {
        "&ndash;": "–", "&mdash;": "—", "{{snd}}": "–", "{{spnd}}": "–", "{{ndash}}": "–",
        "{{mdash}}": "—", "&nbsp;": " ", "{{nbsp}}": " ",
    }
    for source, target in replacements.items():
        text = text.replace(source, target)
    return text


def parse_leading_date(text):
    for pattern in START_DATE_PATTERNS:
        match = pattern.match(text)
        if not match:
            continue
        start_month = MONTH_NUMBERS[match.group("start_month").lower()]
        start_day = int(match.group("start_day"))
        rest = text[match.end():]
        end_month = None
        end_day = None
        for end_pattern in END_DATE_PATTERNS:
            end_match = end_pattern.match(rest)
            if end_match:
                groups = end_match.groupdict()
                end_month = MONTH_NUMBERS[groups["end_month"].lower()] if groups.get("end_month") else start_month
                end_day = int(groups["end_day"])
                rest = rest[end_match.end():]
                break
        return ParsedDate(start_month, start_day, end_month, end_day, rest)
    month_match = MONTH_ONLY_PATTERN.match(text)
    if month_match:
        month = MONTH_NUMBERS[month_match.group("month").lower()]
        return ParsedDate(month, None, None, None, text[month_match.end():], month_only=True)
    return None


def strip_separator(remainder):
    parenthetical = ""
    match = PARENTHETICAL_PATTERN.match(remainder)
    if match:
        parenthetical = match.group(0).strip()
        remainder = remainder[match.end():]
    if not remainder.strip():
        return parenthetical, True
    separator = SEPARATOR_PATTERN.match(remainder)
    if not separator:
        return None, False
    body = remainder[separator.end():]
    if parenthetical:
        body = parenthetical + " " + body
    return body, True


def incomplete(text):
    return (not text.strip() or text.rstrip().endswith(":")
            or any(mark in text for mark in ("[[", "]]", "{{", "}}", "|", "<!--", "-->"))
            or bool(re.fullmatch(r"(?i)(?:January|February|March|April|May|June|July|August|September|October|November|December|WWII?)\.?", text)))


def make_title(text):
    if len(text) <= 90:
        return text.rstrip(".")
    cut = text[:90].rsplit(" ", 1)[0]
    return cut.rstrip(",;:–— ") + "…"


def is_date_title(title):
    return bool(DATE_TITLE_PATTERN.match(title))


def slugify(text):
    return SLUG_PATTERN.sub("-", text.lower()).strip("-")[:60]


def build_date(page_year, month, day, precision, calendar):
    if month and day:
        if not timescale.is_valid_calendar_date(page_year, month, day, calendar):
            return None
        return HistoricalDate(page_year, month, day, timescale.PRECISION_DAY, calendar)
    if month:
        return HistoricalDate(page_year, month, None, timescale.PRECISION_MONTH, calendar)
    return HistoricalDate(page_year, None, None, precision, calendar)


def calendar_for_year(year):
    return timescale.JULIAN if year < 1583 else timescale.GREGORIAN


def interpret_entry(page_year, parsed, inherited, heading_month, calendar):
    if parsed is None:
        if inherited is not None:
            return inherited
        if heading_month:
            return build_date(page_year, heading_month, None, timescale.PRECISION_MONTH, calendar), None
        return build_date(page_year, None, None, timescale.PRECISION_YEAR, calendar), None
    if heading_month and parsed.start_month != heading_month:
        return None
    if parsed.month_only:
        return build_date(page_year, parsed.start_month, None, timescale.PRECISION_MONTH, calendar), None
    start = build_date(page_year, parsed.start_month, parsed.start_day, timescale.PRECISION_DAY, calendar)
    if start is None:
        return None
    end = None
    if parsed.end_day is not None:
        end = build_date(page_year, parsed.end_month, parsed.end_day, timescale.PRECISION_DAY, calendar)
        if end is None:
            return None
        if timescale.date_window(end)[0] <= timescale.date_window(start)[0]:
            return None
    return start, end


def find_events_lines(wikitext):
    lines = COMMENT_PATTERN.sub("", wikitext).splitlines()
    inside = False
    collected = []
    for line in lines:
        heading = LEVEL_TWO_HEADING.match(line.strip())
        if heading:
            if inside:
                break
            inside = heading.group(1).strip().lower() == "events"
            continue
        if inside:
            collected.append(line)
    return collected


def heading_month_from_stack(heading_stack):
    for _, text in reversed(heading_stack):
        month = MONTH_NUMBERS.get(text.lower())
        if month:
            return month
    return None


def parse_year_page(page_title, wikitext):
    page_year = parse_year_title(page_title)
    if page_year is None:
        return [], 0
    calendar = calendar_for_year(page_year)
    uses_world_war_two_prefix = '"WWII" prefix' in wikitext
    entries = []
    skipped = 0
    heading_stack = []
    parent_date = None
    parent_world_war_two = False
    for raw_line in find_events_lines(wikitext):
        line = raw_line.strip()
        heading = DEEPER_HEADING.match(line)
        if heading:
            level = len(heading.group(1))
            heading_stack = [item for item in heading_stack if item[0] < level]
            heading_stack.append((level, to_plain_text(heading.group(2))))
            parent_date = None
            continue
        bullet = BULLET.match(line)
        if not bullet:
            continue
        depth = len(bullet.group(1))
        body = normalize_dashes(bullet.group(2)).strip()
        heading_month = heading_month_from_stack(heading_stack)
        section = " › ".join(text for _, text in heading_stack)
        inherited = parent_date if depth > 1 else None
        parsed = parse_leading_date(body)
        content = body
        if parsed is not None:
            stripped, ok = strip_separator(parsed.remainder)
            if not ok:
                skipped += 1
                if depth == 1:
                    parent_date = None
                continue
            content = stripped
        interpreted = interpret_entry(page_year, parsed, inherited, heading_month, calendar)
        if interpreted is None:
            skipped += 1
            if depth == 1:
                parent_date = None
            continue
        start, end = interpreted
        world_war_two = depth > 1 and parent_world_war_two
        prefix = WORLD_WAR_TWO_PREFIX.match(content)
        if uses_world_war_two_prefix and prefix:
            world_war_two = True
            content = content[prefix.end():]
        if depth == 1:
            parent_date = (start, end)
            parent_world_war_two = world_war_two
        text = to_plain_text(content)
        if len(text) < 3 or incomplete(text):
            continue
        links = [link for link in extract_links(content) if not is_date_title(link)][:MAX_LINKS_PER_ENTRY]
        entries.append(YearPageEntry(
            page_title=page_title,
            start=start,
            end=end,
            text=text,
            title=make_title(text),
            links=links,
            section=section,
            month_heading=timescale.MONTH_NAMES[heading_month - 1] if heading_month else None,
            world_war_two=world_war_two,
        ))
    assign_entry_ids(entries)
    return entries, skipped


def assign_entry_ids(entries):
    occurrences = {}
    for entry in entries:
        anchor = slugify(entry.links[0]) if entry.links else slugify(" ".join(entry.text.split()[:6]))
        key = (timescale.date_key(entry.start), anchor)
        occurrences[key] = occurrences.get(key, 0) + 1
        entry.entry_id = f"enwiki:{entry.page_title}:{key[0]}:{anchor}:{occurrences[key]}"


def page_url(page_title, section=None):
    url = "https://en.wikipedia.org/wiki/" + urllib.parse.quote(page_title.replace(" ", "_"))
    if section:
        url += "#" + urllib.parse.quote(section.replace(" ", "_"))
    return url


def permanent_url(page_title, revision):
    return "https://en.wikipedia.org/w/index.php?" + urllib.parse.urlencode({"title": page_title, "oldid": revision})
