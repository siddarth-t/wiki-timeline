importScripts("calendar.js", "catalog.js", "live.js");

const BUDGET = 50 * 1024 * 1024;
const active = new Map(), recentShards = new Map();
let config, catalog, wiki, storage;
let hidden = false, downloading = false, retry = 0, completed = 0;
const cache = new Map();

async function readData(name) {
  const response = await fetch("data/" + name);
  if (!response.ok) throw new Error("Timeline data unavailable. Reload the page.");
  const stream = response.body.pipeThrough(new DecompressionStream("gzip"));
  return new Response(stream).json();
}

function stored(request) {
  return new Promise((resolve, reject) => {
    request.onsuccess = () => resolve(request.result);
    request.onerror = () => reject(request.error);
  });
}

async function initialize() {
  config = await (await fetch("manifest.json", { cache: "no-cache" })).json();
  const index = await readData(config.index);
  wiki = new Wikimedia(index.rules);
  catalog = new Catalog(index);
  if (!config.live) return;
  try {
    const open = indexedDB.open("WikiTimeline:" + new URL(".", location.href).pathname, 1);
    open.onupgradeneeded = () => open.result.createObjectStore("pages", { keyPath: "key" });
    storage = await stored(open);
    const pages = await stored(storage.transaction("pages").objectStore("pages").getAll());
    for (const page of pages) {
      if (page.version === 1 && Date.now() - page.saved < 30 * 86400000) cache.set(page.key, page);
      else storage.transaction("pages", "readwrite").objectStore("pages").delete(page.key);
    }
    if (cache.size) catalog.reset(cache.values());
  } catch {
    storage = null;
  }
  if (config.queue) setTimeout(syncDiscoveries, 2000);
}

const omitIdentity = { credentials: "omit", referrerPolicy: "no-referrer" };

async function syncDiscoveries() {
  try {
    if (hidden || used() >= BUDGET * 0.8) return;
    const response = await fetch(config.queue + "/discoveries", { ...omitIdentity, signal: AbortSignal.timeout(8000) });
    if (!response.ok) return;
    const ids = await response.json();
    if (!Array.isArray(ids)) return;
    let remaining = 3;
    for (const id of new Set(ids.slice(0, 12))) {
      if (hidden || !remaining) break;
      if (typeof id !== "string" || !qidPattern.test(id) || catalog.subjects.has(id)) continue;
      remaining--;
      const page = await wiki.subject(id);
      if (!page.events.length || catalog.subjects.has(id)) continue;
      save([page]);
      postMessage({ refresh: true });
    }
  } catch {
    // The timeline stays usable when either provider is unavailable.
  } finally {
    setTimeout(syncDiscoveries, 120000);
  }
}

async function shareSubject(qid) {
  try {
    const response = await fetch(config.queue + "/suggest", {
      ...omitIdentity, method: "POST", body: qid, signal: AbortSignal.timeout(8000)
    });
    if (!response.ok) throw new Error();
    postMessage({ notice: "Shared " + qid + " with other visitors." });
  } catch {
    postMessage({ notice: "Could not share " + qid + ". Its dates are still available here." });
  }
}

function used() {
  let bytes = 0;
  for (const p of cache.values()) bytes += p.bytes;
  return bytes;
}

function save(pages) {
  const now = Date.now();
  const removed = [];
  for (const page of pages) {
    const key = page.qid || page.year;
    const bytes = new Blob([JSON.stringify(page)]).size;
    if (!key || bytes > BUDGET) continue;
    cache.set(key, { ...page, key, saved: now, used: now, bytes, version: 1 });
  }
  let size = used();
  for (const page of [...cache.values()].sort((a, b) => a.used - b.used)) {
    if (size <= BUDGET) break;
    size -= page.bytes;
    removed.push(page.key);
    cache.delete(page.key);
  }
  catalog.reset(cache.values());
  completed++;
  if (!storage) return;
  try {
    const tx = storage.transaction("pages", "readwrite");
    tx.onabort = () => { storage = null; };
    const store = tx.objectStore("pages");
    for (const key of removed) store.delete(key);
    for (const page of pages) {
      const record = cache.get(page.qid || page.year);
      if (record) store.put(record);
    }
  } catch {
    storage = null;
  }
}

