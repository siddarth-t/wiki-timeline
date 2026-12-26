const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const assert = require("node:assert/strict");
const { test } = require("node:test");

function load() {
  const elements = new Map();
  const context = {
    URLSearchParams, AbortController, AbortSignal,
    window: { matchMedia: () => ({ matches: false }) },
    location: { hash: "" },
    requestAnimationFrame() {},
    setTimeout() {},
    clearTimeout() {},
    document: {
      getElementById(id) {
        if (!elements.has(id)) elements.set(id, {
          handlers: {}, classList: { add() {}, remove() {} }, removeAttribute() {}, setAttribute() {},
          addEventListener(name, fn) { this.handlers[name] = fn; },
          getBoundingClientRect: () => ({ left: 0, width: 800 }),
          setPointerCapture() {}, contains(target) { return target === this; },
        });
        return elements.get(id);
      },
      createElement: () => ({ dataset: {}, style: { setProperty() {} }, getContext: () => ({ measureText: text => ({ width: text.length * 7 }) }) }),
    },
  };
  vm.createContext(context);
  const root = path.resolve(__dirname, "../web");
  for (const file of ["calendar.js", "periods.js", "app.js"]) {
    const code = fs.readFileSync(path.join(root, file), "utf8").replace("  start();", `  globalThis.app = {
      state, elements, renderDetail, attachOverviewHandlers, clampView, resizeViewEdge, renderOverview, setView,
      readHash, showTimelineEvent, filterQuery, periodChoices, groupPoints, layoutPoints, layoutSpans, animateMarker,
      retireElement, reuseElement, elementCache, Calendar, zoomToEvent, goToUnit, headingForView, facetOptionsHtml,
      renderAllEvents, closeSearchResults, updateSearchResults, namedViewRange, currentUnit, unitLabel, childrenOf, fetchEvents,
      canSuggest, discoverSubject, renderHistories, renderMarker, activateMarker, focusDate, cardWidth, attachPointerHandlers,
      markerDate, loadFilterLabels, refreshOverview, renderAxis, jumpOptionHtml
    };`);
    vm.runInContext(code, context);
  }
  vm.runInContext("globalThis.periods = Periods;", context);
  return context;
}

test("double-click zoom requires both presses to start on empty space", () => {
  const context = load(), { app } = context;
  context.window.matchMedia = () => ({ matches: true });
  Object.assign(app.state, { width: 800, viewStart: 0, viewSpan: 1000 });
  app.attachPointerHandlers();
  const stage = app.elements.stage;
  function click(target) {
    const e = { pointerId: 1, pointerType: "mouse", button: 0, clientX: 400, clientY: 50, target };
    stage.handlers.pointerdown(e);
    stage.handlers.pointerup({ ...e, type: "pointerup", target: stage });
  }
  const double = () => stage.handlers.dblclick({ target: stage, clientX: 400 });
  click({});
  click({});
  double();
  assert.equal(app.state.viewSpan, 1000);
  click({});
  click(stage);
  double();
  assert.equal(app.state.viewSpan, 1000);
  click(stage);
  click(stage);
  double();
  assert.equal(app.state.viewSpan, 400);
});

test("the four Explore views narrow from the universe to modern history", () => {
  const { app } = load();
  const html = fs.readFileSync(path.join(__dirname, "../web/index.html"), "utf8");
  const names = [...html.matchAll(/data-view="(\w+)"/g)].map(match => match[1]);
  assert.deepEqual(names, ["all", "earth", "human", "modern"]);
  const starts = names.map(name => app.namedViewRange(name)[0]);
  assert.ok(starts.every((day, i) => !i || day > starts[i - 1]));
  for (const name of ["earth", "modern"]) {
    const [start, end] = app.namedViewRange(name);
    assert.equal(end, app.state.maxDay);
    app.setView(start, end - start);
    assert.equal(app.unitLabel(app.currentUnit()), name === "modern" ? "Modern history" : "Earth & life");
  }
  const children = app.childrenOf(app.currentUnit());
  assert.equal(app.unitLabel(children[0]), "1800s");
  assert.ok(children.at(-1).end >= app.state.maxDay);
});

