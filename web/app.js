(() => {
  const DAYS_PER_YEAR = Calendar.DAYS_PER_YEAR;
  const MIN_VIEW_DAYS = 1;
  const MAX_VIEW_DAYS = 16e9 * DAYS_PER_YEAR;
  const AXIS_HEIGHT = 56;
  const SPAN_LANE_HEIGHT = 26;
  const SPAN_LAYER_TOP = 10;
  const CARD_HEIGHT = 40;
  const CARD_LANE_HEIGHT = 47;
  const CARD_GAP = 6;
  const MAX_CARD_WIDTH = 240;
  const MIN_CARD_WIDTH = 80;
  const BUCKET_PIXELS = 115;
  const LIVE_REFRESH_MS = 3000;
  const TICK_SPACING = 110;
  const FILTER_TYPES = ["parent", "person", "topic", "period"];
  const FILTER_TYPE_NAMES = { parent: "Part of", person: "Person", topic: "Topic", period: "Period" };
  const TOPIC_COLOR_VARIABLES = {
    "War & conflict": "--topic-war",
    "Space & astronomy": "--topic-space",
    "Earth & life": "--topic-earth",
    "Disasters & disease": "--topic-disaster",
    "Politics & government": "--topic-politics",
    "Empires & eras": "--topic-eras",
    "Science & technology": "--topic-science",
    "Religion": "--topic-religion",
    "Economy": "--topic-economy",
    "Culture & arts": "--topic-culture",
    "Sports": "--topic-sports",
    "Lives": "--topic-lives",
  };

  const elements = {
    stage: document.getElementById("stage"),
    spanLayer: document.getElementById("span-layer"),
    pointLayer: document.getElementById("point-layer"),
    axis: document.getElementById("axis"),
    emptyMessage: document.getElementById("empty-message"),
    summary: document.getElementById("dataset-summary"),
    viewRange: document.getElementById("view-range"),
    inViewCount: document.getElementById("in-view-count"),
    loading: document.getElementById("loading-indicator"),
    jumpForm: document.getElementById("jump-form"),
    jumpInput: document.getElementById("jump-input"),
    filterInput: document.getElementById("filter-input"),
    filterResults: document.getElementById("filter-results"),
    activeFilters: document.getElementById("active-filters"),
    detailPanel: document.getElementById("detail-panel"),
    detailContent: document.getElementById("detail-content"),
    detailClose: document.getElementById("detail-close"),
    syncStatus: document.getElementById("sync-status"),
  };

  const state = {
    viewStart: 0,
    viewSpan: 365,
    width: 1,
    height: 1,
    minDay: Calendar.daysFromCivil(-13800000000, 1, 1),
    maxDay: Calendar.daysFromCivil(Calendar.PRESENT_YEAR + 1, 1, 1),
    filters: {},
    filterLabels: {},
    points: [],
    spans: [],
    inView: null,
    loaded: null,
    requestSerial: 0,
    inFlight: null,
    loadError: null,
    fetching: 0,
    fetchTimer: null,
    hashTimer: null,
    renderQueued: false,
    selectedId: null,
    meta: null,
    animation: null,
    facetSerial: 0,
    facetTimer: null,
    activeOption: -1,
  };

  const elementCache = new Map();
  const measureContext = document.createElement("canvas").getContext("2d");
  const widthCache = new Map();

  function escapeHtml(text) {
    return String(text ?? "").replace(/[&<>"']/g, (character) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[character]);
  }

  function topicColor(topic) {
    return `var(${TOPIC_COLOR_VARIABLES[topic] || "--topic-other"})`;
  }

  function textWidth(text, font) {
    const key = `${font}|${text}`;
    if (!widthCache.has(key)) {
      measureContext.font = font;
      widthCache.set(key, measureContext.measureText(text).width);
    }
    return widthCache.get(key);
  }

  function cardWidth(event) {
    const titleWidth = textWidth(event.title, "600 12.5px system-ui, -apple-system, 'Segoe UI', Roboto, sans-serif");
    const dateWidth = textWidth(event.date, "11.5px system-ui, -apple-system, 'Segoe UI', Roboto, sans-serif");
    return Math.max(MIN_CARD_WIDTH, Math.min(MAX_CARD_WIDTH, Math.ceil(Math.max(titleWidth, dateWidth)) + 22));
  }

  function dayToX(day) {
    return ((day - state.viewStart) / state.viewSpan) * state.width;
  }

  function xToDay(x) {
    return state.viewStart + (x / state.width) * state.viewSpan;
  }

  function clampView(start, span) {
    const clampedSpan = Math.min(MAX_VIEW_DAYS, Math.max(MIN_VIEW_DAYS, span));
    const lowest = state.minDay - clampedSpan * 0.25;
    const highest = state.maxDay + clampedSpan * 0.25 - clampedSpan;
    const clampedStart = highest < lowest ? (lowest + highest) / 2 : Math.min(highest, Math.max(lowest, start));
    return { start: clampedStart, span: clampedSpan };
  }

  function setView(start, span) {
    const view = clampView(start, span);
    state.viewStart = view.start;
    state.viewSpan = view.span;
    scheduleRender();
    scheduleFetch();
    scheduleHashUpdate();
  }

  function zoomAround(x, factor) {
    const anchorDay = xToDay(x);
    const newSpan = Math.min(MAX_VIEW_DAYS, Math.max(MIN_VIEW_DAYS, state.viewSpan * factor));
    setView(anchorDay - (x / state.width) * newSpan, newSpan);
  }

  function animateTo(targetStart, targetSpan, duration = 550) {
    const target = clampView(targetStart, targetSpan);
    const fromCenter = state.viewStart + state.viewSpan / 2;
    const toCenter = target.start + target.span / 2;
    const fromLogSpan = Math.log(state.viewSpan);
    const toLogSpan = Math.log(target.span);
    const startedAt = performance.now();
    const token = {};
    state.animation = token;
    function step(now) {
      if (state.animation !== token) return;
      const progress = Math.min(1, (now - startedAt) / duration);
      const eased = progress < 0.5 ? 2 * progress * progress : 1 - (-2 * progress + 2) ** 2 / 2;
      const span = Math.exp(fromLogSpan + (toLogSpan - fromLogSpan) * eased);
      const centerWeight = Math.abs(toLogSpan - fromLogSpan) > 2 ? eased ** 0.35 : eased;
      const center = fromCenter + (toCenter - fromCenter) * centerWeight;
      setView(center - span / 2, span);
      if (progress < 1) {
        requestAnimationFrame(step);
      } else {
        state.animation = null;
        scheduleFetch(true);
      }
    }
    requestAnimationFrame(step);
  }

  function showRange(startDay, endDay, padding = 0.08) {
    const length = Math.max(endDay - startDay, 1);
    const span = length * (1 + padding * 2);
    animateTo(startDay - length * padding, span);
  }

  function stopAnimation() {
    state.animation = null;
  }

  function scheduleRender() {
    if (state.renderQueued) return;
    state.renderQueued = true;
    requestAnimationFrame(() => {
      state.renderQueued = false;
      render();
    });
  }

  function reuseElement(key, create) {
    let element = elementCache.get(key);
    if (!element) {
      element = create();
      elementCache.set(key, element);
    }
    element.dataset.frame = "current";
    return element;
  }

  function renderAxis() {
    const { ticks } = Calendar.ticks(state.viewStart, state.viewStart + state.viewSpan, state.viewSpan / state.width, TICK_SPACING);
    const parts = [];
    for (const tick of ticks) {
      const x = dayToX(tick.day);
      if (x < -60 || x > state.width + 60) continue;
      const majorClass = tick.major ? " major" : "";
      parts.push(`<div class="tick${majorClass}" style="left:${x.toFixed(1)}px"></div>`);
      parts.push(`<div class="tick-label${majorClass}" style="left:${x.toFixed(1)}px">${escapeHtml(tick.label)}</div>`);
    }
    return parts;
  }

  function layoutSpans() {
    const laneLimit = state.height > 560 ? 5 : state.height > 420 ? 4 : 3;
    const lanes = Array.from({ length: laneLimit }, () => []);
    const placed = [];
    const ordered = [...state.spans].sort((a, b) => b.score - a.score);
    for (const span of ordered) {
      const left = Math.max(-4, dayToX(span.start));
      const right = Math.min(state.width + 4, dayToX(span.end + 1));
      if (right - left < 8 || right < 0 || left > state.width) continue;
      for (let lane = 0; lane < laneLimit; lane += 1) {
        if (lanes[lane].every(([a, b]) => right + 3 < a || left - 3 > b)) {
          lanes[lane].push([left, right]);
          placed.push({ span, lane, left, right, openLeft: dayToX(span.start) < 0 });
          break;
        }
      }
    }
    const usedLanes = placed.reduce((most, item) => Math.max(most, item.lane + 1), 0);
    return { placed, height: usedLanes ? SPAN_LAYER_TOP + usedLanes * SPAN_LANE_HEIGHT + 6 : 4 };
  }

  function layoutPoints(topLimit) {
    const axisTop = state.height - AXIS_HEIGHT;
    const laneCount = Math.max(1, Math.floor((axisTop - topLimit - 10) / CARD_LANE_HEIGHT));
    const lanes = Array.from({ length: laneCount }, () => []);
    const visible = state.points
      .map((event) => ({ event, x: dayToX(event.start) }))
      .filter((item) => item.x >= -2 && item.x <= state.width + 2);
    visible.sort((a, b) => b.event.score - a.event.score);
    const leaders = new Map();
    for (const item of visible) {
      const bucket = Math.floor(item.x / BUCKET_PIXELS);
      if (!leaders.has(bucket)) leaders.set(bucket, item);
    }
    const leaderSet = new Set(leaders.values());
    const ordered = [...leaderSet, ...visible.filter((item) => !leaderSet.has(item))];
    const placed = [];
    const unplaced = [];
    for (const item of ordered) {
      const width = cardWidth(item.event);
      let left = item.x - 1;
      let alignRight = false;
      if (left + width > state.width - 4) {
        left = item.x - width + 1;
        alignRight = true;
      }
      let chosenLane = -1;
      for (let lane = 0; lane < laneCount; lane += 1) {
        if (lanes[lane].every(([a, b]) => left + width + CARD_GAP < a || left - CARD_GAP > b)) {
          chosenLane = lane;
          break;
        }
      }
      if (chosenLane < 0) {
        unplaced.push(item);
        continue;
      }
      lanes[chosenLane].push([left, left + width]);
      const top = axisTop - 12 - CARD_HEIGHT - chosenLane * CARD_LANE_HEIGHT;
      placed.push({ ...item, left, width, top, alignRight });
    }
    return { placed, unplaced, axisTop };
  }

  function render() {
    state.width = Math.max(1, elements.stage.clientWidth);
    state.height = Math.max(1, elements.stage.clientHeight);
    for (const element of elementCache.values()) element.dataset.frame = "stale";

    const spanLayout = layoutSpans();
    for (const item of spanLayout.placed) {
      const element = reuseElement(`span:${item.span.id}`, () => createSpanElement(item.span));
      element.style.transform = `translate(${item.left.toFixed(1)}px, ${(item.lane * SPAN_LANE_HEIGHT).toFixed(0)}px)`;
      element.style.width = `${Math.max(8, item.right - item.left).toFixed(1)}px`;
      element.classList.toggle("is-open-left", item.openLeft);
      element.classList.toggle("is-selected", item.span.id === state.selectedId);
    }

    const pointLayout = layoutPoints(spanLayout.height + 4);
    for (const item of pointLayout.placed) {
      const card = reuseElement(`card:${item.event.id}`, () => createCardElement(item.event));
      card.style.transform = `translate(${item.left.toFixed(1)}px, ${item.top.toFixed(0)}px)`;
      card.style.width = `${item.width}px`;
      card.classList.toggle("align-right", item.alignRight);
      card.classList.toggle("is-selected", item.event.id === state.selectedId);
      const stem = reuseElement(`stem:${item.event.id}`, () => createDecoration("event-stem", item.event));
      stem.style.transform = `translate(${item.x.toFixed(1)}px, ${(item.top + CARD_HEIGHT).toFixed(0)}px)`;
      stem.style.height = `${Math.max(0, pointLayout.axisTop - item.top - CARD_HEIGHT)}px`;
      const dot = reuseElement(`dot:${item.event.id}`, () => createDecoration("event-dot", item.event));
      dot.style.transform = `translate(${item.x.toFixed(1)}px, ${(pointLayout.axisTop - 5).toFixed(0)}px)`;
    }

    for (const [key, element] of elementCache) {
      if (element.dataset.frame === "stale") {
        element.remove();
        elementCache.delete(key);
      }
    }

    const axisParts = renderAxis();
    for (const item of pointLayout.unplaced) {
      axisParts.push(`<div class="density-mark" style="left:${item.x.toFixed(1)}px" title="${escapeHtml(item.event.title)}"></div>`);
    }
    elements.axis.innerHTML = axisParts.join("");

    elements.viewRange.textContent = Calendar.describeRange(state.viewStart, state.viewStart + state.viewSpan);
    const visibleCount = spanLayout.placed.length + pointLayout.placed.length;
    if (state.loadError) {
      elements.inViewCount.textContent = `Could not load events (${state.loadError}); retrying…`;
    } else if (state.inView !== null) {
      const fetching = state.fetching
        ? ` · fetching ${state.fetching} decade${state.fetching === 1 ? "" : "s"} from Wikipedia…`
        : "";
      elements.inViewCount.textContent = `${visibleCount} shown of ${state.inView.toLocaleString("en-US")} in view${fetching}`;
    }
    const nothingVisible = state.inView !== null && visibleCount === 0 && pointLayout.unplaced.length === 0;
    elements.emptyMessage.hidden = !nothingVisible;
    if (nothingVisible) {
      elements.emptyMessage.textContent = state.fetching
        ? "Fetching this period from Wikipedia…"
        : Object.keys(state.filters).length
        ? "No events match these filters in this period. Zoom out, pan, or remove a filter."
        : "No events in this period yet. Zoom out or pan to explore.";
    }
  }

  function createSpanElement(span) {
    const element = document.createElement("button");
    element.type = "button";
    element.className = "span-bar";
    element.dataset.eventId = span.id;
    element.style.setProperty("--topic-color", topicColor(span.topic));
    element.innerHTML = `<span class="span-text">${escapeHtml(span.title)}<span class="span-date">${escapeHtml(span.date)}</span></span>`;
    element.title = `${span.title} (${span.date})`;
    elements.spanLayer.appendChild(element);
    return element;
  }

  function createCardElement(event) {
    const element = document.createElement("button");
    element.type = "button";
    element.className = "event-card";
    element.dataset.eventId = event.id;
    element.style.setProperty("--topic-color", topicColor(event.topic));
    element.innerHTML = `<span class="card-title">${escapeHtml(event.title)}</span><span class="card-date">${escapeHtml(event.date)}</span>`;
    element.title = `${event.title} (${event.date})`;
    elements.pointLayer.appendChild(element);
    return element;
  }

  function createDecoration(className, event) {
    const element = document.createElement("div");
    element.className = className;
    element.style.setProperty("--topic-color", topicColor(event.topic));
    elements.pointLayer.prepend(element);
    return element;
  }

  function filterQuery() {
    const params = new URLSearchParams();
    for (const type of FILTER_TYPES) {
      if (state.filters[type]) params.set(type, state.filters[type]);
    }
    return params;
  }

  function scheduleFetch(immediate = false) {
    clearTimeout(state.fetchTimer);
    state.fetchTimer = setTimeout(fetchEvents, immediate ? 0 : 90);
  }

  async function fetchEvents() {
    const viewEnd = state.viewStart + state.viewSpan;
    const filterKey = filterQuery().toString();
    const loaded = state.loaded;
    if (
      !state.inFlight &&
      loaded &&
      loaded.filterKey === filterKey &&
      loaded.start <= state.viewStart &&
      loaded.end >= viewEnd &&
      loaded.span / 2 / state.viewSpan < 1.3 &&
      loaded.span / 2 / state.viewSpan > 0.77
    ) {
      return;
    }
    const fetchStart = Math.floor(state.viewStart - state.viewSpan * 0.5);
    const fetchEnd = Math.ceil(viewEnd + state.viewSpan * 0.5);
    const buckets = Math.max(8, Math.min(80, Math.round((state.width * 2) / BUCKET_PIXELS)));
    const params = filterQuery();
    params.set("start", fetchStart);
    params.set("end", fetchEnd);
    params.set("count_start", Math.floor(state.viewStart));
    params.set("count_end", Math.ceil(viewEnd));
    params.set("buckets", buckets);
    params.set("per", 5);
    if (state.inFlight) state.inFlight.abort();
    const controller = new AbortController();
    state.inFlight = controller;
    const serial = ++state.requestSerial;
    elements.loading.hidden = false;
    try {
      const response = await fetch(`api/events?${params}`, { signal: controller.signal });
      const data = await response.json();
      if (serial !== state.requestSerial) return;
      if (!response.ok) throw new Error(data.error || response.statusText);
      state.points = data.points;
      state.spans = data.spans;
      state.inView = data.inView;
      state.loadError = null;
      const finishedFetching = state.fetching > 0 && !data.fetching;
      state.fetching = data.fetching;
      state.loaded = data.fetching ? null : { start: fetchStart, end: fetchEnd, span: fetchEnd - fetchStart, filterKey };
      if (data.fetching) {
        clearTimeout(state.fetchTimer);
        state.fetchTimer = setTimeout(fetchEvents, LIVE_REFRESH_MS);
      } else if (finishedFetching) {
        loadMeta();
      }
      scheduleRender();
    } catch (error) {
      if (serial === state.requestSerial && error.name !== "AbortError") {
        state.loadError = error.message;
        state.loaded = null;
        scheduleRender();
        clearTimeout(state.fetchTimer);
        state.fetchTimer = setTimeout(fetchEvents, 3000);
      }
    } finally {
      if (serial === state.requestSerial) {
        state.inFlight = null;
        elements.loading.hidden = true;
      }
    }
  }

  function scheduleHashUpdate() {
    clearTimeout(state.hashTimer);
    state.hashTimer = setTimeout(() => {
      const params = filterQuery();
      params.set("start", Math.round(state.viewStart));
      params.set("span", Math.max(1, Math.round(state.viewSpan)));
      if (state.selectedId) params.set("event", state.selectedId);
      history.replaceState(null, "", `#${params}`);
    }, 250);
  }

  function readHash() {
    const params = new URLSearchParams(location.hash.slice(1));
    const result = { filters: {} };
    const start = parseFloat(params.get("start"));
    const span = parseFloat(params.get("span"));
    if (Number.isFinite(start) && Number.isFinite(span) && span > 0) {
      result.start = start;
      result.span = span;
    }
    for (const type of FILTER_TYPES) {
      if (params.get(type)) result.filters[type] = params.get(type);
    }
    result.event = params.get("event");
    return result;
  }

  function attachPointerHandlers() {
    const pointers = new Map();
    let drag = null;
    let pinch = null;

    elements.stage.addEventListener("pointerdown", (event) => {
      if (event.button !== 0 && event.pointerType === "mouse") return;
      stopAnimation();
      elements.stage.setPointerCapture(event.pointerId);
      pointers.set(event.pointerId, { x: event.clientX, y: event.clientY });
      const bounds = elements.stage.getBoundingClientRect();
      if (pointers.size === 1) {
        drag = { startX: event.clientX, startView: state.viewStart, moved: false, target: event.target };
      } else if (pointers.size === 2) {
        const [first, second] = [...pointers.values()];
        const centerX = (first.x + second.x) / 2 - bounds.left;
        pinch = {
          distance: Math.max(10, Math.abs(first.x - second.x)),
          anchorDay: xToDay(centerX),
          span: state.viewSpan,
        };
        drag = null;
      }
    });

    elements.stage.addEventListener("pointermove", (event) => {
      if (!pointers.has(event.pointerId)) return;
      pointers.set(event.pointerId, { x: event.clientX, y: event.clientY });
      if (pinch && pointers.size >= 2) {
        const bounds = elements.stage.getBoundingClientRect();
        const [first, second] = [...pointers.values()];
        const distance = Math.max(10, Math.abs(first.x - second.x));
        const centerX = (first.x + second.x) / 2 - bounds.left;
        const span = pinch.span * (pinch.distance / distance);
        setView(pinch.anchorDay - (centerX / state.width) * span, span);
        return;
      }
      if (drag) {
        const deltaX = event.clientX - drag.startX;
        if (Math.abs(deltaX) > 4) {
          drag.moved = true;
          elements.stage.classList.add("is-dragging");
        }
        if (drag.moved) setView(drag.startView - (deltaX / state.width) * state.viewSpan, state.viewSpan);
      }
    });

    function finish(event) {
      if (!pointers.has(event.pointerId)) return;
      pointers.delete(event.pointerId);
      if (pointers.size < 2) pinch = null;
      if (drag && !drag.moved && event.type === "pointerup") {
        const target = drag.target.closest ? drag.target.closest("[data-event-id]") : null;
        if (target) selectEvent(target.dataset.eventId);
      }
      if (pointers.size === 0) {
        drag = null;
        elements.stage.classList.remove("is-dragging");
      }
    }

    elements.stage.addEventListener("pointerup", finish);
    elements.stage.addEventListener("pointercancel", finish);

    elements.stage.addEventListener(
      "wheel",
      (event) => {
        event.preventDefault();
        stopAnimation();
        const bounds = elements.stage.getBoundingClientRect();
        const unit = event.deltaMode === 1 ? 33 : event.deltaMode === 2 ? bounds.height : 1;
        const deltaX = event.deltaX * unit;
        const deltaY = event.deltaY * unit;
        if (!event.ctrlKey && Math.abs(deltaX) > Math.abs(deltaY)) {
          setView(state.viewStart + (deltaX / state.width) * state.viewSpan, state.viewSpan);
          return;
        }
        const sensitivity = event.ctrlKey ? 0.01 : 0.0018;
        zoomAround(event.clientX - bounds.left, Math.exp(deltaY * sensitivity));
      },
      { passive: false },
    );

    elements.stage.addEventListener("dblclick", (event) => {
      if (event.target.closest("[data-event-id]")) return;
      const bounds = elements.stage.getBoundingClientRect();
      const anchorDay = xToDay(event.clientX - bounds.left);
      const span = state.viewSpan / (event.shiftKey ? 0.4 : 2.5);
      animateTo(anchorDay - ((event.clientX - bounds.left) / state.width) * span, span, 300);
    });

    elements.stage.addEventListener("keydown", (event) => {
      const step = state.viewSpan * 0.15;
      if (event.key === "ArrowLeft") setView(state.viewStart - step, state.viewSpan);
      else if (event.key === "ArrowRight") setView(state.viewStart + step, state.viewSpan);
      else if (event.key === "+" || event.key === "=") zoomAround(state.width / 2, 0.7);
      else if (event.key === "-" || event.key === "_") zoomAround(state.width / 2, 1 / 0.7);
      else if (event.key === "Enter" && event.target.dataset.eventId) selectEvent(event.target.dataset.eventId);
      else return;
      event.preventDefault();
    });
  }

  async function selectEvent(eventId) {
    state.selectedId = eventId;
    scheduleRender();
    scheduleHashUpdate();
    elements.detailPanel.hidden = false;
    elements.detailContent.innerHTML = `<p class="detail-date">Loading…</p>`;
    try {
      const response = await fetch(`api/event?id=${encodeURIComponent(eventId)}`);
      if (!response.ok) throw new Error("This event is no longer in the database.");
      const detail = await response.json();
      if (state.selectedId !== eventId) return;
      elements.detailContent.innerHTML = renderDetail(detail);
      elements.detailContent.dataset.start = detail.start;
      elements.detailContent.dataset.end = detail.end;
    } catch (error) {
      elements.detailContent.innerHTML = `<p>${escapeHtml(error.message)}</p>`;
    }
    scheduleRender();
  }

  function closeDetail() {
    state.selectedId = null;
    elements.detailPanel.hidden = true;
    scheduleRender();
    scheduleHashUpdate();
  }

  function chip(type, value, label, extra = "", start = null, end = null) {
    const bounds = start !== null && start !== undefined ? ` data-start="${start}" data-end="${end}"` : "";
    return `<button type="button" class="detail-chip" data-filter-type="${type}" data-value="${escapeHtml(value)}" data-label="${escapeHtml(label)}"${bounds}>${escapeHtml(label)}${extra ? ` <small>${escapeHtml(extra)}</small>` : ""}</button>`;
  }

  function linkItem(label, url) {
    return url ? `<li><a href="${escapeHtml(url)}" target="_blank" rel="noopener">${escapeHtml(label)}</a></li>` : "";
  }

  function renderDetail(detail) {
    const sections = [];
    sections.push(`<h2>${escapeHtml(detail.title)}</h2>`);
    sections.push(`<p class="detail-date">${escapeHtml(detail.date)}${detail.span ? " · span" : ""}</p>`);
    if (detail.description) {
      sections.push(`<p class="detail-description">${escapeHtml(detail.description)}</p>`);
    }
    if (detail.license.name) {
      const attribution = detail.permanentUrl
        ? `Text from the English Wikipedia article <a href="${escapeHtml(detail.sourceUrl)}" target="_blank" rel="noopener">${escapeHtml(detail.sourceName.replace("Wikipedia: ", ""))}</a> (<a href="${escapeHtml(detail.permanentUrl)}" target="_blank" rel="noopener">revision ${escapeHtml(detail.revision)}</a>, <a href="${escapeHtml(detail.sourceUrl.split("#")[0])}?action=history" target="_blank" rel="noopener">authors</a>), licensed <a href="${escapeHtml(detail.license.url)}" target="_blank" rel="noopener">CC BY-SA 4.0</a>. Shown after removing wiki markup.`
        : `Description and dates from <a href="${escapeHtml(detail.sourceUrl)}" target="_blank" rel="noopener">Wikidata</a>, <a href="${escapeHtml(detail.license.url)}" target="_blank" rel="noopener">CC0</a>.`;
      sections.push(`<p class="detail-license">${attribution}</p>`);
    }
    if (detail.parents.length) {
      sections.push(`<div class="detail-section"><h3>Part of</h3><div class="detail-chips">${detail.parents.map((parent) => chip("parent", parent.qid, parent.label)).join("")}</div></div>`);
    }
    if (detail.subject && detail.span) {
      sections.push(`<div class="detail-section"><h3>Explore inside</h3><div class="detail-chips">${chip("parent", detail.subject.qid, detail.subject.label, "show its parts", detail.start, detail.end)}</div></div>`);
    }
    if (detail.people.length) {
      sections.push(`<div class="detail-section"><h3>People</h3><div class="detail-chips">${detail.people.map((person) => chip("person", person.qid, person.label, person.role === "mentioned" ? "linked" : person.role)).join("")}</div></div>`);
    }
    if (detail.topics.length) {
      sections.push(`<div class="detail-section"><h3>Topics</h3><div class="detail-chips">${detail.topics.map((topic) => chip("topic", topic, topic)).join("")}</div></div>`);
    }
    const sourceLinks = [];
    if (detail.permanentUrl) {
      sourceLinks.push(linkItem(`${detail.sourceName}${detail.section ? ` › ${detail.section}` : ""}`, detail.sourceUrl));
      sourceLinks.push(linkItem(`Exact revision used (${detail.revision})`, detail.permanentUrl));
    } else {
      sourceLinks.push(linkItem(detail.sourceName, detail.sourceUrl));
      if (detail.articleUrl) sourceLinks.push(linkItem(`Wikipedia article: ${detail.subject ? detail.subject.label : detail.title}`, detail.articleUrl));
    }
    for (const related of detail.related) {
      if (related.wikipedia) sourceLinks.push(linkItem(`Wikipedia: ${related.label}`, related.wikipedia));
    }
    sections.push(`<div class="detail-section"><h3>Sources</h3><ul class="detail-links">${sourceLinks.join("")}</ul></div>`);
    if (detail.alsoDescribed.length) {
      const notes = detail.alsoDescribed
        .map((item) => `<div class="also-described">${escapeHtml(item.text)}<br><small>Also listed on <a href="${escapeHtml(item.source)}" target="_blank" rel="noopener">Wikipedia: ${escapeHtml(item.page)}</a> (<a href="${escapeHtml(item.permanent)}" target="_blank" rel="noopener">revision</a>, CC BY-SA 4.0). Merged because the date and linked article match exactly.</small></div>`)
        .join("");
      sections.push(`<div class="detail-section"><h3>Also described</h3>${notes}</div>`);
    }
    sections.push(`<div class="detail-actions"><button type="button" data-action="zoom-to-event">Zoom to this event</button></div>`);
    return sections.join("");
  }

  function applyFilter(type, value, label, start, end) {
    state.filters[type] = value;
    state.filterLabels[type] = label;
    renderFilterChips();
    state.loaded = null;
    scheduleFetch(true);
    scheduleHashUpdate();
    if ((type === "parent" || type === "period") && Number.isFinite(start) && Number.isFinite(end)) {
      showRange(start, end);
    }
  }

  function removeFilter(type) {
    delete state.filters[type];
    delete state.filterLabels[type];
    renderFilterChips();
    state.loaded = null;
    scheduleFetch(true);
    scheduleHashUpdate();
  }

  function renderFilterChips() {
    elements.activeFilters.innerHTML = FILTER_TYPES.filter((type) => state.filters[type])
      .map(
        (type) =>
          `<span class="filter-chip"><span class="chip-type">${FILTER_TYPE_NAMES[type]}:</span> ${escapeHtml(state.filterLabels[type] || state.filters[type])}<button type="button" data-remove-filter="${type}" aria-label="Remove ${FILTER_TYPE_NAMES[type]} filter">×</button></span>`,
      )
      .join("");
  }

  async function loadFilterLabels() {
    await Promise.all(
      FILTER_TYPES.filter((type) => state.filters[type] && !state.filterLabels[type]).map(async (type) => {
        try {
          const response = await fetch(`api/label?type=${type}&value=${encodeURIComponent(state.filters[type])}`);
          const data = await response.json();
          state.filterLabels[type] = data.label;
        } catch (error) {
          state.filterLabels[type] = state.filters[type];
        }
      }),
    );
    renderFilterChips();
  }

  function facetOptionsHtml(data) {
    const groups = [
      ["Larger events", data.parents, (item) => `${item.count} events`],
      ["People", data.people, (item) => `${item.count} events`],
      ["Topics", data.topics, (item) => `${item.count} events`],
      ["Periods", data.periods, (item) => item.detail],
    ];
    const html = [];
    let index = 0;
    for (const [title, items, detail] of groups) {
      if (!items.length) continue;
      html.push(`<div class="filter-group-title">${title}</div>`);
      for (const item of items) {
        const bounds = item.start !== undefined && item.start !== null ? ` data-start="${item.start}" data-end="${item.end}"` : "";
        const description = item.type === "period" ? "" : item.detail ? `<small>${escapeHtml(item.detail)}</small>` : "";
        html.push(
          `<button type="button" role="option" class="filter-option" data-index="${index}" data-filter-type="${item.type}" data-value="${escapeHtml(item.value)}" data-label="${escapeHtml(item.label)}"${bounds}><span>${escapeHtml(item.label)}${description}</span><span class="count">${escapeHtml(detail(item))}</span></button>`,
        );
        index += 1;
      }
    }
    return html.length ? html.join("") : `<div class="filter-empty">Nothing matches. Try a war, a person, or a topic like “Space”.</div>`;
  }

  async function updateFacetResults() {
    const serial = ++state.facetSerial;
    const query = elements.filterInput.value.trim();
    try {
      const response = await fetch(`api/facets?q=${encodeURIComponent(query)}`);
      const data = await response.json();
      if (serial !== state.facetSerial) return;
      elements.filterResults.innerHTML = facetOptionsHtml(data);
      elements.filterResults.hidden = false;
      elements.filterInput.setAttribute("aria-expanded", "true");
      state.activeOption = -1;
    } catch (error) {
      elements.filterResults.innerHTML = `<div class="filter-empty">Could not search filters.</div>`;
    }
  }

  function closeFacetResults() {
    elements.filterResults.hidden = true;
    elements.filterInput.setAttribute("aria-expanded", "false");
  }

  function activateFilterButton(button) {
    const start = button.dataset.start !== undefined ? parseFloat(button.dataset.start) : NaN;
    const end = button.dataset.end !== undefined ? parseFloat(button.dataset.end) : NaN;
    applyFilter(button.dataset.filterType, button.dataset.value, button.dataset.label, start, end);
  }

  function attachControlHandlers() {
    elements.jumpForm.addEventListener("submit", (event) => {
      event.preventDefault();
      const target = Calendar.parseJump(elements.jumpInput.value);
      if (!target) {
        elements.jumpInput.setCustomValidity("Try 1942, 4 June 1942, 1942-06-04, 44 BCE, or 66 million years ago");
        elements.jumpInput.reportValidity();
        return;
      }
      elements.jumpInput.setCustomValidity("");
      animateTo(target.day - target.spanDays / 2, target.spanDays, 700);
    });
    elements.jumpInput.addEventListener("input", () => elements.jumpInput.setCustomValidity(""));

    elements.filterInput.addEventListener("focus", updateFacetResults);
    elements.filterInput.addEventListener("input", () => {
      clearTimeout(state.facetTimer);
      state.facetTimer = setTimeout(updateFacetResults, 140);
    });
    elements.filterInput.addEventListener("keydown", (event) => {
      const options = [...elements.filterResults.querySelectorAll(".filter-option")];
      if (event.key === "Escape") {
        closeFacetResults();
        return;
      }
      if (!options.length) return;
      if (event.key === "ArrowDown" || event.key === "ArrowUp") {
        event.preventDefault();
        const direction = event.key === "ArrowDown" ? 1 : -1;
        state.activeOption = (state.activeOption + direction + options.length) % options.length;
        options.forEach((option, index) => option.classList.toggle("is-active", index === state.activeOption));
        options[state.activeOption].scrollIntoView({ block: "nearest" });
      } else if (event.key === "Enter") {
        event.preventDefault();
        const option = options[Math.max(0, state.activeOption)];
        activateFilterButton(option);
        elements.filterInput.value = "";
        closeFacetResults();
      }
    });
    elements.filterResults.addEventListener("mousedown", (event) => event.preventDefault());
    elements.filterResults.addEventListener("click", (event) => {
      const option = event.target.closest(".filter-option");
      if (!option) return;
      activateFilterButton(option);
      elements.filterInput.value = "";
      closeFacetResults();
      elements.filterInput.blur();
    });
    elements.filterInput.addEventListener("blur", () => setTimeout(closeFacetResults, 120));

    elements.activeFilters.addEventListener("click", (event) => {
      const button = event.target.closest("[data-remove-filter]");
      if (button) removeFilter(button.dataset.removeFilter);
    });

    elements.detailClose.addEventListener("click", closeDetail);
    elements.detailContent.addEventListener("click", (event) => {
      const filterButton = event.target.closest("[data-filter-type]");
      if (filterButton) {
        activateFilterButton(filterButton);
        return;
      }
      if (event.target.closest("[data-action='zoom-to-event']")) {
        const start = parseFloat(elements.detailContent.dataset.start);
        const end = parseFloat(elements.detailContent.dataset.end);
        if (end - start < 2) {
          animateTo(start - 10, 21);
        } else {
          showRange(start, end, 0.15);
        }
      }
    });
    document.addEventListener("keydown", (event) => {
      if (event.key === "Escape" && !elements.detailPanel.hidden && document.activeElement !== elements.filterInput) closeDetail();
    });

    document.querySelectorAll("[data-view]").forEach((button) => {
      button.addEventListener("click", () => showNamedView(button.dataset.view));
    });

    new ResizeObserver(() => {
      scheduleRender();
      scheduleFetch();
    }).observe(elements.stage);
  }

  function namedViewRange(name) {
    const today = Calendar.daysFromCivil(Calendar.PRESENT_YEAR, 12, 31);
    if (name === "all") return [state.minDay - 0.02 * (today - state.minDay), today];
    if (name === "earth") return [Calendar.daysFromCivil(-4700000000, 1, 1), today];
    if (name === "ww2") return [Calendar.daysFromCivil(1939, 1, 1), Calendar.daysFromCivil(1946, 1, 1)];
    return [Calendar.daysFromCivil(-3499, 1, 1), today];
  }

  function showNamedView(name) {
    const [start, end] = namedViewRange(name);
    animateTo(start, end - start, 650);
  }

  function formatTimestamp(text) {
    if (!text) return null;
    const date = new Date(text);
    return Number.isNaN(date.getTime()) ? text : date.toLocaleString();
  }

  async function loadMeta() {
    try {
      const response = await fetch("api/meta");
      const meta = await response.json();
      state.meta = meta;
      if (meta.first) state.minDay = meta.first.day;
      if (meta.totalEvents === 0) {
        elements.summary.textContent = "This timeline has no events yet.";
      } else {
        const pages = meta.yearPages.length;
        elements.summary.textContent = `${meta.totalEvents.toLocaleString("en-US")} events from ${meta.first.label} to ${meta.last.label} · ${meta.wikidataItems.toLocaleString("en-US")} Wikidata items and ${pages} Wikipedia year page${pages === 1 ? "" : "s"}`;
        elements.summary.title = `Year pages: ${meta.yearPages.join(", ")}`;
      }
      const lastSync = formatTimestamp(meta.lastSync);
      const snapshot = formatTimestamp(meta.starterSnapshot);
      elements.syncStatus.textContent = (lastSync
        ? `Last successful sync with Wikimedia: ${lastSync}`
        : `Not synced yet${snapshot ? ` · starter data captured ${snapshot}` : ""}`)
        + (meta.live ? " · decades you zoom into are fetched from Wikipedia on demand" : "");
    } catch (error) {
      elements.summary.textContent = "Could not reach the WikiTimeline server.";
    }
  }

  async function start() {
    attachPointerHandlers();
    attachControlHandlers();
    await loadMeta();
    state.width = Math.max(1, elements.stage.clientWidth);
    state.height = Math.max(1, elements.stage.clientHeight);
    const saved = readHash();
    state.filters = saved.filters;
    loadFilterLabels();
    if (saved.start !== undefined) {
      setView(saved.start, saved.span);
    } else {
      const [startDay, endDay] = namedViewRange("human");
      setView(startDay, endDay - startDay);
    }
    if (saved.event) selectEvent(saved.event);
    scheduleFetch(true);
    window.addEventListener("hashchange", applyHashFromLocation);
  }

  function applyHashFromLocation() {
    const saved = readHash();
    state.filters = saved.filters;
    state.filterLabels = {};
    state.loaded = null;
    loadFilterLabels();
    if (saved.start !== undefined) setView(saved.start, saved.span);
    scheduleFetch(true);
    if (saved.event && saved.event !== state.selectedId) selectEvent(saved.event);
    if (!saved.event && state.selectedId) closeDetail();
  }

  start();
})();
