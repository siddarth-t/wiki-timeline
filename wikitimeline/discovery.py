import json
import re
import threading
import time

from . import database, derive, importer, wikidata_events, wikimedia


class Discovery:
    def __init__(self):
        self.client = wikimedia.WikimediaClient(pause_seconds=0.5, max_attempts=1, timeout=12)
        self.lock = threading.Lock()
        self.resume = 0

    def fetch(self, function, *args):
        if not self.lock.acquire(timeout=2):
            raise wikimedia.TransientFetchError("Wikidata is busy")
        try:
            if time.monotonic() < self.resume:
                raise wikimedia.TransientFetchError("Wikidata is busy")
            try:
                return function(*args)
            except wikimedia.TransientFetchError as error:
                self.resume = time.monotonic() + (error.wait_seconds or 5)
                raise
        finally:
            self.lock.release()

    def suggest(self, query):
        if query.casefold().startswith(("timeline of ", "history of ")):
            query = query.split(" ", 2)[-1].strip() or query
        data = self.fetch(self.client.get_json, wikimedia.WIKIDATA_API, {
            "action": "wbsearchentities", "search": query, "language": "en", "uselang": "en",
            "type": "item", "limit": 8,
        })
        candidates = []
        words = re.findall(r"\w+", query.casefold())
        for item in data.get("search", []):
            label = item.get("label")
            description = item.get("description") or ""
            if not label or not importer.QID_PATTERN.fullmatch(item.get("id", "")):
                continue
            if description.startswith(("Wikimedia disambiguation", "Wikimedia category")):
                continue
            title = label.casefold()
            tokens = re.findall(r"\w+", title)
            relevant = all(any(token.startswith(word) for token in tokens) for word in words)
            score = (relevant, title == query.casefold(), title.startswith(query.casefold()), relevant and bool(description))
            candidates.append((score, {"type": "discover", "value": item["id"], "label": label, "detail": description}))
        candidates.sort(key=lambda pair: pair[0], reverse=True)
        results = []
        seen = {}
        for score, item in candidates:
            if not score[0] and results:
                break
            name = item["label"].casefold()
            detail = item["detail"].casefold()
            if name in seen and (not detail or detail in seen[name]):
                continue
            seen.setdefault(name, set()).add(detail)
            results.append(item)
        return results

    def load(self, connection, qid):
        source = f"wikidata:{qid}"
        if connection.execute("SELECT 1 FROM events WHERE source_key = ?", (source,)).fetchone():
            with connection:
                connection.execute("UPDATE live_cache SET last_used = ? WHERE table_name = 'sources' AND record_key = ?",
                                   (time.time(), source))
            return
        raw = self.fetch(wikimedia.fetch_full_entities, self.client, [qid]).get(qid)
        if not raw or "missing" in raw or raw.get("id") != qid:
            return
        entity = wikidata_events.trim_entity(raw)
        metadata = wikidata_events.entity_metadata(entity)
        labels = database.load_class_labels(connection)
        needed = set(metadata["classes"])
        for prop, qualifier, *_ in wikidata_events.QUALIFIER_RULES:
            for statement in wikidata_events.usable_statements(entity, prop):
                value = statement["mainsnak"].get("datavalue")
                if value and value["type"] == "wikibase-entityid" and wikidata_events.qualifier_time(statement, qualifier):
                    needed.add(value["value"]["id"])
        missing = sorted(needed - labels.keys())
        if missing:
            try:
                labels.update(self.fetch(wikimedia.fetch_labels, self.client, missing[:50]))
            except (wikimedia.TransientFetchError, wikimedia.PermanentFetchError):
                pass
        events = wikidata_events.extract_events(entity, labels.get)
        if not events:
            return
        with connection:
            database.upsert_entity(connection, metadata)
            database.store_class_labels(connection, {key: labels[key] for key in metadata["classes"] if key in labels})
            database.replace_source_events(connection, source, "wikidata", qid, entity.get("lastrevid"), events,
                                           document=json.dumps(entity, separators=(",", ":")))
        derive.rebuild_derived(connection, lambda _: None)