test("background downloads poll only when enabled and visible", async () => {
  const context = load();
  const { app } = context;
  app.elements.loadNearby.checked = true;
  const calls = [], delays = [];
  context.setTimeout = (_, ms) => { delays.push(ms); return ms; };
  context.clearTimeout = id => {
    const index = delays.indexOf(id);
    if (index !== -1) delays.splice(index, 1);
  };
  context.fetch = async url => {
    calls.push(url);
    return { ok: true, json: async () => ({ fetching: 0, nearby: url.includes("nearby=1"), prefetchCount: 0 }) };
  };
  await app.fetchEvents();
  assert.match(calls[0], /nearby=1/);
  assert.equal(app.state.fetching, 0);
  assert.deepEqual(delays, [12000]);
  context.document.hidden = true;
  await app.fetchEvents();
  assert.doesNotMatch(calls[1], /nearby/);
  context.document.hidden = false;
  app.state.loaded = null;
  app.elements.loadNearby.checked = false;
  await app.fetchEvents();
  assert.doesNotMatch(calls[2], /nearby/);
  assert.equal(delays.length, 1);
});

test("a vertical pinch becomes a pan after one finger lifts and cancels cleanly", () => {
  const { app } = load();
  Object.assign(app.state, { width: 800, viewStart: 0, viewSpan: 1000 });
  app.attachPointerHandlers();
  const touch = (type, pointerId, clientX, clientY) => app.elements.stage.handlers[type]({
    pointerType: "touch", type, pointerId, clientX, clientY, target: {},
  });
  touch("pointerdown", 1, 400, 0);
  touch("pointerdown", 2, 400, 100);
  touch("pointermove", 2, 400, 200);
  assert.equal(app.state.viewSpan, 500);
  assert.equal(app.state.viewStart, 250);
  touch("pointerup", 2, 400, 200);
  touch("pointermove", 1, 560, 0);
  assert.equal(app.state.viewStart, 150);
  touch("pointercancel", 1, 560, 0);
  touch("pointermove", 1, 100, 0);
  assert.equal(app.state.viewStart, 150);
});

test("a stalled request preserves saved results, retries, and recovers", async () => {
  const context = load();
  const { app } = context;
  const timers = new Map();
  context.setTimeout = (fn, ms) => { timers.set(ms, fn); return ms; };
  context.clearTimeout = ms => timers.delete(ms);
  app.state.points = ["saved"];
  context.fetch = (_, { signal }) => new Promise((_, reject) => {
    signal.addEventListener("abort", () => reject(signal.reason));
  });
  const stalled = app.fetchEvents();
  timers.get(15000)();
  await stalled;
  assert.equal(app.state.loadError, "timeout");
  assert.deepEqual(app.state.points, ["saved"]);
  app.state.hasMeta = true;
  context.fetch = async () => ({ ok: true, json: async () => ({ points: ["new"], spans: [], fetching: 0 }) });
  await timers.get(3000)();
  assert.equal(app.state.loadError, null);
  assert.equal(app.state.failures, 0);
  assert.deepEqual(app.state.points, ["new"]);
});

test("a late response cannot replace a newly selected period", async () => {
  const context = load();
  const { app } = context;
  app.state.points = ["saved"];
  context.fetch = async () => ({ ok: true, json: async () => ({ points: ["stale"] }) });
  const pending = app.fetchEvents();
  app.setView(100, 900);
  await pending;
  assert.deepEqual(app.state.points, ["saved"]);
});

test("a small phone fits both ends of the timeline without overlapping labels", () => {
  const { app } = load();
  Object.assign(app.state, { width: 288, height: 200, viewStart: 0, viewSpan: 1000,
    points: [20, 990].map(start => ({ id: String(start), start, title: "A long event title", date: "1970", score: 50 })) });
  const { placed, axisTop } = app.layoutPoints(8);
  assert.equal(placed.length, 2);
  assert.ok(placed.every(item => item.top >= 8 && item.top + 64 < axisTop));
  assert.ok(placed[0].left + placed[0].width < placed[1].left);
});

test("ambiguous names show distinct descriptions and corrections are explicit", () => {
  const { app } = load();
  app.elements.searchInput.value = "mercury";
  const html = app.facetOptionsHtml({ people: [], periods: [], events: [], parents: [], topics: [],
    alternatives: ["Mercury & Co"], discover: ["planet", "chemical element"].map((detail, i) =>
      ({ type: "discover", value: "Q" + i, label: "Mercury", detail })) });
  assert.match(html, /planet/);
  assert.match(html, /chemical element/);
  assert.match(html, /data-correction="Mercury &amp; Co"/);
});

