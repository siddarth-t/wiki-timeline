import argparse
import gzip
import hashlib
import json
import os
import re
import shutil
import tempfile
import urllib.request
from collections import defaultdict
from pathlib import Path
from urllib.parse import urlsplit

from . import (chronologies, classify, database, derive, discovery, importer, ranking,
               server, starter, wikidata_events, wikimedia)

ROOT = Path(__file__).resolve().parent.parent
MAX_BYTES = 300 * 1024 * 1024
MAX_INDEX = 12 * 1024 * 1024
SHARD_SIZE = 256


def pack(value):
    return gzip.compress(json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode(), mtime=0)


def write_data(folder, name, value):
    content = pack(value)
    digest = hashlib.sha256(content).hexdigest()[:16]
    filename = f"{name}-{digest}.json.gz"
    (folder / filename).write_bytes(content)
    return filename


def compact_event(row, detail, subjects, depth):
    kind, title, description = row["kind"], row["title"], row["description"]
    year, source, base = row["start_year"], row["source_key"], row["base_score"]
    duration = (row["end_day"] - row["start_day"]) / ranking.DAYS_PER_YEAR if row["is_span"] else 0
    limit = ranking.display_range(kind, title, description, year, source, base, duration, depth)
    fields = ("id", "title", "date", "start", "end", "span", "kind", "score", "sourceName",
              "sourceUrl", "permanentUrl", "authorsUrl", "revision")
    event = {k: detail[k] for k in fields if detail[k] is not None}
    event.update(year=year, precision=row["start_precision"], topic=row["primary_topic"],
                 tags=detail["topics"] + detail["histories"], subject=row["subject_qid"],
                 primary=row["primary_qid"], links=sorted(subjects),
                 people={p["qid"]: p["role"] for p in detail["people"]},
                 parents={p["qid"]: -1 if p["weak"] else p["depth"] for p in detail["parents"]},
                 depth=depth, limit=limit, source=source, licenseKey=row["description_license"],
                 container=ranking.calendar_container(title, kind),
                 planetary=ranking.planetary(kind, title, description),
                 breakthrough=bool(ranking.BREAKTHROUGH.search(description or "")),
                 taxon=ranking.taxon_scope(kind, description, year, source))
    return {k: v for k, v in event.items() if v is not None and v not in ([], {})}


def export(db, folder, budget=MAX_BYTES):
    folder.mkdir(parents=True)
    meta = server.meta(db)
    links = defaultdict(set)
    for row in db.execute("""SELECT COALESCE(e.duplicate_of,e.id), l.qid FROM event_links l
                             JOIN events e ON e.id=l.event_id UNION
                             SELECT COALESCE(duplicate_of,id),subject_qid FROM events WHERE subject_qid IS NOT NULL"""):
        links[row[0]].add(row[1])
    depths = dict(db.execute("SELECT event_id,MAX(depth) FROM event_parents WHERE via='part of' GROUP BY event_id"))
    entities = {}
    events, shards, details = [], [], {}
    for row in db.execute("SELECT * FROM timeline_events WHERE duplicate_of IS NULL ORDER BY start_day,id"):
        key = row["id"]
        detail = server.event_detail(db, {"id": [key]})
        event = compact_event(row, detail, links[key], depths.get(key, 0) if row["subject_qid"] else 0)
        event["shard"] = len(shards)
        events.append(event)
        details[key] = detail
        if len(details) == SHARD_SIZE:
            shards.append(write_data(folder, "events", details))
            details = {}
    if details:
        shards.append(write_data(folder, "events", details))
    server.add_marker_labels(db, events)
    for row in db.execute("""SELECT qid,label,description,is_human FROM entities WHERE label IS NOT NULL AND
                             (qid IN (SELECT qid FROM event_links) OR qid IN (SELECT person_qid FROM event_people)
                             OR qid IN (SELECT parent_qid FROM event_parents) OR qid IN (SELECT subject_qid FROM events))"""):
        entities[row[0]] = list(row[1:])
    rules = dict(topics=classify.TOPIC_RULES, countries=classify.HISTORIES, kinds=classify.KIND_TOPICS,
                 periods=sorted(classify.PERIOD_TOPICS), aliases=server.TOPIC_ALIASES,
                 factors=ranking.DETAIL_FACTORS, scopes=ranking.KIND_SCOPES,
                 changes=ranking.GLOBAL_CHANGE.pattern, turning=ranking.TURNING_POINT.pattern,
                 actions=ranking.MAJOR_ACTION.pattern, competitions=ranking.COMPETITION.pattern,
                 breakthroughs=ranking.BREAKTHROUGH.pattern, single=wikidata_events.SINGLE_DATE_RULES,
                 qualifiers=wikidata_events.QUALIFIER_RULES, licenses=wikimedia.LICENSES)
    aliases = dict(db.execute("SELECT id,duplicate_of FROM events WHERE duplicate_of IS NOT NULL"))
    index = write_data(folder, "index", dict(meta=meta, events=events, entities=entities, aliases=aliases,
                                             rules=rules, shards=shards, attribution=starter.ATTRIBUTION))
    if (folder / index).stat().st_size > MAX_INDEX:
        raise ValueError("Compressed index exceeds 12 MiB. Reduce optional imports.")
    size = sum(file.stat().st_size for file in folder.iterdir())
    if size > budget:
        raise ValueError("Shared data budget exceeded. Reduce optional imports.")
    print(f"{len(events)} events, {len(shards)} detail files, {size:,} compressed bytes")
    return index


