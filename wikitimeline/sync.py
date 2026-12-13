import json

from . import chronologies, database, derive, importer, wikimedia

CHECK_BATCH_SIZE = 50


def check_targets(connection):
    targets = []
    for row in connection.execute("SELECT identifier, revision FROM sources WHERE kind IN ('enwiki_year', 'enwiki_timeline') AND status = 'active' ORDER BY identifier"):
        targets.append(("page", row["identifier"], row["revision"]))
    source_items = set()
    for row in connection.execute("SELECT identifier, revision FROM sources WHERE kind = 'wikidata' AND status = 'active' ORDER BY identifier"):
        targets.append(("item", row["identifier"], row["revision"]))
        source_items.add(row["identifier"])
    for row in connection.execute("SELECT qid, revision FROM entities ORDER BY qid"):
        if row["qid"] not in source_items:
            targets.append(("metadata", row["qid"], row["revision"]))
    return targets


def open_run(connection, log):
    unfinished = connection.execute(
        "SELECT * FROM sync_runs WHERE status IN ('running', 'interrupted') ORDER BY id DESC LIMIT 1"
    ).fetchone()
    if unfinished:
        log(f"Resuming sync run {unfinished['id']} from phase '{unfinished['phase']}'")
        with connection:
            connection.execute("UPDATE sync_runs SET status = 'running' WHERE id = ?", (unfinished["id"],))
        return unfinished["id"]
    with connection:
        cursor = connection.execute(
            "INSERT INTO sync_runs(started_at, status, phase) VALUES (?, 'running', 'checking')", (database.utc_now(),)
        )
    log(f"Started sync run {cursor.lastrowid}")
    return cursor.lastrowid


def enqueue(connection, run_id, item_key, action, detail=None):
    connection.execute(
        "INSERT OR IGNORE INTO sync_queue(run_id, item_key, action, detail) VALUES (?, ?, ?, ?)",
        (run_id, item_key, action, json.dumps(detail) if detail is not None else None),
    )


def check_revisions(connection, client, run_id, log):
    run = connection.execute("SELECT * FROM sync_runs WHERE id = ?", (run_id,)).fetchone()
    targets = check_targets(connection)
    offset = run["check_offset"]
    log(f"Checking {len(targets) - offset} of {len(targets)} tracked sources for edits")
    while offset < len(targets):
        batch = targets[offset:offset + CHECK_BATCH_SIZE]
        kind = batch[0][0]
        batch = [target for target in batch if target[0] == kind]
        identifiers = [identifier for _, identifier, _ in batch]
        if kind == "page":
            current = wikimedia.fetch_page_revisions(client, identifiers)
        else:
            current = wikimedia.fetch_entity_revisions(client, identifiers)
        changed = 0
        with connection:
            for target_kind, identifier, stored_revision in batch:
                latest = current.get(identifier, "unknown")
                if latest == "unknown":
                    continue
                if latest is None:
                    enqueue(connection, run_id, f"{target_kind}:{identifier}", "remove_" + target_kind)
                    changed += 1
                elif isinstance(latest, tuple):
                    enqueue(connection, run_id, f"{target_kind}:{identifier}", "remove_" + target_kind)
                    if target_kind == "item":
                        enqueue(connection, run_id, f"item:{latest[1]}", "item")
                    changed += 1
                elif latest != stored_revision:
                    enqueue(connection, run_id, f"{target_kind}:{identifier}", target_kind)
                    changed += 1
            offset += len(batch)
            connection.execute(
                "UPDATE sync_runs SET check_offset = ?, checked = checked + ?, changed = changed + ? WHERE id = ?",
                (offset, len(batch), changed, run_id),
            )
    with connection:
        connection.execute("UPDATE sync_runs SET phase = 'processing' WHERE id = ?", (run_id,))


def mark_done(connection, run_id, item_keys):
    with connection:
        for item_key in item_keys:
            connection.execute("UPDATE sync_queue SET state = 'done' WHERE run_id = ? AND item_key = ?", (run_id, item_key))


def process_queue(connection, client, run_id, log):
    pending = connection.execute(
        "SELECT item_key, action FROM sync_queue WHERE run_id = ? AND state = 'pending' ORDER BY action, item_key", (run_id,)
    ).fetchall()
    log(f"Processing {len(pending)} changed sources")
    metadata_keys = [row["item_key"] for row in pending if row["action"] == "metadata"]
    for batch in wikimedia.batched(metadata_keys, 200):
        importer.fetch_metadata(client, connection, [key.split(":", 1)[1] for key in batch], log)
        mark_done(connection, run_id, batch)
    item_keys = [row["item_key"] for row in pending if row["action"] == "item"]
    for batch in wikimedia.batched(item_keys, 25):
        importer.import_entities(client, connection, [key.split(":", 1)[1] for key in batch], log)
        mark_done(connection, run_id, batch)
    removed_total = 0
    for row in pending:
        identifier = row["item_key"].split(":", 1)[1]
        if row["action"] == "page":
            pages = wikimedia.fetch_page_wikitext(client, [identifier])
            page = pages.get(identifier)
            if page is None:
                removed_total += database.remove_source(connection, f"enwiki:{identifier}")
            else:
                revision, wikitext = page
                if identifier in chronologies.SOURCES:
                    chronologies.store(connection, identifier, revision, wikitext)
                else:
                    importer.process_year_page(client, connection, identifier, revision, wikitext, log)
            mark_done(connection, run_id, [row["item_key"]])
        elif row["action"] == "remove_page":
            removed_total += database.remove_source(connection, f"enwiki:{identifier}")
            mark_done(connection, run_id, [row["item_key"]])
        elif row["action"] == "remove_item":
            removed_total += database.remove_source(connection, f"wikidata:{identifier}")
            mark_done(connection, run_id, [row["item_key"]])
        elif row["action"] == "remove_metadata":
            with connection:
                connection.execute("DELETE FROM entities WHERE qid = ?", (identifier,))
            mark_done(connection, run_id, [row["item_key"]])
    with connection:
        connection.execute("UPDATE sync_runs SET removed = removed + ? WHERE id = ?", (removed_total, run_id))


def run_sync(connection, client, log=print):
    run_id = open_run(connection, log)
    try:
        run = connection.execute("SELECT phase FROM sync_runs WHERE id = ?", (run_id,)).fetchone()
        if run["phase"] == "checking":
            check_revisions(connection, client, run_id, log)
        process_queue(connection, client, run_id, log)
        importer.ensure_ancestors(client, connection, log)
        importer.ensure_class_labels(client, connection, log)
        derive.rebuild_derived(connection, log)
        with connection:
            connection.execute(
                "UPDATE sync_runs SET status = 'completed', phase = 'done', finished_at = ? WHERE id = ?",
                (database.utc_now(), run_id),
            )
        summary = connection.execute("SELECT checked, changed, removed FROM sync_runs WHERE id = ?", (run_id,)).fetchone()
        log(f"Sync complete: checked {summary['checked']}, changed {summary['changed']}, removed {summary['removed']} events")
    except BaseException as error:
        with connection:
            connection.execute(
                "UPDATE sync_runs SET status = 'interrupted', message = ? WHERE id = ?", (repr(error)[:500], run_id)
            )
        log("Sync interrupted; run the sync command again to resume where it stopped")
        raise


def last_successful_sync(connection):
    row = connection.execute(
        "SELECT finished_at FROM sync_runs WHERE status = 'completed' ORDER BY finished_at DESC LIMIT 1"
    ).fetchone()
    return row["finished_at"] if row else None
