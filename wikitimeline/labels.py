import re
from functools import lru_cache


LIMIT = 48
STRUCTURED = {
    "birth": (" is born", "Birth"),
    "death": (" dies", "Death"),
    "launch": (" is launched", "Launch"),
    "publication": (" is published", "Publication"),
    "premiere": (" premieres", "Premiere"),
    "discovery": (" is discovered", "Discovery"),
    "opening": (" opens", "Opening"),
}
CONTEXT = re.compile(
    r"\b(?:wars?|WWI{1,2}|world war (?:I{1,2}|[12])|revolution|conflict|crisis|pandemic|"
    r"offensives|invasion|campaign|program|holocaust|rebellion|occupation|insurgency|protests)\b", re.I
)
NAMED_EVENT = re.compile(
    r"\b(?:battle|siege|treaty|assassination|bombings?|massacre|eruption|earthquake|hurricane|"
    r"operation|signing|revolt|cyclone|landing|explosion|election|referendum|summit|inauguration|"
    r"championships?|final|crash|attacks?|coup|floods?|collapse|grand prix|world cup|contest|games|"
    r"incursion|heist|shipwreck|disaster|drought|fire|exhibition|festival|eclipse|conference|"
    r"proclamation|declaration of independence|mutiny|protests?|uprising|expedition|coronation|trial)\b", re.I
)
PASSIVE = {
    "assassinated": "Assassination", "crowned": "Coronation", "inaugurated": "Inauguration",
    "founded": "Founding", "established": "Establishment", "launched": "Launch", "discovered": "Discovery",
    "published": "Publication", "signed": "Signing", "opened": "Opening", "released": "Release", "sworn in": "Swearing-in",
}
ACTION = re.compile(
    r"(.{2,90}?) ((?:is|was) (?:" + "|".join(PASSIVE) + r"|born)|dies)(?=[., ]|$)"
)
ASIDE = re.compile(
    r"^([^,]{2,44}), (?:while |who |led by |a |an |the )[^,]{3,100}, "
    r"(?=(?:is|was|are|were|has|becomes|wins|dies|made|makes|begins|defeats)\b)"
)


def excerpt(text, limit=LIMIT):
    if len(text) <= limit:
        return text
    words = text[:limit].rsplit(" ", 1)[0].rstrip(" ,;:–—")
    words = re.sub(r"(?: (?:a|an|the|on|in|to|at|of|by|with|and|from|for|as|is|are|was|were|that|which|against))+$", "", words)
    return (words or text[:limit - 1])[:limit - 1] + "…"


def linked_event(text, articles, year):
    for article in articles:
        if len(article) > LIMIT or not NAMED_EVENT.search(article):
            continue
        date = re.match(r"(\d{4}) ", article)
        if date and int(date[1]) != year:
            continue
        name = article[date.end():] if date else article
        if len(name.split()) < 2 or not text.casefold().startswith(name.casefold() + " "):
            continue
        if re.match(r"(?:begins|takes place|is held|are held|occurs|strikes|kills|starts)\b", text[len(name) + 1:]):
            return article


def action_label(text, articles):
    match = ACTION.match(text)
    if not match:
        return
    subject, action = match.groups()
    if not subject[0].isupper() or subject.startswith(("In ", "On ", "At ", "By ", "From ", "To ")) or re.search(
        r"[,;:]|\b(?:who|which|that|when|as|if|after|before|during|until|while|once|where|how|why)\b", subject, re.I
    ):
        return
    if action in ("dies", "is born", "was born", "is assassinated", "is crowned", "is inaugurated"):
        name = re.sub(r"^(?:King|Queen|President|Emperor|Pope) ", "", subject).split(" of ")[0]
        if " " in name and name in articles:
            subject = name
    if subject.startswith(("The ", "A ", "An ")):
        subject = subject[0].lower() + subject[1:]
    verb = action.partition(" ")[2] or action
    noun = {"born": "Birth", "dies": "Death"}.get(verb) or PASSIVE[verb]
    return f"{noun} of {subject}"