def queue_ids(endpoint):
    token = os.environ["TIMELINE_QUEUE_TOKEN"]
    request = urllib.request.Request(endpoint.rstrip("/") + "/pending")
    # Never forward the build token to a redirect target.
    request.add_unredirected_header("Authorization", "Bearer " + token)
    with urllib.request.urlopen(request, timeout=20) as response:
        ids = json.loads(response.read(32768))
    if not isinstance(ids, list) or any(not isinstance(q, str) or not re.fullmatch(r"Q[1-9]\d{0,11}", q) for q in ids):
        raise ValueError("Invalid discovery queue")
    return list(dict.fromkeys(ids))[:100]


def populate(db, args):
    if args.database:
        source = server.open_reader(args.database.resolve())
        try:
            source.backup(db)
        finally:
            source.close()
    else:
        starter.load_starter(db)
    if args.refresh:
        client = wikimedia.WikimediaClient(max_attempts=2, timeout=40)
        chronologies.import_timelines(db, client, refresh=True)
        if args.years:
            titles = importer.parse_year_argument(args.years)
            importer.import_year_pages(client, db, titles, refresh=True)
        derive.rebuild_derived(db)
    if args.queue and os.environ.get("TIMELINE_QUEUE_TOKEN"):
        loader = discovery.Discovery()
        for qid in queue_ids(args.queue):
            try:
                loader.load(db, qid)
            except wikimedia.PermanentFetchError:
                continue
            except wikimedia.TransientFetchError:
                print("Wikidata is busy. Deferring remaining suggestions.")
                break


def build(args):
    target = args.output.resolve()
    if target.exists() or target.is_relative_to(ROOT):
        raise ValueError("Choose a new output directory outside the source tree")
    if args.queue:
        args.queue = args.queue.rstrip("/")
        url = urlsplit(args.queue)
        if url.scheme != "https" or not url.hostname or url.username or url.password or url.query or url.fragment:
            raise ValueError("Expected an HTTPS queue URL")
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=target.parent) as temp:
        site = Path(temp) / "site"
        db = database.connect(Path(temp) / "build.db")
        try:
            populate(db, args)
            index = export(db, site / "data")
        finally:
            db.close()
        for name in ("calendar.js", "periods.js", "styles.css", "icon.svg", "app.js"):
            shutil.copyfile(ROOT / "web" / name, site / name)
        for file in (ROOT / "pages").glob("*.js"):
            shutil.copyfile(file, site / file.name)
        html = (ROOT / "web/index.html").read_text(encoding="utf-8")
        notice = ("Search runs in this browser. Live loading contacts Wikimedia directly and caches events on this device. "
                  "With live suggestions enabled, search text goes to Wikidata after you pause.")
        if args.offline:
            notice = "Search uses the bundled timeline. Live requests and sharing are disabled."
        if args.queue:
            notice += (' This site checks Cloudflare for recent shared subjects and loads their dates from Wikidata.'
                       '</p><label><input type="checkbox" id="share-discoveries"> Share the public Wikidata IDs of '
                       'subjects I load with other visitors via Cloudflare. Search text stays out of the feed.</label>'
                       '<p id="sharing-status" role="status">Sharing is off.')
        html = re.sub(r"Search text goes to this server\..*?</p>", notice + "</p>", html)
        html = html.replace('<script src="app.js">', '<script src="browser.js"></script>\n<script src="app.js">')
        (site / "index.html").write_text(html, encoding="utf-8")
        (site / "manifest.json").write_text(json.dumps(dict(index=index, live=not args.offline, queue=args.queue)))
        (site / ".nojekyll").touch()
        site.rename(target)


def main():
    parser = argparse.ArgumentParser(description="Build a static WikiTimeline site without publishing it")
    parser.add_argument("output", type=Path)
    parser.add_argument("--database", type=Path, help="Use a read-only copy of an existing database instead of the starter")
    parser.add_argument("--refresh", action="store_true", help="Fetch current Wikipedia timelines")
    parser.add_argument("--years", nargs="+", help="Also refresh selected years or year ranges")
    parser.add_argument("--offline", action="store_true", help="Disable live browser requests")
    parser.add_argument("--queue", help="Optional discovery service URL")
    args = parser.parse_args()
    if args.years and not args.refresh:
        parser.error("--years requires --refresh")
    if args.offline and args.queue:
        parser.error("Offline builds cannot enable suggestions for the shared timeline")
    build(args)


if __name__ == "__main__":
    main()
