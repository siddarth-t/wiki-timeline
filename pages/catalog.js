const YEAR = 365.2425;
const compare = (a, b) => b.score - a.score || (a.id < b.id ? -1 : a.id > b.id ? 1 : 0);
const normalize = text => text.normalize("NFKD").replace(/\p{Mark}/gu, "").toLowerCase().trim();
const historyName = name => name.endsWith(" history") || name.startsWith("History of ");

function spellingDistance(a, b) {
  if (Math.abs(a.length - b.length) > 2) return Infinity;
  let row = Array.from({ length: b.length + 1 }, (_, i) => i);
  for (let i = 1; i <= a.length; i++) {
    const prev = row;
    row = [i];
    for (let j = 1; j <= b.length; j++) {
      row[j] = Math.min(prev[j] + 1, row[j - 1] + 1, prev[j - 1] + Number(a[i - 1] !== b[j - 1]));
    }
  }
  return row[b.length];
}

class Catalog {
  constructor(index) {
    this.index = index;
    this.rules = index.rules;
    this.patterns = {};
    for (const key of ["changes", "turning", "actions", "competitions", "breakthroughs"]) {
      this.patterns[key] = new RegExp(index.rules[key], "i");
    }
    this.reset([]);
  }

  reset(pages) {
    const { events, entities, aliases, meta } = this.index;
    this.byId = new Map(events.map(e => [e.id, e]));
    this.aliases = new Map(Object.entries(aliases));
    this.entities = new Map(Object.entries(entities));
    this.extras = new Map();
    this.years = new Set(meta.yearPages);
    this.subjects = new Set(events.map(e => e.subject).filter(Boolean));
    const exact = new Map(events.map(e => [this.signature(e), e.id]));
    for (const page of pages) {
      if (page.year) this.years.add(page.year);
      if (page.qid) this.subjects.add(page.qid);
      for (const [qid, entity] of Object.entries(page.entities || {})) this.entities.set(qid, entity);
      for (const e of page.events) {
        if (this.byId.has(e.id) || this.aliases.has(e.id)) continue;
        const signature = this.signature(e);
        const duplicate = exact.get(signature);
        if (duplicate) {
          this.aliases.set(e.id, duplicate);
          if (!this.extras.has(duplicate)) this.extras.set(duplicate, []);
          this.extras.get(duplicate).push(e);
        } else {
          this.byId.set(e.id, e);
          exact.set(signature, e.id);
        }
      }
    }
    this.events = [...this.byId.values()];
    this.counts = new Map();
    this.facets = new Map();
    for (const e of this.events) {
      for (const tag of e.tags || []) this.counts.set(tag, (this.counts.get(tag) || 0) + 1);
      for (const [type, ids] of [["person", Object.keys(e.people || {})], ["parent", Object.keys(e.parents || {})],
        ["subject", this.linked(e)]]) {
        for (const qid of ids) {
          const entity = this.entities.get(qid);
          if (!entity) continue;
          const key = type + ":" + qid;
          let item = this.facets.get(key);
          if (!item) {
            item = { type, value: qid, label: entity[0], detail: entity[1], count: 0, start: e.start, end: e.end };
            this.facets.set(key, item);
          }
          item.count++;
          item.start = Math.min(item.start, e.start);
          item.end = Math.max(item.end, e.end);
        }
      }
    }
    for (const e of this.events) {
      const parent = this.facets.get("parent:" + e.subject);
      if (parent && e.span) Object.assign(parent, { start: e.start, end: e.end });
    }
  }

  signature(e) {
    return [e.start, e.end, normalize(e.title).replace(/[.\s]+$/, "")].join("|");
  }

  linked(e) {
    const ids = new Set(e.links);
    if (e.subject) ids.add(e.subject);
    for (const extra of this.extras.get(e.id) || []) {
      if (extra.subject) ids.add(extra.subject);
      for (const id of extra.links || []) ids.add(id);
    }
    return ids;
  }

  meta(live) {
    const meta = this.index.meta;
    const histories = [...this.counts.keys()].filter(historyName).sort((a, b) => this.counts.get(b) - this.counts.get(a));
    const countryNames = Object.fromEntries(histories.map(h => [h, this.rules.countries[h]?.[0] || h.replace(/^History of /, "")]));
    const last = this.events.reduce((latest, e) => e.end > latest.day ? { day: e.end, label: e.date } : latest, meta.last);
    return { ...meta, live, staticSite: true, histories, countryNames, totalEvents: this.events.length, yearPages: [...this.years],
      wikidataItems: this.subjects.size, last };
  }

  filter(p) {
    const period = this.byId.get(p.period);
    return this.events.filter(e => (!p.topic || e.tags?.includes(p.topic)) && (!p.history || e.tags?.includes(p.history))
      && (!p.person || e.people?.[p.person]) && (!p.parent || e.parents?.[p.parent] || e.subject === p.parent)
      && (!p.subject || this.linked(e).has(p.subject))
      && (!p.period || period && period.start <= e.end && period.end >= e.start));
  }

