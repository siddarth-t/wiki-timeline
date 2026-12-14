const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const assert = require("node:assert/strict");
const { test } = require("node:test");

function load() {
  const elements = new Map();
  const context = {
    URLSearchParams,
    window: { matchMedia: () => ({ matches: false }) },
    location: { hash: "" },
    requestAnimationFrame() {},
    setTimeout() {},
    clearTimeout() {},
    document: {
      getElementById(id) {
        if (!elements.has(id)) elements.set(id, {
          handlers: {}, classList: { add() {}, remove() {} },
          addEventListener(name, fn) { this.handlers[name] = fn; },
          getBoundingClientRect: () => ({ left: 0, width: 800 }),
          setPointerCapture() {}, contains(target) { return target === this; },
        });
        return elements.get(id);
      },
      createElement: () => ({ getContext: () => ({ measureText: text => ({ width: text.length * 7 }) }) }),
    },
  };
  vm.createContext(context);
  const root = path.resolve(__dirname, "../web");
  for (const file of ["calendar.js", "periods.js", "app.js"]) {
    const code = fs.readFileSync(path.join(root, file), "utf8").replace("  start();", "  globalThis.app = { state, elements, renderDetail, attachOverviewHandlers, clampView, resizeViewEdge, renderOverview, setView, readHash, showTimelineEvent, filterQuery, periodChoices, groupPoints, layoutPoints, animateMarker, retireElement, reuseElement, elementCache }; ");
    vm.runInContext(code, context);
  }
  vm.runInContext("globalThis.periods = Periods;", context);
  return context;
}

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

test("close markers group into a zoom target while selected events stay accessible", () => {
  const { app } = load();
  app.state.viewSpan = 1e9;
  const items = [
    { x: 100, event: { id: "a", title: "A", start: 1000, end: 1010, score: 80 } },
    { x: 105, event: { id: "b", title: "B", start: 1200, end: 1210, score: 60 } },
    { x: 115, event: { id: "c", title: "C", start: 1400, end: 1410, score: 50 } },
  ];
  let groups = app.groupPoints(items);
  assert.equal(groups.length, 2);
  assert.equal(groups[0].event.zoomStart, 1000);
  assert.equal(groups[0].event.zoomEnd, 1211);
  assert.equal(groups[0].event.title, "A · +1");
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