test("merged Wikipedia text keeps the author link, revision, license and changes", () => {
  const { app } = load();
  const html = app.renderDetail({
    title: "Test", date: "1970", license: { name: "" }, parents: [], people: [], topics: [], related: [],
    alsoDescribed: [{
      text: "Alternate text", sourceName: "Wikipedia: 1970", source: "https://en.wikipedia.org/wiki/1970",
      permanent: "https://en.wikipedia.org/w/index.php?oldid=10", revision: 10,
      authorsUrl: "https://en.wikipedia.org/wiki/1970?action=history",
      license: "CC-BY-SA-4.0", licenseUrl: "https://creativecommons.org/licenses/by-sa/4.0/",
      changes: "Wiki markup removed.",
    }],
  });
  for (const text of ["action=history", "oldid=10", "by-sa/4.0/", "Wiki markup removed."]) assert.ok(html.includes(text));
});

test("period catalog has valid sources, dates, and nested geological boundaries", () => {
  const { periods } = load();
  assert.equal(new Set(periods.items.map(item => item.id)).size, periods.items.length);
  for (const item of periods.items) {
    assert.ok(Number.isFinite(item.start) && item.end > item.start, item.id);
    assert.ok(item.source.url.startsWith("https://"), item.id);
    if (item.parent) {
      const parent = periods.items.find(other => other.id === item.parent);
      assert.ok(parent && parent.start <= item.start && parent.end >= item.end, item.id);
      assert.equal(parent.rank + 1, item.rank);
    }
  }
  for (const mode of Object.keys(periods.modes).filter(mode => mode !== "calendar")) assert.ok(periods.catalogue(mode).length);
});

test("geological context finds Carboniferous and its real ancestors", () => {
  const { periods } = load();
  const period = periods.items.find(item => item.id === "carboniferous");
  const context = periods.context("geological", [], period.start, period.end - period.start);
  assert.equal(context.focus.id, "carboniferous");
  assert.deepEqual(Array.from(context.parents, item => item.id), ["phanerozoic", "paleozoic"]);
  assert.equal(context.rank, 3);
});

test("overlapping dynasties get distinct lanes without inventing a sequence", () => {
  const { periods } = load();
  const pool = periods.catalogue("dynasties", ["China"]);
  const first = Math.min(...pool.map(item => item.start));
  const rows = periods.rows(pool, first, Math.max(...pool.map(item => item.end)) - first);
  assert.equal(rows.length, 1);
  assert.ok(rows[0].lanes.length > 1);
  for (const lane of rows[0].lanes) for (let i = 1; i < lane.length; i++) assert.ok(lane[i - 1].end <= lane[i].start);
  assert.ok(periods.rows(periods.catalogue("dynasties"), first, 2e6).length > 1);
});

test("organization is preserved in links and does not become an event filter", () => {
  const context = load();
  context.location.hash = "#start=-10000&span=1000&organize=dynasties&regions=China&section=dynasties-china-ming-dynasty&topic=War+%26+conflict";
  const saved = context.app.readHash();
  assert.equal(saved.organization, "dynasties");
  assert.deepEqual(Array.from(saved.regions), ["China"]);
  assert.equal(saved.periodFocus, "dynasties-china-ming-dynasty");
  Object.assign(context.app.state, saved);
  assert.equal(context.app.filterQuery().toString(), "topic=War+%26+conflict");
  context.location.hash = "#organize=invalid&regions=Unknown&section=invalid&level=50";
  const invalid = context.app.readHash();
  assert.equal(invalid.organization, "calendar");
  assert.equal(invalid.regions.length, 0);
  assert.equal(invalid.periodFocus, null);
  assert.equal(invalid.periodLevel, "auto");
});

test("period navigation suppresses duplicate period labels but keeps duration events", () => {
  const { app } = load();
  app.state.organization = "geological";
  assert.equal(app.showTimelineEvent({ id: "wikidata:Q75507:span", title: "Paleozoic" }), false);
  assert.equal(app.showTimelineEvent({ id: "wikidata:Q362:span", title: "World War II" }), true);
  app.state.organization = "calendar";
  assert.equal(app.showTimelineEvent({ id: "wikidata:Q75507:span", title: "Paleozoic" }), true);
});

