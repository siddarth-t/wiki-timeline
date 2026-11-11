import urllib.parse

from . import timescale
from .wikimedia import wikipedia_sitelink_count

HUMAN_CLASS = "Q5"
EVENT_DATE_PROPERTIES = ["P580", "P582", "P585", "P571", "P576", "P569", "P570", "P577", "P619", "P1191", "P575", "P1619"]
RELATION_PROPERTIES = ["P31", "P361", "P607", "P710", "P1344"]
QUALIFIER_RULE_PROPERTIES = ["P39", "P26", "P166", "P793"]
KEPT_PROPERTIES = set(EVENT_DATE_PROPERTIES + RELATION_PROPERTIES + QUALIFIER_RULE_PROPERTIES)
KEPT_QUALIFIERS = {"P580", "P582", "P585"}

SINGLE_DATE_RULES = [
    ("P569", "birth", "{label} is born", -12),
    ("P570", "death", "{label} dies", -12),
    ("P577", "publication", "{label} is published", -4),
    ("P619", "launch", "{label} is launched", -2),
    ("P1191", "premiere", "{label} premieres", -4),
    ("P575", "discovery", "{label} is discovered", -10),
    ("P1619", "opening", "{label} opens", -4),
]

QUALIFIER_RULES = [
    ("P39", "P580", "took_office", "{label} takes office as {value}", -16),
    ("P39", "P582", "left_office", "{label} leaves office as {value}", -20),
    ("P26", "P580", "marriage", "{label} marries {value}", -22),
    ("P166", "P585", "award", "{label} receives the {value}", -20),
    ("P793", "P585", "significant_event", "{label}: {value}", -14),
]

ENTITY_KIND_ADJUSTMENTS = {"span": 0, "point": 0, "formation": -2, "dissolution": -4, "beginning": -3, "ending": -4}


def trim_entity(entity):
    claims = {}
    for property_id, statements in entity.get("claims", {}).items():
        if property_id not in KEPT_PROPERTIES:
            continue
        kept = []
        for statement in statements:
            qualifiers = {
                qualifier_id: [{"datavalue": snak.get("datavalue")} for snak in snaks if snak.get("datavalue")]
                for qualifier_id, snaks in statement.get("qualifiers", {}).items()
                if qualifier_id in KEPT_QUALIFIERS
            }
            kept.append({
                "id": statement.get("id"),
                "rank": statement.get("rank", "normal"),
                "mainsnak": {"datavalue": statement.get("mainsnak", {}).get("datavalue")},
                "qualifiers": qualifiers,
            })
        claims[property_id] = kept
    sitelinks = entity.get("sitelinks", {})
    return {
        "id": entity.get("id"),
        "lastrevid": entity.get("lastrevid"),
        "label": entity.get("labels", {}).get("en", {}).get("value"),
        "description": entity.get("descriptions", {}).get("en", {}).get("value"),
        "sitelink_count": wikipedia_sitelink_count(sitelinks),
        "enwiki_title": sitelinks.get("enwiki", {}).get("title"),
        "claims": claims,
    }


def usable_statements(entity, property_id):
    statements = [item for item in entity["claims"].get(property_id, []) if item["rank"] != "deprecated"]
    preferred = [item for item in statements if item["rank"] == "preferred"]
    return preferred or statements


def best_time(entity, property_id):
    for statement in usable_statements(entity, property_id):
        datavalue = statement["mainsnak"].get("datavalue")
        if datavalue and datavalue.get("type") == "time":
            parsed = timescale.parse_wikidata_time(datavalue["value"])
            if parsed:
                return parsed
    return None


def item_values(entity, property_id):
    values = []
    for statement in usable_statements(entity, property_id):
        datavalue = statement["mainsnak"].get("datavalue")
        if datavalue and datavalue.get("type") == "wikibase-entityid":
            values.append(datavalue["value"]["id"])
    return values


def qualifier_time(statement, qualifier_id):
    for snak in statement.get("qualifiers", {}).get(qualifier_id, []):
        datavalue = snak.get("datavalue")
        if datavalue and datavalue.get("type") == "time":
            parsed = timescale.parse_wikidata_time(datavalue["value"])
            if parsed:
                return parsed
    return None


def referenced_item_ids(entity):
    referenced = set()
    for property_id in QUALIFIER_RULE_PROPERTIES + ["P710", "P361", "P607", "P1344", "P31"]:
        referenced.update(item_values(entity, property_id))
    return referenced


def wikidata_url(qid):
    return f"https://www.wikidata.org/wiki/{qid}"


def wikipedia_url(title):
    if not title:
        return None
    return "https://en.wikipedia.org/wiki/" + urllib.parse.quote(title.replace(" ", "_"))


def is_human(entity):
    return HUMAN_CLASS in item_values(entity, "P31")


