import re

TOPIC_RULES = [
    ("War & conflict", [
        "war", "battle", "siege", "invasion", "military operation", "military campaign", "offensive", "campaign",
        "armed conflict", "massacre", "genocide", "bombing", "uprising", "rebellion", "revolt", "insurgency",
        "raid", "naval", "military", "conflict", "occupation", "evacuation", "landing operation", "airstrike",
        "air raid", "surrender", "ceasefire", "armistice", "holocaust", "hijacking", "terrorist attack", "suicide attack",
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
        "first flight", "prototype", "spacecraft", "spaceflight", "space probe", "space mission", "moon landing",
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

HISTORIES = {
    "American history": ("United States", "American", "Americans", "US", "USA", "U.S.", "Thirteen Colonies",
                         "Confederate States", "Continental Congress", "Abraham Lincoln", "George Washington",
                         "Washington, D.C.", "New York City", "Pearl Harbor", "Gettysburg"),
    "Argentine history": ("Argentina", "Argentine", "Argentinian"),
    "Australian history": ("Australia", "Australian", "Australians"),
    "Brazilian history": ("Brazil", "Brazilian", "Brazilians"),
    "British history": ("United Kingdom", "Britain", "British", "UK", "England", "English", "Scotland", "Wales", "London"),
    "Canadian history": ("Canada", "Canadian", "Canadians"),
    "Chinese history": ("China", "Chinese", "Beijing", "Qing dynasty", "Ming dynasty"),
    "Dutch history": ("Netherlands", "Dutch", "Holland"),
    "Egyptian history": ("Egypt", "Egyptian", "Egyptians"),
    "French history": ("France", "French", "Paris"),
    "German history": ("Germany", "German", "Germans", "Prussia", "Prussian", "Berlin"),
    "Greek history": ("Greece", "Greek", "Greeks", "Athens"),
    "Indian history": ("India", "Indian", "Indians", "Delhi", "Mughal Empire"),
    "Indonesian history": ("Indonesia", "Indonesian"),
    "Iranian history": ("Iran", "Iranian", "Persia", "Persian"),
    "Irish history": ("Ireland", "Irish"),
    "Italian history": ("Italy", "Italian", "Italians"),
    "Japanese history": ("Japan", "Japanese", "Tokyo"),
    "Korean history": ("Korea", "Korean", "Koreans", "Joseon"),
    "Mexican history": ("Mexico", "Mexican", "Mexicans"),
    "Nigerian history": ("Nigeria", "Nigerian"),
    "Polish history": ("Poland", "Polish"),
    "Portuguese history": ("Portugal", "Portuguese"),
    "Russian history": ("Russia", "Russian", "Russians", "Moscow"),
    "South African history": ("South Africa", "South African", "South Africans"),
    "Spanish history": ("Spain", "Spanish", "Spaniards"),
    "Turkish history": ("Turkey", "Turkish", "Türkiye", "Ottoman Empire"),
    "Ukrainian history": ("Ukraine", "Ukrainian", "Ukrainians"),
    "Vietnamese history": ("Vietnam", "Vietnamese"),
}

HISTORY_TERMS = {term: name for name, terms in HISTORIES.items() for term in terms}


def country_histories(entities):
    return {
        qid: HISTORY_TERMS.get(item["enwiki_title"]) or HISTORY_TERMS.get(item["label"], "History of " + item["label"])
        for qid, item in entities.items()
        if item["label"] and ("Q6256" in item["classes"] or "Q3624078" in item["classes"])
    }


def is_history(name):
    return name in HISTORIES or name.startswith("History of ")


HISTORY_PATTERN = re.compile(r"(?<!\w)(?:" + "|".join(map(re.escape, HISTORY_TERMS)) + r")(?!\w)")
AMBIGUOUS_TERMS = re.compile(
    r"\b(?:(?:North|South|Central|Latin|Native|Pan)[ -]Americans?|(?:West|East) Indians?"
    r"|Indian (?:Ocean|Wars|Territory)|English (?:language|Channel)|French language|New England|New Mexico)\b"
)


def histories_for_text(text):
    text = AMBIGUOUS_TERMS.sub("", text.replace("American Indian", "American Indigenous"))
    return {HISTORY_TERMS[match[0]] for match in HISTORY_PATTERN.finditer(text)}


def keyword_pattern(keywords):
    terms = [re.escape(word) + (r"\b" if len(word) <= 4 else "") for word in keywords]
    return re.compile(r"\b(?:" + "|".join(terms) + ")")


TOPIC_PATTERNS = [(topic, keyword_pattern(words)) for topic, words in TOPIC_RULES]
PLACE_PATTERN = keyword_pattern(PLACE_KEYWORDS)
INCIDENT = re.compile(r"\b(?:aircraft|helicopter) (?=hijacking|accident|crash|disaster)")


def topics_for_texts(texts):
    labels = [text.lower() for text in texts if text]
    if any("newspaper" in label for label in labels):
        labels = [label for label in labels if label != "scientific journal"]
    text = INCIDENT.sub("", "\n".join(labels))
    return [topic for topic, pattern in TOPIC_PATTERNS if pattern.search(text)]


def is_place(class_labels):
    lowered = [label.lower() for label in class_labels if label]
    if not lowered:
        return False
    for label in lowered:
        if any(exception in label for exception in PLACE_EXCEPTIONS):
            return False
    return any(PLACE_PATTERN.search(label) for label in lowered)