test("overview edges resize independently, cannot cross, and the middle pans", () => {
  const { app } = load();
  app.attachOverviewHandlers();
  const handlers = app.elements.overview.handlers;
  function reset() {
    Object.assign(app.state, { viewStart: 2000, viewSpan: 1000, minDay: -1e6, maxDay: 1e6, overview: { start: 0, end: 8000 } });
  }
  function drag(edge, from, to) {
    reset();
    const target = edge ? { closest: () => ({ dataset: { edge } }) } : app.elements.overviewWindow;
    target.closest ||= () => null;
    handlers.pointerdown({ clientX: from, target, button: 0, pointerType: "mouse", pointerId: 1 });
    handlers.pointermove({ clientX: to, pointerId: 1 });
    handlers.pointerup({ pointerId: 1 });
    return [app.state.viewStart, app.state.viewSpan];
  }
  assert.deepEqual(drag("start", 200, 100), [1000, 2000]);
  assert.deepEqual(drag("end", 300, 400), [2000, 2000]);
  assert.deepEqual(drag("start", 200, 400), [2999, 1]);
  assert.deepEqual(drag("end", 300, 100), [2000, 1]);
  assert.deepEqual(drag(null, 250, 350), [3000, 1000]);
  reset();
  let prevented = false;
  handlers.keydown({ key: "ArrowLeft", target: { dataset: { edge: "start" } }, preventDefault() { prevented = true; } });
  assert.equal(app.state.viewStart + app.state.viewSpan, 3000);
  assert.equal(app.state.viewStart, 1900);
  assert.ok(prevented);
});


test("the full overview has no hidden padding or dead travel at either end", () => {
  const { app } = load();
  const { state, elements } = app;
  const minDay = -13.787e9 * 365.2425;
  const maxDay = 20820;
  Object.assign(state, { minDay, maxDay });
  elements.overviewWindow.style = {};
  app.attachOverviewHandlers();
  const handlers = elements.overview.handlers;
  for (const edge of ["start", "end"]) {
    app.setView(-15e9 * 365.2425, 16e9 * 365.2425);
    app.renderOverview();
    assert.equal(state.viewStart, minDay);
    assert.equal(state.viewSpan, maxDay - minDay);
    const from = edge === "start" ? 0 : 800;
    const target = { closest: () => ({ dataset: { edge } }) };
    handlers.pointerdown({ pointerId: 1, clientX: from, target });
    handlers.pointermove({ pointerId: 2, clientX: 400 });
    assert.equal(state.viewSpan, maxDay - minDay);
    handlers.pointermove({ pointerId: 1, clientX: from ? 790 : 10 });
    app.renderOverview();
    assert.ok(Math.abs(parseFloat(elements.overviewWindow.style.width) - 98.75) < 1e-8);
    if (from) assert.equal(state.viewStart, minDay);
    else assert.equal(state.viewStart + state.viewSpan, maxDay);
    handlers.pointermove({ pointerId: 1, clientX: from ? 900 : -100 });
    handlers.lostpointercapture({ pointerId: 1 });
    assert.equal(state.overviewDragging, false);
    assert.equal(state.viewStart, minDay);
    assert.equal(state.viewSpan, maxDay - minDay);
  }
});

test("future padding cannot prevent the left handle reaching the first event", () => {
  const { app } = load();
  const unit = 1e9 * 365.2425;
  Object.assign(app.state, { minDay: -13.787 * unit, maxDay: 0 });
  app.setView(-11 * unit, 14 * unit);
  assert.equal(app.state.viewStart, app.state.minDay);
  app.setView(-10 * unit, 13 * unit);
  assert.equal(app.state.viewStart + app.state.viewSpan, 0);
  app.resizeViewEdge("start", -16 * unit);
  assert.equal(app.state.viewStart, app.state.minDay);
  assert.equal(app.state.viewStart + app.state.viewSpan, 0);
  app.resizeViewEdge("end", 2 * unit);
  assert.equal(app.state.viewStart, app.state.minDay);
});

test("detail levels round-trip through links and ignore invalid input", () => {
  const { app, location } = load();
  for (const [value, expected] of [["0", 0], ["4", 4], ["8", 2], ["", 2], ["-1", 2]]) {
    location.hash = "#detail=" + value;
    assert.equal(app.readHash().detail, expected);
  }
});

