import math
from collections import defaultdict

from . import classify, database, timescale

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
    frontier = [(qid, first_depth) for qid in start_qids]
    while frontier:
        qid, depth = frontier.pop(0)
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


def rebuild_derived(connection, log=print):
    entities = database.load_entities(connection)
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
        "SELECT id, source_key, kind, title, description, subject_qid, is_span, start_day, end_day, start_precision, score_adjustment FROM events"
    )]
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
        primary_qid = None
        if is_year_entry:
            for qid, role in links:
                entity = entities.get(qid)
                if role != "mentioned" or not entity:
                    continue
                if classify.is_place(class_labels_for(entity, class_labels)):
                    continue
                primary_qid = qid
                break
        else:
            primary_qid = event["subject_qid"]
        primary_entity = entities.get(primary_qid) if primary_qid else None
        topic_texts = []
        if is_year_entry:
            for qid, role in links:
                entity = entities.get(qid)
                if role == "mentioned" and entity and not entity["is_human"]:
                    labels = class_labels_for(entity, class_labels)
                    if not classify.is_place(labels):
                        topic_texts.extend(labels)
        elif primary_entity:
            topic_texts.extend(class_labels_for(primary_entity, class_labels))
        topics = []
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
    with connection:
        connection.execute("DELETE FROM event_people")
        connection.execute("DELETE FROM event_topics")
        connection.execute("DELETE FROM event_parents")
        connection.executemany("INSERT OR REPLACE INTO event_people(event_id, person_qid, role) VALUES (?, ?, ?)", people_rows)
        connection.executemany("INSERT OR REPLACE INTO event_topics(event_id, topic, is_primary) VALUES (?, ?, ?)", topic_rows)
        connection.executemany("INSERT OR REPLACE INTO event_parents(event_id, parent_qid, depth, via) VALUES (?, ?, ?, ?)", parent_rows)
        connection.executemany("UPDATE events SET base_score = ?, primary_qid = ?, primary_topic = ? WHERE id = ?", score_rows)
        connection.execute("UPDATE events SET duplicate_of = NULL")
        connection.executemany("UPDATE events SET duplicate_of = ? WHERE id = ?", [(canonical, duplicate) for duplicate, canonical in duplicates.items()])
    log(f"Derived data rebuilt: {len(events)} events, {len(people_rows)} person links, {len(parent_rows)} parent links, {len(duplicates)} duplicates merged")


def find_duplicates(connection, links_by_event):
    wikidata_by_subject = defaultdict(list)
    for row in connection.execute(
        "SELECT id, subject_qid, start_day, end_day, start_precision, end_precision, is_span FROM events "
        "WHERE source_key LIKE 'wikidata:%' AND kind IN ('span', 'point', 'beginning', 'ending', 'formation', 'dissolution')"
    ):
        wikidata_by_subject[row["subject_qid"]].append(dict(row))
    duplicates = {}
    for row in connection.execute(
        "SELECT id, start_day, end_day, start_precision, end_precision, is_span FROM events WHERE source_key LIKE 'enwiki:%' AND start_precision = ?",
        (timescale.PRECISION_DAY,),
    ):
        for qid, role in links_by_event.get(row["id"], []):
            if role != "mentioned":
                continue
            for candidate in wikidata_by_subject.get(qid, []):
                if candidate["start_precision"] != timescale.PRECISION_DAY or candidate["start_day"] != row["start_day"]:
                    continue
                if row["is_span"]:
                    if not candidate["is_span"] or candidate["end_precision"] != timescale.PRECISION_DAY or candidate["end_day"] != row["end_day"]:
                        continue
                duplicates[row["id"]] = candidate["id"]
                break
            if row["id"] in duplicates:
                break
    return duplicates
