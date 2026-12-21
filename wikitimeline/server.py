import gzip
from contextlib import closing
import json
import math
import mimetypes
import sqlite3
import threading
from concurrent.futures import Future
import urllib.parse
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from . import chronologies, database, derive, discovery, importer, labels, live, milestones, ranking, sync, timescale, wikimedia
from .classify import HISTORIES, PERIOD_TOPICS, TOPIC_ORDER, is_history

WEB_ROOT = Path(__file__).resolve().parent.parent / "web"
MAX_BUCKETS = 80
MAX_PER_BUCKET = 20
MAX_SPANS = 60

STATIC_TYPES = {
    ".html": "text/html; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".svg": "image/svg+xml",
    ".json": "application/json; charset=utf-8",
}


class BadRequest(Exception):
    pass


def number_param(params, name, default=None):
    values = params.get(name)
    if not values or values[0] == "":
        if default is None:
            raise BadRequest(f"missing parameter {name}")
        return default
    try:
        value = float(values[0])
        if not math.isfinite(value) or abs(value) > 2 ** 53:
            raise ValueError
        return value
    except ValueError:
        raise BadRequest(f"parameter {name} must be a number")


def text_param(params, name):
    values = params.get(name)
    if not values:
        return None
    value = values[0].strip()
    return value or None


def like_pattern(text):
    escaped = text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


SUBJECT_IDS = """SELECT COALESCE(e.duplicate_of, e.id) FROM event_links l
                 JOIN timeline_events e ON e.id = l.event_id WHERE l.qid = :subject
                 UNION SELECT COALESCE(duplicate_of, id) FROM timeline_events WHERE subject_qid = :subject"""


def build_filters(connection, params):
    clauses = []
    bonus_terms = []
    arguments = {}
    for name in ("topic", "history"):
        value = text_param(params, name)
        if value:
            clauses.append(f"EXISTS (SELECT 1 FROM event_topics ft WHERE ft.event_id = e.id AND ft.topic = :{name})")
            arguments[name] = value
    if "topic" in arguments:
        bonus_terms.append("CASE WHEN e.primary_topic = :topic THEN 6 ELSE 0 END")
    subject = text_param(params, "subject")
    if subject:
        clauses.append(f"e.id IN ({SUBJECT_IDS})")
        bonus_terms.append("CASE WHEN e.subject_qid = :subject THEN 40 ELSE 0 END")
        arguments["subject"] = subject
    person = text_param(params, "person")
    if person:
        clauses.append("EXISTS (SELECT 1 FROM event_people fp WHERE fp.event_id = e.id AND fp.person_qid = :person)")
        bonus_terms.append(
            "COALESCE((SELECT MAX(CASE fp.role WHEN 'subject' THEN 14 WHEN 'participant' THEN 8 ELSE 2 END) "
            "FROM event_people fp WHERE fp.event_id = e.id AND fp.person_qid = :person), 0)"
        )
        arguments["person"] = person
    parent = text_param(params, "parent")
    if parent:
        clauses.append(
            "(e.subject_qid = :parent AND e.kind IN ('span', 'point', 'beginning', 'ending', 'formation', 'dissolution') "
            "OR EXISTS (SELECT 1 FROM event_parents fe WHERE fe.event_id = e.id AND fe.parent_qid = :parent))"
        )
        bonus_terms.append(
            "CASE WHEN e.subject_qid = :parent THEN 40 ELSE COALESCE((SELECT MAX(CASE WHEN fe.via = :page_prefix THEN -8 "
            "WHEN fe.depth = 1 THEN 12 WHEN fe.depth = 2 THEN 8 ELSE 4 END) "
            "FROM event_parents fe WHERE fe.event_id = e.id AND fe.parent_qid = :parent), 0) END"
        )
        arguments["parent"] = parent
        arguments["page_prefix"] = derive.PAGE_PREFIX
    period = text_param(params, "period")
    if period:
        row = connection.execute("SELECT start_day, end_day FROM events WHERE id = ?", (period,)).fetchone()
        if row is None:
            raise BadRequest("unknown period")
        clauses.append("e.end_day >= :period_start AND e.start_day <= :period_end")
        arguments["period_start"] = row["start_day"]
        arguments["period_end"] = row["end_day"]
    where = "".join(f" AND {clause}" for clause in clauses)
    bonus = " + ".join(bonus_terms) if bonus_terms else "0"
    return where, bonus, arguments


def date_label(row):
    if row["kind"] == "timeline_entry":
        return chronologies.date_label(row)
    milestone = milestones.catalog().get(row["id"])
    if milestone:
        return milestone["date"]
    start = database.row_to_date(row, "start")
    end = database.row_to_date(row, "end")
    return timescale.format_range(start, end)


def event_attribution(row):
    wikipedia = row["source_key"].startswith("enwiki:")
    return {
        "sourceName": source_name(row),
        "sourceUrl": row["source_url"],
        "revision": row["source_revision"],
        "permanentUrl": row["article_url"] if wikipedia else None,
        "authorsUrl": row["source_url"].split("#")[0] + "?action=history" if wikipedia and row["source_url"] else None,
        "license": wikimedia.LICENSES.get(row["description_license"], {"name": "", "url": ""}),
    }


def summarize(row):
    return {
        "id": row["id"],
        "title": row["title"],
        "start": row["start_day"],
        "end": row["end_day"],
        "span": bool(row["is_span"]),
        "kind": row["kind"],
        "topic": row["primary_topic"],
        "score": round(row["rank_score"], 2),
        "date": date_label(row),
        **event_attribution(row),
    }


SUMMARY_COLUMNS = (
    "e.id, e.title, e.kind, e.is_span, e.start_day, e.end_day, e.primary_topic, e.calendar, "
    "e.source_key, e.subject_qid, e.source_url, e.article_url, e.source_revision, e.description_license, "
    "e.start_year, e.start_month, e.start_dom, e.start_precision, e.end_year, e.end_month, e.end_dom, e.end_precision"
)


BUCKET_ORIGIN_DAY = -(2 ** 44)


def bucket_days(approximate_days):
    return 2 ** max(0, min(44, round(math.log2(max(1.0, approximate_days)))))