test("marker labels fit the layout and keep full text on hover after a live refresh", () => {
  const { app } = load();
  const event = { id: "launch", date: "July 1969", title: "Apollo 11 is launched from Kennedy Space Center",
    label: "Launch of Apollo 11", preview: "Apollo 11 is launched from Kennedy Space Center in Florida." };
  assert.ok(app.cardWidth(event, false) < app.cardWidth({ ...event, label: null }, false));
  const layer = { appendChild() {} };
  app.elements.pointLayer = app.elements.spanLayer = layer;
  for (const span of [false, true]) {
    const marker = app.renderMarker(event, span);
    assert.ok(marker.innerHTML.includes(event.label));
    assert.ok(marker.title.includes(event.preview));
    const updated = app.renderMarker({ ...event, label: "Launch <updated>" }, span);
    assert.equal(updated, marker);
    assert.ok(updated.innerHTML.includes("Launch &lt;updated&gt;"));
  }
});

test("close markers cycle through real events without changing the view", () => {
  const { app } = load();
  app.state.viewSpan = 1e9;
  const items = [
    { x: 100, event: { id: "a", title: "A", label: "Short", start: 1000, end: 1010, score: 80 } },
    { x: 105, event: { id: "b", title: "B", start: 1200, end: 1210, score: 60 } },
    { x: 115, event: { id: "c", title: "C", start: 1400, end: 1410, score: 50 } },
  ];
  let groups = app.groupPoints(items);
  assert.equal(groups.length, 2);
  const marker = { dataset: { eventId: "a" }, member: items[0].event };
  const next = { dataset: { action: "next" }, closest: () => marker };
  app.activateMarker(next);
  groups = app.groupPoints(items);
  assert.equal(groups[0].event.index, 1);
  assert.equal(app.state.clusters.get("a").current, "b");
  app.activateMarker(next);
  assert.equal(app.groupPoints(items)[0].event.index, 0);
  assert.equal(app.state.viewSpan, 1e9);
  assert.equal(groups[0].event.groupCount, 2);
  assert.equal(groups[0].event.title, "A");
  assert.equal(groups[0].event.label, "Short");
  app.state.selectedId = "b";
  groups = app.groupPoints(items);
  assert.ok(groups.some(item => item.event.id === "b"));
  app.state.viewSpan = 1;
  assert.equal(app.groupPoints(items).length, 3);
});

test("cached lanes cannot displace a newly higher-ranked label", () => {
  const { app } = load();
  Object.assign(app.state, { width: 800, height: 150, viewStart: 0, viewSpan: 1000,
    points: [{ id: "low", title: "Low", date: "Date", start: 500, score: 10 },
      { id: "high", title: "High", date: "Date", start: 520, score: 90 }] });
  app.state.cardLanes.set("low", 0);
  const result = app.layoutPoints(8);
  assert.equal(result.placed.length, 1);
  assert.equal(result.placed[0].event.id, "high");
});

test("marker exit reverses an active entrance and reentry cancels removal", () => {
  const { app } = load();
  let removed = false;
  const element = { dataset: {}, remove() { removed = true; }, animate(frames, options) {
    this.frames = frames;
    return { playState: "running", reversals: 0, reverse() { this.reversals++; }, cancel() {} };
  } };
  app.reuseElement("marker", () => element);
  app.animateMarker(element, 180);
  assert.equal(element.frames[0].translate, "0 180px");
  app.retireElement("marker", element);
  assert.equal(element.motion.reversals, 1);
  assert.equal(element.inert, true);
  app.reuseElement("marker", () => { throw Error("must reuse"); });
  assert.equal(element.motion.reversals, 2);
  element.motion.onfinish();
  assert.equal(removed, false);
  assert.equal(element.inert, false);
  app.retireElement("marker", element);
  element.motion.onfinish();
  assert.equal(removed, true);
  assert.equal(app.elementCache.has("marker"), false);
});

test("reduced motion skips marker travel and removes retired markers immediately", () => {
  const context = load();
  context.window.matchMedia = () => ({ matches: true });
  const { app } = context;
  let removed = false;
  const element = { dataset: {}, remove() { removed = true; }, animate() { throw Error("unexpected animation"); } };
  app.reuseElement("marker", () => element);
  app.animateMarker(element, 180);
  app.retireElement("marker", element);
  assert.equal(removed, true);
});


