import html
import re

COMMENT_PATTERN = re.compile(r"<!--.*?(?:-->|$)", re.DOTALL)
SELF_CLOSING_REF_PATTERN = re.compile(r"<ref[^>/]*/>", re.IGNORECASE)
REF_PATTERN = re.compile(r"<ref[^>]*>.*?</ref\s*>", re.IGNORECASE | re.DOTALL)
TAG_PATTERN = re.compile(r"</?[a-zA-Z][^>]*>")
INNERMOST_TEMPLATE_PATTERN = re.compile(r"\{\{([^{}]*)\}\}")
LINK_PATTERN = re.compile(r"\[\[([^\[\]]+)\]\]")
EXTERNAL_LINK_PATTERN = re.compile(r"\[(?:https?:)?//[^\s\]]+(?:\s+([^\]]*))?\]")
BOLD_ITALIC_PATTERN = re.compile(r"'{2,5}")
WHITESPACE_PATTERN = re.compile(r"\s+")

NON_ARTICLE_PREFIXES = (
    "file:", "image:", "category:", "wikt:", "wiktionary:", "s:", "commons:", "help:",
    "wikipedia:", "wp:", "template:", "portal:", ":category:", "special:", "media:",
)

DASH_TEMPLATES = {"ndash": "–", "mdash": "—", "snd": " – ", "spnd": " – ", "nbsp": " ", "!": "|", "=": "="}
FIRST_ARGUMENT_TEMPLATES = {
    "nowrap", "nobr", "small", "big", "em", "strong", "ill", "interlanguage link", "nihongo",
    "abbr", "lang-en", "noitalic", "smallcaps", "sc", "flagdeco", "visible anchor", "vanchor",
    "anchor-text", "nowrap begin", "proper name", "ship", "sclass", "usage",
}
LAST_ARGUMENT_TEMPLATES = {"lang", "transl", "transliteration", "langx"}
CIRCA_TEMPLATES = {"c.", "circa", "ca."}


def split_template_arguments(inner):
    parts = []
    depth = 0
    current = []
    index = 0
    while index < len(inner):
        pair = inner[index:index + 2]
        if pair == "[[":
            depth += 1
            current.append(pair)
            index += 2
            continue
        if pair == "]]" and depth > 0:
            depth -= 1
            current.append(pair)
            index += 2
            continue
        character = inner[index]
        if character == "|" and depth == 0:
            parts.append("".join(current))
            current = []
        else:
            current.append(character)
        index += 1
    parts.append("".join(current))
    return parts


def positional_arguments(arguments):
    return [argument.strip() for argument in arguments if "=" not in argument.split("[[")[0]]


def render_template(inner):
    arguments = split_template_arguments(inner)
    name = arguments[0].strip().lower().replace("_", " ")
    values = positional_arguments(arguments[1:])
    if name in DASH_TEMPLATES:
        return DASH_TEMPLATES[name]
    if name in CIRCA_TEMPLATES:
        return "c. " + (values[0] if values else "")
    if name in FIRST_ARGUMENT_TEMPLATES:
        return values[0] if values else ""
    if name in LAST_ARGUMENT_TEMPLATES:
        return values[-1] if values else ""
    if name in ("convert", "cvt"):
        return " ".join(values[:2])
    if name == "frac" and values:
        return "/".join(values)
    if name in ("hms ship", "hmas", "uss", "hms", "sms", "ss", "rms", "hmcs", "hmnzs", "ins") and values:
        return f"{name.upper()} {values[0]}"
    return ""


def expand_templates(text):
    previous = None
    while previous != text:
        previous = text
        text = INNERMOST_TEMPLATE_PATTERN.sub(lambda match: render_template(match.group(1)), text)
    return text


def remove_markup_noise(text):
    text = COMMENT_PATTERN.sub("", text)
    text = SELF_CLOSING_REF_PATTERN.sub("", text)
    text = REF_PATTERN.sub("", text)
    return text


def is_article_link(target):
    lowered = target.strip().lower()
    return bool(lowered) and not lowered.startswith(NON_ARTICLE_PREFIXES) and not lowered.startswith("#")


def normalize_title(target):
    title = target.split("#", 1)[0].replace("_", " ").strip()
    title = WHITESPACE_PATTERN.sub(" ", html.unescape(title))
    if not title:
        return ""
    return title[0].upper() + title[1:]


def extract_links(text):
    cleaned = expand_templates(remove_markup_noise(text))
    links = []
    for match in LINK_PATTERN.finditer(cleaned):
        target = match.group(1).split("|", 1)[0]
        if is_article_link(target):
            title = normalize_title(target)
            if title:
                links.append(title)
    return links


def replace_link(match):
    parts = match.group(1).split("|")
    target = parts[0]
    if not is_article_link(target):
        return ""
    display = parts[-1] if len(parts) > 1 else target
    return display.split("#", 1)[0] if len(parts) == 1 else display


def to_plain_text(text):
    text = remove_markup_noise(text)
    text = expand_templates(text)
    # Multiline references and captions may continue beyond a year-page bullet.
    text = re.split(r"\{\{(?:cite\b|sfn\b)|<ref\b", text, maxsplit=1, flags=re.I)[0]
    while LINK_PATTERN.search(text):
        text = LINK_PATTERN.sub(replace_link, text)
    text = EXTERNAL_LINK_PATTERN.sub(lambda match: match.group(1) or "", text)
    text = BOLD_ITALIC_PATTERN.sub("", text)
    text = TAG_PATTERN.sub("", text)
    text = html.unescape(text)
    text = WHITESPACE_PATTERN.sub(" ", text).strip()
    text = re.sub(r"\s+([,.;:!?])", r"\1", text)
    return text
