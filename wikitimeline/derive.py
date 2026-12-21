import math
import re
from collections import defaultdict, deque

from . import chronologies, classify, database, milestones, timescale, yearpages

DERIVED_VERSION = 10
YEAR_ENTRY_PENALTY = 8.0
UNLINKED_ENTRY_SCORE = 12.0
MAX_PARENT_DEPTH = 5
WORLD_WAR_TWO_QID = "Q362"


def popularity(sitelinks):
    return 10.0 * math.log2(1 + max(0, sitelinks or 0))


PAGE_PREFIX = "page prefix"


def parent_strength(depth, via):
    return (via == PAGE_PREFIX, depth)


def ancestor_chain(entities, start_qids, first_depth):
    found = {}
    frontier = deque((qid, first_depth) for qid in start_qids)
    while frontier:
        qid, depth = frontier.popleft()
        if depth > MAX_PARENT_DEPTH or (qid in found and found[qid] <= depth):
            continue
        found[qid] = depth
        for parent in entities.get(qid, {}).get("parents", []):
            frontier.append((parent, depth + 1))
    return found


def class_labels_for(entity, class_labels):
    if not entity:
        return []
    return [class_labels.get(qid, "") for qid in entity.get("classes", [])]


def falls_within(entity, start_day):
    span_start = entity.get("span_start_day")
    span_end = entity.get("span_end_day")
    if span_start is None and span_end is None:
        return False
    slack = 366
    if span_start is not None and start_day < span_start - slack:
        return False
    if span_end is not None and start_day > span_end + slack:
        return False
    return True


def is_dated_container(entity, day):
    return bool(entity) and bool(entity.get("has_span")) and falls_within(entity, day)


def ensure_derived(connection, log=print):
    if database.get_setting(connection, "derived_version", 0) < DERIVED_VERSION:
        rebuild_derived(connection, log)