def add_marker_labels(connection, events):
    entries = {}
    for event in events:
        if event["kind"] in ("year_entry", "timeline_entry"):
            entries[event["id"]] = event
        else:
            event["label"] = labels.marker_label(event["kind"], event["title"])

    # Only read text and article links for the selected markers.
    for ids in wikimedia.batched(entries, 500):
        rows = connection.execute(f"""
            SELECT e.id, e.start_year, substr(e.description, 1, 320) AS detail,
                   group_concat(en.enwiki_title, char(31)) AS articles
            FROM timeline_events e
            LEFT JOIN event_links l ON l.event_id = e.id AND l.role = 'mentioned'
            LEFT JOIN entities en ON en.qid = l.qid
            WHERE e.id IN ({','.join('?' for _ in ids)})
            GROUP BY e.id
        """, ids)
        for row in rows:
            event = entries[row["id"]]
            title = event["title"]
            if row["detail"] and title.endswith("…"):
                title = row["detail"]
                event["preview"] = labels.excerpt(title, 240)
            articles = tuple(row["articles"].split("\x1f")) if row["articles"] else ()
            event["label"] = labels.marker_label(event["kind"], title, articles, row["start_year"])


def events_in_view(connection, params):
    view_start = int(number_param(params, "start"))
    view_end = int(number_param(params, "end"))
    if view_end <= view_start:
        raise BadRequest("end must be after start")
    buckets = int(min(MAX_BUCKETS, max(1, number_param(params, "buckets", 24))))
    per_bucket = int(min(MAX_PER_BUCKET, max(1, number_param(params, "per", 6))))
    view_length = float(view_end - view_start)
    visible_start = int(number_param(params, "count_start", view_start))
    visible_end = int(number_param(params, "count_end", view_end))
    if visible_end <= visible_start:
        raise BadRequest("count_end must be after count_start")
    visible_years = (visible_end - visible_start) / ranking.DAYS_PER_YEAR
    explicit_subject = any(text_param(params, key) for key in ("person", "parent", "period", "history", "subject"))
    focused = explicit_subject or bool(text_param(params, "topic"))
    detail = int(min(4, max(0, number_param(params, "detail", 2))))
    cluster_recent = visible_years >= ranking.CLUSTER_YEARS * ranking.DETAIL_FACTORS[detail] and not focused

    def view_score(base, kind, title, description, year, source, days, depth):
        duration = days / ranking.DAYS_PER_YEAR
        if not ranking.visible_at_scale(kind, description, year, source, visible_years, explicit_subject,
                                        title, base, duration, depth, detail):
            return None
        return ranking.score(base, kind, title, description, year, source, visible_years, focused, duration, depth)

    connection.create_function("calendar_container", 2, ranking.calendar_container, deterministic=True)
    connection.create_function("view_score", 8, view_score, deterministic=True)
    rank_score = """view_score(e.base_score, e.kind, e.title, e.description, e.start_year, e.source_key,
        CASE WHEN e.is_span THEN e.end_day - e.start_day ELSE 0 END,
        CASE WHEN e.subject_qid IS NOT NULL THEN COALESCE(
            (SELECT MAX(depth) FROM event_parents WHERE event_id = e.id AND via = 'part of'), 0) ELSE 0 END)"""
    minimum_span = max(1, int((visible_end - visible_start) * 0.012))
    where, bonus, arguments = build_filters(connection, params)
    event_where = where + " AND NOT calendar_container(e.title, e.kind)"
    if not explicit_subject:
        # A century-only date belongs in an overview, not on its first day.
        precision = timescale.PRECISION_YEAR
        while precision > 0 and visible_end - visible_start >= 365 * 10 ** (10 - precision):
            precision -= 1
        event_where += " AND (e.kind != 'point' OR e.start_precision >= :precision)"
        arguments["precision"] = precision
    if not explicit_subject and visible_years > 400 * ranking.DETAIL_FACTORS[detail]:
        event_where += " AND e.kind != 'year_entry' AND e.kind NOT IN ('award', 'marriage', 'took_office', 'left_office', 'birth', 'death')"
    if not explicit_subject and visible_years <= live.WIDEST_VIEW_YEARS:
        event_where += """ AND (e.kind != 'timeline_entry' OR e.start_year < -800 OR NOT EXISTS (
            SELECT 1 FROM sources s WHERE s.source_key = 'enwiki:' || CASE
            WHEN e.start_year < 0 THEN -e.start_year || ' BC'
            WHEN e.start_year < 100 THEN 'AD ' || e.start_year ELSE e.start_year END
            AND s.event_count > 0))"""
    if cluster_recent:
        event_where += f" AND e.start_year < {ranking.RECENT_YEAR}"
    arguments.update({
        "view_start": view_start,
        "view_end": view_end,
        "bucket_days": bucket_days(view_length / buckets),
        "bucket_origin": BUCKET_ORIGIN_DAY,
        "per_bucket": per_bucket,
        "minimum_span": minimum_span,
        "visible_start": visible_start, "visible_end": visible_end,
        "repeat_penalty": 0 if explicit_subject else 12,
    })
    # Keep the panning margin from displacing on-screen events.
    point_sql = f"""
        WITH candidates AS (
            SELECT {SUMMARY_COLUMNS}, {rank_score} + {bonus} AS raw_score,
                   COALESCE(e.subject_qid, e.primary_qid, e.id) AS subject,
                   e.start_day >= :visible_start AND e.start_day < :visible_end AS in_view,
                   (e.start_day - :bucket_origin) / :bucket_days AS bucket,
                   (e.start_day - :bucket_origin) / MAX(1, :bucket_days / 4) AS sub_bucket
            FROM timeline_events e
            WHERE e.duplicate_of IS NULL
              AND e.start_day >= :view_start AND e.start_day < :view_end
              AND (e.is_span = 0 OR e.end_day - e.start_day < :minimum_span)
              {event_where}
        ), varied AS (
            SELECT *, raw_score - :repeat_penalty * MIN(3, ROW_NUMBER() OVER (
                PARTITION BY subject, kind, in_view
                ORDER BY raw_score DESC, id) - 1) AS rank_score
            FROM candidates WHERE raw_score IS NOT NULL
        ), spread AS (
            SELECT *, ROW_NUMBER() OVER (PARTITION BY sub_bucket ORDER BY in_view DESC, rank_score DESC, id) AS sub_rank FROM varied
        )
        SELECT * FROM (
            SELECT *, ROW_NUMBER() OVER (PARTITION BY bucket ORDER BY in_view DESC, sub_rank, rank_score DESC, id) AS bucket_rank FROM spread
        ) WHERE bucket_rank <= :per_bucket
        ORDER BY rank_score DESC, id
    """
    span_sql = f"""
        SELECT {SUMMARY_COLUMNS}, {rank_score} + {bonus} AS rank_score
        FROM timeline_events e
        WHERE e.duplicate_of IS NULL AND e.is_span = 1
          AND e.start_day < :view_end AND e.end_day >= :view_start
          AND e.end_day - e.start_day >= :minimum_span
          {event_where}
          AND rank_score IS NOT NULL
        ORDER BY (e.start_day < :visible_end AND e.end_day >= :visible_start) DESC, rank_score DESC, e.id
        LIMIT {MAX_SPANS}
    """
    count_sql = f"""
        SELECT COUNT(*) FROM timeline_events e
        WHERE e.duplicate_of IS NULL AND e.start_day < :visible_end AND e.end_day >= :visible_start {where}
    """
    points = [summarize(row) for row in connection.execute(point_sql, arguments)]
    spans = [summarize(row) for row in connection.execute(span_sql, arguments)]
    add_marker_labels(connection, points + spans)
    in_view = connection.execute(count_sql, arguments).fetchone()[0]
    if cluster_recent:
        recent = connection.execute(f"""
            SELECT COUNT(*) AS count, MIN(e.start_day) AS first, MAX(e.end_day) AS last
            FROM timeline_events e WHERE e.duplicate_of IS NULL AND e.start_year >= :recent_year
              AND e.start_day >= :visible_start AND e.start_day < :visible_end
              AND NOT calendar_container(e.title, e.kind) {where}
        """, dict(arguments, recent_year=ranking.RECENT_YEAR)).fetchone()
        if recent["count"]:
            points.append({
                "id": "cluster:recent", "title": "Recent history", "start": recent["first"], "end": recent["last"],
                "span": False, "kind": "cluster", "topic": None, "score": 60,
                "date": f"{recent['count']:,} recorded events · zoom in", "count": recent["count"],
                "zoomStart": recent["first"], "zoomEnd": recent["last"] + 1,
            })
    return {"points": points, "spans": spans, "inView": in_view}


