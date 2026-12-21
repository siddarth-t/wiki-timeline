import hashlib
import re

from . import database, timescale, wikimedia, wikitext, yearpages

BIG_BANG = 13_787_000_000
COSMOS = "Chronology of the universe"
GALAXIES = "List of the most distant astronomical objects"
CLUSTERS = "List of open clusters"
EARTH = "Timeline of Earth"
LIFE = "Timeline of life"
PREHISTORY = "Timeline of prehistory"
ANCIENT = "Timeline of ancient history"
MEDIEVAL = "Timeline of post-classical history"

# Historical years covered by each page, oldest first. Narrow views prefer specialist pages.
SOURCES = {
    COSMOS: (-BIG_BANG, -3_980_000_000),
    GALAXIES: (-13_600_000_000, -12_000_000_000),
    CLUSTERS: (-13_000_000_000, -4_600_000_001),
    EARTH: (-4_600_000_000, -310000),
    LIFE: (-4_550_000_000, -310000),
    PREHISTORY: (-320000, -3201),
    ANCIENT: (-3200, 399),
    MEDIEVAL: (400, 1500),
    "16th century": (1501, 1600),
    **{f"Timeline of the {n}{timescale.ordinal_suffix(n)} century": ((n - 1) * 100 + 1, n * 100)
       for n in range(17, 22)},
}


def sources_for_view(first, last):
    first, last = timescale.historical_year(first), timescale.historical_year(last)
    if first >= -500 and last - first <= 400:
        return []
    middle = (first + last) / 2
    choices = []
    for title, (start, end) in SOURCES.items():
        if start > last or end < first:
            continue
        if title == CLUSTERS and last - first > 9e9:
            continue
        if title == GALAXIES and last - first > 1e9:
            continue
        if title == COSMOS and first >= -4_600_000_000:
            continue
        choices.append((max(0, start - middle, middle - end), title))
    return [title for _, title in sorted(choices)[:2]]


NUMBER = r"(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?"
UNIT = r"(?:bya|ga|mya|ma|kya|ka|bce?|ad|ce)"
DATE = re.compile(
    rf"(?:c\.\s*|ca\.\s*|~\s*)?({NUMBER})\s*({UNIT})?"
    rf"(?:\s*[–—-]\s*({NUMBER})\s*({UNIT})?)?\??", re.I,
)
AGES = {"bya": 1e9, "ga": 1e9, "mya": 1e6, "ma": 1e6, "kya": 1000, "ka": 1000}
HEADING = re.compile(r"^={2,6}\s*(.+?)\s*={2,6}$")


def parse_dates(label, page):
    match = DATE.fullmatch(label.strip().lower())
    if not match:
        return None
    first, unit, last, other = match.groups()
    unit = unit or other
    other = other or unit
    dates = []
    for value, suffix in [(first, unit), (last, other)]:
        if not value:
            continue
        number = float(value.replace(",", ""))
        if number <= 0 or number > BIG_BANG:
            return None
        if suffix in AGES:
            age = round(number * AGES[suffix])
            if page in (COSMOS, GALAXIES):
                age = BIG_BANG - age
            year = timescale.historical_year(1950 - age)
        else:
            if not number.is_integer() or (not suffix and SOURCES[page][0] < 0):
                return None
            year = int(number) * (-1 if suffix in ("bce", "bc") else 1)
        low, high = SOURCES[page]
        if not low <= year <= high:
            return None
        dates.append(timescale.HistoricalDate(year, None, None, timescale.PRECISION_YEAR))
    if len(dates) == 2 and dates[1].year <= dates[0].year:
        return None
    return dates[0], dates[1] if len(dates) == 2 else None