def rebuild_derived(connection, log=print):
    entities = database.load_entities(connection)
    countries = classify.country_histories(entities)
    class_labels = database.load_class_labels(connection)
    links_by_event = defaultdict(list)
    for row in connection.execute("SELECT event_id, qid, role, position FROM event_links ORDER BY event_id, position"):
        links_by_event[row["event_id"]].append((row["qid"], row["role"]))
    participants_by_event_subject = defaultdict(set)
    for qid, entity in entities.items():
        if entity["is_human"]:
            for event_qid in entity["participates_in"]:
                participants_by_event_subject[event_qid].add(qid)
    events = [dict(row) for row in connection.execute(
        "SELECT id, source_key, kind, title, description, subject_qid, is_span, start_day, end_day, start_year, start_precision, score_adjustment FROM events"
    )]
    omitted = [(e["id"],) for e in events if e["kind"] == "year_entry"
               and yearpages.incomplete(e["description"] or e["title"])]
    people_rows = []
    topic_rows = []
    parent_rows = []
    score_rows = []
    for event in events:
        links = links_by_event.get(event["id"], [])
        is_year_entry = event["source_key"].startswith("enwiki:")
        people = {}
        for qid, role in links:
            entity = entities.get(qid)
            if not entity or not entity["is_human"]:
                continue
            person_role = {"subject": "subject", "participant": "participant"}.get(role, "mentioned")
            if qid not in people or person_role == "subject":
                people[qid] = person_role
        if event["subject_qid"] and event["kind"] in ("span", "point", "beginning", "ending"):
            for person in participants_by_event_subject.get(event["subject_qid"], ()):
                people.setdefault(person, "participant")
        for person, role in people.items():
            people_rows.append((event["id"], person, role))
        parents = {}
        event_day = event["start_day"]

        def add_parent(qid, depth, via):
            if qid not in parents or parent_strength(depth, via) < parent_strength(*parents[qid]):
                parents[qid] = (depth, via)

        def add_dated_ancestors(start_qids, first_depth, via):
            for ancestor, depth in ancestor_chain(entities, start_qids, first_depth).items():
                if is_dated_container(entities.get(ancestor), event_day):
                    add_parent(ancestor, depth, via)

        if is_year_entry:
            for qid, role in links:
                if role == "parent_hint":
                    add_parent(qid, 1, PAGE_PREFIX)
                    add_dated_ancestors(entities.get(qid, {}).get("parents", []), 2, PAGE_PREFIX)
                    continue
                entity = entities.get(qid)
                if not entity or entity["is_human"]:
                    continue
                if is_dated_container(entity, event_day):
                    add_parent(qid, 1, "linked article")
                add_dated_ancestors(entity.get("parents", []), 2, "part of linked article")
        elif event["subject_qid"] and event["kind"] in ("span", "point", "beginning", "ending", "formation", "dissolution"):
            subject = entities.get(event["subject_qid"], {})
            add_dated_ancestors(subject.get("parents", []), 1, "part of")
        parents.pop(event["subject_qid"], None)
        for parent, (depth, via) in parents.items():
            parent_rows.append((event["id"], parent, depth, via))
        primary_qid = None if is_year_entry else event["subject_qid"]
        topic_texts = []
        if is_year_entry:
            for qid, role in links:
                entity = entities.get(qid)
                if role != "mentioned" or not entity:
                    continue
                labels = class_labels_for(entity, class_labels)
                if classify.is_place(labels):
                    continue
                if not primary_qid:
                    primary_qid = qid
                if not entity["is_human"]:
                    topic_texts.extend(labels)
        primary_entity = entities.get(primary_qid)
        if not is_year_entry and primary_entity:
            topic_texts.extend(class_labels_for(primary_entity, class_labels))
        milestone = milestones.catalog().get(event["id"])
        topics = [milestone["topic"]] if milestone else []
        if event["kind"] == "timeline_entry":
            page = event["source_key"].split(":", 1)[1]
            if page in (chronologies.COSMOS, chronologies.GALAXIES, chronologies.CLUSTERS):
                topics.append("Space & astronomy")
            elif page in (chronologies.EARTH, chronologies.LIFE):
                topics.append("Earth & life")
        kind_topic = classify.KIND_TOPICS.get(event["kind"])
        if kind_topic:
            topics.append(kind_topic)
        topics.extend(topic for topic in classify.topics_for_texts(topic_texts) if topic not in topics)
        if is_year_entry and WORLD_WAR_TWO_QID in parents and "War & conflict" not in topics:
            topics.insert(0, "War & conflict")
        if not topics and is_year_entry:
            topics.extend(classify.topics_for_texts([event["title"]])[:1])
        if event["kind"] in ("birth", "death", "marriage", "award", "took_office", "left_office"):
            topics = [topic for topic in topics if topic in ("Lives", "Politics & government")] or topics
        for position, topic in enumerate(topics):
            topic_rows.append((event["id"], topic, 1 if position == 0 else 0))
        if event["start_year"] >= -3500:
            context = [event["description"] or ""]
            if event["title"] not in context[0]:
                context.append(event["title"])
            context.extend(entities.get(qid, {}).get("label") or "" for qid in parents)
            histories = classify.histories_for_text("\n".join(context))
            for qid, _ in links:
                if qid in countries:
                    histories.add(countries[qid])
                    continue
                label = entities.get(qid, {}).get("label")
                if label in classify.HISTORY_TERMS:
                    histories.add(classify.HISTORY_TERMS[label])
            topic_rows.extend((event["id"], history, 0) for history in histories)
        if is_year_entry:
            if primary_entity:
                base = popularity(primary_entity["sitelinks"]) - YEAR_ENTRY_PENALTY
            else:
                base = UNLINKED_ENTRY_SCORE
        else:
            base = popularity(primary_entity["sitelinks"] if primary_entity else 0)
        base += event["score_adjustment"] or 0
        if event["is_span"]:
            base += 2
        score_rows.append((round(max(base, 0.0), 3), primary_qid, topics[0] if topics else None, event["id"]))
    duplicates = find_duplicates(connection, links_by_event)
    people = {(event, person): role for event, person, role in people_rows}
    topics = {(event, topic): primary for event, topic, primary in topic_rows}
    parents = {(event, parent): (depth, via) for event, parent, depth, via in parent_rows}
    subjects = {event["id"]: event["subject_qid"] for event in events}
    roles = {"subject": 0, "participant": 1, "mentioned": 2}
    for event, person, role in people_rows:
        if event in duplicates:
            key = (duplicates[event], person)
            if role == "subject" and subjects[duplicates[event]] != person:
                role = "mentioned"
            if key not in people or roles[role] < roles[people[key]]:
                people[key] = role
    for event, topic, _ in topic_rows:
        if event in duplicates:
            topics.setdefault((duplicates[event], topic), 0)
    for event, parent, depth, via in parent_rows:
        if event in duplicates and parent != subjects[duplicates[event]]:
            key = (duplicates[event], parent)
            if key not in parents or parent_strength(depth, via) < parent_strength(*parents[key]):
                parents[key] = (depth, via)
    people_rows = [(event, person, role) for (event, person), role in people.items()]
    topic_rows = [(event, topic, primary) for (event, topic), primary in topics.items()]
    parent_rows = [(event, parent, depth, via) for (event, parent), (depth, via) in parents.items()]
    with connection:
        connection.execute("DELETE FROM omitted_events")
        connection.executemany("INSERT INTO omitted_events VALUES (?)", omitted)
        connection.execute("DELETE FROM event_people")
        connection.execute("DELETE FROM event_topics")
        connection.execute("DELETE FROM event_parents")
        connection.executemany("INSERT OR REPLACE INTO event_people(event_id, person_qid, role) VALUES (?, ?, ?)", people_rows)
        connection.executemany("INSERT OR REPLACE INTO event_topics(event_id, topic, is_primary) VALUES (?, ?, ?)", topic_rows)
        connection.executemany("INSERT OR REPLACE INTO event_parents(event_id, parent_qid, depth, via) VALUES (?, ?, ?, ?)", parent_rows)
        connection.executemany("UPDATE events SET base_score = ?, primary_qid = ?, primary_topic = ? WHERE id = ?", score_rows)
        connection.execute("UPDATE events SET duplicate_of = NULL")
        connection.executemany("UPDATE events SET duplicate_of = ? WHERE id = ?", [(canonical, duplicate) for duplicate, canonical in duplicates.items()])
        database.set_setting(connection, "derived_version", DERIVED_VERSION)
    log(f"Derived data rebuilt: {len(events)} events, {len(people_rows)} person links, {len(parent_rows)} parent links, {len(duplicates)} duplicates merged")


