import gzip
import json
import math
import mimetypes
import sqlite3
import urllib.parse
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from . import chronologies, database, derive, live, milestones, ranking, sync, timescale, wikimedia
from .classify import PERIOD_TOPICS, TOPIC_ORDER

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
        return float(values[0])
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


def build_filters(connection, params):
    clauses = []
    bonus_terms = []
    arguments = {}
    topic = text_param(params, "topic")
    if topic:
        clauses.append("EXISTS (SELECT 1 FROM event_topics ft WHERE ft.event_id = e.id AND ft.topic = :topic)")
        bonus_terms.append("CASE WHEN e.primary_topic = :topic THEN 6 ELSE 0 END")
        arguments["topic"] = topic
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
    focused = any(text_param(params, key) for key in ("topic", "person", "parent", "period"))
    explicit_subject = any(text_param(params, key) for key in ("person", "parent", "period"))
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
    point_sql = f"""
        WITH candidates AS (
            SELECT {SUMMARY_COLUMNS}, {rank_score} + {bonus} AS raw_score,
                   COALESCE(e.subject_qid, e.primary_qid, e.id) AS subject,
                   (e.start_day - :bucket_origin) / :bucket_days AS bucket,
                   (e.start_day - :bucket_origin) / MAX(1, :bucket_days / 4) AS sub_bucket
            FROM events e
            WHERE e.duplicate_of IS NULL
              AND e.start_day BETWEEN :view_start AND :view_end
              AND (e.is_span = 0 OR e.end_day - e.start_day < :minimum_span)
              {event_where}
        ), varied AS (
            SELECT *, raw_score - :repeat_penalty * MIN(3, ROW_NUMBER() OVER (
                PARTITION BY subject, kind, start_day BETWEEN :visible_start AND :visible_end
                ORDER BY raw_score DESC, id) - 1) AS rank_score
            FROM candidates WHERE raw_score IS NOT NULL
        ), spread AS (
            SELECT *, ROW_NUMBER() OVER (PARTITION BY sub_bucket ORDER BY rank_score DESC, id) AS sub_rank FROM varied
        )
        SELECT * FROM (
            SELECT *, ROW_NUMBER() OVER (PARTITION BY bucket ORDER BY sub_rank, rank_score DESC, id) AS bucket_rank FROM spread
        ) WHERE bucket_rank <= :per_bucket
        ORDER BY rank_score DESC
    """
    span_sql = f"""
        SELECT {SUMMARY_COLUMNS}, {rank_score} + {bonus} AS rank_score
        FROM events e
        WHERE e.duplicate_of IS NULL AND e.is_span = 1
          AND e.start_day <= :view_end AND e.end_day >= :view_start
          AND e.end_day - e.start_day >= :minimum_span
          {event_where}
          AND rank_score IS NOT NULL
        ORDER BY rank_score DESC, e.id
        LIMIT {MAX_SPANS}
    """
    count_sql = f"""
        SELECT COUNT(*) FROM events e
        WHERE e.duplicate_of IS NULL AND e.start_day <= :view_end AND e.end_day >= :view_start {where}
    """
    points = [summarize(row) for row in connection.execute(point_sql, arguments)]
    spans = [summarize(row) for row in connection.execute(span_sql, arguments)]
    count_arguments = dict(arguments)
    count_arguments["view_start"] = int(number_param(params, "count_start", view_start))
    count_arguments["view_end"] = int(number_param(params, "count_end", view_end))
    in_view = connection.execute(count_sql, count_arguments).fetchone()[0]
    if cluster_recent:
        recent = connection.execute(f"""
            SELECT COUNT(*) AS count, MIN(e.start_day) AS first, MAX(e.end_day) AS last
            FROM events e WHERE e.duplicate_of IS NULL AND e.start_year >= :recent_year
              AND e.start_day BETWEEN :visible_start AND :visible_end
              AND NOT calendar_container(e.title, e.kind) {where}
        """, dict(arguments, recent_year=ranking.RECENT_YEAR, visible_start=visible_start, visible_end=visible_end)).fetchone()
        if recent["count"]:
            points.append({
                "id": "cluster:recent", "title": "Recent history", "start": recent["first"], "end": recent["last"],
                "span": False, "kind": "cluster", "topic": None, "score": 60,
                "date": f"{recent['count']:,} recorded events · zoom in", "count": recent["count"],
                "zoomStart": recent["first"], "zoomEnd": recent["last"] + 1,
            })
    return {"points": points, "spans": spans, "inView": in_view}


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
            FROM events e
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
    except ValueError:
        raise BadRequest("edges must be numbers")
    if not 2 <= len(edges) <= MAX_COUNT_EDGES or edges != sorted(edges):
        raise BadRequest(f"edges must be 2 to {MAX_COUNT_EDGES} ascending day numbers")
    where, _, arguments = build_filters(connection, params)
    counts = []
    for first, last in zip(edges, edges[1:]):
        counts.append(connection.execute(
            f"SELECT COUNT(*) FROM events e WHERE e.duplicate_of IS NULL AND e.start_day >= :first AND e.start_day < :last {where}",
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
    return {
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
        "topics": topics,
        "alsoDescribed": also_described,
        "score": row["base_score"],
        "calendar": row["calendar"],
    }


def first_and_last(connection):
    first = connection.execute(
        f"SELECT {SUMMARY_COLUMNS}, 0 AS rank_score FROM events e WHERE duplicate_of IS NULL ORDER BY start_day ASC LIMIT 1"
    ).fetchone()
    last = connection.execute(
        f"SELECT {SUMMARY_COLUMNS}, 0 AS rank_score FROM events e WHERE duplicate_of IS NULL ORDER BY end_day DESC LIMIT 1"
    ).fetchone()
    return first, last


def meta(connection):
    total = connection.execute("SELECT COUNT(*) FROM events WHERE duplicate_of IS NULL").fetchone()[0]
    merged = connection.execute("SELECT COUNT(*) FROM events WHERE duplicate_of IS NOT NULL").fetchone()[0]
    first, last = first_and_last(connection)
    by_kind = {row["kind"]: row["count"] for row in connection.execute(
        "SELECT kind, COUNT(*) AS count FROM sources WHERE status = 'active' GROUP BY kind"
    )}
    pages = [row["identifier"] for row in connection.execute(
        "SELECT identifier FROM sources WHERE kind = 'enwiki_year' AND status = 'active'"
    )]
    pages.sort(key=lambda title: timescale.astronomical_year(int(title.split()[0]) * (-1 if title.endswith("BC") else 1)) if title.split()[0].isdigit() else 0)
    topics = {row["topic"]: row["count"] for row in connection.execute(
        "SELECT topic, COUNT(*) AS count FROM event_topics GROUP BY topic"
    )}
    return {
        "totalEvents": total,
        "mergedDuplicates": merged,
        "first": {"day": first["start_day"], "label": date_label(first)} if first else None,
        "last": {"day": last["end_day"], "label": timescale.format_date(database.row_to_date(last, "end") or database.row_to_date(last, "start"))} if last else None,
        "wikidataItems": by_kind.get("wikidata", 0),
        "yearPages": pages,
        "lastSync": sync.last_successful_sync(connection),
        "starterSnapshot": database.get_setting(connection, "starter_snapshot"),
        "topics": [{"value": topic, "count": topics[topic]} for topic in TOPIC_ORDER if topic in topics],
    }


def facets(connection, params):
    query = text_param(params, "q") or ""
    pattern = like_pattern(query)
    limit = 6 if query else 5
    topics = [
        {"type": "topic", "value": row["topic"], "label": row["topic"], "count": row["count"]}
        for row in connection.execute(
            "SELECT topic, COUNT(*) AS count FROM event_topics WHERE topic LIKE ? ESCAPE '\\' GROUP BY topic ORDER BY count DESC LIMIT ?",
            (pattern, limit),
        )
    ]
    people = [
        {"type": "person", "value": row["qid"], "label": row["label"], "detail": row["description"], "count": row["count"]}
        for row in connection.execute(
            """SELECT en.qid, en.label, en.description, COUNT(*) AS count FROM event_people p
               JOIN entities en ON en.qid = p.person_qid
               JOIN events e ON e.id = p.event_id AND e.duplicate_of IS NULL
               WHERE en.label LIKE ? ESCAPE '\\'
               GROUP BY en.qid ORDER BY (en.label LIKE ? ESCAPE '\\') DESC, count DESC, en.sitelinks DESC LIMIT ?""",
            (pattern, like_pattern(query)[1:], limit),
        )
    ]
    parents = []
    for row in connection.execute(
        """SELECT en.qid, en.label, en.description, COUNT(*) AS count FROM event_parents ep
           JOIN entities en ON en.qid = ep.parent_qid
           JOIN events e ON e.id = ep.event_id AND e.duplicate_of IS NULL
           WHERE en.label LIKE ? ESCAPE '\\'
           GROUP BY en.qid HAVING count >= 2 ORDER BY (en.label LIKE ? ESCAPE '\\') DESC, count DESC LIMIT ?""",
        (pattern, like_pattern(query)[1:], limit),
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
            f"""SELECT {SUMMARY_COLUMNS}, e.base_score AS rank_score FROM events e
                WHERE e.is_span = 1 AND e.duplicate_of IS NULL AND e.title LIKE ? ESCAPE '\\'
                  AND EXISTS (SELECT 1 FROM event_topics t WHERE t.event_id = e.id AND t.topic IN ({topic_placeholders}))
                ORDER BY (e.title LIKE ? ESCAPE '\\') DESC, e.base_score DESC LIMIT ?""",
            (pattern, *sorted(PERIOD_TOPICS), like_pattern(query)[1:], limit),
        )
    ]
    return {"topics": topics, "parents": parents, "people": people, "periods": periods}


def parent_bounds(connection, qid):
    row = connection.execute(
        "SELECT start_day, end_day FROM events WHERE subject_qid = ? AND kind IN ('span', 'point') AND duplicate_of IS NULL LIMIT 1", (qid,)
    ).fetchone()
    if row:
        return row["start_day"], row["end_day"]
    row = connection.execute(
        """SELECT MIN(e.start_day) AS first_day, MAX(e.end_day) AS last_day FROM events e
           JOIN event_parents ep ON ep.event_id = e.id WHERE ep.parent_qid = ? AND e.duplicate_of IS NULL""",
        (qid,),
    ).fetchone()
    return row["first_day"], row["last_day"]


def label_lookup(connection, params):
    kind = text_param(params, "type")
    value = text_param(params, "value")
    if kind in ("person", "parent"):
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


class TimelineRequestHandler(BaseHTTPRequestHandler):
    database_path = None
    live_fetcher = None
    server_version = "WikiTimeline/0.1"
    sys_version = ""
    quiet = False

    def log_message(self, format, *args):
        if not self.quiet:
            super().log_message(format, *args)

    def do_GET(self):
        self.respond(include_body=True)

    def do_HEAD(self):
        self.respond(include_body=False)

    def respond(self, include_body):
        self.include_body = include_body
        parsed = urllib.parse.urlparse(self.path)
        params = urllib.parse.parse_qs(parsed.query)
        if parsed.path == "/healthz":
            self.send_body(b"ok", "text/plain; charset=utf-8", "no-store")
        elif parsed.path.startswith("/api/"):
            self.handle_api(parsed.path, params)
        else:
            self.serve_static(parsed.path)

    def events_with_fetching(self, connection, params):
        result = events_in_view(connection, params)
        result["fetching"] = 0
        if self.live_fetcher:
            view_start = number_param(params, "count_start", number_param(params, "start"))
            view_end = number_param(params, "count_end", number_param(params, "end"))
            result["fetching"] = self.live_fetcher.request(connection, view_start, view_end)
        return result

    def handle_api(self, path, params):
        routes = {
            "/api/meta": lambda connection: dict(meta(connection), live=self.live_fetcher is not None),
            "/api/events": lambda connection: self.events_with_fetching(connection, params),
            "/api/event": lambda connection: event_detail(connection, params),
            "/api/density": lambda connection: event_density(connection, params),
            "/api/counts": lambda connection: event_counts(connection, params),
            "/api/facets": lambda connection: facets(connection, params),
            "/api/label": lambda connection: label_lookup(connection, params),
        }
        route = routes.get(path)
        if route is None:
            self.send_json({"error": "not found"}, HTTPStatus.NOT_FOUND)
            return
        connection = sqlite3.connect(f"file:{self.database_path}?mode=ro", uri=True, timeout=10)
        connection.row_factory = sqlite3.Row
        try:
            result = route(connection)
            if result is None:
                self.send_json({"error": "not found"}, HTTPStatus.NOT_FOUND)
            else:
                self.send_json(result, cacheable=not result.get("fetching"))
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
        self.end_headers()
        if self.include_body:
            self.wfile.write(body)

    def serve_static(self, path):
        relative = urllib.parse.unquote(path).lstrip("/") or "index.html"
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


def serve(database_path, host, port, quiet=False, live_fetching=True, cache_bytes=50 * 1024 * 1024):
    TimelineRequestHandler.database_path = str(Path(database_path).resolve()).replace("\\", "/")
    TimelineRequestHandler.quiet = quiet
    TimelineRequestHandler.live_fetcher = (
        live.LiveFetcher(TimelineRequestHandler.database_path, log=lambda message: print(message, flush=True), cache_bytes=cache_bytes) if live_fetching else None
    )
    httpd = ThreadingHTTPServer((host, port), TimelineRequestHandler)
    httpd.daemon_threads = True
    shown_host = "127.0.0.1" if host in ("0.0.0.0", "::") else host
    print(f"WikiTimeline is running at http://{shown_host}:{port}/  (press Ctrl+C to stop)", flush=True)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("Stopped")
    finally:
        httpd.server_close()