def table_entry(page, cells):
    if page == CLUSTERS and len(cells) == 10 and re.fullmatch(NUMBER, cells[6]):
        return cells[6] + " Ma", "Formation of the open star cluster " + cells[0]
    if page == LIFE and len(cells) == 2:
        return cells[0].split("|")[-1].strip(), cells[1]
    if page == MEDIEVAL and len(cells) >= 3:
        return cells[0], cells[2]
    if page == COSMOS and len(cells) == 5:
        # The second column is elapsed time since the Big Bang.
        label = wikitext.to_plain_text(cells[1].split("<br")[0])
        name = re.sub(r"\[\[#[^|]+\|([^\]]+)\]\]", r"\1", cells[0])
        return label, name + ": " + cells[4]
    if page == GALAXIES and len(cells) == 6 and cells[4] == "Galaxy":
        age = re.fullmatch(r"\{\{val\|(\d+)\}\}", cells[3], re.I)
        if age:
            return age[1] + " Ma", "Light from " + cells[1] + " was emitted about " + age[1] + " million years after the Big Bang."
    return None


def entries(page, text):
    section = ""
    parent_date = ""
    precambrian = False
    cells = []
    for line in wikitext.remove_markup_noise(text).splitlines():
        line = line.strip()
        heading = HEADING.fullmatch(line)
        if heading:
            parent_date = ""
            section = wikitext.to_plain_text(heading[1])
            if page == EARTH and section in ("Precambrian Supereon", "Phanerozoic Eon"):
                precambrian = section == "Precambrian Supereon"
            cells = []
            if section.lower() in ("see also", "references", "further reading", "external links"):
                break
        elif page in (LIFE, MEDIEVAL, COSMOS, GALAXIES, CLUSTERS):
            if line.startswith(("|-", "|}")):
                entry = table_entry(page, cells)
                if entry:
                    yield section, *entry
                cells = []
                if page in (CLUSTERS, GALAXIES) and line.startswith("|}"):
                    break
            elif line.startswith("|") and not line.startswith("|+"):
                cells.extend(cell.strip() for cell in line[1:].split("||"))
        elif line.startswith("**"):
            if parent_date and not line.startswith("***"):
                yield section, section, parent_date + " " + line[2:].strip()
        elif line.startswith("*"):
            parent_date = ""
            body = line[1:].strip()
            if page == EARTH:
                parts = re.split(r"\s+[–—-]\s+", body, maxsplit=1)
            elif section.isdigit() and len(section) == 4:
                if body.endswith(":") and yearpages.parse_leading_date(body):
                    parent_date = body
                    continue
                parts = [section, body]
            else:
                parts = body.split(":", 1)
            if len(parts) == 2:
                if precambrian and re.search(r"\b\d\.\d{3}\s*Ma", parts[0]):
                    continue
                yield section, *parts


def parse(page, revision, text):
    key = "enwiki:" + page
    for section, label, body in entries(page, text):
        label = wikitext.to_plain_text(label)
        if page == ANCIENT and section == "Common Era" and label[-1:].isdigit():
            label += " AD"
        dates = parse_dates(label, page)
        if not dates:
            continue
        start, end = dates
        description = wikitext.to_plain_text(body)
        if section.isdigit() and len(section) == 4:
            parsed = yearpages.parse_leading_date(description)
            if parsed and parsed.remainder.lstrip().startswith(":"):
                start = yearpages.build_date(start.year, parsed.start_month, parsed.start_day,
                                             timescale.PRECISION_YEAR, timescale.GREGORIAN)
                if not start:
                    continue
                if parsed.end_day:
                    end = yearpages.build_date(start.year, parsed.end_month, parsed.end_day,
                                               timescale.PRECISION_YEAR, timescale.GREGORIAN)
                    if not end or (end.month, end.day) < (start.month, start.day):
                        continue
                description = parsed.remainder.lstrip()[1:].strip()
        if description.endswith((" of", " and", " to", " the", " in", " including", " out")):
            continue
        if len(description) < 6 or any(token in description for token in ("[[", "{{", "]]", "}}", "File:", "|")):
            continue
        title = description.split(":")[0] if page == COSMOS else yearpages.make_title(description)
        if page == GALAXIES:
            title = description.split(" was emitted")[0]
        digest = hashlib.sha256(description.encode()).hexdigest()[:16]
        yield {
            "id": f"{key}:{timescale.date_key(start)}:{digest}", "source_key": key, "kind": "timeline_entry",
            "title": title, "description": description, "description_license": "CC-BY-SA-4.0",
            "start": start, "end": end, "is_span": end is not None,
            "source_url": yearpages.page_url(page, section), "source_section": section or None,
            "article_url": yearpages.permanent_url(page, revision), "source_revision": revision,
            "score_adjustment": 40,
        }