test("period picker searches names and respects the selected regions", () => {
  const { app } = load();
  app.state.organization = "geological";
  const matches = app.periodChoices("  CARBONIFEROUS  ");
  assert.ok(matches.some(item => item.id === "carboniferous"));
  assert.ok(matches.length < app.periodChoices("").length);
  assert.equal(app.periodChoices("no-such-period").length, 0);
  app.state.organization = "dynasties";
  app.state.regions = ["China"];
  assert.ok(app.periodChoices("ming").length);
  assert.ok(app.periodChoices("").every(item => item.region === "China"));
  assert.equal(app.periodChoices("tudor").length, 0);
});

test("calendar search rejects impossible days and malformed ages", () => {
  const { Calendar } = load().app;
  for (const text of ["31 April 2020", "1900-02-29", "-0", ". million", "1.2.3 billion"]) {
    assert.equal(Calendar.parseJump(text), null, text);
  }
  assert.ok(Calendar.parseJump("2000-02-29"));
  assert.ok(Calendar.parseJump("13.8 billion years ago"));
});

test("calendar jumps use the exact year, month or day, including leap years and BCE", () => {
  const { app } = load();
  const { Calendar } = app;
  for (const [query, year, month, day, length] of [
    ["1945", 1945, 1, 1, 365], ["2000", 2000, 1, 1, 366], ["1 BCE", 0, 1, 1, 366],
    ["February 2000", 2000, 2, 1, 29], ["December 1945", 1945, 12, 1, 31], ["7 May 1945", 1945, 5, 7, 1],
  ]) {
    const target = Calendar.parseJump(query);
    assert.equal(target.spanDays, length);
    assert.equal(target.day - target.spanDays / 2, Calendar.daysFromCivil(year, month, day));
  }
});

test("one-day navigation excludes the following day, and ancient searches keep context", () => {
  const { app, window } = load();
  window.matchMedia = () => ({ matches: true });
  app.goToUnit({ start: 0, end: 1 });
  assert.equal(app.headingForView(), "1 January 1970");
  app.zoomToEvent(0, 0);
  assert.equal(app.state.viewSpan, 21);
  const day = app.Calendar.daysFromCivil(-5000000000, 1, 1);
  app.zoomToEvent(day, day + 364);
  assert.ok(app.state.viewSpan > 1e8 * app.Calendar.DAYS_PER_YEAR);
  assert.ok(app.state.viewStart < day && app.state.viewStart + app.state.viewSpan > day);
});

test("short spans get readable flags and the selected event wins a crowded lane", () => {
  const { app } = load();
  const span = { start: 200, end: 209, id: "short", score: 1, title: "Short span", date: "Date" };
  Object.assign(app.state, { width: 800, height: 150, viewStart: 0, viewSpan: 1000, selectedId: span.id,
    spans: [span], points: [{ ...span, id: "other", score: 99 }, { ...span, id: "next", start: 1000 }] });
  const layout = app.layoutSpans();
  assert.equal(layout.compact.length, 1);
  const points = app.layoutPoints(8, layout.compact);
  assert.equal(points.placed[0].event.id, span.id);
  assert.equal(points.unplaced.length, 1);
});

test("country lookup finds a generated history or its country name", () => {
  const { app } = load();
  app.state.histories = [{ name: "American history", country: "United States" },
    { name: "History of Peru", country: "Peru" }];
  app.elements.countrySearch.value = "states";
  app.renderHistories();
  assert.match(app.elements.histories.innerHTML, /American history/);
  assert.doesNotMatch(app.elements.histories.innerHTML, /Peru/);
  app.elements.countrySearch.value = "peru";
  app.renderHistories();
  assert.match(app.elements.histories.innerHTML, /History of Peru/);
});

test("live suggestions wait for text and respect local-only settings", () => {
  const { app } = load();
  app.elements.liveSearch.checked = true;
  assert.equal(app.canSuggest("Ada Lovelace"), false);
  app.state.online = true;
  for (const q of ["ad", "1843", "4 June 1942", "test@example.org", "https://example.org"]) {
    assert.equal(app.canSuggest(q), false);
  }
  assert.equal(app.canSuggest("Ada Lovelace"), true);
  app.elements.liveSearch.checked = false;
  assert.equal(app.canSuggest("Ada Lovelace"), false);
});