def event_list(connection, params):
    start, end = int(number_param(params, "start")), int(number_param(params, "end"))
    if end <= start:
        raise BadRequest("end must be after start")
    where, _, args = build_filters(connection, params)
    args.update(start=start, end=end, offset=max(0, int(number_param(params, "offset", 0))))
    query = text_param(params, "q")
    if query:
        where += " AND e.title LIKE :pattern ESCAPE '\\'"
        args["pattern"] = like_pattern(query)
    matches = f"FROM timeline_events e WHERE e.duplicate_of IS NULL AND e.start_day < :end AND e.end_day >= :start {where}"
    total = connection.execute(f"SELECT COUNT(*) {matches}", args).fetchone()[0]
    rows = connection.execute(f"""
        SELECT {SUMMARY_COLUMNS}, e.base_score AS rank_score FROM timeline_events e JOIN (
            SELECT e.id {matches}
            ORDER BY e.start_day < :start, e.start_day, e.id LIMIT 50 OFFSET :offset
        ) page ON page.id = e.id ORDER BY e.start_day < :start, e.start_day, e.id
    """, args)
    return {"items": [summarize(row) for row in rows], "total": total}


MAX_DENSITY_BINS = 400


def event_density(connection, params):
    range_start = int(number_param(params, "start"))
    range_end = int(number_param(params, "end"))
    if range_end <= range_start:
        raise BadRequest("end must be after start")
    bins = int(min(MAX_DENSITY_BINS, max(1, number_param(params, "bins", 120))))
    where, _, arguments = build_filters(connection, params)
    arguments.update({"range_start": range_start, "range_end": range_end, "bins": bins, "range_length": float(range_end - range_start)})
    counts = [0] * bins
    for row in connection.execute(
        f"""SELECT CAST((e.start_day - :range_start) * :bins / :range_length AS INTEGER) AS bin, COUNT(*) AS count
            FROM timeline_events e
            WHERE e.duplicate_of IS NULL AND e.start_day >= :range_start AND e.start_day < :range_end {where}
            GROUP BY bin""",
        arguments,
    ):
        counts[min(bins - 1, max(0, row["bin"]))] += row["count"]
    return {"start": range_start, "end": range_end, "counts": counts}


MAX_COUNT_EDGES = 64


def event_counts(connection, params):
    text = text_param(params, "edges") or ""
    try:
        edges = [int(float(value)) for value in text.split(",") if value]
    except (ValueError, OverflowError):
        raise BadRequest("edges must be numbers")
    if not 2 <= len(edges) <= MAX_COUNT_EDGES or edges != sorted(edges) or any(abs(value) > 2 ** 53 for value in edges):
        raise BadRequest(f"edges must be 2 to {MAX_COUNT_EDGES} ascending day numbers")
    where, _, arguments = build_filters(connection, params)
    counts = []
    for first, last in zip(edges, edges[1:]):
        counts.append(connection.execute(
            f"SELECT COUNT(*) FROM timeline_events e WHERE e.duplicate_of IS NULL AND e.start_day >= :first AND e.start_day < :last {where}",
            dict(arguments, first=first, last=last),
        ).fetchone()[0])
    return {"edges": edges, "counts": counts}


def entity_link(entities_row):
    if entities_row is None:
        return None
    title = entities_row["enwiki_title"]
    return {
        "qid": entities_row["qid"],
        "label": entities_row["label"] or entities_row["qid"],
        "wikipedia": "https://en.wikipedia.org/wiki/" + urllib.parse.quote(title.replace(" ", "_")) if title else None,
        "wikidata": f"https://www.wikidata.org/wiki/{entities_row['qid']}",
    }


def entity_parents(connection, qid):
    row = connection.execute("SELECT parents FROM entities WHERE qid = ?", (qid,)).fetchone()
    return json.loads(row["parents"]) if row else []


def leads_to(connection, qid, target):
    frontier, seen = [qid], {qid}
    for _ in range(derive.MAX_PARENT_DEPTH):
        frontier = [parent for item in frontier for parent in entity_parents(connection, item) if parent not in seen]
        if target in frontier:
            return True
        seen.update(frontier)
    return False


