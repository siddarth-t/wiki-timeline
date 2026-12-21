import json
import os
import ssl
import subprocess
import time
import urllib.error
import urllib.parse
import urllib.request

WIKIDATA_API = "https://www.wikidata.org/w/api.php"
ENGLISH_WIKIPEDIA_API = "https://en.wikipedia.org/w/api.php"
WIKIDATA_SPARQL = "https://query.wikidata.org/sparql"
LICENSES = {
    "CC0-1.0": {"name": "Wikidata, CC0 1.0", "url": "https://creativecommons.org/publicdomain/zero/1.0/"},
    "CC-BY-SA-4.0": {
        "name": "Wikipedia, CC BY-SA 4.0",
        "url": "https://creativecommons.org/licenses/by-sa/4.0/",
        "changes": "Adapted from Wikipedia. Wiki markup removed, dates extracted and some titles shortened or rewritten.",
    },
}
DEFAULT_USER_AGENT = "WikiTimeline/0.1 (https://github.com/siddarth-t/wiki-timeline; https://github.com/siddarth-t)"
ANONYMOUS_PAUSE_SECONDS = 6.5
IDENTIFIED_PAUSE_SECONDS = 0.35
RATE_LIMIT_WAIT_SECONDS = 65
STATUS_MARKER = "\n__WIKITIMELINE_STATUS__"
TRANSIENT_STATUS_CODES = {429, 500, 502, 503, 504}


class TransientFetchError(Exception):
    def __init__(self, message, wait_seconds=None):
        super().__init__(message)
        self.wait_seconds = wait_seconds


class PermanentFetchError(Exception):
    pass


class WikimediaClient:
    def __init__(self, pause_seconds=None, max_attempts=5, log=print, timeout=None):
        custom_user_agent = os.environ.get("WIKITIMELINE_USER_AGENT", "").strip()
        self.user_agent = custom_user_agent or DEFAULT_USER_AGENT
        if pause_seconds is None:
            pause_seconds = IDENTIFIED_PAUSE_SECONDS if custom_user_agent else ANONYMOUS_PAUSE_SECONDS
        self.pause_seconds = pause_seconds
        self.max_attempts = max_attempts
        self.timeout = timeout
        self.log = log
        self.use_curl = False
        self.last_request_time = 0.0
        self.request_count = 0

    def get_json(self, base_url, params):
        query = dict(params)
        query.setdefault("format", "json")
        url = base_url + "?" + urllib.parse.urlencode(query)
        for attempt in range(1, self.max_attempts + 1):
            self.wait_politely()
            try:
                body = self.download(url)
                data = json.loads(body)
                error_code = data.get("error", {}).get("code") if isinstance(data, dict) else None
                if error_code in ("maxlag", "ratelimited"):
                    raise TransientFetchError(error_code)
                if error_code:
                    raise PermanentFetchError(f"{error_code}: {data['error'].get('info', '')}")
                return data
            except (TransientFetchError, json.JSONDecodeError) as error:
                if attempt == self.max_attempts:
                    raise TransientFetchError(f"giving up on {base_url} after {attempt} attempts: {error}",
                                              getattr(error, "wait_seconds", None)) from error
                delay = getattr(error, "wait_seconds", None) or min(60, 5 * 2 ** attempt)
                self.log(f"  retrying in {delay}s ({error})")
                time.sleep(delay)
        raise TransientFetchError("unreachable")

    def wait_politely(self):
        elapsed = time.monotonic() - self.last_request_time
        if elapsed < self.pause_seconds:
            time.sleep(self.pause_seconds - elapsed)
        self.last_request_time = time.monotonic()
        self.request_count += 1

    def download(self, url):
        if self.use_curl:
            return self.download_with_curl(url)
        request = urllib.request.Request(url, headers={"User-Agent": self.user_agent, "Accept": "application/json"})
        try:
            with urllib.request.urlopen(request, timeout=self.timeout or 120) as response:
                return response.read().decode("utf-8")
        except urllib.error.HTTPError as error:
            if error.code in TRANSIENT_STATUS_CODES:
                retry_after = error.headers.get("Retry-After", "")
                wait_seconds = int(retry_after) if retry_after.isdigit() else (RATE_LIMIT_WAIT_SECONDS if error.code == 429 else None)
                raise TransientFetchError(f"HTTP {error.code}", wait_seconds)
            raise PermanentFetchError(f"HTTP {error.code} for {url[:120]}")
        except urllib.error.URLError as error:
            if isinstance(error.reason, ssl.SSLCertVerificationError):
                self.log("  Python could not verify the TLS certificate chain; using the system curl instead")
                self.use_curl = True
                return self.download_with_curl(url)
            raise TransientFetchError(str(error.reason))
        except TimeoutError as error:
            raise TransientFetchError(str(error))

    def download_with_curl(self, url):
        command = [
            "curl", "--silent", "--show-error", "--location", "--max-time", str(self.timeout or 180),
            "--user-agent", self.user_agent, "--header", "Accept: application/json",
            "--write-out", STATUS_MARKER + "%{http_code}", url,
        ]
        completed = subprocess.run(command, capture_output=True)
        if completed.returncode != 0:
            raise TransientFetchError(completed.stderr.decode("utf-8", "replace").strip())
        output = completed.stdout.decode("utf-8", "replace")
        body, _, status_text = output.rpartition(STATUS_MARKER)
        status = int(status_text) if status_text.isdigit() else 0
        if status in TRANSIENT_STATUS_CODES:
            raise TransientFetchError(f"HTTP {status}", RATE_LIMIT_WAIT_SECONDS if status == 429 else None)
        if status >= 400:
            raise PermanentFetchError(f"HTTP {status} for {url[:120]}")
        return body