def find_duplicates(connection, links_by_event):
    wikidata_by_subject = defaultdict(list)
    for row in connection.execute(
        "SELECT id, subject_qid, kind, start_day, end_day, start_precision, end_precision, is_span FROM events "
        "WHERE source_key LIKE 'wikidata:%' AND kind IN ('span', 'point', 'beginning', 'ending', 'formation', 'dissolution', 'launch')"
    ):
        wikidata_by_subject[row["subject_qid"]].append(dict(row))
    duplicates = wikidata_duplicates(connection, links_by_event)
    duplicates.update(milestones.duplicates(connection))
    for row in connection.execute(
        "SELECT id, title, start_day, end_day, start_precision, end_precision, is_span FROM events WHERE source_key LIKE 'enwiki:%' AND start_precision = ?",
        (timescale.PRECISION_DAY,),
    ):
        for qid, role in links_by_event.get(row["id"], []):
            if role != "mentioned":
                continue
            for candidate in wikidata_by_subject.get(qid, []):
                if candidate["start_precision"] != timescale.PRECISION_DAY or candidate["start_day"] != row["start_day"]:
                    continue
                if candidate["kind"] == "launch" and not re.search(r"\b(launch(?:es|ed)?|lifts? off|liftoff)\b", row["title"], re.I):
                    continue
                if row["is_span"]:
                    if not candidate["is_span"] or candidate["end_precision"] != timescale.PRECISION_DAY or candidate["end_day"] != row["end_day"]:
                        continue
                duplicates[row["id"]] = candidate["id"]
                break
            if row["id"] in duplicates:
                break
    # Compare complete text so two entries with the same shortened title stay distinct.
    seen = {}
    for row in connection.execute("""
        SELECT id, start_day, end_day, calendar, start_precision, end_precision, description
        FROM events WHERE kind='year_entry' AND description IS NOT NULL ORDER BY id
    """):
        text = " ".join(row["description"].casefold().split()).rstrip(".")
        if len(text) < 15 or row["id"] in duplicates:
            continue
        key = (*row[1:6], text)
        if key in seen:
            duplicates[row["id"]] = seen[key]
        else:
            seen[key] = row["id"]
    duplicates.update(chronologies.duplicates(connection))
    for duplicate, canonical in duplicates.items():
        while canonical in duplicates:
            canonical = duplicates[canonical]
        duplicates[duplicate] = canonical
    return duplicates


def wikidata_duplicates(connection, links_by_event):
    events = [dict(row) for row in connection.execute(
        "SELECT id, subject_qid, kind, start_day, end_day, start_precision, end_precision, is_span, calendar "
        "FROM events WHERE source_key LIKE 'wikidata:%' ORDER BY id"
    )]
    labels = {row["qid"]: (row["label"] or "").casefold().strip() for row in connection.execute("SELECT qid, label FROM entities")}
    duplicates, signatures = {}, {}
    by_subject = defaultdict(list)

    def dates(event):
        return tuple(event[key] for key in ("start_day", "end_day", "start_precision", "end_precision", "is_span", "calendar"))

    for event in events:
        if not event["subject_qid"] or event["start_precision"] != timescale.PRECISION_DAY:
            continue
        related = tuple(sorted((qid, role) for qid, role in links_by_event.get(event["id"], []) if role != "subject"))
        if event["kind"] in {"award", "marriage", "took_office", "left_office", "significant_event"} and not related:
            continue
        key = (event["subject_qid"], event["kind"], dates(event), related)
        if key in signatures:
            duplicates[event["id"]] = signatures[key]
        else:
            signatures[key] = event["id"]
            by_subject[event["subject_qid"]].append(event)

    for event in events:
        if event["kind"] != "significant_event" or event["id"] in duplicates or event["start_precision"] != timescale.PRECISION_DAY:
            continue
        objects = [qid for qid, role in links_by_event.get(event["id"], []) if role == "object"]
        if len(objects) != 1:
            continue
        target = objects[0]
        candidates = [other for other in by_subject[target] if other["kind"] in {"span", "point", "beginning", "formation"} and dates(other) == dates(event)]
        subject = labels.get(event["subject_qid"], "")
        if target == "Q797476":  # Rocket launch
            candidates.extend(other for other in by_subject[event["subject_qid"]] if other["kind"] == "launch" and dates(other) == dates(event))
        for kind in ("birth", "death"):
            if labels.get(target) in {kind, f"{kind} of {subject}"} and subject:
                candidates.extend(other for other in by_subject[event["subject_qid"]] if other["kind"] == kind and dates(other) == dates(event))
        if candidates:
            duplicates[event["id"]] = min(candidates, key=lambda other: (other["kind"] not in {"birth", "death"}, other["id"]))["id"]
    return duplicates