def event_phrase(text):
    match = re.match(
        r"[^.;:]{2,120}? (votes?|agrees?) to (.{4,40}?)(?= and (?:make|approve|adopt|release|create) | in response to | after |\. |$)",
        text
    )
    if (match and len(match[2].split()) > 2 and match[2].split()[0].islower()
            and not re.search(r"\b(?:to|will|cannot|must|should|can) (?:vote|agree)\b|\b(?:him|it|them|her|his|their)\b", match[0])):
        noun = "Vote" if match[1].startswith("vote") else "Agreement"
        return excerpt(f"{noun} to {match[2]}")
    main = re.split(r" after | against |, ", text, maxsplit=1)[0]
    if len(main) <= LIMIT and re.search(r" (?:is elected|becomes|wins|takes office as) .{3,}\D$", main):
        if not re.search(r"[:;]|\b\d+(?:st|nd|rd|th)$", main):
            return main

    # Extract a named incident from a casualty report or a descriptive lead.
    lead = re.sub(r"^[^.;:]{2,95}?\b(?:killed|injured|die|dead|missing) in (?:a series of )?", "", text)
    lead = re.sub(r"^An? ", "", lead)
    lead = lead.replace(" off the coast of ", " off ")
    phrase = re.split(
        r", | (?:which|that|perpetrated by|kills?|injures?|leaves?|causes?|destroys?|is|are|was|were|"
        r"takes place|strikes|occurs|claims|forces|sparks|hits|results in|begins|starts|erupts)\b", lead, maxsplit=1
    )[0]
    if not 8 <= len(phrase) <= LIMIT or not NAMED_EVENT.search(phrase):
        return
    if re.search(r"^(?:In|On|During|After|When|Following|Before|As|At|By) |\b(?:while|ends|ended|during)\b|[;:]|\. ", phrase):
        return
    if not re.search(r"\b(?:in|off|at|on|of|near) \S", phrase) and not re.search(r" \b[A-Z]\w+", phrase):
        return
    return phrase[0].upper() + phrase[1:]


