import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from . import timescale

SCHEMA = """
CREATE TABLE IF NOT EXISTS events (
    id TEXT PRIMARY KEY,
    source_key TEXT NOT NULL,
    kind TEXT NOT NULL,
    title TEXT NOT NULL,
    description TEXT,
    description_license TEXT,
    subject_qid TEXT,
    is_span INTEGER NOT NULL,
    start_day INTEGER NOT NULL,
    end_day INTEGER NOT NULL,
    start_year INTEGER NOT NULL,
    start_month INTEGER,
    start_dom INTEGER,
    start_precision INTEGER NOT NULL,
    end_year INTEGER,
    end_month INTEGER,
    end_dom INTEGER,
    end_precision INTEGER,
    calendar TEXT NOT NULL,
    source_url TEXT,
    article_url TEXT,
    source_section TEXT,
    source_revision INTEGER,
    score_adjustment REAL NOT NULL DEFAULT 0,
    base_score REAL NOT NULL DEFAULT 0,
    primary_qid TEXT,
    primary_topic TEXT,
    duplicate_of TEXT,
    updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS events_by_start ON events(is_span, start_day);
CREATE INDEX IF NOT EXISTS events_by_end ON events(is_span, end_day);
CREATE INDEX IF NOT EXISTS events_by_source ON events(source_key);
CREATE INDEX IF NOT EXISTS events_by_subject ON events(subject_qid);
CREATE INDEX IF NOT EXISTS events_by_score ON events(base_score);
CREATE INDEX IF NOT EXISTS event_dates ON events(start_day, end_day) WHERE duplicate_of IS NULL;
CREATE INDEX IF NOT EXISTS event_titles ON events(title, id) WHERE duplicate_of IS NULL;
CREATE INDEX IF NOT EXISTS merged_events ON events(id) WHERE duplicate_of IS NOT NULL;

CREATE TABLE IF NOT EXISTS omitted_events (event_id TEXT PRIMARY KEY);
CREATE VIEW IF NOT EXISTS timeline_events AS
    SELECT * FROM events WHERE id NOT IN (SELECT event_id FROM omitted_events);

CREATE TABLE IF NOT EXISTS event_links (
    event_id TEXT NOT NULL,
    qid TEXT NOT NULL,
    role TEXT NOT NULL,
    position INTEGER NOT NULL,
    PRIMARY KEY (event_id, qid, role)
);
CREATE INDEX IF NOT EXISTS event_links_by_qid ON event_links(qid);

CREATE TABLE IF NOT EXISTS event_people (
    event_id TEXT NOT NULL,
    person_qid TEXT NOT NULL,
    role TEXT NOT NULL,
    PRIMARY KEY (event_id, person_qid)
);
CREATE INDEX IF NOT EXISTS event_people_by_person ON event_people(person_qid);

CREATE TABLE IF NOT EXISTS event_topics (
    event_id TEXT NOT NULL,
    topic TEXT NOT NULL,
    is_primary INTEGER NOT NULL,
    PRIMARY KEY (event_id, topic)
);
CREATE INDEX IF NOT EXISTS event_topics_by_topic ON event_topics(topic);

CREATE TABLE IF NOT EXISTS event_parents (
    event_id TEXT NOT NULL,
    parent_qid TEXT NOT NULL,
    depth INTEGER NOT NULL,
    via TEXT NOT NULL,
    PRIMARY KEY (event_id, parent_qid)
);
CREATE INDEX IF NOT EXISTS event_parents_by_parent ON event_parents(parent_qid);

CREATE TABLE IF NOT EXISTS entities (
    qid TEXT PRIMARY KEY,
    label TEXT,
    description TEXT,
    enwiki_title TEXT,
    sitelinks INTEGER NOT NULL DEFAULT 0,
    classes TEXT NOT NULL DEFAULT '[]',
    parents TEXT NOT NULL DEFAULT '[]',
    participates_in TEXT NOT NULL DEFAULT '[]',
    is_human INTEGER NOT NULL DEFAULT 0,
    has_span INTEGER NOT NULL DEFAULT 0,
    span_start_day INTEGER,
    span_end_day INTEGER,
    revision INTEGER,
    fetched_at TEXT
);

CREATE INDEX IF NOT EXISTS entity_names ON entities(label COLLATE NOCASE, qid);
CREATE INDEX IF NOT EXISTS topic_events ON event_topics(topic, event_id);

CREATE TABLE IF NOT EXISTS class_labels (
    qid TEXT PRIMARY KEY,
    label TEXT
);

CREATE TABLE IF NOT EXISTS wiki_titles (
    title TEXT PRIMARY KEY,
    qid TEXT,
    resolved_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS sources (
    source_key TEXT PRIMARY KEY,
    kind TEXT NOT NULL,
    identifier TEXT NOT NULL,
    revision INTEGER,
    status TEXT NOT NULL DEFAULT 'active',
    event_count INTEGER NOT NULL DEFAULT 0,
    skipped_count INTEGER NOT NULL DEFAULT 0,
    processed_at TEXT
);

CREATE TABLE IF NOT EXISTS source_documents (
    source_key TEXT PRIMARY KEY,
    revision INTEGER,
    content TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS sync_runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    started_at TEXT NOT NULL,
    finished_at TEXT,
    status TEXT NOT NULL,
    phase TEXT NOT NULL,
    check_offset INTEGER NOT NULL DEFAULT 0,
    checked INTEGER NOT NULL DEFAULT 0,
    changed INTEGER NOT NULL DEFAULT 0,
    removed INTEGER NOT NULL DEFAULT 0,
    message TEXT
);

CREATE TABLE IF NOT EXISTS sync_queue (
    run_id INTEGER NOT NULL,
    item_key TEXT NOT NULL,
    action TEXT NOT NULL,
    detail TEXT,
    state TEXT NOT NULL DEFAULT 'pending',
    PRIMARY KEY (run_id, item_key)
);

CREATE TABLE IF NOT EXISTS live_cache (
    table_name TEXT NOT NULL,
    record_key TEXT NOT NULL,
    last_used REAL NOT NULL,
    PRIMARY KEY (table_name, record_key)
);

CREATE TABLE IF NOT EXISTS settings (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
"""