  score(e, years, p, focused) {
    const { kind, title, year } = e;
    const r = this.patterns;
    const duration = e.span ? (e.end - e.start) / YEAR : 0;
    let base = e.score;
    let scope = 10000;
    if (kind === "timeline_entry") scope = e.limit / 4;
    else if (kind === "year_entry") {
      base = base * 0.55 + 12;
      scope = 100;
    } else if (this.rules.scopes[kind]) scope = this.rules.scopes[kind];
    else if (year < -100000) {
      scope = Math.min(Math.max(100000, Math.abs(year) * 4), e.taxon || Infinity);
      if (e.planetary) {
        scope = 16e9;
        base += 18;
      }
    }
    if (kind === "milestone") scope = e.limit / 8;
    if (focused) {
      if (p.topic && e.topic === p.topic) base += 6;
      if (p.subject && e.subject === p.subject) base += 40;
      if (p.person) base += ({ subject: 14, participant: 8 })[e.people[p.person]] || 2;
      if (p.parent) base += e.subject === p.parent ? 40 : ({ "-1": -8, 1: 12, 2: 8 })[e.parents[p.parent]] || 4;
      return base;
    }
    if (["award", "marriage", "took_office", "left_office", "significant_event"].includes(kind)) base -= 18;
    else if (["birth", "death"].includes(kind)) base -= Math.min(22, 9 * Math.log10(1 + years * 30));
    else if (kind === "point" && /^(fall of|collapse of|abolition of) /i.test(title)) base += 16;
    else if (["point", "year_entry", "timeline_entry"].includes(kind) && r.actions.test(title)) base += 12;
    else if (kind === "milestone" && year >= -100000) base += Math.min(10, 3 * Math.log10(Math.max(1, years)));
    else if (kind !== "year_entry" && year >= -100000 && r.competitions.test(title)) base -= Math.min(24, 12 * Math.log10(Math.max(1, years / 4)));
    else if (r.changes.exec(title)?.[0] === title || r.turning.test(title)) base += 10;
    else if (["launch", "discovery", "beginning", "point"].includes(kind) && year >= -100000 &&
      (e.breakthrough || r.breakthroughs.test(title))) base += 14;
    else if (["beginning", "ending"].includes(kind) && year >= -100000) base -= Math.min(22, 8 * Math.log10(1 + years * 8));
    else if (kind === "span") base += Math.min(8, 2 * Math.log10(1 + duration));
    return base - 5 * (e.depth || 0) - 16 * Math.max(0, Math.log10(Math.max(1, duration) / (Math.max(1, years) * 4)))
      - 22 * Math.max(0, Math.log10(Math.max(1, years) / scope));
  }

  view(p) {
    const start = +p.start, end = +p.end;
    const left = +(p.count_start ?? start), right = +(p.count_end ?? end);
    const years = (right - left) / YEAR;
    const factor = this.rules.factors[p.detail ?? 2];
    const explicit = !!(p.subject || p.person || p.period || p.history || p.parent);
    const focused = explicit || !!p.topic;
    const cluster = !focused && years >= 1e6 * factor;
    const width = 2 ** Math.round(Math.log2(Math.max(1, (end - start) / (+p.buckets || 24))));
    const candidates = [], spans = [];
    let inView = 0, recent = 0, first = Infinity, last = -Infinity;
    for (const e of this.filter(p)) {
      if (e.start >= end || e.end < start) continue;
      const visible = e.start < right && e.end >= left;
      if (visible) inView++;
      if (e.container) continue;
      if (cluster && e.year >= -100000) {
        if (visible && e.start >= left) {
          recent++;
          first = Math.min(first, e.start);
          last = Math.max(last, e.end);
        }
        continue;
      }
      if (!explicit) {
        if (years > e.limit * factor || e.kind === "point" && e.precision < 9 && right - left < 365 * 10 ** (9 - e.precision)) continue;
        if (years > 400 * factor && ["year_entry","award","marriage","took_office","left_office","birth","death"].includes(e.kind)) continue;
        if (e.kind === "timeline_entry" && years <= 400 && this.years.has(yearTitle(e.year))) continue;
      }
      const long = e.span && e.end - e.start >= Math.max(1, Math.floor((right - left) * 0.012));
      if (!long && e.start < start) continue;
      const item = { ...e, score: this.score(e, years, p, focused), visible: visible && (long || e.start >= left) };
      (long ? spans : candidates).push(item);
    }
    const repeats = new Map();
    for (const e of candidates.sort(compare)) {
      const key = [e.subject || e.primary || e.id, e.kind, e.visible].join("|");
      const n = repeats.get(key) || 0;
      if (!explicit) e.score -= 12 * Math.min(n, 3);
      repeats.set(key, n + 1);
    }
    const byView = (a, b) => b.visible - a.visible || compare(a, b);
    const sub = new Map(), buckets = new Map(), points = [];
    for (const e of candidates.sort(byView)) {
      const k = Math.floor(e.start / Math.max(1, width / 4));
      e.order = sub.get(k) || 0;
      sub.set(k, e.order + 1);
    }
    for (const e of candidates.sort((a, b) => b.visible - a.visible || a.order - b.order || compare(a, b))) {
      const k = Math.floor(e.start / width);
      const n = buckets.get(k) || 0;
      if (n < (+p.per || 6)) points.push(e);
      buckets.set(k, n + 1);
    }
    points.sort(compare);
    if (recent) points.push({ id: "cluster:recent", title: "Recent history", kind: "cluster", score: 60,
      date: recent.toLocaleString("en-US") + " recorded events · zoom in", start: first, end: last,
      zoomStart: first, zoomEnd: last + 1, count: recent });
    return { points, spans: spans.sort(byView).slice(0, 60), inView };
  }

