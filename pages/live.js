const WIKI = "https://en.wikipedia.org";
const DATA = "https://www.wikidata.org";
const qidPattern = /^Q[1-9]\d{0,11}$/;
const yearTitle = y => y < 0 ? -y + " BC" : y < 100 ? "AD " + y : String(y);
const article = title => WIKI + "/wiki/" + encodeURIComponent(title.replace(/ /g, "_"));
const entityUrl = id => DATA + "/wiki/" + id;
const historic = y => y <= 0 ? y - 1 : y;
const pad = n => String(n).padStart(2, "0");
const months = Calendar.MONTH_NAMES;

function dateParts(year, month = 0, day = 0, julian = false, precision = day ? 11 : month ? 10 : 9) {
  if (!year || Math.abs(year) > 14e9 || month > 12 || day > 31) return null;
  const y = Calendar.astronomicalFromHistorical(year);
  function number(a, m, d) {
    if (!julian) return Calendar.daysFromCivil(a, m, d);
    const shift = Math.floor((14 - m) / 12);
    const b = a + 4800 - shift;
    return d + Math.floor((153 * (m + 12 * shift - 3) + 2) / 5) + 365 * b + Math.floor(b / 4) - 32083 - 2440588;
  }
  const m = month || 1;
  const next = m === 12 ? number(y + 1, 1, 1) : number(y, m + 1, 1);
  let start = number(y, m, day || 1);
  if (start >= next) return null;
  let end = day ? start : month ? next - 1 : number(y, 12, 31);
  let label = year < -99999 ? Calendar.describeYear(start) : year < 0 ? -year + " BCE" : year < 1000 ? year + " CE" : String(year);
  if (precision >= 6 && precision < 9) {
    const size = 10 ** (9 - precision);
    const first = precision === 8 ? Math.floor(y / size) * size : Math.floor((y - 1) / size) * size + 1;
    start = number(first, 1, 1);
    end = number(first + size - 1, 12, 31);
    label = Calendar.describeYear(start + 100) + " – " + Calendar.describeYear(end - 100);
  } else if (precision < 6) {
    end = start;
    label = "c. " + label;
  }
  if (month) label = (day ? day + " " : "") + months[m - 1] + " " + label;
  if (julian) label += " (Julian calendar)";
  const key = (year < 0 ? "-" : "") + String(Math.abs(year)).padStart(4, "0") + (month ? "-" + pad(m) : "") + (day ? "-" + pad(day) : "");
  return { year, start, end, precision, key, label };
}

function wikiTime(value) {
  const parts = /^([+-]\d+)-(\d\d)-(\d\d)T/.exec(value?.time || "");
  if (!parts) return null;
  const precision = Math.min(11, value.precision ?? 9, !+parts[2] ? 9 : !+parts[3] ? 10 : 11);
  return dateParts(+parts[1], precision >= 10 ? +parts[2] : 0, precision === 11 ? +parts[3] : 0,
    value.calendarmodel?.endsWith("/Q1985786"), precision);
}

function plain(text) {
  let result = text.replace(/<ref\b[^>]*?\/>|<ref\b[^>]*>[\s\S]*?<\/ref>/gi, "")
    .replace(/<!--[\s\S]*?-->/g, "").replace(/\{\{(?:ndash|snd|spaced ndash)\}\}|&ndash;/gi, " – ")
    .replace(/&mdash;/gi, " — ").replace(/&nbsp;/gi, " ").replace(/&amp;/gi, "&")
    .replace(/\[\[(?:File|Image):.*?\]\]/gi, "").replace(/\[\[([^\]|]+)(?:\|([^\]]*))?\]\]/g, (_, target, label) => label || target)
    .replace(/'{2,5}|<[^>]*>/g, "");
  for (let i = 0; i < 5 && result.includes("{{"); i++) result = result.replace(/\{\{[^{}]*\}\}/g, "");
  return result.replace(/\s+/g, " ").trim();
}