EVENT_COLUMNS = [
    "id", "source_key", "kind", "title", "description", "description_license", "subject_qid", "is_span",
    "start_day", "end_day", "start_year", "start_month", "start_dom", "start_precision", "end_year",
    "end_month", "end_dom", "end_precision", "calendar", "source_url", "article_url", "source_section",
    "source_revision", "score_adjustment", "updated_at",
]

DEFAULT_DATABASE_PATH = Path(__file__).resolve().parent.parent / "data" / "wikitimeline.db"


def utc_now():
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


class Connection(sqlite3.Connection):
    cache_fetch = False
    pin_imports = False


def connect(path=None):
    database_path = Path(path or DEFAULT_DATABASE_PATH)
    database_path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(database_path, timeout=30, factory=Connection)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA journal_mode=WAL")
    connection.execute("PRAGMA synchronous=NORMAL")
    connection.executescript(SCHEMA)
    connection.create_function("cache_fetch", 0, lambda: connection.cache_fetch)
    connection.create_function("pin_imports", 0, lambda: connection.pin_imports)
    for table, key in (("sources", "source_key"), ("entities", "qid"), ("class_labels", "qid"), ("wiki_titles", "title")):
        connection.executescript(f"""
            CREATE TEMP TRIGGER cache_{table} AFTER INSERT ON main.{table} WHEN cache_fetch() BEGIN
                INSERT OR IGNORE INTO live_cache VALUES ('{table}', NEW.{key}, CAST(strftime('%s', 'now') AS INTEGER));
            END;
            CREATE TEMP TRIGGER pin_{table} AFTER UPDATE ON main.{table} WHEN pin_imports() BEGIN
                DELETE FROM live_cache WHERE table_name = '{table}' AND record_key = NEW.{key};
            END;
        """)
    return connection


