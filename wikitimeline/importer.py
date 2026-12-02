import json
import re

from . import database, derive, timescale, wikidata_events, wikimedia, yearpages

QID_PATTERN = re.compile(r"^Q\d+$")
SPARQL_TIME_PATTERN = re.compile(r"^(-?)(\d+)-(\d{2})-(\d{2})T")
METADATA_BATCH_SIZE = 80


def sparql_time_to_day(value):
    if not value:
        return None
    match = SPARQL_TIME_PATTERN.match(value)
    if not match:
        return None
    sign, year_text, month_text, day_text = match.groups()
    astronomical = int(year_text) * (-1 if sign else 1)
    month = max(1, int(month_text))
    day = max(1, int(day_text))
    try:
        return timescale.days_from_gregorian(astronomical, month, min(day, 28))
    except (ValueError, OverflowError):
        return None


def metadata_query(qids):
    values = " ".join(f"wd:{qid}" for qid in qids)
    return f"""
SELECT ?item ?label ?description
       (GROUP_CONCAT(DISTINCT ?class; separator=" ") AS ?classes)
       (GROUP_CONCAT(DISTINCT ?parent; separator=" ") AS ?parents)
       (SAMPLE(?start) AS ?startTime) (SAMPLE(?end) AS ?endTime)
       (SAMPLE(?inception) AS ?inceptionTime) (SAMPLE(?dissolved) AS ?dissolvedTime)
WHERE {{
  VALUES ?item {{ {values} }}
  OPTIONAL {{ ?item rdfs:label ?label FILTER(LANG(?label) = "en") }}
  OPTIONAL {{ ?item schema:description ?description FILTER(LANG(?description) = "en") }}
  OPTIONAL {{ ?item wdt:P31 ?class }}
  OPTIONAL {{ ?item wdt:P361|wdt:P607 ?parent }}
  OPTIONAL {{ ?item wdt:P580 ?start }}
  OPTIONAL {{ ?item wdt:P582 ?end }}
  OPTIONAL {{ ?item wdt:P571 ?inception }}
  OPTIONAL {{ ?item wdt:P576 ?dissolved }}
}}
GROUP BY ?item ?label ?description
"""


def fetch_metadata(client, connection, qids, log=print):
    qids = sorted({qid for qid in qids if QID_PATTERN.match(qid or "")})
    if not qids:
        return {}
    overview = wikimedia.fetch_entity_overview(client, qids)
    fetched = {}
    for batch in wikimedia.batched(qids, METADATA_BATCH_SIZE):
        rows = wikimedia.run_sparql(client, metadata_query(batch))
        for row in rows:
            qid = wikimedia.qid_from_uri(row.get("item"))
            classes = [wikimedia.qid_from_uri(uri) for uri in (row.get("classes") or "").split()]
            parents = [wikimedia.qid_from_uri(uri) for uri in (row.get("parents") or "").split()]
            start_day = sparql_time_to_day(row.get("startTime")) or sparql_time_to_day(row.get("inceptionTime"))
            end_day = sparql_time_to_day(row.get("endTime")) or sparql_time_to_day(row.get("dissolvedTime"))
            details = overview.get(qid)
            if details is None:
                continue
            metadata = {
                "qid": qid,
                "label": row.get("label"),
                "description": row.get("description"),
                "enwiki_title": details["enwiki_title"],
                "sitelinks": details["wikipedias"],
                "classes": [item for item in classes if item],
                "parents": [item for item in parents if item and item != qid],
                "participates_in": [],
                "is_human": wikidata_events.HUMAN_CLASS in classes,
                "has_span": bool(row.get("startTime") or row.get("endTime")),
                "span_start_day": start_day,
                "span_end_day": end_day,
                "revision": details["revision"],
            }
            fetched[qid] = metadata
    with connection:
        for metadata in fetched.values():
            database.upsert_entity(connection, metadata)
    log(f"  stored metadata for {len(fetched)} linked items")
    return fetched


def known_entity_ids(connection, qids):
    known = set()
    for batch in wikimedia.batched(sorted(qids), 500):
        placeholders = ", ".join("?" for _ in batch)
        known.update(row["qid"] for row in connection.execute(f"SELECT qid FROM entities WHERE qid IN ({placeholders})", batch))
    return known


def ensure_metadata(client, connection, qids, log=print, refresh=False):
    wanted = {qid for qid in qids if qid}
    missing = wanted if refresh else wanted - known_entity_ids(connection, wanted)
    if missing:
        fetch_metadata(client, connection, missing, log)


