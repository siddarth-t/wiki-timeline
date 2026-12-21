import math
import re

from . import chronologies, milestones

DAYS_PER_YEAR = 365.2425
RECENT_YEAR = -100000
CLUSTER_YEARS = 1_000_000
DETAIL_FACTORS = (0.125, 0.35, 1, 3, 8)
GLOBAL_CHANGE = re.compile(r"\b(world war [i12]+|global (?:conflict|pandemic)|industrial revolution|black death)\b", re.I)
TURNING_POINT = re.compile(r"\b(independence|revolution|unification|abolition|peace treaty|first (?:human|crewed)|moon landing)\b", re.I)
MAJOR_ACTION = re.compile(
    r"\b(?:declares? (?:war|independence)|gains? independence|is (?:founded|abolished|assassinated)|"
    r"unconditional surrender|instrument of surrender|surrender of|ceasefire (?:begins|takes effect)|"
    r"signs? (?:the |a )?(?:declaration of independence|peace treaty)|declaration of independence [–—]|atomic bombings?|"
    r"first (?:human|crewed|successful|powered|artificial)|is eradicated)\b|^(?:the )?assassination of\b", re.I
)
COMPETITION = re.compile(r"\b(?:world cup|olympics|grand prix|championships?|tournament)\b", re.I)
BREAKTHROUGH = re.compile(r"\b(?:first (?:human|crewed|successful|powered|artificial)|moon landing|eradication|vaccine|pandemic)\b", re.I)
LOCAL_ACTION = re.compile(r"\b(battle|siege|skirmish|military operation|raid)\b", re.I)
CALENDAR_TITLE = re.compile(r"(?:\d+(?: BCE?| CE| AD)?|\d+(?:st|nd|rd|th) (?:century|millennium)(?: BCE?| CE)?)", re.I)
KIND_SCOPES = {"birth": 30, "death": 30, "marriage": 5, "award": 1, "took_office": 5, "left_office": 5,
               "publication": 20, "first_performance": 20, "significant_event": 25}
PLANETARY_TERMS = ("mass extinction", "oxygenation", "cambrian explosion", "big bang", "reionization", "recombination", "heavy bombardment", "origin of life")

TAXON_SCOPES = {"species": 2e6, "genus": 10e6, "family": 40e6, "order": 200e6,
                "class": 1e9, "phylum": 4e9, "kingdom": 8e9, "domain": 16e9}
TAXON_RANK = re.compile(r"\b(species|genus|family|order|class|phylum|kingdom|domain) of\b", re.I)
TAXON_KINDS = {"point", "span", "beginning", "ending", "formation", "dissolution"}


def taxon_scope(kind, description, year, source):
    if kind not in TAXON_KINDS or year >= RECENT_YEAR or not source.startswith("wikidata:"):
        return None
    rank = TAXON_RANK.search(description or "")
    return TAXON_SCOPES[rank[1].lower()] if rank else None


def display_range(kind, title, description, year, source, base, duration, depth):
    if kind == "milestone":
        return milestones.catalog().get(source, {}).get("scope_years", 2e9) * 8
    if kind == "timeline_entry":
        if source == "enwiki:" + chronologies.COSMOS:
            return 16e9
        if source == "enwiki:" + chronologies.CLUSTERS:
            return 9e9
        if year < -4_600_000_000:
            return 1e9
        if year < -400_000:
            return min(5e9, max(2e6, abs(year) * 2))
        if year >= -800 and LOCAL_ACTION.search(title):
            return 500
        return max(30000, abs(year) * 3) if year < -800 else 6000
    if kind in KIND_SCOPES:
        return KIND_SCOPES[kind] * (1 if kind in ("award", "marriage") else 4)
    if year < RECENT_YEAR:
        taxon = taxon_scope(kind, description, year, source)
        if taxon:
            return taxon * 8
        if planetary(kind, title, description):
            return 128e9
        return max(1e6, abs(year) * 4) if kind != "discovery" else 1e9
    if source.startswith("enwiki:"):
        return 400 if base >= 50 else 100
    if COMPETITION.search(title):
        return 80
    if BREAKTHROUGH.search(title) or BREAKTHROUGH.search(description or ""):
        return 8000
    if kind in ("beginning", "ending") and not GLOBAL_CHANGE.search(title):
        return 500
    if LOCAL_ACTION.search(title) or LOCAL_ACTION.search(description or ""):
        return 500 / (4 ** max(0, depth - 2))
    if GLOBAL_CHANGE.search(title) or GLOBAL_CHANGE.search(description or ""):
        return 20000
    if TURNING_POINT.search(title):
        return 5000
    reach = 10000 if base >= 65 else 3000 if base >= 40 else 1200
    return max(reach, min(100000, duration * 100)) / (4 ** min(depth, 4))