def get_setting(connection, key, default=None):
    row = connection.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
    return json.loads(row["value"]) if row else default


def set_setting(connection, key, value):
    connection.execute(
        "INSERT INTO settings(key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value",
        (key, json.dumps(value)),
    )


def event_row(event, now):
    start = event["start"]
    end = event.get("end")
    start_first, start_last = timescale.date_window(start)
    if end is not None:
        _, end_last = timescale.date_window(end)
    else:
        end_last = start_last if start.precision >= timescale.PRECISION_DECADE else start_first
    return {
        "id": event["id"],
        "source_key": event["source_key"],
        "kind": event["kind"],
        "title": event["title"],
        "description": event.get("description"),
        "description_license": event.get("description_license"),
        "subject_qid": event.get("subject_qid"),
        "is_span": 1 if event.get("is_span") else 0,
        "start_day": start_first,
        "end_day": max(end_last, start_first),
        "start_year": start.year,
        "start_month": start.month,
        "start_dom": start.day,
        "start_precision": start.precision,
        "end_year": end.year if end else None,
        "end_month": end.month if end else None,
        "end_dom": end.day if end else None,
        "end_precision": end.precision if end else None,
        "calendar": start.calendar,
        "source_url": event.get("source_url"),
        "article_url": event.get("article_url"),
        "source_section": event.get("source_section"),
        "source_revision": event.get("source_revision"),
        "score_adjustment": event.get("score_adjustment", 0),
        "updated_at": now,
    }


def delete_events(connection, event_ids):
    for event_id in event_ids:
        connection.execute("DELETE FROM events WHERE id = ?", (event_id,))
        connection.execute("DELETE FROM event_links WHERE event_id = ?", (event_id,))
        connection.execute("DELETE FROM event_people WHERE event_id = ?", (event_id,))
        connection.execute("DELETE FROM event_topics WHERE event_id = ?", (event_id,))
        connection.execute("DELETE FROM event_parents WHERE event_id = ?", (event_id,))


def replace_source_events(connection, source_key, kind, identifier, revision, events, document=None, skipped=0):
    now = utc_now()
    placeholders = ", ".join("?" for _ in EVENT_COLUMNS)
    updates = ", ".join(f"{column} = excluded.{column}" for column in EVENT_COLUMNS if column != "id")
    insert_sql = f"INSERT INTO events({', '.join(EVENT_COLUMNS)}) VALUES ({placeholders}) ON CONFLICT(id) DO UPDATE SET {updates}"
    unique_events = {event["id"]: event for event in events}
    with connection:
        existing = {row["id"] for row in connection.execute("SELECT id FROM events WHERE source_key = ?", (source_key,))}
        removed = existing - set(unique_events)
        delete_events(connection, removed)
        for event in unique_events.values():
            row = event_row(event, now)
            connection.execute(insert_sql, [row[column] for column in EVENT_COLUMNS])
            connection.execute("DELETE FROM event_links WHERE event_id = ?", (event["id"],))
            for position, (qid, role) in enumerate(event.get("links", [])):
                connection.execute(
                    "INSERT OR IGNORE INTO event_links(event_id, qid, role, position) VALUES (?, ?, ?, ?)",
                    (event["id"], qid, role, position),
                )
        connection.execute(
            """INSERT INTO sources(source_key, kind, identifier, revision, status, event_count, skipped_count, processed_at)
               VALUES (?, ?, ?, ?, 'active', ?, ?, ?)
               ON CONFLICT(source_key) DO UPDATE SET kind = excluded.kind, identifier = excluded.identifier,
               revision = excluded.revision, status = 'active', event_count = excluded.event_count,
               skipped_count = excluded.skipped_count, processed_at = excluded.processed_at""",
            (source_key, kind, identifier, revision, len(unique_events), skipped, now),
        )
        if document is not None:
            connection.execute(
                "INSERT INTO source_documents(source_key, revision, content) VALUES (?, ?, ?) "
                "ON CONFLICT(source_key) DO UPDATE SET revision = excluded.revision, content = excluded.content",
                (source_key, revision, document),
            )
    return len(unique_events), len(removed)