def date_label(row):
    def label(year):
        if year < -10000:
            return timescale.format_years_ago(timescale.astronomical_year(year) - 1950)
        return timescale.format_year(year)

    if row["start_precision"] > timescale.PRECISION_YEAR:
        return timescale.format_range(database.row_to_date(row, "start"), database.row_to_date(row, "end"))
    result = label(row["start_year"])
    if row["end_year"] is not None:
        result += " – " + label(row["end_year"])
    return ("c. " if row["start_year"] < 0 else "") + result


def import_timelines(connection, client, refresh=False, log=print):
    saved = {row[0] for row in connection.execute(
        "SELECT identifier FROM sources WHERE kind = 'enwiki_timeline' AND status = 'active'"
    )}
    titles = [title for title in SOURCES if refresh or title not in saved]
    pages = wikimedia.fetch_page_wikitext(client, titles)
    for title in titles:
        if not pages.get(title):
            log(f"Skipped unavailable page: {title}")
            continue
        try:
            count = store(connection, title, *pages[title])
        except ValueError as error:
            log(f"Skipped {title}: {error}")
            continue
        log(f"{title}: {count} entries")


def store(connection, page, revision, text):
    events = list(parse(page, revision, text))
    if not events:
        raise ValueError(f"No recognized dates in {page}")
    count, _ = database.replace_source_events(connection, "enwiki:" + page, "enwiki_timeline", page, revision, events)
    return count


# Match specific events across chronologies with different wording and rounded ages.
ALIASES = {
    "planet earth forms": "formation of earth",
    "mammoths appear in the fossil record": "the mammoth appears",
    "according to the giant-impact hypothesis, the moon originated": "formation of moon",
    "cambrian explosion:": "cambrian explosion",
    "permian mass extinction": "permian-triassic mass extinction",
    "the permian–triassic extinction event": "permian-triassic mass extinction",
    "massive triassic/jurassic extinction": "end-triassic mass extinction",
    "the cretaceous–paleogene extinction event": "cretaceous-paleogene mass extinction",
    "earliest demonstrable evidence of the controlled use of fire": "evidence of controlled fire",
    "approximate date of appearance of homo sapiens (jebel irhoud": "early homo sapiens in africa",
    "stonehenge construction begins": "stonehenge’s first earthwork enclosure is built",
    "king khufu completes the great pyramid of giza": "formation of great pyramid of giza",
}


def duplicates(connection):
    rows = connection.execute(
        "SELECT id, CASE WHEN title LIKE '%…' THEN COALESCE(description, title) ELSE title END AS title, "
        "start_year, end_year, start_month, start_dom, end_month, end_dom FROM events WHERE kind = 'timeline_entry' ORDER BY id"
    ).fetchall()
    if not rows:
        return {}
    known = {}
    for row in connection.execute(
        "SELECT id, CASE WHEN title LIKE '%…' THEN COALESCE(description, title) ELSE title END AS title, "
        "start_year, end_year, start_month, start_dom, end_month, end_dom FROM events WHERE kind != 'timeline_entry' ORDER BY id"
    ):
        known.setdefault((row["title"].casefold(), *row[2:]), row["id"])
    result = {}
    for row in rows:
        title = row["title"].casefold()
        key = (title, *row[2:])
        canonical = known.get(key)
        if not canonical:
            alias = next((name for prefix, name in ALIASES.items() if title.startswith(prefix)), title)
            if alias != title or title == "recombination":
                canonical = next((event_id for (name, year, *_), event_id in known.items()
                                  if name == alias and abs(year - row["start_year"]) <= max(2, abs(year) * 0.08)), None)
        if canonical:
            result[row["id"]] = canonical
        else:
            known[key] = row["id"]
    return result