test("closing a live search prevents a late import from replacing the view", async () => {
  const context = load();
  const { app } = context;
  app.elements.searchResults.querySelectorAll = () => [];
  app.elements.searchResults.querySelector = () => null;
  context.fetch = async () => ({ ok: true, json: async () => ({ count: 2, start: 0, end: 200 }) });
  const pending = app.discoverSubject("Q123", "Example");
  app.closeSearchResults();
  await pending;
  assert.equal(app.state.filters.subject, undefined);
  assert.equal(app.elements.searchResults.hidden, true);
});

test("online matches keep the broad topic first and escape descriptions", () => {
  const { app } = load();
  app.elements.searchInput.value = "america";
  const html = app.facetOptionsHtml({ parents: [], people: [], events: [], periods: [],
    topics: [{ type: "history", label: "American history", count: 12 }],
    discover: [{ type: "discover", value: "Q123", label: "America", detail: "<movie>" }] });
  assert.ok(html.indexOf("American history") < html.indexOf("From Wikidata"));
  assert.ok(html.includes("&lt;movie&gt;") && html.includes("Load dates"));
});

test("closing search discards outstanding results", async () => {
  const context = load();
  const { app } = context;
  app.elements.searchInput = { value: "moon", setAttribute() {}, removeAttribute() {} };
  context.fetch = async () => ({ ok: true, json: async () => ({}) });
  const pending = app.updateSearchResults();
  app.closeSearchResults();
  await pending;
  assert.equal(app.elements.searchResults.hidden, true);
  assert.equal(app.elements.searchResults.innerHTML, undefined);
});

test("search escapes titles and ranks exact matches ahead of related results", () => {
  const { app } = load();
  app.elements.searchInput.value = "a & b";
  const html = app.facetOptionsHtml({ parents: [], people: [], topics: [{ type: "topic", label: "A & B topics", count: 1 }],
    periods: [], events: [{ type: "event", label: "A & B", value: "x", detail: "<date>", start: 0, end: 1 }] });
  assert.ok(html.indexOf("Events") < html.indexOf("Topics"));
  assert.ok(html.includes("A &amp; B") && html.includes("&lt;date&gt;"));
  assert.ok(html.includes('data-start="0"'));
});

test("search suggests country history before individual conflicts without repeating the same war", () => {
  const { app } = load();
  const war = { label: "American Civil War", start: 1, end: 2 };
  const data = {
    topics: [{ type: "history", label: "American history", value: "American history", count: 120 }],
    parents: [{ ...war, type: "parent", value: "Q1", count: 20 }], people: [],
    periods: [{ ...war, type: "period", value: "1" }], events: [{ ...war, type: "event", value: "1" }],
  };
  app.elements.searchInput.value = "america";
  const html = app.facetOptionsHtml(data);
  assert.ok(html.indexOf("American history") < html.indexOf("American Civil War"));
  assert.equal((html.match(/data-label="American Civil War"/g) || []).length, 1);
  assert.ok(html.includes('data-filter-type="history"'));
  app.elements.searchInput.value = "American Civil War";
  assert.ok(app.facetOptionsHtml(data).indexOf("Larger events") < app.facetOptionsHtml(data).indexOf("History by country"));
});

test("country and subject filters survive a shared link together", () => {
  const context = load();
  context.location.hash = "#history=American+history&topic=War+%26+conflict";
  context.app.state.filters = context.app.readHash().filters;
  assert.equal(context.app.filterQuery().toString(), "history=American+history&topic=War+%26+conflict");
});

test("changing the period resets list pagination and ignores a stale response", async () => {
  const context = load();
  const { app } = context;
  app.elements.listSearch.value = "Apollo";
  let callback;
  context.setTimeout = (fn) => { callback = fn; };
  context.fetch = async () => ({ ok: true, json: async () => ({ items: [], total: 0 }) });
  app.renderAllEvents();
  const first = callback();
  app.state.listOffset = 50;
  app.state.viewStart = 200;
  app.renderAllEvents();
  await first;
  assert.equal(app.state.listOffset, 0);
  assert.match(app.elements.eventListItems.innerHTML, /Loading/);
  await callback();
  assert.match(app.elements.eventListItems.innerHTML, /No matching/);
});

