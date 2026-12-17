import argparse
import os
import sys
from pathlib import Path

from wikitimeline import cache, chronologies, database, derive, importer, milestones, server, starter, sync, wikimedia

STARTER_YEAR_PAGES = ["44 BC", "1066", "1939", "1940", "1941", "1942", "1943", "1944", "1945", "1969"]
STARTER_PART_OF = ["Q362"]
STARTER_ITEMS = [
    "Q323", "Q3373825", "Q1670901", "Q2", "Q405", "Q104460", "Q104168", "Q104162", "Q101313", "Q837561",
    "Q591571", "Q32919", "Q75507", "Q83222", "Q102416", "Q47158", "Q45805", "Q44626", "Q141118", "Q55811",
    "Q55816", "Q25546", "Q25445", "Q1979625", "Q944279", "Q180548", "Q214944", "Q11761", "Q11764", "Q11768",
    "Q37200", "Q39671", "Q2277", "Q17167", "Q42834", "Q608613", "Q12554", "Q4692", "Q133641", "Q2269",
    "Q12544", "Q12560", "Q12557", "Q7209", "Q9683", "Q9903", "Q62943", "Q389688", "Q486761", "Q12562",
    "Q214078", "Q6534", "Q192769", "Q8676", "Q361", "Q362", "Q8683", "Q43653", "Q69163529", "Q5167679",
    "Q10806", "Q81068910", "Q42005", "Q33745", "Q83224", "Q12546", "Q12551", "Q2487", "Q78994", "Q178275",
    "Q8698", "Q8663", "Q8740", "Q1932",
]


def configure_output():
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")


def open_database(arguments):
    return database.connect(arguments.database)


def command_serve(arguments):
    connection = open_database(arguments)
    if starter.database_is_empty(connection):
        if starter.STARTER_PATH.exists():
            starter.load_starter(connection, anchors=None if arguments.offline else STARTER_ITEMS)
        else:
            print("The database is empty and no starter dataset was found; run the import command first")
    updated = milestones.load(connection)
    evicted = cache.prune(connection, arguments.cache_mb * 1024 * 1024) if not arguments.offline else 0
    if updated or evicted:
        derive.rebuild_derived(connection)
    else:
        derive.ensure_derived(connection)
    connection.close()
    server.serve(
        arguments.database or database.DEFAULT_DATABASE_PATH, arguments.host, arguments.port, arguments.quiet,
        live_fetching=not arguments.offline, cache_bytes=arguments.cache_mb * 1024 * 1024,
        open_browser=arguments.open,
    )


def command_load_starter(arguments):
    connection = open_database(arguments)
    if not starter.database_is_empty(connection) and not arguments.replace:
        print("The database already has events. Add --replace to overwrite it with the starter dataset.")
        return 1
    starter.load_starter(connection)
    print_stats(connection)
    return 0


def command_import(arguments):
    connection = open_database(arguments)
    connection.pin_imports = True
    year_titles = importer.parse_year_argument(arguments.years or [])
    titles = list(year_titles)
    if arguments.timelines:
        titles.extend(chronologies.SOURCES)
    if not (titles or arguments.items or arguments.parts_of):
        print("Nothing to import. Pass --timelines, --years, --items, or --parts-of.")
        return 1
    with connection:
        connection.executemany("DELETE FROM live_cache WHERE table_name = 'sources' AND record_key = ?",
                               [(f"enwiki:{title}",) for title in titles])
    client = wikimedia.WikimediaClient()
    if arguments.timelines:
        if starter.database_is_empty(connection) and starter.STARTER_PATH.exists():
            starter.load_starter(connection)
        milestones.load(connection)
        chronologies.import_timelines(connection, client, arguments.refresh)
    if year_titles or arguments.items or arguments.parts_of:
        importer.run_import(
            connection,
            client,
            year_titles=year_titles,
            item_qids=[item.upper() for item in arguments.items or []],
            part_of_qids=[item.upper() for item in arguments.parts_of or []],
            min_part_sitelinks=arguments.min_part_sitelinks,
            people_min_sitelinks=arguments.people_min_sitelinks,
            max_people=arguments.max_people,
            refresh=arguments.refresh,
        )
    else:
        derive.rebuild_derived(connection)
    print(f"Made {client.request_count} requests to Wikimedia")
    print_stats(connection)
    return 0


def command_sync(arguments):
    connection = open_database(arguments)
    client = wikimedia.WikimediaClient()
    try:
        sync.run_sync(connection, client)
    except KeyboardInterrupt:
        return 130
    print_stats(connection)
    return 0


def command_rebuild(arguments):
    connection = open_database(arguments)
    derive.rebuild_derived(connection)
    print_stats(connection)
    return 0


def command_reprocess(arguments):
    connection = open_database(arguments)
    importer.reprocess_stored(wikimedia.WikimediaClient(), connection)
    print_stats(connection)
    return 0