def first_leading_to(connection, candidates, target):
    return next((qid for qid in candidates if qid != target and leads_to(connection, qid, target)), None)


def parent_reason(connection, row, parent, label_of, linked_qids, hint_qids):
    target, depth, via = parent["parent_qid"], parent["depth"], parent["via"]
    label = label_of(target)
    page = row["source_key"].split(":", 1)[1]
    if via == derive.PAGE_PREFIX:
        hint = next(iter(hint_qids), target)
        if hint == target:
            return f"Only because Wikipedia's {page} page tags this entry with {label}"
        return f"Only because Wikipedia's {page} page tags this entry with {label_of(hint)}, which is part of {label}"
    if via == "linked article":
        return f"Links to the {label} article and falls within its dates"
    if via == "part of linked article":
        through = first_leading_to(connection, linked_qids, target)
        return f"Links to {label_of(through)}, which is part of {label}" if through else f"Links to an article that is part of {label}"
    if depth > 1:
        through = first_leading_to(connection, entity_parents(connection, row["subject_qid"]), target)
        if through:
            return f"Wikidata lists it as part of {label_of(through)}, which is part of {label}"
    return f"Wikidata lists it as part of {label}"


def source_name(row):
    milestone = milestones.catalog().get(row["id"])
    if milestone:
        return milestone["source_name"]
    if row["source_key"].startswith("enwiki:"):
        return f"Wikipedia: {row['source_key'].split(':', 1)[1]}"
    return f"Wikidata: {row['subject_qid']}"


def event_detail(connection, params):
    event_id = text_param(params, "id")
    if not event_id:
        raise BadRequest("missing id")
    row = connection.execute("SELECT * FROM events WHERE id = ?", (event_id,)).fetchone()
    if row is None:
        return None
    if row["duplicate_of"]:
        row = connection.execute("SELECT * FROM events WHERE id = ?", (row["duplicate_of"],)).fetchone()
        if row is None:
            return None
        event_id = row["id"]

    def entity(qid):
        return connection.execute("SELECT * FROM entities WHERE qid = ?", (qid,)).fetchone()

    people = []
    for person in connection.execute(
        "SELECT person_qid, role FROM event_people WHERE event_id = ? ORDER BY CASE role WHEN 'subject' THEN 0 WHEN 'participant' THEN 1 ELSE 2 END",
        (event_id,),
    ):
        link = entity_link(entity(person["person_qid"]))
        if link:
            link["role"] = person["role"]
            people.append(link)
    def label_of(qid):
        found = entity(qid)
        return found["label"] if found and found["label"] else qid

    links_by_role = {}
    for linked in connection.execute("SELECT qid, role FROM event_links WHERE event_id = ? ORDER BY position", (event_id,)):
        links_by_role.setdefault(linked["role"], []).append(linked["qid"])
    parents = []
    for parent in connection.execute(
        "SELECT parent_qid, depth, via FROM event_parents WHERE event_id = ? ORDER BY via = ?, depth",
        (event_id, derive.PAGE_PREFIX),
    ):
        link = entity_link(entity(parent["parent_qid"]))
        if link:
            link["depth"] = parent["depth"]
            link["weak"] = parent["via"] == derive.PAGE_PREFIX
            link["reason"] = parent_reason(
                connection, row, parent, label_of, links_by_role.get("mentioned", []), links_by_role.get("parent_hint", []),
            )
            parents.append(link)
    related = []
    for linked in connection.execute(
        "SELECT DISTINCT qid, role FROM event_links WHERE (event_id = ? OR event_id IN "
        "(SELECT id FROM events WHERE duplicate_of = ?)) AND role IN ('mentioned', 'object') ORDER BY position",
        (event_id, event_id),
    ):
        link = entity_link(entity(linked["qid"]))
        if link and all(person["qid"] != link["qid"] for person in people):
            related.append(link)
    topics = [topic["topic"] for topic in connection.execute(
        "SELECT topic FROM event_topics WHERE event_id = ? ORDER BY is_primary DESC, topic", (event_id,)
    )]
    also_described = []
    for duplicate in connection.execute("SELECT * FROM events WHERE duplicate_of = ?", (event_id,)):
        credit = event_attribution(duplicate)
        also_described.append({
            "id": duplicate["id"],
            "text": (duplicate["description"] or duplicate["title"]) if duplicate["source_key"].startswith("enwiki:") else duplicate["title"],
            "title": duplicate["title"],
            "source": duplicate["source_url"],
            "permanent": duplicate["article_url"],
            "page": duplicate["source_key"].split(":", 1)[1],
            "sourceName": credit["sourceName"],
            "authorsUrl": credit["authorsUrl"],
            "changes": credit["license"].get("changes"),
            "revision": duplicate["source_revision"],
            "license": duplicate["description_license"] or "",
            "licenseUrl": credit["license"]["url"],
        })
    subject = entity_link(entity(row["subject_qid"])) if row["subject_qid"] else None
    label = None
    if row["kind"] in ("year_entry", "timeline_entry") and row["description"]:
        marker = dict(id=event_id, title=row["title"], kind=row["kind"])
        add_marker_labels(connection, [marker])
        label = marker.get("label")
    return {
        "label": label,
        "id": row["id"],
        "title": row["title"],
        "date": date_label(row),
        "span": bool(row["is_span"]),
        "start": row["start_day"],
        "end": row["end_day"],
        "kind": row["kind"],
        "description": row["description"],
        **event_attribution(row),
        "articleUrl": None if row["source_key"].startswith("enwiki:") else row["article_url"],
        "section": row["source_section"],
        "subject": subject,
        "people": people,
        "parents": parents,
        "related": related[:12],
        "topics": [topic for topic in topics if not is_history(topic)],
        "histories": [topic for topic in topics if is_history(topic)],
        "alsoDescribed": also_described,
        "score": row["base_score"],
        "calendar": row["calendar"],
    }


def first_and_last(connection):
    first = connection.execute(
        f"SELECT {SUMMARY_COLUMNS}, 0 AS rank_score FROM timeline_events e WHERE duplicate_of IS NULL ORDER BY start_day ASC LIMIT 1"
    ).fetchone()
    last = connection.execute(
        f"SELECT {SUMMARY_COLUMNS}, 0 AS rank_score FROM timeline_events e WHERE duplicate_of IS NULL ORDER BY end_day DESC LIMIT 1"
    ).fetchone()
    return first, last