def planetary(kind, title, description):
    text = (description or "").lower()
    return any(term in title.lower() for term in PLANETARY_TERMS) or (
        kind == "formation" and ("planet" in text or "natural satellite" in text)
    )


def visible_at_scale(kind, description, year, source, view_years, explicit_subject=False,
                     title="", base=0, duration=0, depth=0, detail=2):
    if explicit_subject:
        return True
    limit = display_range(kind, title, description, year, source, base, duration, depth)
    return view_years <= limit * DETAIL_FACTORS[detail]


def calendar_container(title, kind):
    return kind in {"span", "point", "beginning", "ending"} and bool(CALENDAR_TITLE.fullmatch(title))


def score(base, kind, title, description, year, source, view_years, focused=False, duration_years=0, depth=0):
    # Scope is a display heuristic, not a claim about historical importance.
    if kind == "timeline_entry":
        scope = display_range(kind, title, description, year, source, base, duration_years, depth) / 4
    elif source.startswith("enwiki:"):
        base = 0.55 * base + 12
        scope = 100
    elif kind in KIND_SCOPES:
        scope = KIND_SCOPES[kind]
    elif year < RECENT_YEAR:
        scope = max(100000, abs(year) * 4)
        if planetary(kind, title, description):
            scope = 16e9
            base += 18
        else:
            scope = min(scope, taxon_scope(kind, description, year, source) or scope)
    else:
        scope = 10000
    scope = milestones.catalog().get(source, {}).get("scope_years") or scope
    if focused:
        return base
    if kind in ("award", "marriage", "took_office", "left_office", "significant_event"):
        base -= 18
    elif kind in ("birth", "death"):
        base -= min(22, 9 * math.log10(1 + view_years * 30))
    elif kind == "point" and title.casefold().startswith(("fall of ", "collapse of ", "abolition of ")):
        base += 16
    elif kind in ("point", "year_entry", "timeline_entry") and MAJOR_ACTION.search(title):
        base += 12
    elif kind == "milestone" and year >= RECENT_YEAR:
        base += min(10, 3 * math.log10(max(1, view_years)))
    elif kind != "year_entry" and year >= RECENT_YEAR and COMPETITION.search(title):
        base -= min(24, 12 * math.log10(max(1, view_years / 4)))
    elif GLOBAL_CHANGE.fullmatch(title) or TURNING_POINT.search(title):
        base += 10
    elif kind in ("launch", "discovery", "beginning", "point") and year >= RECENT_YEAR and (
        BREAKTHROUGH.search(title) or BREAKTHROUGH.search(description or "")
    ):
        base += 14
    elif kind in ("beginning", "ending") and year >= RECENT_YEAR:
        base -= min(22, 8 * math.log10(1 + view_years * 8))
    elif kind == "span":
        base += min(8, 2 * math.log10(1 + duration_years))
    base -= 5 * depth
    base -= 16 * max(0, math.log10(max(1, duration_years) / (max(1, view_years) * 4)))
    return base - 22 * max(0, math.log10(max(1, view_years) / scope))