  search(query) {
    const q = normalize(query).replace(/\./g, "").replace(/\s+/g, " ").replace(" and ", " & ");
    const topics = [];
    for (const [name, count] of this.counts) {
      const history = historyName(name);
      const terms = [normalize(name), ...(this.rules.aliases[name] || []), ...(history ? [normalize(this.rules.countries[name]?.[0] || name)] : [])];
      const key = q.replace(/^history of (the )?/, "");
      if (terms.some(t => t.startsWith(key) || t.includes(" " + key))) {
        topics.push({ label: name, value: name, type: history ? "history" : "topic", count, exact: terms.includes(key) });
      }
    }
    topics.sort((a, b) => b.exact - a.exact || b.count - a.count);
    const result = { topics: topics.slice(0, 6), people: [], subjects: [], periods: [], parents: [], events: [] };
    if (!q || q.length <= 2 && topics.length) return result;
    const term = q.replace(/^(?:ww|world\s*war)\s*(1|2|ii?)$/, (_, n) => "world war " + (n === "2" || n === "ii" ? "ii" : "i"))
      .replace(/^usa? /, "american ");
    const relevance = label => label === term ? 3 : label.startsWith(term) ? 2 : label.includes(" " + term) ? 1 : 0;
    const names = new Set();
    for (const item of this.facets.values()) {
      const label = normalize(item.label);
      if (item.type !== "subject" || item.count > 1) names.add(item.label);
      if (!label.includes(term)) continue;
      if (item.type === "person" && (!topics.length || label === term)) result.people.push(item);
      if (item.type === "parent" && item.count > 1 && (!topics.length || label.startsWith(term))) result.parents.push(item);
      if (item.type === "subject" && !topics.length && term.length >= 3 && item.count > 1 && label.startsWith(term)
        && !this.entities.get(item.value)[2] && !this.facets.has("parent:" + item.value)) result.subjects.push(item);
    }
    for (const e of this.events) {
      if (e.title.length < 80 && ["span","point","milestone"].includes(e.kind)) names.add(e.title);
      const label = normalize(e.title);
      if (!label.includes(term) || topics.length && !relevance(label)) continue;
      const item = { type: "event", label: e.title, value: e.id, start: e.start, end: e.end, detail: e.date, score: e.score };
      result.events.push(item);
      if (e.kind === "span" && e.tags?.some(t => this.rules.periods.includes(t))) result.periods.push({ ...item, type: "period" });
    }
    for (const key of ["people", "parents", "subjects", "periods", "events"]) {
      result[key] = result[key].sort((a, b) => relevance(normalize(b.label)) - relevance(normalize(a.label))
        || (b.count || b.score) - (a.count || a.score)).slice(0, 6);
    }
    if (term.length >= 4 && term.length <= 64 && !Object.values(result).some(group => group.length)) {
      const close = [...names].filter(name => normalize(name).split(" ").some(word => spellingDistance(term, word) <= 1)
        || spellingDistance(term, normalize(name)) <= 1);
      result.alternatives = close.slice(0, 3);
    }
    return result;
  }

  query(route, p) {
    if (route === "facets") return this.search(p.q || "");
    if (route === "events") return this.view(p);
    if (route === "label") {
      const event = this.byId.get(p.value);
      return this.facets.get(p.type + ":" + p.value) || { label: event?.title || this.entities.get(p.value)?.[0] || p.value,
        start: event?.start, end: event?.end };
    }
    const items = this.filter(p);
    if (route === "list") {
      const rows = items.filter(e => e.start < +p.end && e.end >= +p.start && (!p.q || normalize(e.title).includes(normalize(p.q))));
      rows.sort((a, b) => (a.start < +p.start) - (b.start < +p.start) || a.start - b.start || a.id.localeCompare(b.id));
      return { items: rows.slice(+p.offset || 0, (+p.offset || 0) + 50), total: rows.length };
    }
    if (route === "counts") {
      const edges = p.edges.split(",").map(Number);
      const counts = edges.slice(1).map((end, i) => items.reduce((n, e) => n + (e.start >= edges[i] && e.start < end), 0));
      return { edges, counts };
    }
    if (route === "density") {
      const counts = Array(+p.bins || 120).fill(0);
      for (const e of items) if (e.start >= +p.start && e.start < +p.end) {
        counts[Math.floor((e.start - p.start) * counts.length / (p.end - p.start))]++;
      }
      return { start: +p.start, end: +p.end, counts };
    }
    throw new Error("Unknown timeline request");
  }
}