def topic_counts(connection):
    return {row["topic"]: row["count"] for row in connection.execute(
        """SELECT topic, COUNT(*) AS count FROM event_topics
           WHERE event_id NOT IN (SELECT id FROM events WHERE duplicate_of IS NOT NULL)
             AND event_id NOT IN (SELECT event_id FROM omitted_events) GROUP BY topic"""
    )}


def meta(connection):
    total = connection.execute("SELECT COUNT(*) FROM timeline_events WHERE duplicate_of IS NULL").fetchone()[0]
    merged = connection.execute("SELECT COUNT(*) FROM events WHERE duplicate_of IS NOT NULL").fetchone()[0]
    first, last = first_and_last(connection)
    by_kind = {row["kind"]: row["count"] for row in connection.execute(
        "SELECT kind, COUNT(*) AS count FROM sources WHERE status = 'active' GROUP BY kind"
    )}
    pages = [row["identifier"] for row in connection.execute(
        "SELECT identifier FROM sources WHERE kind = 'enwiki_year' AND status = 'active'"
    )]
    pages.sort(key=lambda title: timescale.astronomical_year(int(title.split()[0]) * (-1 if title.endswith("BC") else 1)) if title.split()[0].isdigit() else 0)
    topics = topic_counts(connection)
    return {
        "totalEvents": total,
        "mergedDuplicates": merged,
        "first": {"day": first["start_day"], "label": date_label(first)} if first else None,
        "last": {"day": last["end_day"], "label": timescale.format_date(database.row_to_date(last, "end") or database.row_to_date(last, "start"))} if last else None,
        "wikidataItems": by_kind.get("wikidata", 0),
        "timelinePages": by_kind.get("enwiki_timeline", 0),
        "yearPages": pages,
        "lastSync": sync.last_successful_sync(connection),
        "starterSnapshot": database.get_setting(connection, "starter_snapshot"),
        "topics": [{"value": topic, "count": topics[topic]} for topic in TOPIC_ORDER if topic in topics],
        "histories": sorted(filter(is_history, topics), key=topics.get, reverse=True),
        "countryNames": {name: country_name(name) for name in topics if is_history(name)},
    }


TOPIC_ALIASES = {
    "American history": ("america", "us", "usa", "united states of america"),
    "British history": ("uk", "britain", "great britain", "england"),
    "War & conflict": ("wars", "military", "battles"),
    "Politics & government": ("political", "elections", "presidents"),
    "Science & technology": ("tech", "inventions", "scientific discoveries"),
    "Culture & arts": ("art", "music", "literature", "film"),
    "Earth & life": ("evolution", "geology", "biology", "dinosaurs"),
    "Space & astronomy": ("universe", "spaceflight", "cosmos"),
    "Disasters & disease": ("pandemics", "natural disasters"),
    "Empires & eras": ("civilizations", "dynasties"),
    "Lives": ("people", "biographies", "births", "deaths"),
    "Economy": ("economics", "finance", "trade"),
}


def country_name(name):
    return HISTORIES[name][0] if name in HISTORIES else name.removeprefix("History of ")


def topic_suggestions(counts, query):
    if query and not query.strip("."):
        return []
    query = query.casefold().replace(".", "").replace(" and ", " & ")
    by_country = query.startswith("history of ")
    if by_country:
        query = query.removeprefix("history of ").removeprefix("the ")
    matches = []
    for name, count in counts.items():
        terms = [name.casefold(), *TOPIC_ALIASES.get(name, ())]
        if is_history(name):
            terms.append(country_name(name).casefold())
            terms.extend([alias + " history" for alias in terms[1:]])
        elif by_country:
            continue
        if query and not any(term.startswith(query) or " " + query in term for term in terms):
            continue
        matches.append((query in terms, any(term.startswith(query) for term in terms), count, name))
    return [{"type": "history" if is_history(name) else "topic", "value": name, "label": name, "count": count}
            for _, _, count, name in sorted(matches, reverse=True)]