def ensure_ancestors(client, connection, log=print, rounds=4, starting=None):
    entities = database.load_entities(connection)
    frontier = set(entities) if starting is None else set(starting)
    for _ in range(rounds):
        missing = {
            parent
            for qid in frontier
            for parent in entities.get(qid, {}).get("parents", [])
            if parent not in entities
        }
        if not missing:
            return
        log(f"  fetching {len(missing)} parent events")
        fetch_metadata(client, connection, missing, log)
        entities = database.load_entities(connection)
        frontier = missing


def ensure_class_labels(client, connection, log=print):
    entities = database.load_entities(connection)
    known = database.load_class_labels(connection)
    wanted = {qid for entity in entities.values() for qid in entity["classes"] if qid not in known}
    if wanted:
        log(f"  fetching labels for {len(wanted)} classes")
        labels = wikimedia.fetch_labels(client, wanted)
        labels.update({qid: None for qid in wanted if qid not in labels})
        database.store_class_labels(connection, labels)


def query_parts_of(client, parent_qid, min_sitelinks):
    query = f"""
SELECT DISTINCT ?item WHERE {{
  {{ ?item wdt:P361 wd:{parent_qid} }} UNION {{ ?item wdt:P361/wdt:P361 wd:{parent_qid} }}
  UNION {{ ?item wdt:P361/wdt:P361/wdt:P361 wd:{parent_qid} }}
  ?item wikibase:sitelinks ?sitelinks .
  FILTER(?sitelinks >= {int(min_sitelinks)})
}}
"""
    return {wikimedia.qid_from_uri(row["item"]) for row in wikimedia.run_sparql(client, query)}


def import_entities(client, connection, qids, log=print):
    qids = sorted({qid for qid in qids if QID_PATTERN.match(qid)})
    if not qids:
        return 0
    log(f"Fetching {len(qids)} Wikidata items")
    total_events = 0
    for batch in wikimedia.batched(qids, 50):
        raw_entities = wikimedia.fetch_full_entities(client, batch)
        trimmed = {}
        for requested_id, raw in raw_entities.items():
            source_key = f"wikidata:{requested_id}"
            if "missing" in raw or raw.get("id") != requested_id:
                removed = database.remove_source(connection, source_key)
                log(f"  {requested_id} is missing or redirected; removed {removed} events")
                continue
            trimmed[requested_id] = wikidata_events.trim_entity(raw)
        referenced = set()
        for entity in trimmed.values():
            referenced.update(wikidata_events.referenced_item_ids(entity))
        with connection:
            for entity in trimmed.values():
                metadata = wikidata_events.entity_metadata(entity)
                database.upsert_entity(connection, metadata)
        ensure_metadata(client, connection, referenced - set(trimmed), log)
        entities = database.load_entities(connection)

        def label_for(qid):
            return entities.get(qid, {}).get("label")

        for qid, entity in trimmed.items():
            events = wikidata_events.extract_events(entity, label_for)
            count, removed = database.replace_source_events(
                connection, f"wikidata:{qid}", "wikidata", qid, entity.get("lastrevid"), events,
                document=json.dumps(entity, separators=(",", ":")),
            )
            total_events += count
    log(f"  {total_events} Wikidata events stored")
    return total_events


def year_entry_events(entry, revision, title_qids):
    links = []
    for title in entry.links:
        qid = title_qids.get(title)
        if qid and all(existing != qid for existing, _ in links):
            links.append((qid, "mentioned"))
    if entry.world_war_two:
        links.append((yearpages.WORLD_WAR_TWO_QID, "parent_hint"))
    section_anchor = entry.month_heading or (entry.section.split(" › ")[-1] if entry.section else None)
    return {
        "id": entry.entry_id,
        "source_key": f"enwiki:{entry.page_title}",
        "kind": "year_entry",
        "title": entry.title,
        "description": entry.text,
        "description_license": "CC-BY-SA-4.0",
        "subject_qid": None,
        "is_span": entry.end is not None,
        "start": entry.start,
        "end": entry.end,
        "source_url": yearpages.page_url(entry.page_title, section_anchor),
        "article_url": yearpages.permanent_url(entry.page_title, revision),
        "source_section": entry.section or None,
        "source_revision": revision,
        "score_adjustment": 0,
        "links": links,
    }