def remove_source(connection, source_key):
    with connection:
        event_ids = [row["id"] for row in connection.execute("SELECT id FROM events WHERE source_key = ?", (source_key,))]
        delete_events(connection, event_ids)
        connection.execute("UPDATE sources SET status = 'removed', event_count = 0, processed_at = ? WHERE source_key = ?", (utc_now(), source_key))
        connection.execute("DELETE FROM source_documents WHERE source_key = ?", (source_key,))
    return len(event_ids)


def upsert_entity(connection, metadata):
    connection.execute(
        """INSERT INTO entities(qid, label, description, enwiki_title, sitelinks, classes, parents, participates_in,
               is_human, has_span, span_start_day, span_end_day, revision, fetched_at)
           VALUES (:qid, :label, :description, :enwiki_title, :sitelinks, :classes, :parents, :participates_in,
               :is_human, :has_span, :span_start_day, :span_end_day, :revision, :fetched_at)
           ON CONFLICT(qid) DO UPDATE SET label = excluded.label, description = excluded.description,
               enwiki_title = excluded.enwiki_title, sitelinks = excluded.sitelinks, classes = excluded.classes,
               parents = excluded.parents, participates_in = excluded.participates_in, is_human = excluded.is_human,
               has_span = excluded.has_span, span_start_day = excluded.span_start_day,
               span_end_day = excluded.span_end_day, revision = COALESCE(excluded.revision, entities.revision),
               fetched_at = excluded.fetched_at""",
        {
            "qid": metadata["qid"],
            "label": metadata.get("label"),
            "description": metadata.get("description"),
            "enwiki_title": metadata.get("enwiki_title"),
            "sitelinks": metadata.get("sitelinks") or 0,
            "classes": json.dumps(metadata.get("classes", [])),
            "parents": json.dumps(metadata.get("parents", [])),
            "participates_in": json.dumps(metadata.get("participates_in", [])),
            "is_human": 1 if metadata.get("is_human") else 0,
            "has_span": 1 if metadata.get("has_span") else 0,
            "span_start_day": metadata.get("span_start_day"),
            "span_end_day": metadata.get("span_end_day"),
            "revision": metadata.get("revision"),
            "fetched_at": utc_now(),
        },
    )


def load_entities(connection):
    entities = {}
    for row in connection.execute("SELECT * FROM entities"):
        record = dict(row)
        record["classes"] = json.loads(record["classes"])
        record["parents"] = json.loads(record["parents"])
        record["participates_in"] = json.loads(record["participates_in"])
        entities[record["qid"]] = record
    return entities


def load_class_labels(connection):
    return {row["qid"]: row["label"] for row in connection.execute("SELECT qid, label FROM class_labels")}


def store_class_labels(connection, labels):
    with connection:
        for qid, label in labels.items():
            connection.execute(
                "INSERT INTO class_labels(qid, label) VALUES (?, ?) ON CONFLICT(qid) DO UPDATE SET label = excluded.label",
                (qid, label),
            )


def cached_title_qids(connection, titles):
    found = {}
    for title in titles:
        row = connection.execute("SELECT qid FROM wiki_titles WHERE title = ?", (title,)).fetchone()
        if row is not None:
            found[title] = row["qid"]
    return found


def store_title_qids(connection, mapping):
    now = utc_now()
    with connection:
        for title, qid in mapping.items():
            connection.execute(
                "INSERT INTO wiki_titles(title, qid, resolved_at) VALUES (?, ?, ?) "
                "ON CONFLICT(title) DO UPDATE SET qid = excluded.qid, resolved_at = excluded.resolved_at",
                (title, qid, now),
            )


def row_to_date(row, prefix):
    year = row[f"{prefix}_year"]
    if year is None:
        return None
    return timescale.HistoricalDate(year, row[f"{prefix}_month"], row[f"{prefix}_dom"], row[f"{prefix}_precision"], row["calendar"])