def facets(connection, params, cache=None):
    query = " ".join((text_param(params, "q") or "").split())
    if len(query) > 100:
        raise BadRequest("Search is limited to 100 characters")
    counts = cache("topics", lambda: topic_counts(connection)) if cache else topic_counts(connection)
    topics = topic_suggestions(counts, query)
    if not query or (len(query.replace(".", "")) <= 2 and topics):
        subjects = [item for item in topics if item["type"] == "topic"][:5]
        histories = [item for item in topics if item["type"] == "history"][:3]
        return {"topics": topics[:6] if query else subjects + histories, "parents": [], "people": [], "periods": [], "events": []}
    query = {"ww1": "World War I", "ww2": "World War II", "wwi": "World War I", "wwii": "World War II",
             "worldwar2": "World War II", "worldwar1": "World War I"}.get(
        query.casefold().replace(" ", ""), query)
    if query.split()[0].lower().replace(".", "") in ("us", "usa") and " " in query:
        query = "American " + query.split(" ", 1)[1]
    pattern = like_pattern(query)
    limit = 6
    people = [
        {"type": "person", "value": row["qid"], "label": row["label"], "detail": row["description"], "count": row["count"]}
        for row in connection.execute(
            """SELECT en.qid, en.label, en.description, COUNT(*) AS count FROM entities en
               CROSS JOIN event_people p ON en.qid = p.person_qid
               CROSS JOIN timeline_events e ON e.id = p.event_id AND e.duplicate_of IS NULL
               WHERE en.qid IN (SELECT qid FROM entities INDEXED BY entity_names WHERE label LIKE ? ESCAPE '\\')
               GROUP BY en.qid ORDER BY en.label = ? COLLATE NOCASE DESC, (en.label LIKE ? ESCAPE '\\') DESC,
               (en.label LIKE ? ESCAPE '\\') DESC, count DESC, en.sitelinks DESC LIMIT ?""",
            (pattern, query, pattern[1:], "% " + pattern[1:], limit),
        )
    ]
    parents = []
    for row in connection.execute(
        """SELECT en.qid, en.label, en.description, COUNT(*) AS count FROM entities en
           CROSS JOIN event_parents ep ON en.qid = ep.parent_qid
           CROSS JOIN timeline_events e ON e.id = ep.event_id AND e.duplicate_of IS NULL
           WHERE en.qid IN (SELECT qid FROM entities INDEXED BY entity_names WHERE label LIKE ? ESCAPE '\\')
           GROUP BY en.qid HAVING count >= 2 ORDER BY en.label = ? COLLATE NOCASE DESC,
           ((' ' || en.label || ' ') LIKE ? ESCAPE '\\') DESC, (en.label LIKE ? ESCAPE '\\') DESC,
           (en.label LIKE ? ESCAPE '\\') DESC, count DESC LIMIT ?""",
        (pattern, query, "% " + pattern[1:-1] + " %", pattern[1:], "% " + pattern[1:], limit),
    ):
        bounds = parent_bounds(connection, row["qid"])
        parents.append({
            "type": "parent", "value": row["qid"], "label": row["label"], "detail": row["description"],
            "count": row["count"], "start": bounds[0], "end": bounds[1],
        })
    topic_placeholders = ", ".join("?" for _ in PERIOD_TOPICS)
    periods = [
        {"type": "period", "value": row["id"], "label": row["title"], "detail": date_label(row),
         "start": row["start_day"], "end": row["end_day"], **event_attribution(row)}
        for row in connection.execute(
            f"""SELECT {SUMMARY_COLUMNS}, e.base_score AS rank_score FROM timeline_events e
                WHERE e.kind = 'span' AND e.is_span = 1 AND e.duplicate_of IS NULL AND e.title LIKE ? ESCAPE '\\'
                  AND EXISTS (SELECT 1 FROM event_topics t WHERE t.event_id = e.id AND t.topic IN ({topic_placeholders}))
                ORDER BY e.title = ? COLLATE NOCASE DESC, (e.title LIKE ? ESCAPE '\\') DESC, e.base_score DESC LIMIT ?""",
            (pattern, *sorted(PERIOD_TOPICS), query, pattern[1:], limit),
        )
    ]
    events = [
        {"type": "event", "value": row["id"], "label": row["title"], "detail": date_label(row),
         "start": row["start_day"], "end": row["end_day"], **event_attribution(row)}
        for row in connection.execute(
            f"""SELECT {SUMMARY_COLUMNS} FROM timeline_events e
                WHERE e.id IN (SELECT id FROM events INDEXED BY event_titles
                               WHERE duplicate_of IS NULL AND title LIKE ? ESCAPE '\\')
                ORDER BY e.title = ? COLLATE NOCASE DESC, (e.title LIKE ? ESCAPE '\\') DESC,
                         (e.title LIKE ? ESCAPE '\\') DESC, e.base_score DESC, e.start_day, e.id LIMIT ?""",
            (pattern, query, pattern[1:], "% " + pattern[1:], limit),
        )
    ]
    if topics:
        # Avoid unrelated fragments such as Warsaw and Warren for "war".
        needle = " " + query.casefold()
        def related(item):
            label = " " + item["label"].casefold() + " "
            return needle + (" " if len(query) <= 3 else "") in label

        parents = [item for item in parents if item["label"].casefold().startswith(query.casefold())]
        people = [item for item in people if item["label"].casefold() == query.casefold()]
        periods = list(filter(related, periods))
        events = list(filter(related, events))
    subjects = []
    if not topics and len(query) >= 3:
        known = {item["value"] for item in parents + people}
        for row in connection.execute(
            """SELECT en.qid, en.label, en.description, COUNT(DISTINCT COALESCE(e.duplicate_of, e.id)) AS n,
                      MIN(e.start_day) AS first, MAX(e.end_day) AS last
               FROM entities en CROSS JOIN event_links l ON en.qid = l.qid CROSS JOIN timeline_events e ON l.event_id = e.id
               WHERE en.qid IN (SELECT qid FROM entities INDEXED BY entity_names WHERE label LIKE ? ESCAPE '\\') AND NOT en.is_human
               GROUP BY en.qid HAVING n > 1
               ORDER BY en.label = ? COLLATE NOCASE DESC, n DESC, en.sitelinks DESC LIMIT ?""",
            (pattern[1:], query, limit),
        ):
            if row["qid"] not in known:
                subjects.append({"type": "subject", "value": row["qid"], "label": row["label"],
                                 "detail": row["description"], "count": row["n"], "start": row["first"], "end": row["last"]})
    result = {"topics": topics[:limit], "parents": parents, "people": people, "subjects": subjects,
              "periods": periods, "events": events}
    if not any(result.values()) and 4 <= len(query) <= 64 and any(c.isalpha() for c in query):
        def names():
            return discovery.vocabulary(connection, list(counts) + [a for t in counts for a in TOPIC_ALIASES.get(t, ())])
        result["alternatives"] = discovery.alternatives(query, cache("names", names) if cache else names())
    return result


def subject_result(connection, qid):
    row = connection.execute(
        f"""SELECT COUNT(*) AS n, MIN(id) AS event, MIN(start_day) AS first, MAX(end_day) AS last
            FROM events WHERE id IN ({SUBJECT_IDS})""", {"subject": qid},
    ).fetchone()
    return {"count": row["n"], "start": row["first"], "end": row["last"],
            "event": row["event"] if row["n"] == 1 else None}


def parent_bounds(connection, qid):
    row = connection.execute(
        "SELECT start_day, end_day FROM timeline_events WHERE subject_qid = ? AND kind IN ('span', 'point') AND duplicate_of IS NULL LIMIT 1", (qid,)
    ).fetchone()
    if row:
        return row["start_day"], row["end_day"]
    row = connection.execute(
        """SELECT MIN(e.start_day) AS first_day, MAX(e.end_day) AS last_day FROM timeline_events e
           JOIN event_parents ep ON ep.event_id = e.id WHERE ep.parent_qid = ? AND e.duplicate_of IS NULL""",
        (qid,),
    ).fetchone()
    return row["first_day"], row["last_day"]