def make_event(entity, event_id, kind, title, start, end, is_span, description, score_adjustment, links):
    return {
        "id": event_id,
        "source_key": f"wikidata:{entity['id']}",
        "kind": kind,
        "title": title,
        "description": description,
        "description_license": "CC0-1.0",
        "subject_qid": entity["id"],
        "is_span": is_span,
        "start": start,
        "end": end,
        "source_url": wikidata_url(entity["id"]),
        "article_url": wikipedia_url(entity.get("enwiki_title")),
        "source_section": None,
        "source_revision": entity.get("lastrevid"),
        "score_adjustment": score_adjustment,
        "links": links,
    }


def entity_level_events(entity, label, links):
    events = []
    description = entity.get("description")
    start = best_time(entity, "P580")
    end = best_time(entity, "P582")
    inception = best_time(entity, "P571")
    dissolution = best_time(entity, "P576")
    point = best_time(entity, "P585")
    qid = entity["id"]
    if start and end and timescale.date_window(end)[1] >= timescale.date_window(start)[0]:
        events.append(make_event(entity, f"wikidata:{qid}:span", "span", label, start, end, True, description, 0, links))
    elif point:
        events.append(make_event(entity, f"wikidata:{qid}:point", "point", label, point, None, False, description, 0, links))
    elif inception and dissolution and timescale.date_window(dissolution)[1] >= timescale.date_window(inception)[0]:
        events.append(make_event(entity, f"wikidata:{qid}:span", "span", label, inception, dissolution, True, description, 0, links))
    else:
        if start:
            events.append(make_event(entity, f"wikidata:{qid}:beginning", "beginning", f"Beginning of {label}", start, None, False, description, ENTITY_KIND_ADJUSTMENTS["beginning"], links))
        if end:
            events.append(make_event(entity, f"wikidata:{qid}:ending", "ending", f"End of {label}", end, None, False, description, ENTITY_KIND_ADJUSTMENTS["ending"], links))
        if not start and not end:
            if inception:
                events.append(make_event(entity, f"wikidata:{qid}:formation", "formation", f"Formation of {label}", inception, None, False, description, ENTITY_KIND_ADJUSTMENTS["formation"], links))
            if dissolution:
                events.append(make_event(entity, f"wikidata:{qid}:dissolution", "dissolution", f"Dissolution of {label}", dissolution, None, False, description, ENTITY_KIND_ADJUSTMENTS["dissolution"], links))
    for property_id, kind, template, adjustment in SINGLE_DATE_RULES:
        date = best_time(entity, property_id)
        if date:
            events.append(make_event(entity, f"wikidata:{qid}:{kind}", kind, template.format(label=label), date, None, False, description, adjustment, links))
    return events


def qualifier_events(entity, label, label_for):
    events = []
    subject_description = entity.get("description")
    for property_id, qualifier_id, kind, template, adjustment in QUALIFIER_RULES:
        for statement in usable_statements(entity, property_id):
            datavalue = statement["mainsnak"].get("datavalue")
            if not datavalue or datavalue.get("type") != "wikibase-entityid":
                continue
            value_qid = datavalue["value"]["id"]
            value_label = label_for(value_qid)
            date = qualifier_time(statement, qualifier_id)
            if not date or not value_label or not statement.get("id"):
                continue
            title = template.format(label=label, value=value_label)
            description = f"Recorded on Wikidata as a {property_id} statement on {label}"
            if subject_description:
                description += f" ({subject_description})"
            description += f" with the {qualifier_id} qualifier."
            links = [(entity["id"], "subject"), (value_qid, "participant" if property_id == "P26" else "object")]
            events.append(make_event(
                entity,
                f"wikidata:{statement['id']}:{qualifier_id}",
                kind,
                title,
                date,
                None,
                False,
                description,
                adjustment,
                links,
            ))
    return events


def extract_events(entity, label_for):
    label = entity.get("label")
    if not label:
        return []
    links = [(entity["id"], "subject")]
    links.extend((qid, "participant") for qid in item_values(entity, "P710"))
    events = entity_level_events(entity, label, links)
    events.extend(qualifier_events(entity, label, label_for))
    return events


def entity_metadata(entity):
    span_start = best_time(entity, "P580") or best_time(entity, "P571")
    span_end = best_time(entity, "P582") or best_time(entity, "P576")
    return {
        "qid": entity["id"],
        "label": entity.get("label"),
        "description": entity.get("description"),
        "enwiki_title": entity.get("enwiki_title"),
        "sitelinks": entity.get("sitelink_count", 0),
        "classes": item_values(entity, "P31"),
        "parents": item_values(entity, "P361") + [qid for qid in item_values(entity, "P607") if qid not in item_values(entity, "P361")],
        "participates_in": item_values(entity, "P1344"),
        "is_human": is_human(entity),
        "span_start_day": timescale.date_window(span_start)[0] if span_start else None,
        "span_end_day": timescale.date_window(span_end)[1] if span_end else None,
        "has_span": bool(best_time(entity, "P580") or best_time(entity, "P582")),
        "revision": entity.get("lastrevid"),
    }