def batched(items, size):
    items = list(items)
    for start in range(0, len(items), size):
        yield items[start:start + size]


def fetch_full_entities(client, qids, batch_size=50):
    entities = {}
    for batch in batched(sorted(qids), batch_size):
        data = client.get_json(WIKIDATA_API, {
            "action": "wbgetentities",
            "ids": "|".join(batch),
            "props": "info|claims|labels|descriptions|sitelinks",
            "languages": "en",
            "maxlag": 5,
        })
        for requested_id, entity in data.get("entities", {}).items():
            entities[requested_id] = entity
    return entities


def fetch_entity_revisions(client, qids, batch_size=50):
    revisions = {}
    for batch in batched(sorted(qids), batch_size):
        data = client.get_json(WIKIDATA_API, {
            "action": "wbgetentities",
            "ids": "|".join(batch),
            "props": "info",
            "maxlag": 5,
        })
        for requested_id, entity in data.get("entities", {}).items():
            if "missing" in entity:
                revisions[requested_id] = None
            elif entity.get("id") != requested_id:
                revisions[requested_id] = ("redirect", entity.get("id"))
            else:
                revisions[requested_id] = entity.get("lastrevid")
    return revisions


NON_WIKIPEDIA_SITES = {"commonswiki", "specieswiki", "metawiki", "wikidatawiki", "mediawikiwiki", "sourceswiki", "outreachwiki", "wikimaniawiki", "foundationwiki", "incubatorwiki"}


def wikipedia_sitelink_count(sitelinks):
    return len([site for site in sitelinks if site.endswith("wiki") and site not in NON_WIKIPEDIA_SITES])


def fetch_entity_overview(client, qids, batch_size=50):
    overview = {}
    for batch in batched(sorted(qids), batch_size):
        data = client.get_json(WIKIDATA_API, {
            "action": "wbgetentities",
            "ids": "|".join(batch),
            "props": "info|sitelinks",
            "maxlag": 5,
        })
        for requested_id, entity in data.get("entities", {}).items():
            if "missing" in entity or entity.get("id") != requested_id:
                continue
            sitelinks = entity.get("sitelinks", {})
            overview[requested_id] = {
                "revision": entity.get("lastrevid"),
                "wikipedias": wikipedia_sitelink_count(sitelinks),
                "enwiki_title": sitelinks.get("enwiki", {}).get("title"),
            }
    return overview


def fetch_labels(client, qids, batch_size=50):
    labels = {}
    for batch in batched(sorted(qids), batch_size):
        data = client.get_json(WIKIDATA_API, {
            "action": "wbgetentities",
            "ids": "|".join(batch),
            "props": "labels",
            "languages": "en",
            "maxlag": 5,
        })
        for requested_id, entity in data.get("entities", {}).items():
            label = entity.get("labels", {}).get("en", {}).get("value")
            if label:
                labels[requested_id] = label
    return labels


def fetch_page_wikitext(client, titles, batch_size=10):
    pages = {}
    for batch in batched(titles, batch_size):
        data = client.get_json(ENGLISH_WIKIPEDIA_API, {
            "action": "query",
            "prop": "revisions",
            "rvprop": "ids|content",
            "rvslots": "main",
            "titles": "|".join(batch),
            "formatversion": 2,
            "maxlag": 5,
        })
        for page in data.get("query", {}).get("pages", []):
            if page.get("missing") or not page.get("revisions"):
                pages[page["title"]] = None
                continue
            revision = page["revisions"][0]
            pages[page["title"]] = (revision["revid"], revision["slots"]["main"]["content"])
    return pages


def fetch_page_revisions(client, titles, batch_size=50):
    revisions = {}
    for batch in batched(titles, batch_size):
        data = client.get_json(ENGLISH_WIKIPEDIA_API, {
            "action": "query",
            "prop": "revisions",
            "rvprop": "ids",
            "titles": "|".join(batch),
            "formatversion": 2,
            "maxlag": 5,
        })
        for page in data.get("query", {}).get("pages", []):
            if page.get("missing") or not page.get("revisions"):
                revisions[page["title"]] = None
            else:
                revisions[page["title"]] = page["revisions"][0]["revid"]
    return revisions


def resolve_titles_to_qids(client, titles, batch_size=50):
    resolved = {}
    for batch in batched(titles, batch_size):
        data = client.get_json(ENGLISH_WIKIPEDIA_API, {
            "action": "query",
            "prop": "pageprops",
            "ppprop": "wikibase_item",
            "redirects": 1,
            "titles": "|".join(batch),
            "formatversion": 2,
            "maxlag": 5,
        })
        query = data.get("query", {})
        renamed = {}
        for mapping in query.get("normalized", []) + query.get("redirects", []):
            renamed[mapping["from"]] = mapping["to"]
        final_qids = {}
        for page in query.get("pages", []):
            qid = page.get("pageprops", {}).get("wikibase_item")
            final_qids[page["title"]] = qid
        for title in batch:
            final_title = title
            for _ in range(4):
                if final_title in renamed:
                    final_title = renamed[final_title]
            resolved[title] = final_qids.get(final_title)
    return resolved


def run_sparql(client, query):
    data = client.get_json(WIKIDATA_SPARQL, {"query": query, "format": "json"})
    rows = []
    for binding in data.get("results", {}).get("bindings", []):
        rows.append({name: cell.get("value") for name, cell in binding.items()})
    return rows


def qid_from_uri(uri):
    if not uri:
        return None
    return uri.rsplit("/", 1)[-1]