def label_lookup(connection, params):
    kind = text_param(params, "type")
    value = text_param(params, "value")
    if kind in ("person", "parent", "subject"):
        row = connection.execute("SELECT label FROM entities WHERE qid = ?", (value,)).fetchone()
        bounds = parent_bounds(connection, value) if kind == "parent" else (None, None)
        return {"label": row["label"] if row else value, "start": bounds[0], "end": bounds[1]}
    if kind == "period":
        row = connection.execute("SELECT title, start_day, end_day FROM events WHERE id = ?", (value,)).fetchone()
        return {"label": row["title"] if row else value, "start": row["start_day"] if row else None, "end": row["end_day"] if row else None}
    return {"label": value}


SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "strict-origin-when-cross-origin",
    "X-Frame-Options": "SAMEORIGIN",
    "Content-Security-Policy": (
        "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; "
        "connect-src 'self'; base-uri 'none'; form-action 'self'; frame-ancestors 'self'"
    ),
}
API_CACHE_SECONDS = 60
COMPRESSIBLE_MINIMUM_BYTES = 1024


def open_reader(path, **options):
    uri = Path(path).absolute().as_uri() + "?mode=ro"
    return sqlite3.connect(uri, uri=True, **options)


class TimelineServer(ThreadingHTTPServer):
    request_queue_size = 64

    def __init__(self, address, handler):
        super().__init__(address, handler)
        self.slots = threading.BoundedSemaphore(24)
        self.search_slots = threading.BoundedSemaphore(6)
        self.lock = threading.Lock()
        self.reads = {}
        self.monitor = None
        self.version = None

    def process_request(self, request, client_address):
        request.settimeout(15)
        if not self.slots.acquire(blocking=False):
            try:
                request.sendall(b"HTTP/1.1 503 Service Unavailable\r\nRetry-After: 3\r\nConnection: close\r\n\r\n")
            finally:
                self.shutdown_request(request)
            return
        try:
            super().process_request(request, client_address)
        except Exception:
            self.slots.release()
            raise

    def process_request_thread(self, request, client_address):
        try:
            super().process_request_thread(request, client_address)
        finally:
            self.slots.release()

    def read(self, key, query):
        # Share simultaneous reads, invalidating on commits from the importer or CLI.
        with self.lock:
            if self.monitor is None:
                self.monitor = open_reader(self.RequestHandlerClass.database_path, check_same_thread=False)
            version = self.monitor.execute("PRAGMA data_version").fetchone()[0]
            if version != self.version:
                self.reads.clear()
                self.version = version
            pending = self.reads.get(key)
            if not pending:
                if len(self.reads) >= 32:
                    del self.reads[next(iter(self.reads))]
                self.reads[key] = Future()
                result = self.reads[key]
        if pending:
            return pending.result()
        try:
            result.set_result(query())
        except Exception as error:
            with self.lock:
                if self.reads.get(key) is result:
                    del self.reads[key]
            result.set_exception(error)
            raise
        return result.result()

    def server_close(self):
        super().server_close()
        with self.lock:
            if self.monitor:
                self.monitor.close()
                self.monitor = None


