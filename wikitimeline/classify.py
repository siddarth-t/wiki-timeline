import re

TOPIC_RULES = [
    ("War & conflict", [
        "war", "battle", "siege", "invasion", "military operation", "military campaign", "offensive", "campaign",
        "armed conflict", "massacre", "genocide", "bombing", "uprising", "rebellion", "revolt", "insurgency",
        "raid", "naval", "military", "conflict", "occupation", "evacuation", "landing operation", "airstrike",
        "air raid", "surrender", "ceasefire", "armistice", "holocaust",
    ]),
    ("Space & astronomy", [
        "spaceflight", "space mission", "space probe", "space station", "artificial satellite", "rocket",
        "moon landing", "crewed", "lunar", "astronomical", "galaxy", "star", "planet", "natural satellite",
        "cosmolog", "universe", "big bang",
    ]),
    ("Earth & life", [
        "geologic", "eon", "epoch", "extinction", "glacial", "ice age", "stage", "impact crater", "crater",
        "evolution", "species", "taxon", "fossil", "volcan", "climate", "chronostratigraphic", "geochronologic",
    ]),
    ("Disasters & disease", [
        "disaster", "earthquake", "pandemic", "epidemic", "famine", "flood", "hurricane", "cyclone", "typhoon",
        "eruption", "wildfire", "shipwreck", "accident", "aviation accident", "crash", "disease", "plague",
        "outbreak", "tsunami", "explosion", "fire",
    ]),
    ("Politics & government", [
        "election", "treaty", "revolution", "coup", "referendum", "government", "political", "declaration",
        "legislation", "constitution", "summit", "conference", "head of state", "head of government",
        "president", "prime minister", "monarch", "chancellor", "position", "office", "assassination",
        "independence", "agreement", "act of parliament", "law", "party", "diplomatic", "united nations",
    ]),
    ("Empires & eras", [
        "empire", "dynasty", "historical period", "era", "age", "kingdom", "historical country", "former country",
        "civilization", "archaeological culture", "historical state", "state", "caliphate", "polity",
    ]),
    ("Science & technology", [
        "scientific", "discovery", "invention", "technology", "theory", "experiment", "machine", "aircraft",
        "computer", "nuclear", "vaccine", "patent", "helicopter", "engine", "chemical", "physics", "medicine",
        "first flight", "prototype",
    ]),
    ("Religion", [
        "religio", "church", "schism", "ecumenical council", "crusade", "reformation", "pope", "papal",
        "christian", "islam", "buddhis", "hindu", "jewish", "judaism", "temple", "saint",
    ]),
    ("Economy", [
        "economic", "recession", "depression", "financial", "stock market", "trade", "company", "business",
        "bank", "currency", "strike", "industrial", "rationing",
    ]),
    ("Culture & arts", [
        "film", "album", "song", "novel", "book", "painting", "artwork", "literary work", "musical", "opera",
        "play", "festival", "monument", "architectur", "pyramid", "television", "radio", "magazine",
        "newspaper", "composition", "poem", "cartoon", "comic", "theatre", "theater", "award ceremony",
        "building", "structure", "bridge", "dam",
    ]),
    ("Sports", [
        "sport", "olympic", "championship", "tournament", "world cup", "football", "baseball", "cricket",
        "tennis", "boxing", "race", "grand prix", "league", "cup final",
    ]),
]

KIND_TOPICS = {
    "birth": "Lives",
    "death": "Lives",
    "marriage": "Lives",
    "award": "Lives",
    "took_office": "Politics & government",
    "left_office": "Politics & government",
}

PERIOD_TOPICS = {"Empires & eras", "Earth & life"}

PLACE_KEYWORDS = [
    "country", "sovereign state", "city", "town", "village", "capital", "island", "region", "province",
    "territory", "municipality", "continent", "ocean", "sea", "river", "mountain", "county", "district",
    "colony", "state of the united states", "federated state", "dependent territory", "archipelago",
    "peninsula", "strait", "bay", "metropolis", "human settlement", "port", "commune", "prefecture",
    "oblast", "governorate", "atoll", "desert", "lake", "geographic region", "historical region",
    "neighborhood", "borough",
]

PLACE_EXCEPTIONS = ["war", "battle", "empire", "revolution"]

TOPIC_ORDER = [name for name, _ in TOPIC_RULES] + ["Lives"]


def keyword_matches(text, keyword):
    if len(keyword) <= 4:
        return re.search(r"\b" + re.escape(keyword) + r"\b", text) is not None
    return keyword in text


def topics_for_texts(texts):
    found = []
    lowered = [text.lower() for text in texts if text]
    for topic, keywords in TOPIC_RULES:
        if any(keyword_matches(text, keyword) for text in lowered for keyword in keywords):
            found.append(topic)
    return found


def is_place(class_labels):
    lowered = [label.lower() for label in class_labels if label]
    if not lowered:
        return False
    for label in lowered:
        if any(exception in label for exception in PLACE_EXCEPTIONS):
            return False
    return any(keyword_matches(label, keyword) for label in lowered for keyword in PLACE_KEYWORDS)