def resolve_titles(client, connection, titles, log=print):
    titles = sorted(set(titles))
    cached = database.cached_title_qids(connection, titles)
    missing = [title for title in titles if title not in cached]
    if missing:
        log(f"  resolving {len(missing)} linked article titles to Wikidata items")
        resolved = wikimedia.resolve_titles_to_qids(client, missing)
        database.store_title_qids(connection, resolved)
        cached.update(resolved)
    return cached


def store_year_page(connection, title, revision, wikitext, title_qids, log=print):
    entries, skipped = yearpages.parse_year_page(title, wikitext)
    events = [year_entry_events(entry, revision, title_qids) for entry in entries]
    count, removed = database.replace_source_events(
        connection, f"enwiki:{title}", "enwiki_year", title, revision, events, document=wikitext, skipped=skipped,
    )
    log(f"  {title}: {count} entries stored, {skipped} skipped as uncertain, {removed} removed")
    return entries


def year_page_links(pages):
    return [
        link
        for title, (_, wikitext) in pages.items()
        for entry in yearpages.parse_year_page(title, wikitext)[0]
        for link in entry.links
    ]


def link_year_pages(client, connection, pages, log=print):
    title_qids = resolve_titles(client, connection, year_page_links(pages), log)
    ensure_metadata(client, connection, [qid for qid in title_qids.values() if qid], log)
    for title, (revision, wikitext) in pages.items():
        store_year_page(connection, title, revision, wikitext, title_qids, log)
    return {qid for qid in title_qids.values() if qid}


def process_year_page(client, connection, title, revision, wikitext, log=print):
    return link_year_pages(client, connection, {title: (revision, wikitext)}, log)


def mark_unavailable_page(connection, title, status):
    database.remove_source(connection, f"enwiki:{title}")
    with connection:
        connection.execute(
            "INSERT INTO sources(source_key, kind, identifier, status, processed_at) VALUES (?, 'enwiki_year', ?, ?, ?) "
            "ON CONFLICT(source_key) DO UPDATE SET status = excluded.status, processed_at = excluded.processed_at",
            (f"enwiki:{title}", title, status, database.utc_now()),
        )


def already_imported_pages(connection):
    return {row["identifier"] for row in connection.execute("SELECT identifier FROM sources WHERE kind = 'enwiki_year'")}


def fetch_year_pages(client, connection, titles, log=print):
    available = {}
    for title, page in wikimedia.fetch_page_wikitext(client, titles).items():
        if page is None:
            mark_unavailable_page(connection, title, "missing")
            log(f"  {title}: no such page")
        elif page[1].lstrip().upper().startswith("#REDIRECT"):
            mark_unavailable_page(connection, title, "redirect")
            log(f"  {title}: redirects to a broader page, skipped")
        else:
            available[title] = page
    return available


def import_year_pages(client, connection, titles, log=print, refresh=False):
    linked_qids = set()
    if not refresh:
        done = already_imported_pages(connection)
        skipped = [title for title in titles if title in done]
        titles = [title for title in titles if title not in done]
        if skipped:
            log(f"  skipping {len(skipped)} year pages that are already imported (sync keeps them current; use --refresh to re-read them)")
    finished = 0
    for batch in wikimedia.batched(titles, 5):
        finished += len(batch)
        log(f"  [{finished}/{len(titles)}] {', '.join(batch)}")
        pages = fetch_year_pages(client, connection, batch, log)
        if pages:
            linked_qids |= link_year_pages(client, connection, pages, log)
    return linked_qids


def import_linked_events(client, connection, qids, min_sitelinks, limit, log=print):
    candidates = sorted(qids)
    chosen = []
    for batch in wikimedia.batched(candidates, 500):
        placeholders = ", ".join("?" for _ in batch)
        chosen.extend(connection.execute(
            f"""SELECT qid, sitelinks FROM entities
                WHERE qid IN ({placeholders}) AND has_span = 1 AND is_human = 0 AND sitelinks >= ?
                  AND NOT EXISTS (SELECT 1 FROM sources WHERE sources.source_key = 'wikidata:' || entities.qid)""",
            (*batch, min_sitelinks),
        ).fetchall())
    chosen.sort(key=lambda row: (-row["sitelinks"], row["qid"]))
    return import_entities(client, connection, [row["qid"] for row in chosen[:limit]], log)


