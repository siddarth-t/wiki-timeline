import hashlib
import json
from functools import lru_cache
from pathlib import Path

from . import database, timescale

PATH = Path(__file__).resolve().parent.parent / "data" / "milestones.json"


@lru_cache(maxsize=1)
def catalog():
    payload = json.loads(PATH.read_text(encoding="utf-8"))
    return {
        f"milestone:{item['id']}": dict(item, source_name=payload["sources"][item["source"]][0],
                                      source_url=payload["sources"][item["source"]][1])
        for item in payload["milestones"]
    }


def load(connection, log=print):
    fingerprint = hashlib.sha256(PATH.read_bytes()).hexdigest()
    if database.get_setting(connection, "milestones_version") == fingerprint:
        return False
    for event_id, item in catalog().items():
        year = item.get("year")
        if year is None:
            year = timescale.historical_year(1950 - item["years_ago"])
        event = {
            "id": event_id, "source_key": event_id, "kind": "milestone", "title": item["title"],
            "description": item["description"], "source_url": item["source_url"],
            "start": timescale.HistoricalDate(year, None, None, timescale.PRECISION_YEAR),
            "score_adjustment": 75,
        }
        database.replace_source_events(connection, event_id, "milestone", item["source_name"], None, [event])
    with connection:
        database.set_setting(connection, "milestones_version", fingerprint)
    log(f"Loaded {len(catalog())} sourced milestones")
    return True


def duplicates(connection):
    aliases = {}
    for event_id, item in catalog().items():
        for title in [item["title"], *item.get("aliases", [])]:
            aliases[title.casefold()] = event_id
    existing = {row["id"]: row["start_year"] for row in connection.execute(
        "SELECT id, start_year FROM events WHERE kind = 'milestone'"
    )}
    found = {}
    for row in connection.execute(
        "SELECT id, title, start_year FROM events WHERE source_key LIKE 'wikidata:%' "
        "AND is_span = 0 AND kind IN ('point', 'beginning', 'formation') ORDER BY base_score DESC, id"
    ):
        event_id = aliases.get(row["title"].casefold())
        if event_id in existing and event_id not in found:
            if abs(row["start_year"] - existing[event_id]) <= max(50, abs(existing[event_id]) * 0.03):
                found[event_id] = row["id"]
    return found