@lru_cache(maxsize=4096)
def marker_label(kind, title, articles=(), year=None):
    if kind in STRUCTURED:
        suffix, noun = STRUCTURED[kind]
        if title.endswith(suffix):
            return excerpt(f"{noun} of {title.removesuffix(suffix)}")
    if kind in ("took_office", "left_office", "award") and len(title) > LIMIT:
        phrase, verb = {"took_office": (" takes office as ", " becomes "),
                        "left_office": (" leaves office as ", " leaves post of "),
                        "award": (" receives the ", " receives ")}[kind]
        return excerpt(title.replace(phrase, verb, 1))
    if kind not in ("year_entry", "timeline_entry"):
        return excerpt(title)

    text = title.removesuffix(".").removesuffix(":") or title
    if re.search(
        r"\b(?:reportedly|allegedly|possibly|probably|rumou?red|purportedly|may|might|could|would|not|never|"
        r"denies|claims|plans|expected|scheduled to|according to|disputed|if|unless|proposed|believed to|"
        r"attempts? to|fails? to|intends? to|said to|refuses? to)\b", text, re.I
    ):
        return excerpt(text)

    # A war or crisis often introduces many different events.
    for _ in range(2):
        parts = re.split(r": | [–—] ", text, maxsplit=1)
        if len(parts) == 1 or not 3 <= len(parts[0]) <= LIMIT:
            break
        heading, body = parts
        if CONTEXT.search(heading) and body:
            text = body
            continue
        if NAMED_EVENT.search(heading) or heading.startswith(f"{year} "):
            if not re.search(r"\b(?:is|are|says|declares|announces)\b", heading):
                return heading
        break

    text = re.sub(
        r"^At \d{1,2}:\d{2}(?: [ap]\.?m\.?)?(?: [A-Z]{2,4})?(?: \(\d{1,2}:\d{2} [A-Z]{2,4}\))?,? (?=[A-Z])",
        "", text
    )
    landing = re.match(r"([^,;:.]{2,40}) lands on ((?:the )?[A-Z][\w-]*)['’]s surface(?:[.,]|$)", text)
    if landing and landing[1][0].isupper():
        return excerpt(f"{landing[1]} lands on {landing[2]}")
    text = ASIDE.sub(r"\1 ", text)
    text = re.sub(r"^(?:In|At|After) [^,]{3,60}, (?=[A-Z][^,]{1,36} (?:is|was|are|wins|becomes|declares|signs|dies)\b)", "", text)
    text = re.sub(r" \([^()]{2,60}\) (?=(?:is|was|are|wins|dies|becomes)\b)", " ", text)
    if len(text) > LIMIT:
        text = re.sub(r"^(.{3,70}?) \(([A-Z][A-Z0-9-]{1,9})\) (?=[a-z])", r"\1 ", text)
        text = re.sub(r"^([^,;:]{2,60}) (?:formally|officially|unanimously) "
                      r"(?=declares|signs|announces|opens|becomes|joins|adopts|approves)", r"\1 ", text)
    subject = text.removeprefix("The ")
    linked = linked_event(subject, articles, year)
    if linked:
        return linked
    action = action_label(text, articles)
    if action:
        return excerpt(action)

    match = re.match(r"(.{3,47}?) (?:is held|are held|takes place|occurs|begins|starts|opens|strikes)(?:[., ]|$)", subject)
    if match and NAMED_EVENT.search(match[1]) and " " in match[1]:
        if not match[1].startswith(("A ", "An ")) and not match[1].islower():
            return match[1][0].upper() + match[1][1:]
    match = re.match(
        r"An? (?:magnitude [\d.]+ |[\d.]+ )?(earthquake|tsunami|cyclone|hurricane) (?:hits|strikes) "
        r"([A-Z][\w'-]*(?: (?:[A-Z][\w'-]*|and)){0,5})(?=, |\. |$)", text
    )
    if match:
        return excerpt(f"{match[1].capitalize()} in {match[2]}")
    match = re.match(r"(?:The )?(.{3,34}?) (?:hold|holds|held) (?:an? |the )?((?:emergency )?(?:meeting|summit|talks))\b", text)
    if match:
        return excerpt(f"{match[2].capitalize()} of {match[1]}")
    match = re.match(r"[\w.-]+ launches (?:the )?([A-Z][\w.-]*(?: (?:[A-Z0-9][\w.-]*|of|the)){0,6})(?=[.,]| (?:into|from|on|at) |$)", text)
    if match:
        return excerpt(f"Launch of {match[1]}")
    match = re.match(r"(.{2,32}?) (?:made|makes) an? (emergency landing|first flight|debut|first appearance)\b", text)
    if match:
        return excerpt(f"{match[1]} {match[2]}")
    if len(text) > LIMIT:
        signed = re.search(r"\bsigns? (?:the )?([A-Z][\w ]{2,42})$", text)
        if signed and NAMED_EVENT.search(signed[1]):
            return excerpt("Signing of the " + signed[1])
        main = re.split(r" (?:after|during|amid|following|at a ceremony|for the first time) |, ", text, maxsplit=1)[0]
        if len(main) <= LIMIT and re.fullmatch(
            r"[^,;:]+ (?:joins|ratifies|approves|declares|signs|adopts|elects|recognizes|invades|captures|"
            r"annexes|establishes|attacks|surrenders to|gains independence from) (?:the )?[A-Z][^,;:]+", main
        ):
            return main
        phrase = event_phrase(text)
        if phrase:
            return phrase
    text = re.split(
        r"; |(?<=[a-z]{4})\. (?=[A-Z])|, (?:killing|injuring|leaving|causing|making|becoming|marking|which|resulting in)\b",
        text, maxsplit=1
    )[0] or title
    if len(text) > LIMIT:
        main = re.split(r", | (?:in order to|following|after|during|while) ", text, maxsplit=1)[0]
        if re.search(
            r"\b(?:invades|attacks|captures|defeats|wins|signs|opens|adopts|declares|elects|publishes|"
            r"annexes|seizes|releases|establishes|founds|destroys|surrenders to) \S", main
        ):
            return excerpt(main)
    return excerpt(text)
