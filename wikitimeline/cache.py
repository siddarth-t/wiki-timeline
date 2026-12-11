from . import database

DEFAULT_BYTES = 50 * 1024 * 1024
KEYS = {"sources": "source_key", "entities": "qid", "class_labels": "qid", "wiki_titles": "title"}


def payload_bytes(connection):
    total = 0
    tables = {**{table: (table, key) for table, key in KEYS.items()},
              "source_documents": ("sources", "source_key"), "events": ("sources", "source_key")}
    for table, (owner, key) in tables.items():
        columns = [row[1] for row in connection.execute(f"PRAGMA table_info({table})")]
        size = " + ".join(f"COALESCE(length(CAST(t.{column} AS BLOB)), 0)" for column in columns)
        total += connection.execute(
            f"SELECT COALESCE(SUM(80 + {size}), 0) FROM {table} t JOIN live_cache c "
            f"ON c.table_name = ? AND c.record_key = t.{key}", (owner,),
        ).fetchone()[0]
    for table in ("event_links", "event_topics", "event_people", "event_parents"):
        total += connection.execute(
            f"SELECT COUNT(*) * 120 FROM {table} t JOIN events e ON e.id = t.event_id "
            "JOIN live_cache c ON c.table_name = 'sources' AND c.record_key = e.source_key",
        ).fetchone()[0]
    return total


def collect_metadata(connection):
    entities = database.load_entities(connection)
    managed = {row[0] for row in connection.execute("SELECT record_key FROM live_cache WHERE table_name = 'entities'")}
    keep = set(entities) - managed
    for query in (
        "SELECT subject_qid FROM events", "SELECT qid FROM event_links", "SELECT parent_qid FROM event_parents",
        "SELECT person_qid FROM event_people", "SELECT identifier FROM sources WHERE kind = 'wikidata'",
        "SELECT qid FROM wiki_titles WHERE title NOT IN (SELECT record_key FROM live_cache WHERE table_name = 'wiki_titles')",
    ):
        keep.update(row[0] for row in connection.execute(query) if row[0])
    pending = list(keep)
    while pending:
        entity = entities.get(pending.pop(), {})
        for qid in entity.get("parents", []) + entity.get("participates_in", []) + entity.get("classes", []):
            if qid not in keep:
                keep.add(qid)
                pending.append(qid)
    connection.executemany("DELETE FROM entities WHERE qid = ?", [(qid,) for qid in managed - keep])
    classes = {qid for key in keep for qid in entities.get(key, {}).get("classes", [])}
    for row in connection.execute("SELECT record_key FROM live_cache WHERE table_name = 'class_labels'").fetchall():
        if row[0] not in classes:
            connection.execute("DELETE FROM class_labels WHERE qid = ?", (row[0],))
    connection.execute("DELETE FROM wiki_titles WHERE title IN (SELECT record_key FROM live_cache WHERE table_name = 'wiki_titles') "
                       "AND (qid IS NULL OR qid NOT IN (SELECT qid FROM entities))")
    for table, key in KEYS.items():
        connection.execute(f"DELETE FROM live_cache WHERE table_name = ? AND record_key NOT IN (SELECT {key} FROM {table})", (table,))


def prune(connection, budget=DEFAULT_BYTES, protected=()):
    if payload_bytes(connection) <= budget:
        return 0
    protected = set(protected)
    removed = 0
    with connection:
        # Resolved title lookups can always be fetched again; event links already contain the IDs.
        connection.execute("DELETE FROM wiki_titles WHERE title IN (SELECT record_key FROM live_cache WHERE table_name = 'wiki_titles')")
        collect_metadata(connection)
        candidates = [row[0] for row in connection.execute(
            "SELECT record_key FROM live_cache WHERE table_name = 'sources' ORDER BY last_used, record_key"
        ) if row[0] not in protected]
        for key in candidates:
            if payload_bytes(connection) <= budget:
                break
            event_ids = [row[0] for row in connection.execute("SELECT id FROM events WHERE source_key = ?", (key,))]
            database.delete_events(connection, event_ids)
            connection.execute("DELETE FROM source_documents WHERE source_key = ?", (key,))
            connection.execute("DELETE FROM sources WHERE source_key = ?", (key,))
            connection.execute("DELETE FROM live_cache WHERE table_name = 'sources' AND record_key = ?", (key,))
            removed += 1
            collect_metadata(connection)
    return removed