def command_build_starter(arguments):
    target = Path(arguments.database or database.DEFAULT_DATABASE_PATH)
    if target.exists() and not arguments.force:
        print(f"{target} already exists. Add --force to rebuild it from scratch.")
        return 1
    for suffix in ("", "-wal", "-shm"):
        candidate = Path(str(target) + suffix)
        if candidate.exists():
            candidate.unlink()
    connection = database.connect(target)
    client = wikimedia.WikimediaClient()
    importer.run_import(
        connection,
        client,
        year_titles=STARTER_YEAR_PAGES,
        item_qids=STARTER_ITEMS,
        part_of_qids=STARTER_PART_OF,
        min_part_sitelinks=8,
        people_min_sitelinks=70,
        max_people=100,
    )
    milestones.load(connection)
    derive.rebuild_derived(connection)
    path = starter.export_starter(connection)
    print(f"Starter dataset written to {path} after {client.request_count} requests")
    print_stats(connection)
    return 0


def command_export_starter(arguments):
    connection = open_database(arguments)
    path = starter.export_starter(connection)
    print(f"Starter dataset written to {path}")
    return 0


def print_stats(connection):
    payload = server.meta(connection)
    print(f"Events: {payload['totalEvents']} ({payload['mergedDuplicates']} more merged as duplicates)")
    if payload["first"] and payload["last"]:
        print(f"Covering: {payload['first']['label']} to {payload['last']['label']}")
    print(f"Wikidata items: {payload['wikidataItems']}; Wikipedia timelines: {payload['timelinePages']}; year pages: {len(payload['yearPages'])}")
    for topic in payload["topics"]:
        print(f"  {topic['value']}: {topic['count']}")
    print(f"Last successful sync: {payload['lastSync'] or 'never'}")


def command_stats(arguments):
    print_stats(open_database(arguments))
    return 0


def build_parser():
    parser = argparse.ArgumentParser(prog="timeline.py", description="WikiTimeline: browse history from Wikidata and Wikipedia")
    parser.add_argument("--database", default=os.environ.get("WIKITIMELINE_DATABASE"), help="path to the SQLite database (default: data/wikitimeline.db)")
    commands = parser.add_subparsers(dest="command", required=True)

    serve_parser = commands.add_parser("serve", help="run the web app")
    serve_parser.add_argument("--host", default=os.environ.get("HOST", "127.0.0.1"), help="use 0.0.0.0 to accept outside connections")
    serve_parser.add_argument("--port", type=int, default=int(os.environ.get("PORT", "8000")))
    serve_parser.add_argument("--quiet", action="store_true", help="do not log each request")
    serve_parser.add_argument("--open", action="store_true", help="open the app in the default browser")
    serve_parser.add_argument("--offline", action="store_true", help="only show stored events; do not fetch timelines or year pages from Wikipedia")
    serve_parser.add_argument("--cache-mb", type=int, choices=range(1, 1025), metavar="1..1024", default=50,
                              help="automatic download cache budget in MiB (default: 50; saved imports excluded)")
    serve_parser.set_defaults(handler=command_serve)

    starter_parser = commands.add_parser("load-starter", help="load the bundled starter dataset")
    starter_parser.add_argument("--replace", action="store_true", help="replace existing events")
    starter_parser.set_defaults(handler=command_load_starter)

    import_parser = commands.add_parser("import", help="import more events from Wikimedia")
    import_parser.add_argument("--timelines", action="store_true", help="save all indexed Wikipedia timelines for offline use")
    import_parser.add_argument("--years", nargs="*", help="year pages, e.g. 1914..1918 1066 \"44 BC\"")
    import_parser.add_argument("--items", nargs="*", help="Wikidata item IDs, e.g. Q361 Q8676")
    import_parser.add_argument("--parts-of", nargs="*", help="import every item that is part of these events, e.g. Q361")
    import_parser.add_argument("--min-part-sitelinks", type=int, default=8)
    import_parser.add_argument("--people-min-sitelinks", type=int, default=70)
    import_parser.add_argument("--max-people", type=int, default=100)
    import_parser.add_argument("--refresh", action="store_true", help="re-read year pages and timelines that were already imported")
    import_parser.set_defaults(handler=command_import)

    sync_parser = commands.add_parser("sync", help="check Wikimedia for edits and update changed records")
    sync_parser.set_defaults(handler=command_sync)

    rebuild_parser = commands.add_parser("rebuild", help="recompute rankings, topics, people and parent links")
    rebuild_parser.set_defaults(handler=command_rebuild)

    reprocess_parser = commands.add_parser("reprocess", help="re-run the parsing rules on stored source documents without downloading them again")
    reprocess_parser.set_defaults(handler=command_reprocess)

    stats_parser = commands.add_parser("stats", help="show what the database contains")
    stats_parser.set_defaults(handler=command_stats)

    build_parser_command = commands.add_parser("build-starter", help="rebuild the starter dataset from live Wikimedia data")
    build_parser_command.add_argument("--force", action="store_true")
    build_parser_command.set_defaults(handler=command_build_starter)

    export_parser = commands.add_parser("export-starter", help="write the current database to data/starter.json.gz")
    export_parser.set_defaults(handler=command_export_starter)
    return parser


def main():
    configure_output()
    arguments = build_parser().parse_args()
    return arguments.handler(arguments) or 0


if __name__ == "__main__":
    sys.exit(main())