async function detail(id) {
  const e = catalog.byId.get(catalog.aliases.get(id) || id);
  if (!e) return null;
  let result = e.detail;
  if (!result) {
    const file = catalog.index.shards[e.shard];
    if (!recentShards.has(file)) {
      const records = await readData(file);
      if (recentShards.size >= 4) recentShards.delete(recentShards.keys().next().value);
      recentShards.set(file, records);
    }
    result = recentShards.get(file)[e.id];
  }
  const extras = catalog.extras.get(e.id) || [];
  if (!extras.length) return result;
  return { ...result, alsoDescribed: result.alsoDescribed.concat(extras.map(item => ({
    id: item.id, text: item.description || item.title, source: item.sourceUrl, sourceName: item.sourceName,
    permanent: item.permanentUrl, revision: item.revision, authorsUrl: item.authorsUrl, license: item.licenseKey,
    licenseUrl: item.license.url, changes: item.license.changes
  }))) };
}

function nextYears(p) {
  const start = Calendar.civilFromDays(+p.count_start).year;
  const end = Calendar.civilFromDays(+p.count_end - 1).year;
  const today = new Date().getUTCFullYear();
  if (end - start > 400 || end < -799 || start > today) return null;
  const center = (start + end) / 2;
  const visible = [], adjacent = [];
  for (let y = -799; y <= today; y++) {
    const year = historic(y);
    const key = yearTitle(year);
    if (catalog.years.has(key)) {
      if (cache.has(key) && y >= start && y <= end) cache.get(key).used = Date.now();
      continue;
    }
    if (y >= start && y <= end) visible.push(year);
    else if (p.nearby && !hidden) adjacent.push(year);
  }
  const nearby = !visible.length;
  if (nearby && (!adjacent.length || used() >= BUDGET * 0.8)) return null;
  const years = (nearby ? adjacent : visible).sort((a, b) => Math.abs(a - center) - Math.abs(b - center)).slice(0, 5);
  return { nearby, years };
}

function background(p) {
  const status = { fetching: 0, prefetchCount: completed };
  if (!config.live || hidden) return status;
  const next = nextYears(p);
  if (!next) return status;
  if (retry > Date.now()) return { ...status, retryAfter: Math.ceil((retry - Date.now()) / 1000) };
  if (!downloading) {
    downloading = true;
    wiki.years(next.years).then(async pages => {
      if (!pages.length) throw new Error("No year pages returned");
      // Keep the dated records even when article metadata is unavailable.
      await wiki.linkYears(pages, catalog.entities).catch(() => {});
      save(pages);
    }).catch(() => { retry = Date.now() + 60000; }).finally(() => { downloading = false; });
  }
  return { ...status, nearby: next.nearby, fetching: next.nearby ? 0 : next.years.length };
}

async function discover(qid, share, signal) {
  if (!config.live || !qidPattern.test(qid)) throw new Error("Cannot load this subject");
  if (!catalog.subjects.has(qid)) {
    const page = await wiki.subject(qid, signal);
    if (page.events.length) save([page]);
  }
  if (cache.has(qid)) cache.get(qid).used = Date.now();
  const items = catalog.filter({ subject: qid });
  if (!items.length) return { count: 0 };
  if (share && config.queue && !signal?.aborted) void shareSubject(qid);
  return { count: items.length, event: items.length === 1 ? items[0].id : null,
    start: Math.min(...items.map(e => e.start)), end: Math.max(...items.map(e => e.end)) };
}

async function route({ path, q, share }, signal) {
  const [name, params] = path.slice(4).split("?");
  const p = Object.fromEntries(new URLSearchParams(params));
  if (name === "meta") return catalog.meta(config.live);
  if (name === "event") return detail(p.id);
  if (name === "suggest") return { items: config.live ? await wiki.suggest(q, signal) : [] };
  if (name === "discover") return discover(q, share, signal);
  if (name === "events") return { ...catalog.view(p), ...background(p) };
  return catalog.query(name, p);
}

let ready;
self.onmessage = async ({ data }) => {
  if (data.hidden !== undefined) {
    hidden = data.hidden;
    return;
  }
  if (data.cancel) return active.get(data.cancel)?.abort();
  const controller = new AbortController();
  const id = data.id;
  active.set(id, controller);
  try {
    if (!ready) ready = initialize().catch(error => { ready = null; throw error; });
    await ready;
    controller.signal.throwIfAborted();
    const result = await route(data, controller.signal);
    if (!controller.signal.aborted) postMessage({ id, result });
  } catch (error) {
    postMessage({ id, error: error.message });
  } finally {
    active.delete(id);
  }
};