class TimelineRequestHandler(BaseHTTPRequestHandler):
    database_path = None
    live_fetcher = None
    server_version = "WikiTimeline/0.1"
    sys_version = ""
    quiet = False

    def log_message(self, format, *args):
        if not self.quiet:
            super().log_message(format, *args)

    def log_request(self, code="-", size="-"):
        self.log_message("%s %s %s", getattr(self, "command", "-"), getattr(self, "path", "").partition("?")[0], code)

    def do_GET(self):
        self.respond(include_body=True)

    def do_HEAD(self):
        self.respond(include_body=False)

    def do_POST(self):
        self.include_body = True
        if not self.server.search_slots.acquire(blocking=False):
            self.extra_headers = {"Retry-After": "3"}
            return self.send_json({"error": "Search is busy"}, HTTPStatus.TOO_MANY_REQUESTS)
        try:
            self.handle_search()
        finally:
            self.server.search_slots.release()

    def handle_search(self):
        if not self.live_fetcher or self.path not in ("/api/suggest", "/api/discover"):
            return self.send_json({"error": "Live search unavailable"}, HTTPStatus.NOT_FOUND)
        try:
            size = int(self.headers.get("Content-Length", 0))
            if self.headers.get_content_type() != "application/json" or not 0 < size <= 1024:
                raise ValueError
            payload = json.loads(self.rfile.read(size))
            value = payload.get("q") if isinstance(payload, dict) else None
            if not isinstance(value, str) or not 2 <= len(value.strip()) <= 100:
                raise ValueError
            value = value.strip()
            if self.path == "/api/discover" and not importer.QID_PATTERN.fullmatch(value):
                raise ValueError
        except ValueError:
            return self.send_json({"error": "Invalid search"}, HTTPStatus.BAD_REQUEST)
        try:
            if self.path == "/api/suggest":
                result = {"items": self.live_fetcher.discovery.suggest(value)}
            else:
                self.live_fetcher.load_subject(value)
                connection = open_reader(self.database_path)
                try:
                    connection.row_factory = sqlite3.Row
                    result = subject_result(connection, value)
                finally:
                    connection.close()
        except (wikimedia.TransientFetchError, wikimedia.PermanentFetchError, TimeoutError, sqlite3.Error, OSError):
            return self.send_json({"error": "Live search unavailable"}, HTTPStatus.SERVICE_UNAVAILABLE)
        self.send_json(result, cacheable=False)

    def respond(self, include_body):
        self.include_body = include_body
        if len(self.path) > 4096:
            return self.send_json({"error": "Request too long"}, HTTPStatus.REQUEST_URI_TOO_LONG)
        parsed = urllib.parse.urlparse(self.path)
        params = urllib.parse.parse_qs(parsed.query)
        if parsed.path == "/healthz":
            self.send_body(b"ok", "text/plain; charset=utf-8", "no-store")
        elif parsed.path == "/readyz":
            try:
                with closing(open_reader(self.database_path, timeout=1)) as db:
                    ready = db.execute("SELECT 1 FROM timeline_events LIMIT 1").fetchone()
                if not ready:
                    raise sqlite3.DatabaseError()
                status = {"ready": True, "live": bool(self.live_fetcher)}
                worker = self.live_fetcher
                if worker:
                    with worker.condition:
                        status.update(queued=len(worker.jobs), active=worker.active is not None, searches=len(worker.search_jobs),
                                      completed=worker.completed, failures=worker.failures)
                        if worker.thread and not worker.thread.is_alive():
                            raise sqlite3.DatabaseError()
                self.send_json(status, cacheable=False)
            except sqlite3.Error:
                self.send_json({"ready": False}, HTTPStatus.SERVICE_UNAVAILABLE)
        elif parsed.path.startswith("/api/"):
            self.handle_api(parsed.path, params)
        else:
            self.serve_static(parsed.path)

    def events_with_fetching(self, connection, params):
        key = tuple(sorted((k, v[0]) for k, v in params.items() if k != "nearby"))
        result = self.server.read(("events", key), lambda: events_in_view(connection, params)).copy()
        result["fetching"] = 0
        if self.live_fetcher:
            view_start = number_param(params, "count_start", number_param(params, "start"))
            view_end = number_param(params, "count_end", number_param(params, "end"))
            nearby = text_param(params, "nearby") == "1"
            viewer = self.headers.get("X-Timeline-View", "")[:48]
            result["fetching"] = self.live_fetcher.request(connection, view_start, view_end - 1, nearby, viewer)
            if result["fetching"]:
                result["linking"] = self.live_fetcher.linking_only(viewer)
            result["retryAfter"] = self.live_fetcher.retry_after(viewer)
            if nearby:
                result["nearby"] = self.live_fetcher.prefetch(connection, view_start, view_end - 1, viewer)
            result["prefetchCount"] = self.live_fetcher.prefetch_count
        return result

    def handle_api(self, path, params):
        routes = {
            "/api/meta": lambda connection: dict(meta(connection), live=self.live_fetcher is not None),
            "/api/events": lambda connection: self.events_with_fetching(connection, params),
            "/api/list": lambda connection: event_list(connection, params),
            "/api/event": lambda connection: event_detail(connection, params),
            "/api/density": lambda connection: event_density(connection, params),
            "/api/counts": lambda connection: event_counts(connection, params),
            "/api/facets": lambda connection: facets(connection, params, self.server.read),
            "/api/label": lambda connection: label_lookup(connection, params),
        }
        route = routes.get(path)
        if route is None:
            self.send_json({"error": "not found"}, HTTPStatus.NOT_FOUND)
            return
        try:
            connection = open_reader(self.database_path, timeout=10)
        except sqlite3.Error:
            return self.send_json({"error": "Database unavailable"}, HTTPStatus.SERVICE_UNAVAILABLE)
        connection.row_factory = sqlite3.Row
        try:
            if path in ("/api/counts", "/api/density", "/api/meta"):
                result = self.server.read(self.path, lambda: route(connection))
            else:
                result = route(connection)
            if result is None:
                self.send_json({"error": "not found"}, HTTPStatus.NOT_FOUND)
            else:
                self.send_json(result, cacheable="q" not in params and (not self.live_fetcher or path in ("/api/event", "/api/label")))
        except BadRequest as error:
            self.send_json({"error": str(error)}, HTTPStatus.BAD_REQUEST)
        except sqlite3.Error:
            self.send_json({"error": "the database is busy, please retry"}, HTTPStatus.SERVICE_UNAVAILABLE)
        finally:
            connection.close()

    def send_json(self, payload, status=HTTPStatus.OK, cacheable=True):
        body = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        cache = f"public, max-age={API_CACHE_SECONDS}" if status == HTTPStatus.OK and cacheable else "no-store"
        self.send_body(body, "application/json; charset=utf-8", cache, status)

    def send_body(self, body, content_type, cache_control, status=HTTPStatus.OK):
        accepts_gzip = "gzip" in self.headers.get("Accept-Encoding", "")
        compress = accepts_gzip and len(body) >= COMPRESSIBLE_MINIMUM_BYTES and not content_type.startswith("image/png")
        if compress:
            body = gzip.compress(body, compresslevel=6)
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", cache_control)
        self.send_header("Vary", "Accept-Encoding")
        if compress:
            self.send_header("Content-Encoding", "gzip")
        for name, value in SECURITY_HEADERS.items():
            self.send_header(name, value)
        for name, value in getattr(self, "extra_headers", {}).items():
            self.send_header(name, value)
        self.extra_headers = {}
        try:
            self.end_headers()
            if self.include_body:
                self.wfile.write(body)
        except (ConnectionAbortedError, ConnectionResetError, BrokenPipeError):
            self.close_connection = True

    def serve_static(self, path):
        relative = urllib.parse.unquote(path).lstrip("/") or "index.html"
        if "\x00" in relative:
            return self.send_body(b"Not found", "text/plain", "no-store", HTTPStatus.NOT_FOUND)
        target = (WEB_ROOT / relative).resolve()
        if WEB_ROOT not in target.parents or not target.is_file():
            self.send_body(b"Not found", "text/plain; charset=utf-8", "no-store", HTTPStatus.NOT_FOUND)
            return
        content_type = STATIC_TYPES.get(target.suffix.lower()) or mimetypes.guess_type(target.name)[0] or "application/octet-stream"
        details = target.stat()
        entity_tag = f'"{details.st_mtime_ns:x}-{details.st_size:x}"'
        if self.headers.get("If-None-Match") == entity_tag:
            self.send_response(HTTPStatus.NOT_MODIFIED)
            self.send_header("ETag", entity_tag)
            self.send_header("Cache-Control", "no-cache")
            self.end_headers()
            return
        self.extra_headers = {"ETag": entity_tag}
        self.send_body(target.read_bytes(), content_type, "no-cache")


def serve(database_path, host, port, quiet=False, live_fetching=True, cache_bytes=50 * 1024 * 1024, open_browser=False):
    TimelineRequestHandler.database_path = str(Path(database_path).resolve()).replace("\\", "/")
    TimelineRequestHandler.quiet = quiet
    TimelineRequestHandler.live_fetcher = (
        live.LiveFetcher(TimelineRequestHandler.database_path, log=lambda message: print(message, flush=True), cache_bytes=cache_bytes) if live_fetching else None
    )
    httpd = TimelineServer((host, port), TimelineRequestHandler)
    httpd.daemon_threads = True
    shown_host = "127.0.0.1" if host in ("0.0.0.0", "::") else host
    url = f"http://{shown_host}:{httpd.server_port}/"
    print(f"WikiTimeline is running at {url}  (press Ctrl+C to stop)", flush=True)
    try:
        if open_browser:
            import webbrowser
            webbrowser.open(url)
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("Stopped")
    finally:
        httpd.server_close()
