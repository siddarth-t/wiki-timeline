import gzip
import json
from pathlib import Path

from . import database, derive, milestones, wikimedia

STARTER_PATH = Path(__file__).resolve().parent.parent / "data" / "starter.json.gz"
EXPORTED_TABLES = ["events", "event_links", "entities", "class_labels", "wiki_titles", "sources", "settings"]
CLEARED_TABLES = EXPORTED_TABLES + ["event_people", "event_topics", "event_parents", "source_documents", "sync_runs", "sync_queue", "live_cache"]

ATTRIBUTION = {
    "licenses": wikimedia.LICENSES,
    "events": (
        "Use description_license for the text and titles of Wikimedia events. Credit Wikipedia contributors "
        "by linking source_url (article and author history) and article_url (revision). Keep the license link "
        "and change notice, including for merged entries. Share adapted Wikipedia text under CC BY-SA 4.0. "
        "Wikidata structured data is CC0. Milestones are original summaries with references in source_url."
    ),
}


def export_starter(connection, path=STARTER_PATH):
    payload = {"format": 1, "created_at": database.utc_now(), "attribution": ATTRIBUTION, "tables": {}}
    for table in EXPORTED_TABLES:
        cursor = connection.execute(f"SELECT * FROM {table} ORDER BY 1")
        columns = [description[0] for description in cursor.description]
        payload["tables"][table] = {"columns": columns, "rows": [list(row) for row in cursor.fetchall()]}
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with gzip.open(path, "wt", encoding="utf-8") as handle:
        json.dump(payload, handle, ensure_ascii=False, separators=(",", ":"))
    return path


def load_starter(connection, path=STARTER_PATH, log=print, anchors=None):
    with gzip.open(path, "rt", encoding="utf-8") as handle:
        payload = json.load(handle)
    if anchors is not None:
        # Keep the title and entity index for linking incoming Wikipedia pages.
        tables = payload["tables"]
        keys = {f"wikidata:{qid}" for qid in anchors}
        events = tables["events"]
        source = events["columns"].index("source_key")
        events["rows"] = [row for row in events["rows"] if row[source] in keys]
        ids = {row[events["columns"].index("id")] for row in events["rows"]}
        for table, column, keep in (("event_links", "event_id", ids), ("sources", "source_key", keys)):
            index = tables[table]["columns"].index(column)
            tables[table]["rows"] = [row for row in tables[table]["rows"] if row[index] in keep]
        tables["settings"]["rows"] = []
    with connection:
        for table in CLEARED_TABLES:
            connection.execute(f"DELETE FROM {table}")
        for table, content in payload["tables"].items():
            columns = content["columns"]
            placeholders = ", ".join("?" for _ in columns)
            connection.executemany(
                f"INSERT OR REPLACE INTO {table}({', '.join(columns)}) VALUES ({placeholders})", content["rows"]
            )
        database.set_setting(connection, "starter_snapshot", payload["created_at"])
    log(f"Loaded starter dataset created {payload['created_at']}")
    milestones.load(connection, log)
    derive.rebuild_derived(connection, log)


def database_is_empty(connection):
    return connection.execute("SELECT COUNT(*) FROM events").fetchone()[0] == 0