function yearEntries(page, year) {
  const section = page.text.replace(/<!--[\s\S]*?-->/g, "").split(/^==\s*Events\s*==\s*$/im)[1]?.split(/^==[^=]/m)[0];
  if (!section) return [];
  const m = "(" + months.join("|") + ")";
  const date = "(?:" + m + "\\s+(\\d{1,2})|(\\d{1,2})\\s+" + m + ")";
  const pattern = new RegExp("^" + date + "(?:\\s*[–—-]\\s*(?:" + date + "|(\\d{1,2})))?(?:\\s*[:–—-]\\s*|$)");
  const short = new RegExp("^" + m + "\\s*[:–—-]\\s*");
  const occurrences = new Map(), events = [];
  const when = (month, day) => dateParts(year, months.indexOf(month) + 1, +day || 0, year < 1583);
  let heading = "", parent;
  for (const line of section.split("\n")) {
    const h = /^={3,6}\s*(.*?)\s*={3,6}\s*$/.exec(line);
    if (h) {
      heading = plain(h[1]);
      parent = null;
      continue;
    }
    const bullet = /^(\*+)\s*(.+)/.exec(line.trim());
    if (!bullet) continue;
    const raw = bullet[2], text = plain(raw);
    if (bullet[1].length === 1) parent = null;
    let [start, end] = parent || [when(heading), null];
    const match = pattern.exec(text), month = short.exec(text);
    if (match) {
      const name = match[1] || match[4];
      if (months.includes(heading) && name !== heading) continue;
      start = when(name, match[2] || match[3]);
      end = match[6] || match[7] || match[9] ? when(match[5] || match[8] || name, match[6] || match[7] || match[9]) : null;
      if (!start || (match[6] || match[7] || match[9]) && (!end || end.start <= start.start)) continue;
    } else if (month) start = when(month[1]);
    if (bullet[1].length === 1) parent = [start, end];
    const body = text.slice((match || month)?.[0].length || 0).trim();
    if (body.length < 3 || /[:|]$|\[\[|\]\]|\{\{|\}\}|^File:/.test(body)) continue;
    const links = [...raw.matchAll(/\[\[([^#|\]]+)/g)].map(item => item[1].trim())
      .filter(t => !t.includes(":") && !/^\d+$/.test(t) && !months.includes(t) && !pattern.test(t)).slice(0, 10);
    const anchor = (links[0] || body.split(" ").slice(0, 6).join(" ")).toLowerCase()
      .replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "").slice(0, 60);
    const key = start.key + ":" + anchor;
    occurrences.set(key, (occurrences.get(key) || 0) + 1);
    events.push({ start, end, body, links, heading, key: key + ":" + occurrences.get(key) });
  }
  return events;
}

function statements(entity, prop) {
  const all = (entity.claims?.[prop] || []).filter(s => s.rank !== "deprecated");
  const preferred = all.filter(s => s.rank === "preferred");
  return preferred.length ? preferred : all;
}
const values = (entity, prop) => statements(entity, prop).map(s => s.mainsnak.datavalue?.value).filter(Boolean);
const refs = (e, prop) => values(e, prop).map(v => v.id).filter(id => qidPattern.test(id));
const entityName = e => e?.labels?.en?.value;
const description = e => e?.descriptions?.en?.value || "";

class Wikimedia {
  constructor(rules) {
    this.rules = rules;
    this.next = 0;
    this.pending = Promise.resolve();
    this.suggestions = new Map();
    this.classifiers = [...rules.topics, ...Object.entries(rules.countries)].map(([name, terms]) =>
      [name, new RegExp("\\b(?:" + terms.map(t => t.replace(/[.*+?^\x24{}()|[\]\\]/g, "\\$&")).join("|") + ")\\b",
        historyName(name) ? "" : "i")]);
  }

  request(host, params, signal) {
    const run = async () => {
      signal?.throwIfAborted();
      const wait = this.next - Date.now();
      if (wait > 5000) throw new Error("Wikimedia is busy");
      if (wait > 0) await new Promise(resolve => setTimeout(resolve, wait));
      signal?.throwIfAborted();
      const query = new URLSearchParams({ ...params, format: "json", origin: "*" });
      if (host === WIKI) query.set("maxlag", "5");
      const response = await fetch(host + "/w/api.php?" + query, {
        credentials: "omit", referrerPolicy: "no-referrer",
        headers: { "Api-User-Agent": "WikiTimeline/0.1 (https://github.com/siddarth-t/wiki-timeline)" },
        signal: signal ? AbortSignal.any([signal, AbortSignal.timeout(12000)]) : AbortSignal.timeout(12000)
      });
      if (response.status === 429 || response.status === 503) {
        this.next = Date.now() + Math.max(60, Number(response.headers.get("Retry-After")) || 0) * 1000;
      }
      if (!response.ok) throw new Error("Wikimedia HTTP " + response.status);
      const data = await response.json();
      if (data.error) throw new Error(data.error.code);
      return data;
    };
    const result = this.pending.then(run);
    this.pending = result.catch(() => {}).then(() => { this.next = Math.max(this.next, Date.now() + 500); });
    return result;
  }

  async suggest(query, signal) {
    const search = query.replace(/^(?:timeline|history) of /i, "").trim();
    const cached = this.suggestions.get(search);
    if (cached?.until > Date.now()) return cached.items;
    const data = await this.request(DATA, { action: "wbsearchentities", search, language: "en", type: "item", limit: 8 }, signal);
    const items = [], seen = new Set();
    for (const item of data.search || []) {
      const label = item.label, detail = item.description || "";
      if (!label || !qidPattern.test(item.id) || /^Wikimedia (category|disambiguation|permanent duplicate|redirect|template|list article)/i.test(detail)) continue;
      const key = normalize(label);
      if (seen.has(key + detail) || !detail && seen.has(key)) continue;
      seen.add(key + detail);
      seen.add(key);
      items.push({ type: "discover", label, value: item.id, detail });
    }
    const matches = items.filter(i => normalize(search).split(/\s+/).every(w => normalize(i.label).split(/\s+/).some(t => t.startsWith(w))));
    const result = (matches.length ? matches : items).sort((a, b) =>
      Number(normalize(b.label) === normalize(search)) - Number(normalize(a.label) === normalize(search)));
    if (this.suggestions.size >= 64) this.suggestions.delete(this.suggestions.keys().next().value);
    this.suggestions.set(search, { until: Date.now() + 60000, items: result });
    return result;
  }

  async entities(ids, signal) {
    const result = {};
    for (let i = 0; i < ids.length; i += 50) {
      const data = await this.request(DATA, { action: "wbgetentities", ids: ids.slice(i, i + 50).join("|"),
        languages: "en", props: "labels|descriptions|claims|sitelinks|info", sitefilter: "enwiki" }, signal);
      Object.assign(result, data.entities);
    }
    return result;
  }

  tag(e) {
    const text = e.title + " " + (e.description || "");
    const tags = this.classifiers.filter(([name, re]) => re.test(text) && (!historyName(name) || e.year >= -5000))
      .map(([name]) => name);
    if (this.rules.kinds[e.kind]) tags.unshift(this.rules.kinds[e.kind]);
    e.tags = [...new Set(tags)];
    e.topic = tags.find(t => !historyName(t));
    e.label = e.title.length > 72 ? e.title.slice(0, 71).replace(/\s+\S*$/, "") + "…" : e.title;
    e.people = {};
    e.parents = {};
    e.license = this.rules.licenses[e.licenseKey];
    e.detail = { ...e, topics: e.tags.filter(t => !historyName(t)), histories: e.tags.filter(historyName),
      parents: [], people: [], related: [], alsoDescribed: [] };
    return e;
  }

  async subject(qid, signal) {
    if (!qidPattern.test(qid)) throw new Error("Invalid subject");
    const entity = (await this.entities([qid], signal))[qid];
    const label = entityName(entity);
    if (!label || entity.id !== qid) return { events: [] };
    const ids = new Set(["P361", "P607", "P710", "P17"].flatMap(p => refs(entity, p)));
    for (const [prop, qualifier] of this.rules.qualifiers) {
      for (const s of statements(entity, prop)) {
        const id = s.mainsnak.datavalue?.value?.id;
        if (s.qualifiers?.[qualifier] && qidPattern.test(id)) ids.add(id);
      }
    }
    const lookup = { [qid]: entity };
    const wanted = [...ids].slice(0, 100);
    for (let i = 0; i < wanted.length; i += 50) {
      const batch = await this.request(DATA, { action: "wbgetentities", ids: wanted.slice(i, i + 50).join("|"),
        languages: "en", props: "labels|descriptions|sitelinks", sitefilter: "enwiki" }, signal);
      Object.assign(lookup, batch.entities);
    }
    const entities = {};
    for (const [id, item] of Object.entries(lookup)) {
      if (entityName(item)) entities[id] = [entityName(item), description(item), refs(item, "P31").includes("Q5")];
    }
    const link = id => ({ qid: id, label: entityName(lookup[id]) || id, wikidata: entityUrl(id),
      wikipedia: lookup[id]?.sitelinks?.enwiki ? article(lookup[id].sitelinks.enwiki.title) : null });
    const events = [], source = "wikidata:" + qid;
    const time = prop => values(entity, prop).map(wikiTime).find(Boolean);
    const add = (kind, title, a, b, adjustment = 0, id = source + ":" + kind, other) => {
      if (!a || events.some(e => e.start === a.start && e.kind === kind && e.title === title)) return;
      const e = this.tag({ id, source, subject: qid, title, kind, span: !!b, date: a.label + (b ? " – " + b.label : ""),
        score: 54 + adjustment, precision: a.precision, start: a.start, end: (b || a).end, year: a.year,
        sourceName: "Wikidata: " + label, sourceUrl: entityUrl(qid), articleUrl: link(qid).wikipedia,
        licenseKey: "CC0-1.0", revision: entity.lastrevid, description: description(entity),
        links: [qid, ...refs(entity, "P710"), ...(other ? [other] : [])],
        limit: this.rules.scopes[kind] ? this.rules.scopes[kind] * 4 : Math.max(3000, Math.abs(a.year) * 2) });
      e.detail.subject = link(qid);
      if (entities[qid][2]) {
        e.people[qid] = "subject";
        e.detail.people.push({ ...link(qid), role: "subject" });
      }
      for (const parent of refs(entity, "P361")) {
        e.parents[parent] = 1;
        e.detail.parents.push({ ...link(parent), reason: "Part of " + link(parent).label });
      }
      for (const country of refs(entity, "P17")) {
        const name = entityName(lookup[country]);
        if (!name) continue;
        const history = Object.keys(this.rules.countries).find(h => this.rules.countries[h].includes(name)) || "History of " + name;
        if (!e.tags.includes(history)) {
          e.tags.push(history);
          e.detail.histories.push(history);
        }
      }
      if (other) e.detail.related.push(link(other));
      events.push(e);
    };
    const start = time("P580"), end = time("P582"), inception = time("P571"), dissolution = time("P576");
    if (start && end && start.start <= end.end) add("span", label, start, end);
    else if (time("P585")) add("point", label, time("P585"));
    else if (inception && dissolution && inception.start <= dissolution.end) add("span", label, inception, dissolution);
    else if (start || end) {
      add("beginning", "Beginning of " + label, start, null, -3);
      add("ending", "End of " + label, end, null, -4);
    } else {
      add("formation", "Formation of " + label, inception, null, -2);
      add("dissolution", "Dissolution of " + label, dissolution, null, -4);
    }
    for (const [prop, kind, template, bias] of this.rules.single) add(kind, template.replace("{label}", label), time(prop), null, bias);
    for (const [prop, qualifier, kind, template, bias] of this.rules.qualifiers) {
      for (const s of statements(entity, prop)) {
        const id = s.mainsnak.datavalue?.value?.id;
        const when = s.qualifiers?.[qualifier]?.map(v => wikiTime(v.datavalue?.value)).find(Boolean);
        if (!when || !s.id || !entities[id]) continue;
        if (kind === "significant_event" && events.some(e => e.start === when.start && e.kind === "death" && /^death of /i.test(entities[id][0]))) continue;
        add(kind, template.replace("{label}", label).replace("{value}", entities[id][0]), when, null, bias,
          "wikidata:" + s.id + ":" + qualifier, id);
      }
    }
    return { qid, events, entities };
  }

  async linkYears(pages, known, signal) {
    const labels = new Map();
    for (const [id, item] of known) labels.set(item[0], id);
    const counts = new Map();
    for (const page of pages) for (const e of page.events) {
      for (const { label } of e.detail.related) counts.set(label, (counts.get(label) || 0) + 1);
    }
    // Resolve the most frequently linked articles in a single extra request per batch.
    const titles = [...counts.keys()].filter(t => !labels.has(t) && t.length <= 80)
      .sort((a, b) => counts.get(b) - counts.get(a)).slice(0, 50);
    if (titles.length) {
      const { query } = await this.request(WIKI, { action: "query", prop: "pageprops", ppprop: "wikibase_item",
        titles: titles.join("|"), redirects: 1, formatversion: 2 }, signal);
      for (const item of query.pages) {
        const id = item.pageprops?.wikibase_item;
        if (qidPattern.test(id)) labels.set(item.title, id);
      }
      for (const item of [...query.redirects || [], ...query.normalized || []]) {
        if (labels.has(item.to)) labels.set(item.from, labels.get(item.to));
      }
    }
    for (const page of pages) for (const e of page.events) {
      for (const link of e.detail.related) {
        const id = labels.get(link.label);
        if (!id || e.links.includes(id)) continue;
        e.links.push(id);
        link.qid = id;
        page.entities[id] = known.get(id) || [link.label, "", false];
        if (page.entities[id][2]) {
          e.people[id] = "mentioned";
          e.detail.people.push({ ...link, role: "mentioned" });
        }
      }
    }
  }

  async years(years, signal) {
    const titles = years.map(yearTitle);
    const data = await this.request(WIKI, { action: "query", prop: "revisions", titles: titles.join("|"),
      rvprop: "ids|content", rvslots: "main", formatversion: 2 }, signal);
    const pages = [];
    for (const page of data.query.pages) {
      const year = years[titles.indexOf(page.title)];
      if (!year) continue;
      const revision = page.revisions?.[0];
      const entries = revision ? yearEntries({ text: revision.slots.main.content }, year) : [];
      const url = article(page.title);
      const events = entries.map(({ key, start, end, heading, body, links }) => {
        const source = "enwiki:" + page.title;
        const title = body.length <= 90 ? body.replace(/\.+$/, "") :
          body.slice(0, 90).replace(/ [^ ]*$/, "").replace(/[,;:–— ]+$/, "") + "…";
        const e = this.tag({ id: source + ":" + key, title, description: body, kind: "year_entry", source,
          sourceName: "Wikipedia: " + page.title, sourceUrl: url + (heading ? "#" + encodeURIComponent(heading.replace(/ /g, "_")) : ""),
          permanentUrl: WIKI + "/w/index.php?oldid=" + revision.revid, authorsUrl: url + "?action=history",
          revision: revision.revid, licenseKey: "CC-BY-SA-4.0", section: heading, year, start: start.start, end: (end || start).end,
          span: !!end, precision: start.precision, date: start.label + (end ? " – " + end.label : ""), score: 42, limit: 100, links: [] });
        e.detail.related = links.map(title => ({ label: title, wikipedia: article(title) }));
        return e;
      });
      pages.push({ year: page.title, events, entities: {} });
    }
    return pages;
  }
}