test("group counts stay separate from labels and update on the same marker", () => {
  const context = load();
  const { app } = context;
  app.elements.pointLayer = { appendChild() {} };
  const create = context.document.createElement;
  context.document.createElement = () => ({ ...create(), setAttribute(key, value) { this[key] = value; } });
  const item = { id: "group", kind: "cluster", title: "A & B", date: "20 July 1969", groupCount: 4 };
  app.state.viewSpan = 365250;
  const marker = app.renderMarker(item, false);
  assert.match(marker.innerHTML, /flag-count">1\/4</);
  assert.match(marker.innerHTML, /flag-title">A &amp; B</);
  assert.match(marker.innerHTML, /Next event, 1 of 4/);
  assert.equal(app.markerDate(item), "1969");
  app.renderMarker({ ...item, groupCount: 2 }, false);
  assert.match(marker.innerHTML, /flag-count">1\/2</);
  app.state.viewSpan = 365;
  assert.equal(app.markerDate(item), "20 July 1969");
});

test("a late filter label cannot rename a newer selection", async () => {
  const context = load();
  const { app } = context;
  context.document.querySelectorAll = () => [];
  app.state.filters = { person: "Q1" };
  context.fetch = async () => ({ ok: true, json: async () => ({ label: "Old name" }) });
  const pending = app.loadFilterLabels();
  app.state.filters.person = "Q2";
  app.state.filterLabels.person = "New name";
  await pending;
  assert.equal(app.state.filterLabels.person, "New name");
  assert.doesNotMatch(app.elements.activeFilters.innerHTML, /Old name/);
});

test("a density response cannot overwrite a newer range with the same start", async () => {
  const context = load();
  const { app } = context;
  let run;
  context.setTimeout = fn => { run = fn; };
  context.fetch = async () => ({ ok: true, json: async () => ({ counts: [1, 3] }) });
  Object.assign(app.state, { minDay: 0, maxDay: 10000, viewStart: 0, viewSpan: 100 });
  app.refreshOverview();
  const pending = run();
  app.state.viewSpan = 10;
  app.refreshOverview();
  await pending;
  assert.equal(app.elements.overviewChart.innerHTML, "");
  await run();
  assert.match(app.elements.overviewChart.innerHTML, /<path/);
});

test("today is a one-day local jump and never a live suggestion", () => {
  const { app } = load();
  app.state.online = true;
  app.elements.liveSearch.checked = true;
  assert.equal(app.canSuggest("Today"), false);
  const html = app.jumpOptionHtml("today");
  assert.ok(html.includes(`data-jump-day="${app.state.maxDay - 0.5}"`));
  assert.ok(html.includes('data-jump-span="1"'));
});

test("axis labels have room on both sides on a phone", () => {
  const { app } = load();
  const start = app.Calendar.daysFromCivil(-2000000000, 1, 1);
  Object.assign(app.state, { width: 300, viewStart: start, viewSpan: -start });
  let right = 0;
  const labels = app.renderAxis().filter(part => part.includes("tick-label"));
  assert.ok(labels.length);
  for (const label of labels) {
    const [, x, text] = label.match(/left:([\d.]+)px">([^<]+)</);
    const half = text.length * 3.5;
    assert.ok(Number(x) - half >= right);
    right = Number(x) + half;
    assert.ok(right <= app.state.width);
  }
});

test("a failed request from a previous view does not show an error in the next one", async () => {
  const context = load();
  const { app } = context;
  context.fetch = async () => { throw new Error("stale"); };
  const pending = app.fetchEvents();
  app.state.detail = 4;
  await pending;
  assert.equal(app.state.loadError, null);
  assert.equal(app.state.inFlight, null);
});

test("date actions fit inclusive ranges and center points using filtered neighboring dates", async () => {
  const context = load();
  const { app } = context;
  context.window.matchMedia = () => ({ matches: true });
  app.state.filters = { topic: "science" };
  await app.focusDate({ start: 100, end: 119, span: true });
  assert.equal(app.state.viewStart, 100);
  assert.equal(app.state.viewSpan, 20);
  let request;
  context.fetch = async url => {
    request = url;
    const counts = Array(25).fill(0);
    counts[12] = 200;
    counts[10] = counts[14] = 4;
    return { ok: true, json: async () => ({ counts }) };
  };
  await app.focusDate({ start: 2000 });
  assert.match(request, /topic=science/);
  assert.equal(app.state.viewStart + app.state.viewSpan / 2, 2000);
  assert.equal(app.state.viewSpan, 28);
  await app.focusDate({ start: -100000000 });
  assert.ok(app.state.viewSpan > 100000);
  const pending = app.focusDate({ start: 2000 });
  app.setView(123, 10);
  await pending;
  assert.equal(app.state.viewStart, 123);
});
