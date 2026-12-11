import math
import re

from . import milestones

DAYS_PER_YEAR = 365.2425
RECENT_YEAR = -100000
CLUSTER_YEARS = 5_000_000
CALENDAR_TITLE = re.compile(r"(?:\d+(?: BCE?| CE| AD)?|\d+(?:st|nd|rd|th) (?:century|millennium)(?: BCE?| CE)?)", re.I)
KIND_SCOPES = {"birth": 30, "death": 30, "marriage": 5, "award": 1, "took_office": 5, "left_office": 5, "publication": 20, "first_performance": 20}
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


def visible_at_scale(kind, description, year, source, view_years, explicit_subject=False):
    scope = milestones.catalog().get(source, {}).get("scope_years") or taxon_scope(kind, description, year, source)
    return explicit_subject or scope is None or view_years <= scope * 8


def calendar_container(title, kind):
    return kind in {"span", "point", "beginning", "ending"} and bool(CALENDAR_TITLE.fullmatch(title))


def score(base, kind, title, description, year, source, view_years, focused=False, duration_years=0):
    # Scope is a display heuristic, not a claim about historical importance.
    text = f"{title} {description or ''}".lower()
    if source.startswith("enwiki:"):
        base *= 0.65
        scope = 100
    elif kind in KIND_SCOPES:
        scope = KIND_SCOPES[kind]
    elif year < RECENT_YEAR:
        scope = max(100000, abs(year) * 4)
        if any(term in title.lower() for term in PLANETARY_TERMS) or (
            kind == "formation" and ("planet" in text or "natural satellite" in text)
        ):
            scope = 16e9
            base += 18
        else:
            scope = min(scope, taxon_scope(kind, description, year, source) or scope)
    else:
        scope = 10000
    scope = milestones.catalog().get(source, {}).get("scope_years") or scope
    if focused:
        return base
    base -= 16 * max(0, math.log10(max(1, duration_years) / (max(1, view_years) * 4)))
    return base - 22 * max(0, math.log10(max(1, view_years) / scope))