def reprocess_stored(client, connection, log=print):
    documents = connection.execute(
        "SELECT sources.source_key, sources.kind, sources.identifier, sources.revision, source_documents.content "
        "FROM sources JOIN source_documents ON source_documents.source_key = sources.source_key WHERE sources.status = 'active'"
    ).fetchall()
    log(f"Reprocessing {len(documents)} stored source documents")
    entities = database.load_entities(connection)

    def label_for(qid):
        return entities.get(qid, {}).get("label")

    for document in documents:
        if document["kind"] == "enwiki_year":
            process_year_page(client, connection, document["identifier"], document["revision"], document["content"], log)
        elif document["kind"] == "wikidata":
            entity = json.loads(document["content"])
            events = wikidata_events.extract_events(entity, label_for)
            database.replace_source_events(
                connection, document["source_key"], "wikidata", document["identifier"], document["revision"], events,
                document=document["content"],
            )
    missing = connection.execute(
        "SELECT COUNT(*) FROM sources WHERE status = 'active' AND source_key NOT IN (SELECT source_key FROM source_documents)"
    ).fetchone()[0]
    if missing:
        log(f"  {missing} sources have no stored document (for example after loading the starter file); run sync to refetch changed ones")
    derive.rebuild_derived(connection, log)


def select_people(connection, min_sitelinks, max_people):
    rows = connection.execute(
        """SELECT entities.qid, entities.sitelinks FROM entities
           WHERE entities.is_human = 1 AND entities.sitelinks >= ?
             AND entities.qid IN (SELECT qid FROM event_links WHERE role IN ('mentioned', 'participant', 'object'))
             AND NOT EXISTS (SELECT 1 FROM sources WHERE sources.source_key = 'wikidata:' || entities.qid)
           ORDER BY entities.sitelinks DESC LIMIT ?""",
        (min_sitelinks, max_people),
    ).fetchall()
    return [row["qid"] for row in rows]


def parse_year_endpoint(text):
    text = text.strip().upper().replace(" ", "")
    before_common_era = re.fullmatch(r"(\d+)(?:BC|BCE)", text)
    if before_common_era:
        return -int(before_common_era.group(1))
    common_era = re.fullmatch(r"(?:AD|CE)?(-?\d+)(?:AD|CE)?", text)
    if common_era:
        return int(common_era.group(1))
    raise ValueError(f"cannot read the year {text!r}")


def expand_year_range(text):
    parts = re.split(r"\.\.|to", text, flags=re.IGNORECASE)
    if len(parts) == 2:
        first, last = parse_year_endpoint(parts[0]), parse_year_endpoint(parts[1])
        step = 1 if last >= first else -1
        return [year for year in range(first, last + step, step) if year != 0]
    return [parse_year_endpoint(text)]


def parse_year_argument(values):
    titles = []
    for value in values:
        for part in value.split(","):
            part = part.strip()
            if not part:
                continue
            if re.fullmatch(r"\d{1,4} BC|AD \d{1,4}", part):
                titles.append(part)
                continue
            for year in expand_year_range(part):
                titles.append(yearpages.year_page_title(year))
    return titles


def run_import(connection, client, year_titles=(), item_qids=(), part_of_qids=(), min_part_sitelinks=8,
               people_min_sitelinks=80, max_people=150, refresh=False, log=print):
    source_qids = set(item_qids) | set(part_of_qids)
    for parent in part_of_qids:
        parts = query_parts_of(client, parent, min_part_sitelinks)
        log(f"Found {len(parts)} items that are part of {parent} with at least {min_part_sitelinks} sitelinks")
        source_qids |= parts
    if year_titles:
        log(f"Importing {len(year_titles)} Wikipedia year pages")
        import_year_pages(client, connection, list(year_titles), log, refresh=refresh)
    import_entities(client, connection, source_qids, log)
    if max_people > 0:
        people = select_people(connection, people_min_sitelinks, max_people)
        if people:
            log(f"Importing life events for {len(people)} people linked from imported events")
            import_entities(client, connection, people, log)
    ensure_ancestors(client, connection, log)
    ensure_class_labels(client, connection, log)
    remember_import(connection, year_titles, source_qids, part_of_qids)
    derive.rebuild_derived(connection, log)


def remember_import(connection, year_titles, source_qids, part_of_qids):
    with connection:
        history = database.get_setting(connection, "import_history", [])
        history.append({
            "at": database.utc_now(),
            "years": list(year_titles),
            "items": len(source_qids),
            "parts_of": list(part_of_qids),
        })
        database.set_setting(connection, "import_history", history[-50:])
