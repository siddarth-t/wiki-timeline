import difflib
import json
import unicodedata
import re
import threading
import time

from . import database, derive, importer, wikidata_events, wikimedia


def normalize(text):
    plain = unicodedata.normalize("NFKD", text.casefold())
    return " ".join(re.findall(r"[^\W_]+", "".join(c for c in plain if not unicodedata.combining(c))))


def vocabulary(connection, topics):
    names = list(topics)
    names.extend(row[0] for row in connection.execute("""
        SELECT title FROM timeline_events WHERE kind IN ('span','point','milestone')
        AND duplicate_of IS NULL AND length(title) <= 80 ORDER BY base_score DESC LIMIT 1600
    """))
    names.extend(row[0] for row in connection.execute("""
        SELECT label FROM entities WHERE label IS NOT NULL AND length(label) <= 80
        AND (qid IN (SELECT person_qid FROM event_people UNION SELECT parent_qid FROM event_parents)
             OR qid IN (SELECT qid FROM event_links GROUP BY qid HAVING COUNT(DISTINCT event_id) > 1))
        ORDER BY sitelinks DESC LIMIT 2500
    """))

    return [(name, normalize(name)) for name in dict.fromkeys(names)]


def alternatives(query, names):
    key = normalize(query)
    words = key.split()
    if "war" in words:
        words = [{"1": "i", "2": "ii"}.get(w, w) for w in words]
    if not 4 <= len(key) <= 64 or not any(c.isalpha() for c in key):
        return []
    matches = {}
    matcher = difflib.SequenceMatcher(b=key, autojunk=False)
    for name, candidate in names:
        tokens = candidate.split()
        if not tokens or candidate in matches:
            continue
        if len(words) == len(tokens) and sorted(tokens) == sorted(words):
            score = 1
        elif len(words) > 1 and all(any(t.startswith(w) for t in tokens) for w in words):
            score = 0.95 - 0.01 * len(tokens)
        else:
            score = 0
            for term in ([candidate, *tokens] if len(words) == 1 else [candidate]):
                if abs(len(term) - len(key)) > 2 or term.isdigit():
                    continue
                matcher.set_seq1(term)
                if matcher.quick_ratio() >= 0.8:
                    score = max(score, matcher.ratio())
        if score >= (0.8 if len(words) == 1 else 0.87) and name.casefold() != query.casefold():
            matches[candidate] = (score, name)
    return [name for score, name in sorted(matches.values(), key=lambda item: -item[0])[:3]]


class Discovery:
    def __init__(self):
        self.client = wikimedia.WikimediaClient(pause_seconds=0.5, max_attempts=1, timeout=12)
        self.lock = threading.Lock()
        self.resume = 0
        self.suggestions = {}

    def fetch(self, function, *args, suggestion=None):
        if not self.lock.acquire(timeout=2):
            raise wikimedia.TransientFetchError("Wikidata is busy")
        try:
            if time.monotonic() < self.resume:
                raise wikimedia.TransientFetchError("Wikidata is busy")
            try:
                if suggestion is None:
                    return function(*args)
                key = suggestion.casefold()
                now = time.monotonic()
                self.suggestions = {k: v for k, v in self.suggestions.items() if v[0] > now}
                if key in self.suggestions:
                    return self.suggestions[key][1]
                result = function(*args)
                if len(self.suggestions) >= 64:
                    del self.suggestions[next(iter(self.suggestions))]
                self.suggestions[key] = (now + 60, result)
                return result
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
        }, suggestion=query)
        candidates = []
        words = normalize(query).split()
        for item in data.get("search", []):
            label = item.get("label")
            description = item.get("description") or ""
            if not label or not importer.QID_PATTERN.fullmatch(item.get("id", "")):
                continue
            if description.casefold().startswith(("wikimedia disambiguation", "wikimedia category", "wikimedia permanent duplicate",
                                                   "wikimedia list article", "wikimedia template", "wikimedia redirect")):
                continue
            title = label.casefold()
            tokens = normalize(title).split()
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
