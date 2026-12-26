(() => {
  const requestData = (...args) => (window.timelineRequest || fetch)(...args);
  const DAYS_PER_YEAR = Calendar.DAYS_PER_YEAR;
  const MIN_VIEW_DAYS = 1;
  const axisHeight = () => state.height < 360 || state.width < 560 ? 38 : 58;
  const SPAN_LANE_HEIGHT = 30;
  const SPAN_LAYER_TOP = 8;
  const CARD_HEIGHT = 64;
  const CARD_LANE_HEIGHT = 82;
  const CARD_GAP = 22;
  const MAX_CARD_WIDTH = 230;
  const MIN_CARD_WIDTH = 150;
  const SPAN_LABEL_MIN_WIDTH = 48;
  const BUCKET_PIXELS = 115;
  const LIVE_REFRESH_MS = 3000;
  const NEARBY_REFRESH_MS = 12000;
  const TICK_SPACING = 110;
  const OVERVIEW_BINS = 160;
  const OVERVIEW_CONTEXT = 8;
  const TEXT_FONT = "'Segoe UI', system-ui, -apple-system, sans-serif";
  const MONO_FONT = "'Cascadia Mono', 'SF Mono', Consolas, monospace";
  const YEAR_LEVEL_NAMES = { 1e9: "billion years", 1e8: "100 million years", 1e7: "10 million years", 1e6: "million years", 1e5: "100,000 years", 1e4: "10,000 years", 1000: "millennium", 100: "century", 10: "decade", 1: "year" };
  const LEVELS = [
    ...[1e9, 1e8, 1e7, 1e6, 1e5, 1e4, 1000, 100, 10, 1].map((size) => ({ kind: "year", size, days: size * Calendar.DAYS_PER_YEAR })),
    { kind: "month", days: 30.44 },
    { kind: "day", days: 1 },
  ];
  const HUMAN_SCALE_YEARS = 10000;
  const HUMAN_LEVEL_INDEX = 5;
  const HUMAN_HISTORY_START_DAY = Calendar.daysFromCivil(-3499, 1, 1);
  const MODERN_START_DAY = Calendar.daysFromCivil(1800, 1, 1);
  const CENTURY_LEVEL = LEVELS.findIndex((level) => level.size === 100);
  const MAX_BREADCRUMBS = 4;
  const MAX_CHILDREN = 40;
  const LIST_OPEN_MIN_WIDTH = 1440;
  const MONTH_NAMES = Calendar.MONTH_NAMES;
  const FILTER_TYPES = ["subject", "parent", "person", "history", "topic", "period"];
  const FILTER_TYPE_NAMES = { subject: "Subject", parent: "Part of", person: "Person", history: "History", topic: "Topic", period: "Period" };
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
    viewCaption: document.getElementById("view-caption"),
    organizeBy: document.getElementById("organize-by"),
    periodRegions: document.getElementById("period-regions"),
    regionOptions: document.getElementById("region-options"),
    periodLevel: document.getElementById("period-level"),
    periodBrowse: document.getElementById("period-browse"),
    periodDialog: document.getElementById("period-dialog"),
    periodSearch: document.getElementById("period-search"),
    periodResults: document.getElementById("period-results"),
    periodResultCount: document.getElementById("period-result-count"),
    periodRows: document.getElementById("period-rows"),
    periodNote: document.getElementById("period-note"),
    inViewCount: document.getElementById("in-view-count"),
    progress: document.getElementById("progress"),
    homeLink: document.getElementById("home-link"),
    searchInput: document.getElementById("search-input"),
    searchResults: document.getElementById("search-results"),
    histories: document.getElementById("histories"),
    countrySearch: document.getElementById("country-search"),
    moreHistories: document.getElementById("more-histories"),
    activeFilters: document.getElementById("active-filters"),
    breadcrumbs: document.getElementById("breadcrumbs"),
    navPrev: document.getElementById("nav-prev"),
    navNext: document.getElementById("nav-next"),
    zoomOut: document.getElementById("zoom-out"),
    zoomIn: document.getElementById("zoom-in"),
    zoomOutLabel: document.getElementById("zoom-out-label"),
    zoomInLabel: document.getElementById("zoom-in-label"),
    detailLevel: document.getElementById("detail-level"),
    detailLabel: document.getElementById("detail-label"),
    listToggle: document.getElementById("list-toggle"),
    children: document.getElementById("children"),
    eventList: document.getElementById("event-list"),
    eventListItems: document.getElementById("event-list-items"),
    highlights: document.getElementById("list-highlights"),
    allEvents: document.getElementById("list-all"),
    listSearch: document.getElementById("list-search"),
    listPages: document.getElementById("list-pages"),
    listPosition: document.getElementById("list-position"),
    listPrev: document.getElementById("list-prev"),
    listNext: document.getElementById("list-next"),
    overview: document.getElementById("overview"),
    overviewChart: document.getElementById("overview-chart"),
    overviewWindow: document.getElementById("overview-window"),
    overviewStart: document.getElementById("overview-start"),
    overviewEnd: document.getElementById("overview-end"),
    detailPanel: document.getElementById("detail-panel"),
    detailContent: document.getElementById("detail-content"),
    detailClose: document.getElementById("detail-close"),
    syncStatus: document.getElementById("sync-status"),
    loadNearby: document.getElementById("load-nearby"),
    liveSearch: document.getElementById("live-search"),
    explorer: document.getElementById("explorer"),
    exploreToggle: document.getElementById("explore-toggle"),
    explorerScrim: document.getElementById("explorer-scrim"),
    themeToggle: document.getElementById("theme-toggle"),
  };

  const state = {
    viewStart: 0,
    viewSpan: 365,
    width: 1,
    height: 1,
    minDay: Calendar.daysFromCivil(-13800000000, 1, 1),
    maxDay: Math.floor(Date.now() / 86400000) + 1,
    organization: "calendar",
    regions: [],
    periodLevel: "auto",
    periodFocus: null,
    filters: {},
    filterLabels: {},
    points: [],
    spans: [],
    inView: null,
    loaded: null,
    requestSerial: 0,
    inFlight: null,
    loadError: null,
    viewer: Math.random().toString(36).slice(2),
    failures: 0,
    retryAfter: 0,
    fetching: 0,
    linking: false,
    nearby: false,
    prefetchCount: 0,
    detail: 2,
    cardLanes: new Map(),
    clusters: new Map(),
    childCounts: { key: null, counts: null },
    childTimer: null,
    listKey: null,
    listTimer: null,
    listOffset: 0,
    listEnd: 0,
    listScope: null,
    overview: null,
    overviewTimer: null,
    overviewDragging: false,
    fetchTimer: null,
    hashTimer: null,
    renderQueued: false,
    renderedView: null,
    selectedId: null,
    detailTrigger: null,
    animation: null,
    facetSerial: 0,
    online: false,
    hasMeta: false,
    metaTimer: null,
    histories: [],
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
      if (widthCache.size >= 4096) widthCache.clear();
      measureContext.font = font;
      widthCache.set(key, measureContext.measureText(text).width);
    }
    return widthCache.get(key);
  }

  function markerDate(event) {
    const date = event.date;
    if (state.viewSpan < 100 * DAYS_PER_YEAR) return date;
    const short = date.replace(/\b(?:\d{1,2} )?(?:January|February|March|April|May|June|July|August|September|October|November|December) (?=\d)/g, "");
    const [start, end] = short.split(" – ");
    return start === end ? start : short;
  }

  function cardWidth(event, major) {
    const titleWidth = textWidth(event.label || event.title, `${major ? 600 : 500} 13px ${TEXT_FONT}`);
    const badgeWidth = event.groupCount ? 26 + String(event.groupCount).length * 14 : 0;
    const dateWidth = textWidth(markerDate(event), `11px ${MONO_FONT}`) + badgeWidth;
    if (state.width >= 260 && state.width < 480) return Math.min(184, Math.floor(state.width / 2) - 10);
    const natural = Math.ceil(Math.max(titleWidth, dateWidth)) + 24;
    return Math.min(MAX_CARD_WIDTH, Math.max(MIN_CARD_WIDTH, natural));
  }

  function spanLabelWidth(span) {
    return textWidth(span.label || span.title, `550 12px ${TEXT_FONT}`) + textWidth(markerDate(span), `10px ${MONO_FONT}`) + 26;
  }

  function headingForView() {
    const startDay = state.viewStart;
    const endDay = Math.ceil(state.viewStart + state.viewSpan) - 1;
    const start = Calendar.civilFromDays(Math.floor(startDay));
    const end = Calendar.civilFromDays(Math.floor(endDay));
    const startYear = Calendar.describeYear(startDay);
    const endYear = Calendar.describeYear(endDay);
    if (state.viewSpan > 3 * DAYS_PER_YEAR) {
      return startYear === endYear ? startYear : `${startYear} – ${endYear}`;
    }
    if (state.viewSpan > 62) {
      if (startYear === endYear) {
        return start.month === end.month ? `${MONTH_NAMES[start.month - 1]} ${startYear}` : `${MONTH_NAMES[start.month - 1]} – ${MONTH_NAMES[end.month - 1]} ${startYear}`;
      }
      return `${MONTH_NAMES[start.month - 1]} ${startYear} – ${MONTH_NAMES[end.month - 1]} ${endYear}`;
    }
    if (startYear === endYear && start.month === end.month) {
      return start.day === end.day ? `${start.day} ${MONTH_NAMES[start.month - 1]} ${startYear}` : `${start.day} – ${end.day} ${MONTH_NAMES[start.month - 1]} ${startYear}`;
    }
    return startYear === endYear
      ? `${start.day} ${MONTH_NAMES[start.month - 1]} – ${end.day} ${MONTH_NAMES[end.month - 1]} ${startYear}`
      : `${Calendar.describeDay(startDay)} – ${Calendar.describeDay(endDay)}`;
  }

  function dayToX(day) {
    return ((day - state.viewStart) / state.viewSpan) * state.width;
  }

  function xToDay(x) {
    return state.viewStart + (x / state.width) * state.viewSpan;
  }

  function clampView(start, span) {
    span = Math.min(state.maxDay - state.minDay, Math.max(MIN_VIEW_DAYS, span));
    return { start: Math.min(state.maxDay - span, Math.max(state.minDay, start)), span };
  }

  function setView(start, span) {
    dateRequest++;
    const view = clampView(start, span);
    state.viewStart = view.start;
    state.viewSpan = view.span;
    scheduleRender();
    scheduleFetch();
    scheduleHashUpdate();
  }

  function zoomAround(x, factor) {
    const anchorDay = xToDay(x);
    const newSpan = Math.min(state.maxDay - state.minDay, Math.max(MIN_VIEW_DAYS, state.viewSpan * factor));
    setView(anchorDay - (x / state.width) * newSpan, newSpan);
  }

  function animateTo(targetStart, targetSpan, duration = 550) {
    const target = clampView(targetStart, targetSpan);
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
      state.animation = null;
      setView(target.start, target.span);
      scheduleFetch(true);
      return;
    }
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
      if (progress === 1) setView(target.start, target.span);
      else setView(center - span / 2, span);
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

  function zoomToEvent(start, end) {
    const age = Calendar.daysFromCivil(1950, 1, 1) - start;
    const span = Math.max(21, (end + 1 - start) * 1.3, age > 10000 * DAYS_PER_YEAR ? age * 0.2 : 0);
    animateTo((start + end + 1 - span) / 2, span);
  }

  function stopAnimation() {
    dateRequest++;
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
    if (element.dataset.frame === "leaving") {
      element.motion?.reverse();
      element.inert = false;
    }
    element.dataset.frame = "current";
    return element;
  }

  function animateMarker(element, distance, stem = false) {
    element.riseDistance = distance;
    element.isStem = stem;
    if (element.hasEntered || window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    element.hasEntered = true;
    const frames = stem
      ? [{ scale: "1 0", opacity: 0 }, { scale: "1 1", opacity: 1 }]
      : [{ translate: `0 ${distance}px`, opacity: 0 }, { translate: "0 0", opacity: 1 }];
    element.motion = element.animate(frames, { duration: 320, easing: "cubic-bezier(.2,.7,.2,1)", fill: "none" });
  }

  function retireElement(key, element) {
    if (element.dataset.frame === "leaving") return;
    const remove = () => {
      if (element.dataset.frame === "leaving") {
        element.remove();
        elementCache.delete(key);
      }
    };
    element.dataset.frame = "leaving";
    element.inert = true;
    if (element.riseDistance === undefined || window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
      remove();
      return;
    }
    if (element.motion?.playState === "running") {
      element.motion.reverse();
      element.motion.onfinish = remove;
      return;
    }
    element.motion?.cancel();
    element.motion = element.animate(element.isStem
      ? [{ scale: "1 1", opacity: 1 }, { scale: "1 0", opacity: 0 }]
      : [{ translate: "0 0", opacity: 1 }, { translate: `0 ${element.riseDistance}px`, opacity: 0 }],
    { duration: 240, easing: "cubic-bezier(.4,0,.8,.3)", fill: "none" });
    element.motion.onfinish = remove;
  }

  function renderAxis() {
    const spacing = state.width < 480 && state.viewSpan < 10000 * DAYS_PER_YEAR ? 78 : TICK_SPACING;
    const { ticks } = Calendar.ticks(state.viewStart, state.viewStart + state.viewSpan, state.viewSpan / state.width, spacing);
    const parts = [];
    let labelEnd = -Infinity;
    for (const tick of ticks) {
      const x = dayToX(tick.day);
      if (x < -60 || x > state.width + 60) continue;
      const majorClass = tick.major ? " major" : "";
      parts.push(`<div class="tick${majorClass}" style="left:${x.toFixed(1)}px"></div>`);
      const halfWidth = textWidth(tick.label, tick.major ? `550 12px ${TEXT_FONT}` : `11px ${TEXT_FONT}`) / 2;
      if (x >= halfWidth && x + halfWidth <= state.width && x - halfWidth > labelEnd + 8) {
        labelEnd = x + halfWidth;
        parts.push(`<div class="tick-label${majorClass}" style="left:${x.toFixed(1)}px">${escapeHtml(tick.label)}</div>`);
      }
    }
    return parts;
  }

  function layoutSpans() {
    const room = state.height - axisHeight() - CARD_HEIGHT - 32;
    const reserve = Math.min(state.width < 500 ? 2 : 1, Math.max(0, Math.floor(room / CARD_LANE_HEIGHT))) * CARD_LANE_HEIGHT;
    const availableLanes = Math.max(0, Math.floor((room - reserve) / SPAN_LANE_HEIGHT));
    const laneLimit = Math.min(availableLanes, state.height > 560 ? 5 : state.height > 420 ? 4 : 3);
    const lanes = Array.from({ length: laneLimit }, () => []);
    const placed = [];
    const compact = [];
    const ordered = state.spans.filter(showTimelineEvent).sort(priority);
    for (const span of ordered) {
      const left = Math.max(0, dayToX(span.start));
      const right = Math.min(state.width + 4, dayToX(span.end + 1));
      const width = right - left;
      const tooShort = width < SPAN_LABEL_MIN_WIDTH || (width < 92 && textWidth(span.label || span.title, `550 12px ${TEXT_FONT}`) + 16 > width);
      if ((!laneLimit || tooShort) && span.start >= state.viewStart) {
        compact.push(span);
        continue;
      }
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
    return { placed, compact, height: usedLanes ? SPAN_LAYER_TOP + usedLanes * SPAN_LANE_HEIGHT + 6 : 4 };
  }

  function priority(a, b) {
    return Number(b.id === state.selectedId) - Number(a.id === state.selectedId) || b.score - a.score || a.id.localeCompare(b.id);
  }

  function groupPoints(items) {
    const previous = state.clusters;
    state.clusters = new Map();
    if (state.viewSpan <= 14) return items;
    const grouped = state.selectedId && [...previous.values()].some(group =>
      group.current === state.selectedId || group.selected === state.selectedId);
    const selected = grouped ? null : state.selectedId;
    const groups = [];
    for (const item of [...items].sort((a, b) => a.x - b.x)) {
      const last = groups[groups.length - 1];
      if (last && item.x - last[0].x < 12 && item.event.kind !== "cluster" && last[0].event.kind !== "cluster"
          && item.event.id !== selected && last[0].event.id !== selected) last.push(item);
      else groups.push([item]);
    }
    return groups.map((group) => {
      if (group.length === 1) return group[0];
      const members = group.map(item => item.event).sort((a, b) => b.score - a.score || a.id.localeCompare(b.id));
      const leader = members[0];
      const current = previous.get(leader.id)?.current;
      const index = Math.max(0, members.findIndex(item => item.id === (current || state.selectedId)));
      state.clusters.set(leader.id, { members, current: members[index].id, selected: state.selectedId });
      return { event: { ...leader, groupCount: members.length, index }, x: group.find(item => item.event === leader).x };
    });
  }

  function layoutPoints(topLimit, compact = []) {
    const axisTop = state.height - axisHeight();
    const laneCount = Math.max(0, Math.floor((axisTop - topLimit - 12 - CARD_HEIGHT) / CARD_LANE_HEIGHT) + 1);
    const lanes = Array.from({ length: laneCount }, () => []);
    const visible = groupPoints(state.points.filter(showTimelineEvent).concat(compact)
      .map((event) => ({ event, x: dayToX(event.start) }))
      .filter((item) => item.x >= 0 && item.x < state.width));
    visible.sort((a, b) => priority(a.event, b.event));
    const bucketDays = 2 ** Math.round(Math.log2(Math.max(1, (state.viewSpan * BUCKET_PIXELS) / state.width)));
    const leaders = new Map();
    for (const item of visible) {
      const bucket = Math.floor(item.event.start / bucketDays);
      if (!leaders.has(bucket)) leaders.set(bucket, item);
    }
    const leaderSet = new Set(leaders.values());
    const ordered = [...leaderSet, ...visible.filter((item) => !leaderSet.has(item))];
    const gap = state.width < 480 ? 8 : CARD_GAP;
    const fits = (lane, left, width) => lanes[lane].every(([a, b]) => left + width + gap <= a || left - gap >= b);
    const candidates = ordered.map((item) => {
      const major = leaderSet.has(item);
      const width = Math.min(cardWidth(item.event, major), Math.max(1, state.width - 8));
      const x = Math.max(7, Math.min(state.width - 7, item.x));
      let left = x - 1;
      let alignRight = false;
      if (left + width > state.width - 4) {
        left = x - width + 1;
        alignRight = true;
      }
      left = Math.min(Math.max(left, 4), Math.max(4, state.width - width - 4));
      return { ...item, x, left, width, alignRight, major };
    });
    const placed = [];
    const unplaced = [];
    const nextLanes = new Map();
    for (const item of candidates) {
      const previous = state.cardLanes.get(item.event.id);
      let lane = previous !== undefined && previous < laneCount && fits(previous, item.left, item.width)
        ? previous : lanes.findIndex((_, index) => fits(index, item.left, item.width));
      if (lane < 0) {
        const opposite = item.alignRight ? item.x - 1 : item.x - item.width + 1;
        if (opposite >= 4 && opposite + item.width <= state.width - 4) {
          lane = lanes.findIndex((_, index) => fits(index, opposite, item.width));
          item.left = opposite;
          item.alignRight = !item.alignRight;
        }
      }
      if (lane < 0) {
        unplaced.push(item);
      } else {
        lanes[lane].push([item.left, item.left + item.width]);
        placed.push({ ...item, top: axisTop - 12 - CARD_HEIGHT - lane * CARD_LANE_HEIGHT });
        nextLanes.set(item.event.id, lane);
      }
    }
    state.cardLanes = nextLanes;
    return { placed, unplaced, axisTop };
  }

  function ordinal(number) {
    const tens = number % 100;
    const suffix = tens >= 11 && tens <= 13 ? "th" : ["th", "st", "nd", "rd"][number % 10] || "th";
    return `${number}${suffix}`;
  }

  function levelName(index) {
    if (index < 0) return "all of time";
    const level = LEVELS[index];
    return level.kind === "year" ? YEAR_LEVEL_NAMES[level.size] : level.kind;
  }

  function allTime() {
    return { level: -1, start: state.minDay, end: state.maxDay };
  }

  function unitAt(index, day) {
    if (index < 0) return allTime();
    const level = LEVELS[index];
    if (level.kind === "day") {
      const start = Math.floor(day);
      return { level: index, start, end: start + 1 };
    }
    const { year, month } = Calendar.civilFromDays(Math.floor(day));
    if (level.kind === "month") {
      const end = month === 12 ? Calendar.daysFromCivil(year + 1, 1, 1) : Calendar.daysFromCivil(year, month + 1, 1);
      return { level: index, start: Calendar.daysFromCivil(year, month, 1), end, year, month };
    }
    const first = Math.floor(year / level.size) * level.size;
    return { level: index, start: Calendar.daysFromCivil(first, 1, 1), end: Calendar.daysFromCivil(first + level.size, 1, 1), first };
  }

  function yearRangeLabel(unit) {
    const first = Calendar.describeYear(unit.start);
    const last = Calendar.describeYear(unit.end - 1);
    const agoSuffix = " years ago";
    if (first.endsWith(agoSuffix) && last.endsWith(agoSuffix)) return `${first.slice(0, -agoSuffix.length)} – ${last}`;
    return `${first} – ${last}`;
  }

  function unitLabel(unit, short = false) {
    if (unit.preset) return unit.preset;
    if (unit.level < 0) return "All of time";
    if (unit.human) return "Human history";
    const level = LEVELS[unit.level];
    const { year, month, day } = Calendar.civilFromDays(unit.start);
    if (level.kind === "day") return short ? String(day) : `${day} ${MONTH_NAMES[month - 1]} ${Calendar.describeYear(unit.start)}`;
    if (level.kind === "month") return short ? MONTH_NAMES[month - 1].slice(0, 3) : `${MONTH_NAMES[month - 1]} ${Calendar.describeYear(unit.start)}`;
    if (level.size === 1) return Calendar.describeYear(unit.start);
    if (level.size === 10 && unit.first >= 1) return unit.first >= 1000 ? `${unit.first}s` : `${unit.first}s CE`;
    if (level.size === 100 && unit.first >= 1000 && short) return `${unit.first}s`;
    if (unit.first <= -100000) return yearRangeLabel(unit);
    if (level.size === 100) return unit.first >= 0 ? `${ordinal(unit.first / 100 + 1)} century` : `${ordinal(-unit.first / 100)} century BCE`;
    if (level.size === 1000) return unit.first >= 0 ? `${ordinal(unit.first / 1000 + 1)} millennium` : `${ordinal(-unit.first / 1000)} millennium BCE`;
    return yearRangeLabel(unit);
  }

  function currentLevelIndex() {
    for (let index = LEVELS.length - 1; index >= 0; index -= 1) {
      if (LEVELS[index].days >= state.viewSpan * 0.75) return index;
    }
    return -1;
  }

  function viewCenter() {
    return state.viewStart + state.viewSpan / 2;
  }

  function humanHistory() {
    return { level: HUMAN_LEVEL_INDEX, start: HUMAN_HISTORY_START_DAY, end: state.maxDay, human: true };
  }

  function currentUnit() {
    if (atNamedView("modern")) return { level: CENTURY_LEVEL, start: MODERN_START_DAY, end: state.maxDay, preset: "Modern history" };
    if (atNamedView("earth")) return { ...allTime(), start: state.viewStart, preset: "Earth & life" };
    const index = currentLevelIndex();
    const human = humanHistory();
    const humanLength = human.end - human.start;
    if (index <= HUMAN_LEVEL_INDEX && state.viewStart >= human.start - state.viewSpan * 0.25 && state.viewSpan <= humanLength * 1.5) return human;
    return unitAt(index, viewCenter());
  }

  function ancestorsOf(unit) {
    if (unit.preset) return unit.level < 0 ? [allTime()] : [allTime(), humanHistory()];
    if (unit.human) return [allTime()];
    const center = Math.min(Math.max(viewCenter(), unit.start), unit.end - 1);
    const humanScale = Math.abs(Calendar.civilFromDays(Math.floor(center)).year) < HUMAN_SCALE_YEARS;
    const ancestors = [];
    for (let index = unit.level - 1; index >= 0 && ancestors.length < MAX_BREADCRUMBS; index -= 1) {
      const level = LEVELS[index];
      if (humanScale && level.kind === "year" && level.size >= HUMAN_SCALE_YEARS) continue;
      ancestors.unshift(unitAt(index, center));
    }
    if (unit.level < 0) return [];
    const withinHumanHistory = humanScale && unit.level > HUMAN_LEVEL_INDEX && unit.start >= HUMAN_HISTORY_START_DAY - 1000 * Calendar.DAYS_PER_YEAR;
    return withinHumanHistory ? [allTime(), humanHistory(), ...ancestors] : [allTime(), ...ancestors];
  }

  function childrenOf(unit) {
    const index = unit.level + 1;
    if (index >= LEVELS.length) return [];
    const children = [];
    let day = unit.start;
    while (day < unit.end && children.length < MAX_CHILDREN) {
      const child = unitAt(index, day + 0.5);
      if (child.end <= day) break;
      children.push(child);
      day = child.end;
    }
    return children;
  }

  function goToUnit(unit) {
    const start = Math.max(state.minDay, unit.start);
    animateTo(start, Math.max(1, Math.min(state.maxDay, unit.end) - start), 450);
  }

  function stepUnit(direction) {
    if (stepNamedPeriod(direction)) return;
    const unit = currentUnit();
    if (unit.level < 0 || unit.human || unit.preset) return;
    goToUnit(unitAt(unit.level, direction > 0 ? unit.end + 0.5 : unit.start - 0.5));
  }

  function zoomOutOneLevel() {
    const context = periodContext();
    if (context && context.parents.length) { goToPeriod(context.parents[context.parents.length - 1]); return; }
    if (context?.focus) {
      state.periodFocus = null;
      goToUnit({ start: Math.min(...context.pool.map((item) => item.start)), end: Math.max(...context.pool.map((item) => item.end)) });
      return;
    }
    const ancestors = ancestorsOf(currentUnit());
    if (ancestors.length) goToUnit(ancestors[ancestors.length - 1]);
  }

  function zoomInOneLevel() {
    const context = periodContext();
    const child = context && context.pool.find((item) => item.parent === context.focus?.id && item.start <= viewCenter() && item.end > viewCenter());
    if (child) { goToPeriod(child); return; }
    const unit = currentUnit();
    if (unit.level < LEVELS.length - 1) goToUnit(unitAt(unit.level + 1, viewCenter()));
  }

  function capitalized(text) {
    return text.charAt(0).toUpperCase() + text.slice(1);
  }

  function renderBreadcrumbs(crumbs) {
    const html = crumbs.join('<span class="crumb-separator" aria-hidden="true">›</span>');
    if (elements.breadcrumbs.dataset.html === html) return;
    elements.breadcrumbs.innerHTML = html;
    elements.breadcrumbs.dataset.html = html;
    elements.breadcrumbs.scrollLeft = elements.breadcrumbs.scrollWidth;
  }

  function renderNavigator() {
    const unit = currentUnit();
    const ancestors = ancestorsOf(unit);
    if (state.organization === "calendar") {
      renderBreadcrumbs(ancestors.map((ancestor) =>
        `<button type="button" class="crumb" data-start="${ancestor.start}" data-end="${ancestor.end}">${escapeHtml(unitLabel(ancestor))}</button>`));
    }
    elements.viewRange.textContent = unitLabel(unit);
    elements.viewCaption.textContent = headingForView();
    document.querySelectorAll("[data-view]").forEach((button) => {
      const active = atNamedView(button.dataset.view);
      button.classList.toggle("is-active", active);
      button.setAttribute("aria-pressed", String(active));
    });
    const steppable = unit.level >= 0 && !unit.human && !unit.preset;
    elements.navPrev.disabled = !steppable || unit.start <= state.minDay;
    elements.navNext.disabled = !steppable || unit.end >= state.maxDay;
    const levelWord = steppable ? levelName(unit.level) : "";
    elements.navPrev.setAttribute("aria-label", `Previous ${levelWord || "period"}`);
    elements.navNext.setAttribute("aria-label", `Next ${levelWord || "period"}`);
    const parent = ancestors[ancestors.length - 1];
    elements.zoomOut.disabled = !parent;
    elements.zoomOutLabel.textContent = parent?.human ? "Human history" : parent ? capitalized(levelName(parent.level)) : "Zoom out";
    elements.zoomOut.title = parent ? `Zoom out to ${unitLabel(parent)}` : "";
    const canZoomIn = unit.level < LEVELS.length - 1;
    elements.zoomIn.disabled = !canZoomIn;
    elements.zoomInLabel.textContent = canZoomIn ? capitalized(levelName(unit.level + 1)) : "Zoom in";
    elements.zoomIn.title = canZoomIn ? `Zoom in to one ${levelName(unit.level + 1)}` : "";
    if (state.organization === "calendar") renderChildren(unit);
    renderPeriodNavigation();
  }

  function periodContext() {
    return state.organization === "calendar" ? null : Periods.context(state.organization, state.regions, state.viewStart, state.viewSpan, state.periodFocus);
  }

  function goToPeriod(period) {
    state.periodFocus = period.id;
    state.periodLevel = "auto";
    elements.periodLevel.value = "auto";
    goToUnit(period);
  }

  function periodNeighbors({ pool, focus }) {
    const siblings = pool.filter((item) => item.rank === focus.rank && item.region === focus.region)
      .sort((a, b) => a.start - b.start);
    const index = siblings.findIndex((item) => item.id === focus.id);
    return { previous: siblings[index - 1], next: siblings[index + 1] };
  }

  function stepNamedPeriod(direction) {
    const context = periodContext();
    if (!context?.focus) return false;
    const { previous, next } = periodNeighbors(context);
    const neighbor = direction < 0 ? previous : next;
    if (neighbor) goToPeriod(neighbor);
    return true;
  }

  function updatePeriodControls() {
    elements.organizeBy.value = state.organization;
    const regional = !["calendar", "geological"].includes(state.organization);
    elements.periodRegions.hidden = !regional;
    elements.periodLevel.parentElement.hidden = state.organization !== "geological";
    elements.periodLevel.value = state.periodLevel;
    elements.periodBrowse.hidden = state.organization === "calendar";
    const available = [...new Set(Periods.catalogue(state.organization).map((item) => item.region))];
    elements.regionOptions.innerHTML = available.map((region) => `<label><input type="checkbox" value="${escapeHtml(region)}"${!state.regions.length || state.regions.includes(region) ? " checked" : ""}>${escapeHtml(region)}</label>`).join("");
    elements.periodRegions.querySelector("summary").textContent = !state.regions.length ? "All regions" : state.regions.length === 1 ? state.regions[0] : `${state.regions.length} regions`;
  }

  function periodChoices(query) {
    const terms = query.trim().toLocaleLowerCase().split(/\s+/).filter(Boolean);
    return Periods.catalogue(state.organization, state.regions).filter((item) => {
      const parent = Periods.items.find((other) => other.id === item.parent);
      const text = `${item.label} ${item.region} ${item.range} ${parent?.label || ""}`.toLocaleLowerCase();
      return terms.every((term) => text.includes(term));
    }).sort((a, b) => a.start - b.start || a.rank - b.rank);
  }

  function renderPeriodPicker() {
    const matches = periodChoices(elements.periodSearch.value);
    const groups = new Map();
    for (const item of matches) {
      const group = state.organization === "geological" ? Periods.ranks[item.rank] : item.region;
      if (!groups.has(group)) groups.set(group, []);
      groups.get(group).push(item);
    }
    if (state.organization === "geological") {
      const ordered = Periods.ranks.filter((rank) => groups.has(rank)).map((rank) => [rank, groups.get(rank)]);
      groups.clear();
      for (const [rank, items] of ordered) groups.set(rank, items);
    }
    elements.periodResultCount.textContent = `${Periods.modes[state.organization]} · ${matches.length} periods`;
    elements.periodResults.innerHTML = [...groups].map(([label, items]) => `<section class="period-picker-group"><h3>${escapeHtml(label)}</h3><div>${items.map((item) => `<button type="button" class="period-choice${item.id === state.periodFocus ? " is-current" : ""}" data-period-choice="${item.id}"><span>${escapeHtml(item.label)}</span><small>${escapeHtml(item.range)}</small></button>`).join("")}</div></section>`).join("")
      || `<p class="period-no-results">No matching periods. Try another name or date.</p>`;
    elements.periodResults.scrollTop = 0;
  }

  function renderPeriodNavigation() {
    const context = periodContext();
    elements.periodRows.hidden = !context;
    elements.periodNote.hidden = !context;
    if (!context) return;
    const { pool, focus, parents } = context;
    const rank = state.organization === "geological" && state.periodLevel !== "auto" ? Number(state.periodLevel) : context.rank;
    const rows = Periods.rows(pool, state.viewStart, state.viewSpan, rank);
    if (rows.length) elements.children.hidden = true;
    else renderChildren(currentUnit());
    const crumbs = [`<button type="button" class="crumb" data-period-home>${escapeHtml(Periods.modes[state.organization])}</button>`, ...parents.map((item) => `<button type="button" class="crumb" data-period="${item.id}">${escapeHtml(item.label)}</button>`)];
    renderBreadcrumbs(crumbs);
    elements.viewRange.textContent = focus ? focus.label : Periods.modes[state.organization];
    if (state.viewSpan > 1e5 * DAYS_PER_YEAR) {
      const age = (day) => {
        const years = (Calendar.daysFromCivil(1950, 1, 1) - day) / DAYS_PER_YEAR / 1e6;
        return `${Number(Math.abs(years).toPrecision(4)).toLocaleString("en-US")} million years ${years >= 0 ? "ago" : "from now"}`;
      };
      elements.viewCaption.textContent = `Approx. ${age(state.viewStart)} – ${age(state.viewStart + state.viewSpan)}`;
    }
    if (focus) {
      const { previous, next } = periodNeighbors(context);
      elements.navPrev.disabled = !previous;
      elements.navNext.disabled = !next;
      elements.navPrev.setAttribute("aria-label", "Previous named period");
      elements.navNext.setAttribute("aria-label", "Next named period");
    }
    if (focus && !parents.length) {
      elements.zoomOut.disabled = false;
      elements.zoomOutLabel.textContent = "All periods";
      elements.zoomOut.title = "Show all periods in this organization";
    }
    if (parents.length) {
      elements.zoomOut.disabled = false;
      elements.zoomOutLabel.textContent = "Parent period";
      elements.zoomOut.title = `Zoom out to ${parents[parents.length - 1].label}`;
    }
    if (focus && pool.some((item) => item.parent === focus.id && item.start <= viewCenter() && item.end > viewCenter())) {
      elements.zoomIn.disabled = false;
      elements.zoomInLabel.textContent = "Subperiod";
      elements.zoomIn.title = "Zoom in to a smaller named period";
    }
    const html = rows.map(({label, lanes}) => `<div class="period-row"><span class="period-row-label">${escapeHtml(label)}</span>${lanes.map((lane) => `<div class="period-track">${lane.map((item) => {
      const left = Math.max(0, (item.start - state.viewStart) / state.viewSpan * 100);
      const right = Math.min(100, (item.end - state.viewStart) / state.viewSpan * 100);
      return `<button type="button" class="period-section${item.id === focus?.id ? " is-current" : ""}" style="left:${left}%;width:${right-left}%" data-period="${item.id}" title="${escapeHtml(`${item.label} · ${item.range} · ${item.region}`)}" aria-label="${escapeHtml(`${item.label}, ${item.range}, ${item.region}`)}">${escapeHtml(item.label)}</button>`;
    }).join("")}</div>`).join("")}</div>`).join("");
    if (elements.periodRows.dataset.html !== html) {
      elements.periodRows.innerHTML = html;
      elements.periodRows.dataset.html = html;
    }
    const source = focus?.source;
    elements.periodNote.innerHTML = `${rows.length ? "" : "No cataloged periods here; calendar sections shown. "}${state.organization === "geological" ? "Approximate boundaries · Ma = million years before 1950." : "Selected regional chronologies; approximate boundaries. Events stay worldwide."}${source ? ` <a href="${escapeHtml(source.url)}" target="_blank" rel="noopener">${escapeHtml(source.label)}</a>` : ""}`;
  }

  function attachPeriodHandlers() {
    elements.organizeBy.addEventListener("change", () => {
      state.organization = elements.organizeBy.value;
      state.regions = [];
      state.periodFocus = null;
      state.periodLevel = "auto";
      state.listKey = null;
      updatePeriodControls();
      scheduleRender();
      scheduleHashUpdate();
    });
    elements.periodLevel.addEventListener("change", () => {
      state.periodLevel = elements.periodLevel.value;
      scheduleRender();
      scheduleHashUpdate();
    });
    elements.regionOptions.addEventListener("change", () => {
      const inputs = [...elements.regionOptions.querySelectorAll("input")];
      const checked = inputs.filter((input) => input.checked).map((input) => input.value);
      if (!checked.length) { updatePeriodControls(); return; }
      state.regions = checked.length === inputs.length ? [] : checked;
      state.periodFocus = null;
      updatePeriodControls();
      scheduleRender();
      scheduleHashUpdate();
    });
    elements.periodBrowse.addEventListener("click", () => {
      elements.periodSearch.value = "";
      renderPeriodPicker();
      elements.periodDialog.showModal();
      elements.periodSearch.focus();
    });
    elements.periodSearch.addEventListener("input", renderPeriodPicker);
    elements.periodResults.addEventListener("click", (event) => {
      const id = event.target.closest("[data-period-choice]")?.dataset.periodChoice;
      const period = periodChoices(elements.periodSearch.value).find((item) => item.id === id);
      if (!period) return;
      elements.periodDialog.close();
      goToPeriod(period);
    });
    for (const container of [elements.breadcrumbs, elements.periodRows]) {
      container.addEventListener("click", (event) => {
        const period = Periods.items.find((item) => item.id === event.target.closest("[data-period]")?.dataset.period);
        if (period) goToPeriod(period);
        if (event.target.closest("[data-period-home]")) {
          const pool = Periods.catalogue(state.organization, state.regions);
          state.periodFocus = null;
          if (pool.length) goToUnit({ start: Math.min(...pool.map((item) => item.start)), end: Math.max(...pool.map((item) => item.end)) });
        }
      });
    }
    document.addEventListener("click", (event) => {
      if (!elements.periodRegions.contains(event.target)) elements.periodRegions.open = false;
    });
  }

  function renderChildren(unit) {
    const children = childrenOf(unit);
    const filterKey = filterQuery().toString();
    const key = `${unit.level}:${unit.start}:${unit.end}:${filterKey}`;
    if (state.childCounts.key !== key) {
      state.childCounts = { key, counts: null };
      clearTimeout(state.childTimer);
      if (children.length) {
        state.childTimer = setTimeout(() => loadChildCounts(key, children), 160);
      }
    }
    const counts = state.childCounts.counts;
    const highest = counts ? Math.max(1, ...counts) : 1;
    const center = viewCenter();
    const html = children
      .map((child, index) => {
        const count = counts ? counts[index] : null;
        const current = state.viewSpan < unit.end - unit.start - 1 && center >= child.start && center < child.end;
        const classes = `child${current ? " is-current" : ""}${count === 0 ? " is-empty" : ""}`;
        const share = count ? `${Math.max(4, (count / highest) * 100).toFixed(0)}%` : "0%";
        const countText = count === null ? "…" : `${count.toLocaleString("en-US")} event${count === 1 ? "" : "s"}`;
        return `<button type="button" class="${classes}" style="--share:${share}" data-start="${child.start}" data-end="${child.end}" title="${escapeHtml(unitLabel(child))}"><span class="child-label">${escapeHtml(unitLabel(child, true))}</span><span class="child-count">${countText}</span></button>`;
      })
      .join("");
    elements.children.hidden = children.length === 0;
    if (elements.children.dataset.html !== html) {
      elements.children.innerHTML = html;
      elements.children.dataset.html = html;
      if (elements.children.dataset.start !== String(unit.start)) elements.children.scrollLeft = 0;
      revealCurrentChild();
      elements.children.dataset.start = unit.start;
    }
  }

  function revealCurrentChild() {
    elements.children.querySelector(".is-current")?.scrollIntoView({ block: "nearest", inline: "nearest" });
  }

  async function loadChildCounts(key, children) {
    const params = filterQuery();
    params.set("edges", [...children.map((child) => Math.floor(child.start)), Math.ceil(children[children.length - 1].end)].join(","));
    try {
      const response = await requestData(`api/counts?${params}`);
      const data = await response.json();
      if (!response.ok || state.childCounts.key !== key) return;
      state.childCounts = { key, counts: data.counts };
      scheduleRender();
    } catch (error) {
      if (state.childCounts.key === key) state.childCounts = { key, counts: children.map(() => null) };
    }
  }

  function showTimelineEvent(event) {
    return state.organization === "calendar" || !Periods.isPeriod(event);
  }

  function listItem(item) {
    const classes = `list-item${item.span ? " is-span" : ""}${item.id === state.selectedId ? " is-selected" : ""}`;
    return `<div class="${classes}" data-event-id="${escapeHtml(item.id)}" data-start="${item.start}" data-end="${item.end}" style="--topic-color:${topicColor(item.topic)}"><button type="button" class="list-title">${escapeHtml(item.title)}</button><button type="button" class="list-date" title="Zoom to date">${escapeHtml(item.date)}</button></div>`;
  }

  function setListMode(all) {
    elements.highlights.setAttribute("aria-pressed", String(!all));
    elements.allEvents.setAttribute("aria-pressed", String(all));
    elements.listSearch.hidden = !all;
    elements.listPages.hidden = true;
    state.listKey = null;
    elements.eventListItems.scrollTop = 0;
    renderList();
  }

  function renderAllEvents() {
    const params = filterQuery();
    params.set("start", Math.floor(state.viewStart));
    params.set("end", Math.ceil(state.viewStart + state.viewSpan));
    if (elements.listSearch.value.trim()) params.set("q", elements.listSearch.value.trim());
    const scope = params.toString();
    if (state.listScope !== scope) {
      state.listScope = scope;
      state.listOffset = 0;
    }
    params.set("offset", state.listOffset);
    const key = params.toString();
    if (state.listKey === key) return;
    state.listKey = key;
    clearTimeout(state.listTimer);
    elements.listPages.hidden = true;
    elements.eventListItems.innerHTML = '<p class="list-more">Loading events…</p>';
    state.listTimer = setTimeout(async () => {
      try {
        const response = await requestData(`api/list?${key}`);
        if (!response.ok) throw new Error();
        const { items, total } = await response.json();
        if (state.listKey !== key) return;
        if (!items.length && state.listOffset) {
          state.listOffset = 0;
          renderAllEvents();
          return;
        }
        state.listEnd = state.listOffset + items.length;
        elements.listPosition.textContent = `${state.listOffset + 1}–${state.listEnd} of ${total.toLocaleString("en-US")}`;
        elements.listPrev.disabled = !state.listOffset;
        elements.listNext.disabled = state.listEnd >= total;
        elements.listPages.hidden = !items.length;
        const firstOngoing = items.findIndex((item) => item.start < Number(params.get("start")));
        const html = items.map(listItem);
        if (firstOngoing >= 0) html.splice(firstOngoing, 0, '<div class="list-group">Started earlier</div>');
        elements.eventListItems.innerHTML = html.join("") || '<p class="list-more">No matching events in this period.</p>';
        elements.eventListItems.scrollTop = 0;
      } catch {
        if (state.listKey === key) elements.eventListItems.innerHTML = '<button type="button" class="text-button list-more" data-retry>Could not load events. Retry</button>';
      }
    }, 140);
  }

  function renderList() {
    if (elements.eventList.hidden) return;
    if (!elements.listSearch.hidden) return renderAllEvents();
    const viewEnd = state.viewStart + state.viewSpan;
    const spans = state.spans.filter(showTimelineEvent).filter((span) => span.end >= Math.floor(state.viewStart) && span.start < viewEnd);
    const points = state.points.filter(showTimelineEvent).filter((point) => point.start >= state.viewStart && point.start < viewEnd);
    const ongoing = spans.filter((span) => span.start < state.viewStart).sort((a, b) => b.score - a.score);
    const items = [...spans.filter((span) => span.start >= state.viewStart), ...points].sort((a, b) => a.start - b.start || b.score - a.score);
    const key = `${currentLevelIndex()}#${[...items, ...ongoing].map((item) => item.id).join("|")}#${state.selectedId}#${state.inView}#${state.fetching}#${state.linking}`;
    if (key === state.listKey) return;
    state.listKey = key;
    const groupLevel = Math.min(LEVELS.length - 1, currentLevelIndex() + 1);
    const html = [];
    let group = null;
    for (const item of items) {
      const label = unitLabel(unitAt(groupLevel, item.start));
      if (label !== group) {
        group = label;
        html.push(`<div class="list-group">${escapeHtml(label)}</div>`);
      }
      html.push(listItem(item));
    }
    if (!items.length && !ongoing.length) {
      html.push(`<p class="list-more">${state.linking ? "Linking events to Wikidata…" : state.fetching ? "Fetching this period from Wikipedia…" : state.inView ? "Zoom in or increase detail to see more." : "Nothing recorded here yet."}</p>`);
    } else if (state.inView > points.length + spans.length) {
      const hidden = (state.inView - points.length - spans.length).toLocaleString("en-US");
      html.push(`<button type="button" class="text-button list-more" data-show-all>${hidden} more in this period · View all</button>`);
    }
    if (ongoing.length) {
      html.push(`<div class="list-group">Also ongoing</div>`, ...ongoing.map(listItem));
    }
    elements.eventListItems.innerHTML = html.join("");
  }

  function highlightEvent(eventId, on) {
    for (const key of [`card:${eventId}`, `span:${eventId}`, `stem:${eventId}`, `dot:${eventId}`]) {
      const element = elementCache.get(key);
      if (element) element.classList.toggle("is-hovered", on);
    }
  }

  function setListOpen(open) {
    if (open && !elements.detailPanel.hidden) closeDetail();
    elements.eventList.hidden = !open;
    elements.listToggle.setAttribute("aria-pressed", String(open));
    state.listKey = null;
    scheduleRender();
  }

  function handleNavigationKey(event) {
    if (event.key === "ArrowLeft" || event.key === "ArrowRight") {
      const direction = event.key === "ArrowLeft" ? -1 : 1;
      if (event.shiftKey) setView(state.viewStart + direction * state.viewSpan * 0.15, state.viewSpan);
      else stepUnit(direction);
    } else if (event.key === "ArrowUp" || event.key === "-" || event.key === "_") {
      zoomOutOneLevel();
    } else if (event.key === "ArrowDown" || event.key === "+" || event.key === "=") {
      zoomInOneLevel();
    } else {
      return false;
    }
    event.preventDefault();
    return true;
  }

  function attachNavigatorHandlers() {
    elements.navPrev.addEventListener("click", () => stepUnit(-1));
    elements.navNext.addEventListener("click", () => stepUnit(1));
    elements.zoomOut.addEventListener("click", zoomOutOneLevel);
    elements.zoomIn.addEventListener("click", zoomInOneLevel);
    for (const container of [elements.breadcrumbs, elements.children]) {
      container.addEventListener("click", (event) => {
        const target = event.target.closest("[data-start]");
        if (target) goToUnit({ start: parseFloat(target.dataset.start), end: parseFloat(target.dataset.end) });
      });
    }
    elements.listToggle.addEventListener("click", () => setListOpen(!elements.detailPanel.hidden || elements.eventList.hidden));
    elements.highlights.addEventListener("click", () => setListMode(false));
    elements.allEvents.addEventListener("click", () => setListMode(true));
    elements.listSearch.addEventListener("input", renderList);
    elements.listPrev.addEventListener("click", () => {
      state.listOffset = Math.max(0, state.listOffset - 50);
      renderList();
    });
    elements.listNext.addEventListener("click", () => {
      state.listOffset = state.listEnd;
      renderList();
    });
    document.getElementById("list-close").addEventListener("click", () => {
      setListOpen(false);
      elements.listToggle.focus();
    });
    elements.eventListItems.addEventListener("click", (event) => {
      if (event.target.closest("[data-show-all], [data-retry]")) return setListMode(true);
      const item = event.target.closest("[data-event-id]");
      if (item && event.target.closest(".list-date")) {
        const { start, end } = item.dataset;
        if (window.matchMedia("(max-width: 860px)").matches) setListOpen(false);
        focusDate({ start: Number(start), end: Number(end), span: item.classList.contains("is-span") });
      } else if (item) selectEvent(item.dataset.eventId);
    });
    elements.eventListItems.addEventListener("pointerover", (event) => {
      const item = event.target.closest("[data-event-id]");
      if (item) highlightEvent(item.dataset.eventId, true);
    });
    elements.eventListItems.addEventListener("pointerout", (event) => {
      const item = event.target.closest("[data-event-id]");
      if (item) highlightEvent(item.dataset.eventId, false);
    });
    document.addEventListener("keydown", (event) => {
      if (event.target === document.body) handleNavigationKey(event);
    });
    setListOpen(window.innerWidth > LIST_OPEN_MIN_WIDTH);
  }

  function render() {
    state.width = Math.max(1, elements.stage.clientWidth);
    state.height = Math.max(1, elements.stage.clientHeight);
    const previousView = state.renderedView;
    elements.stage.classList.toggle("is-navigating", !!previousView
      && (previousView.start !== state.viewStart || previousView.span !== state.viewSpan));
    state.renderedView = { start: state.viewStart, span: state.viewSpan };
    for (const element of elementCache.values()) if (element.dataset.frame !== "leaving") element.dataset.frame = "stale";

    elements.stage.style.setProperty("--axis-height", `${axisHeight()}px`);
    const spanLayout = layoutSpans();
    for (const item of spanLayout.placed) {
      const element = renderMarker(item.span, true);
      element.style.left = `${item.left.toFixed(1)}px`;
      element.style.top = `${item.lane * SPAN_LANE_HEIGHT}px`;
      const width = Math.max(8, item.right - item.left);
      element.style.width = `${width.toFixed(1)}px`;
      element.classList.toggle("is-narrow", width < SPAN_LABEL_MIN_WIDTH);
      element.classList.toggle("is-compact", width < spanLabelWidth(item.span));
      element.classList.toggle("is-open-left", item.openLeft);
      element.classList.toggle("is-selected", item.span.id === state.selectedId);
    }

    const pointLayout = layoutPoints(spanLayout.height + 4, spanLayout.compact);
    for (const item of pointLayout.placed) {
      const member = state.clusters.get(item.event.id)?.members[item.event.index] || item.event;
      const card = renderMarker(item.event, false);
      const selected = member.id === state.selectedId;
      card.style.left = `${item.x.toFixed(1)}px`;
      card.style.top = `${item.top.toFixed(0)}px`;
      card.style.transform = `translateX(${(item.left - item.x).toFixed(1)}px)`;
      card.style.width = `${item.width}px`;
      card.style.setProperty("--anchor", `${(item.x - item.left).toFixed(1)}px`);
      card.classList.toggle("align-right", item.alignRight);
      card.classList.toggle("is-major", item.major);
      card.classList.toggle("is-selected", selected);
      const stem = reuseElement(`stem:${item.event.id}`, () => createDecoration("event-stem", item.event));
      stem.style.setProperty("--topic-color", topicColor(member.topic));
      stem.style.left = `${item.x.toFixed(1)}px`;
      stem.style.top = `${(item.top + 11).toFixed(0)}px`;
      stem.style.height = `${Math.max(0, pointLayout.axisTop - item.top - 11)}px`;
      const dot = reuseElement(`dot:${item.event.id}`, () => createDecoration("event-dot", item.event));
      stem.classList.toggle("is-selected", selected);
      dot.classList.toggle("is-selected", selected);
      dot.style.setProperty("--topic-color", topicColor(member.topic));
      dot.style.left = `${item.x.toFixed(1)}px`;
      dot.style.top = `${(pointLayout.axisTop - 3.5).toFixed(1)}px`;
      animateMarker(card, pointLayout.axisTop - item.top - 11);
      animateMarker(stem, 0, true);
      animateMarker(dot, 0);
    }

    for (const [key, element] of elementCache) {
      if (element.dataset.frame === "stale") {
        retireElement(key, element);
      }
    }

    const axisParts = renderAxis();
    for (const item of pointLayout.unplaced) {
      axisParts.push(`<div class="density-mark" style="left:${item.x.toFixed(1)}px" title="${escapeHtml(item.event.title)}"></div>`);
    }
    elements.axis.innerHTML = axisParts.join("");

    const visibleCount = spanLayout.placed.length + pointLayout.placed.length;
    if (state.loadError) {
      elements.inViewCount.textContent = `Could not load events (${state.loadError}). Retrying…`;
    } else if (state.inView !== null) {
      const total = state.inView.toLocaleString("en-US");
      const fetching = state.linking ? " · linking to Wikidata…" : state.fetching
        ? " · fetching from Wikipedia…"
        : state.retryAfter ? " · Wikipedia unavailable, retrying later" : state.nearby ? " · loading nearby periods…" : "";
      const marks = `${visibleCount} marker${visibleCount === 1 ? "" : "s"}`;
      const events = `${total} event${state.inView === 1 ? "" : "s"}`;
      elements.inViewCount.textContent = (state.width < 480 ? events : `${marks} · ${events}`) + fetching;
    }
    renderNavigator();
    renderList();
    renderOverview();
    const nothingVisible = state.inView !== null && visibleCount === 0;
    elements.emptyMessage.hidden = !nothingVisible;
    if (nothingVisible) {
      elements.emptyMessage.textContent = state.loadError ? "Reconnecting to the timeline…"
        : state.retryAfter && !state.inView ? "No saved events here. Wikipedia is unavailable. Retrying automatically."
        : state.linking ? "Linking events to Wikidata…"
        : state.fetching ? "Fetching this period from Wikipedia…"
        : state.inView > 0
        ? "No highlights at this scale. Try more detail or open Events → All events."
        : Object.keys(state.filters).length
        ? "No events match these filters in this period. Zoom out, pan, or remove a filter."
        : "No events in this period yet. Zoom out or pan to explore.";
    }
  }

  function renderMarker(event, span) {
    const key = `${span ? "span" : "card"}:${event.id}`;
    const element = reuseElement(key, () => {
      const marker = document.createElement("div");
      marker.className = span ? "stratum" : "event-flag";
      marker.dataset.eventId = event.id;
      (span ? elements.spanLayer : elements.pointLayer).appendChild(marker);
      return marker;
    });
    const count = event.groupCount || 0;
    const index = event.index || 0;
    const member = state.clusters.get(event.id)?.members[index] || event;
    element.member = member;
    const label = escapeHtml(member.label || member.title);
    const date = escapeHtml(markerDate(member));
    const zoom = `<button type="button" data-action="zoom" title="Zoom to ${escapeHtml(member.date)}" class="${span ? "stratum" : "flag"}-date">${date}</button>`;
    const badge = count ? `<button type="button" data-action="next" title="Next event in group" aria-label="Next event, ${index + 1} of ${count}" class="flag-count">${index + 1}/${count}</button>` : "";
    const html = span
      ? `<button type="button" class="stratum-label">${label}</button>${zoom}`
      : `<span class="flag-meta">${badge}${zoom}</span><button type="button" class="flag-title">${label}</button>`;
    if (element.markerHtml !== html) {
      const refocus = document.activeElement && element.querySelector(".flag-count") === document.activeElement;
      element.markerHtml = html;
      element.innerHTML = html;
      if (refocus) element.querySelector(".flag-count")?.focus({ preventScroll: true });
    }
    element.style.setProperty("--topic-color", topicColor(member.topic));
    element.title = `${member.preview || member.title} (${member.date})`;
    return element;
  }

  function activateMarker(target) {
    const marker = target.closest?.("[data-event-id]");
    if (!marker?.member) return;
    const action = target.dataset.action;
    if (action === "next") {
      const group = state.clusters.get(marker.dataset.eventId);
      if (!group) return;
      const index = group.members.findIndex(item => item.id === group.current);
      group.current = group.members[(index + 1) % group.members.length].id;
      scheduleRender();
    } else if (action === "zoom") {
      focusDate(marker.member);
    } else {
      selectEvent(marker.member.id);
    }
  }

  let dateRequest = 0;

  async function focusDate({ start, end, span }) {
    stopAnimation();
    if (span) return showRange(start, end + 1, 0);
    const token = dateRequest;
    const age = Math.max(0, (Calendar.daysFromCivil(1950, 1, 1) - start) / DAYS_PER_YEAR);
    const minimum = Math.max(7, Math.round(age / 2), Math.round((age - 10000) * DAYS_PER_YEAR * 0.005));
    // Count outward in both directions, excluding events on the center date.
    const radii = Array.from({ length: 12 }, (_, i) => minimum * 2 ** i);
    const params = filterQuery();
    params.set("edges", [...radii.map(r => start - r).reverse(), start, start + 1, ...radii.map(r => start + 1 + r)].join(","));
    let radius = minimum * 4;
    try {
      const response = await requestData(`api/counts?${params}`, { signal: AbortSignal.timeout(1800) });
      if (response.ok) {
        const { counts } = await response.json();
        let nearby = 0;
        for (const [i, r] of radii.entries()) {
          nearby += counts[radii.length - 1 - i] + counts[radii.length + 1 + i];
          if (nearby >= 8 || (nearby >= 3 && i >= 4)) {
            radius = r;
            break;
          }
        }
      }
    } catch {
      // Fall back to an age-based window when counts are unavailable.
    }
    if (token === dateRequest && !state.animation) animateTo(start - radius, 2 * radius);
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
    state.fetchTimer = null;
    const viewEnd = state.viewStart + state.viewSpan;
    const params = filterQuery();
    const view = {
      start: Math.floor(state.viewStart), end: Math.ceil(viewEnd),
      width: state.width, detail: state.detail, filterKey: params.toString(),
    };
    const loaded = state.loaded;
    if (!state.inFlight && loaded && loaded.start === view.start && loaded.end === view.end
        && loaded.detail === view.detail && loaded.width === view.width && loaded.filterKey === view.filterKey) return;
    const fetchStart = Math.floor(state.viewStart - state.viewSpan * 0.5);
    const fetchEnd = Math.ceil(viewEnd + state.viewSpan * 0.5);
    const buckets = Math.max(8, Math.min(80, Math.round((state.width * 2) / BUCKET_PIXELS)));
    params.set("start", fetchStart);
    params.set("end", fetchEnd);
    params.set("count_start", view.start);
    params.set("count_end", view.end);
    if (elements.loadNearby.checked && !document.hidden) params.set("nearby", "1");
    params.set("buckets", buckets);
    params.set("per", [2, 3, 5, 7, 10][state.detail]);
    params.set("detail", state.detail);
    if (state.inFlight) state.inFlight.abort();
    const controller = new AbortController();
    const timeout = setTimeout(() => controller.abort(), 15000);
    state.inFlight = controller;
    const serial = ++state.requestSerial;
    const current = () => serial === state.requestSerial && view.filterKey === filterQuery().toString()
      && view.width === state.width && view.detail === state.detail
      && view.start === Math.floor(state.viewStart) && view.end === Math.ceil(state.viewStart + state.viewSpan);
    elements.progress.hidden = false;
    try {
      const response = await requestData(`api/events?${params}`, {
        signal: controller.signal, headers: { "X-Timeline-View": state.viewer },
      });
      const data = await response.json();
      if (!current()) return;
      if (!response.ok) throw new Error(data.error || response.statusText);
      state.points = data.points;
      state.spans = data.spans;
      state.loadError = null;
      state.failures = 0;
      state.retryAfter = data.retryAfter || 0;
      const finishedFetching = state.fetching > 0 && !data.fetching;
      const addedNearby = data.prefetchCount !== undefined && data.prefetchCount !== state.prefetchCount;
      state.prefetchCount = data.prefetchCount || 0;
      state.nearby = !!data.nearby;
      const viewChanged = finishedFetching || state.inView !== data.inView;
      if (viewChanged || addedNearby) state.childCounts.key = null;
      if (viewChanged) state.listKey = null;
      state.inView = data.inView;
      state.fetching = data.fetching;
      state.linking = !!data.linking;
      state.loaded = data.fetching || state.nearby || state.retryAfter ? null : view;
      if (finishedFetching || addedNearby) {
        if (!state.overviewDragging) refreshOverview();
        loadMeta();
      }
      if (!state.fetchTimer && (data.fetching || state.nearby) && !document.hidden) {
        state.fetchTimer = setTimeout(fetchEvents, data.fetching ? LIVE_REFRESH_MS : NEARBY_REFRESH_MS);
      }
      if (!state.fetchTimer && state.retryAfter && !document.hidden) {
        state.fetchTimer = setTimeout(fetchEvents, state.retryAfter * 1000);
      }
      scheduleRender();
    } catch (error) {
      if (current()) {
        state.loadError = error.name === "AbortError" ? "timeout" : error.message;
        state.loaded = null;
        scheduleRender();
        const delay = Math.min(30000, LIVE_REFRESH_MS * 2 ** state.failures++);
        if (!state.fetchTimer && !document.hidden) state.fetchTimer = setTimeout(fetchEvents, delay);
      }
    } finally {
      clearTimeout(timeout);
      if (serial === state.requestSerial) {
        state.inFlight = null;
        elements.progress.hidden = true;
      }
    }
  }

  function scheduleHashUpdate() {
    clearTimeout(state.hashTimer);
    state.hashTimer = setTimeout(() => {
      const params = filterQuery();
      params.set("start", Math.round(state.viewStart));
      params.set("span", Math.max(1, Math.round(state.viewSpan)));
      if (state.detail !== 2) params.set("detail", state.detail);
      if (state.selectedId) params.set("event", state.selectedId);
      if (state.organization !== "calendar") params.set("organize", state.organization);
      if (state.regions.length) params.set("regions", state.regions.join("|"));
      if (state.periodFocus) params.set("section", state.periodFocus);
      if (state.periodLevel !== "auto") params.set("level", state.periodLevel);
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
    result.organization = Object.hasOwn(Periods.modes, params.get("organize")) ? params.get("organize") : "calendar";
    const regions = new Set(Periods.catalogue(result.organization).map((item) => item.region));
    result.regions = [...new Set((params.get("regions") || "").split("|"))].filter((region) => regions.has(region));
    result.periodFocus = Periods.catalogue(result.organization, result.regions).some((item) => item.id === params.get("section")) ? params.get("section") : null;
    result.periodLevel = ["0", "1", "2", "3"].includes(params.get("level")) ? params.get("level") : "auto";
    result.detail = /^[0-4]$/.test(params.get("detail")) ? Number(params.get("detail")) : 2;
    result.event = params.get("event");
    return result;
  }

  function attachPointerHandlers() {
    const pointers = new Map();
    let drag = null;
    let pinch = null;
    let emptyClicks = 0;

    elements.stage.addEventListener("pointerdown", (event) => {
      if (pointers.size >= 2 || (event.button !== 0 && event.pointerType === "mouse")) return;
      stopAnimation();
      elements.stage.setPointerCapture(event.pointerId);
      pointers.set(event.pointerId, { x: event.clientX, y: event.clientY });
      const bounds = elements.stage.getBoundingClientRect();
      if (pointers.size === 1) {
        drag = { startX: event.clientX, startY: event.clientY, startView: state.viewStart, moved: false, target: event.target };
      } else if (pointers.size === 2) {
        const [first, second] = [...pointers.values()];
        const centerX = (first.x + second.x) / 2 - bounds.left;
        pinch = {
          distance: Math.max(10, Math.hypot(first.x - second.x, first.y - second.y)),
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
        const distance = Math.max(10, Math.hypot(first.x - second.x, first.y - second.y));
        const centerX = (first.x + second.x) / 2 - bounds.left;
        const span = pinch.span * (pinch.distance / distance);
        setView(pinch.anchorDay - (centerX / state.width) * span, span);
        return;
      }
      if (drag) {
        const deltaX = event.clientX - drag.startX;
        if (Math.hypot(deltaX, event.clientY - drag.startY) > (event.pointerType === "touch" ? 8 : 4)) {
          drag.moved = true;
          elements.stage.classList.add("is-dragging");
        }
        if (drag.moved) setView(drag.startView - (deltaX / state.width) * state.viewSpan, state.viewSpan);
      }
    });

    function finish(event) {
      if (!pointers.has(event.pointerId)) return;
      pointers.delete(event.pointerId);
      if (pinch && pointers.size === 1) {
        const [remaining] = pointers.values();
        drag = { startX: remaining.x, startY: remaining.y, startView: state.viewStart, moved: true };
      }
      if (pointers.size < 2) pinch = null;
      // Pointer capture retargets double-clicks to the stage, even over a button.
      const clicked = drag && !drag.moved && event.type === "pointerup";
      emptyClicks = clicked && drag.target === elements.stage ? emptyClicks + 1 : 0;
      if (clicked) {
        activateMarker(drag.target);
      }
      if (pointers.size === 0) {
        drag = null;
        elements.stage.classList.remove("is-dragging");
      }
    }

    elements.stage.addEventListener("pointerover", (event) => {
      const target = event.target.closest("[data-event-id]");
      if (target) highlightEvent(target.dataset.eventId, true);
    });
    elements.stage.addEventListener("pointerout", (event) => {
      const target = event.target.closest("[data-event-id]");
      if (target) highlightEvent(target.dataset.eventId, false);
    });
    elements.stage.addEventListener("pointerup", finish);
    elements.stage.addEventListener("pointercancel", finish);
    elements.stage.addEventListener("lostpointercapture", finish);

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
      if (emptyClicks < 2 || event.target !== elements.stage) return;
      emptyClicks = 0;
      const bounds = elements.stage.getBoundingClientRect();
      const anchorDay = xToDay(event.clientX - bounds.left);
      const span = state.viewSpan / (event.shiftKey ? 0.4 : 2.5);
      animateTo(anchorDay - ((event.clientX - bounds.left) / state.width) * span, span, 300);
    });

    elements.stage.addEventListener("keydown", handleNavigationKey);
    elements.stage.addEventListener("click", event => {
      if (event.detail === 0) activateMarker(event.target);
    });
  }

  async function selectEvent(eventId) {
    const cluster = state.points.find((event) => event.id === eventId && event.kind === "cluster");
    if (cluster) {
      const span = Math.min(state.viewSpan / 2, Math.max(1, state.viewSpan / 100, (cluster.zoomEnd - cluster.zoomStart) * 1.15));
      const center = (cluster.zoomStart + cluster.zoomEnd) / 2;
      animateTo(center - span / 2, span);
      elements.stage.focus({ preventScroll: true });
      return;
    }
    if (elements.detailPanel.hidden) state.detailTrigger = document.activeElement;
    state.selectedId = eventId;
    scheduleRender();
    scheduleHashUpdate();
    elements.detailPanel.hidden = false;
    elements.listToggle.setAttribute("aria-pressed", "false");
    elements.detailClose.focus({ preventScroll: true });
    elements.detailContent.scrollTop = 0;
    elements.detailContent.innerHTML = `<p class="detail-kicker">Loading…</p>`;
    try {
      const response = await requestData(`api/event?id=${encodeURIComponent(eventId)}`);
      if (!response.ok) throw new Error(response.status === 404 ? "This event is no longer in the database." : "Couldn’t load this event. Please try again.");
      const detail = await response.json();
      if (state.selectedId !== eventId) return;
      state.selectedId = detail.id;
      scheduleHashUpdate();
      elements.detailContent.innerHTML = renderDetail(detail);
      elements.detailContent.dataset.start = detail.start;
      elements.detailContent.dataset.end = detail.end;
      elements.detailContent.dataset.span = detail.span;
    } catch (error) {
      if (state.selectedId !== eventId) return;
      elements.detailContent.innerHTML = `<p>${escapeHtml(error.message)}</p>`;
    }
    scheduleRender();
  }

  function closeDetail() {
    state.selectedId = null;
    elements.detailPanel.hidden = true;
    elements.listToggle.setAttribute("aria-pressed", String(!elements.eventList.hidden));
    const trigger = state.detailTrigger;
    if (trigger && trigger.isConnected && trigger.getClientRects().length) trigger.focus({ preventScroll: true });
    else elements.stage.focus({ preventScroll: true });
    state.detailTrigger = null;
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
    sections.push(`<button type="button" data-action="zoom-to-event" title="Zoom to date" class="detail-kicker">${escapeHtml(detail.date)}</button>`);
    const heading = detail.label && !detail.label.endsWith("…") ? detail.label : detail.title;
    sections.push(`<h2>${escapeHtml(heading)}</h2>`);
    sections.push(`<div class="detail-actions"><button type="button" data-action="zoom-to-event">Zoom to this event</button></div>`);
    if (detail.description && detail.description.replace(/\.$/, "") !== heading) {
      sections.push(`<p class="detail-description">${escapeHtml(detail.description)}</p>`);
    }
    if (detail.license.name) {
      const attribution = detail.permanentUrl
        ? `Text from the English Wikipedia article <a href="${escapeHtml(detail.sourceUrl)}" target="_blank" rel="noopener">${escapeHtml(detail.sourceName.replace("Wikipedia: ", ""))}</a> (<a href="${escapeHtml(detail.permanentUrl)}" target="_blank" rel="noopener">revision ${escapeHtml(detail.revision)}</a>, <a href="${escapeHtml(detail.authorsUrl)}" target="_blank" rel="noopener">authors</a>), licensed <a href="${escapeHtml(detail.license.url)}" target="_blank" rel="noopener">CC BY-SA 4.0</a>. ${escapeHtml(detail.license.changes)}`
        : `Description and dates from <a href="${escapeHtml(detail.sourceUrl)}" target="_blank" rel="noopener">Wikidata</a>, <a href="${escapeHtml(detail.license.url)}" target="_blank" rel="noopener">CC0</a>.`;
      sections.push(`<p class="detail-license">${attribution}</p>`);
    }
    if (detail.parents.length) {
      const parentItems = detail.parents.map((parent) => `<li class="parent-item${parent.weak ? " is-weak" : ""}">${chip("parent", parent.qid, parent.label)}<span class="parent-reason">${escapeHtml(parent.reason)}</span></li>`);
      sections.push(`<div class="detail-section"><h3>Part of</h3><ul class="parent-list">${parentItems.join("")}</ul></div>`);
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
    if (detail.histories?.length) {
      sections.push(`<div class="detail-section"><h3>History by country</h3><div class="detail-chips">${detail.histories.map((name) => chip("history", name, name)).join("")}</div></div>`);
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
      const notes = detail.alsoDescribed.map((item) => {
        const revision = item.sourceName.startsWith("Wikipedia:") && item.permanent
          ? ` (<a href="${escapeHtml(item.permanent)}" target="_blank" rel="noopener">revision ${escapeHtml(item.revision)}</a>)` : "";
        const authors = item.authorsUrl ? `, <a href="${escapeHtml(item.authorsUrl)}" target="_blank" rel="noopener">authors</a>` : "";
        const license = item.licenseUrl ? `, <a href="${escapeHtml(item.licenseUrl)}" target="_blank" rel="noopener">${escapeHtml(item.license)}</a>` : "";
        return `<div class="also-described">${escapeHtml(item.text)}<br><small>Also recorded on <a href="${escapeHtml(item.source)}" target="_blank" rel="noopener">${escapeHtml(item.sourceName)}</a>${revision}${authors}${license}. ${item.changes ? escapeHtml(item.changes) : "Matched by event and date."}</small></div>`;
      }).join("");
      sections.push(`<div class="detail-section"><h3>Also described</h3>${notes}</div>`);
    }
    return sections.join("");
  }

  function filtersChanged() {
    renderFilterChips();
    state.loaded = null;
    scheduleFetch(true);
    scheduleHashUpdate();
  }

  function applyFilter(type, value, label, start, end) {
    state.filters[type] = value;
    state.filterLabels[type] = label;
    filtersChanged();
    if (["parent", "period", "subject"].includes(type) && Number.isFinite(start) && Number.isFinite(end)) {
      showRange(start, end);
    } else if (type === "history" && (state.viewSpan > HUMAN_SCALE_YEARS * DAYS_PER_YEAR || state.viewStart + state.viewSpan < HUMAN_HISTORY_START_DAY)) {
      showNamedView("human");
    }
  }

  function removeFilter(type) {
    for (const key of type ? [type] : FILTER_TYPES) {
      delete state.filters[key];
      delete state.filterLabels[key];
    }
    filtersChanged();
  }

  function renderFilterChips() {
    document.querySelectorAll("[data-topic], [data-history]").forEach((button) => {
      const type = button.dataset.history ? "history" : "topic";
      button.setAttribute("aria-pressed", String(state.filters[type] === button.dataset[type]));
    });
    const filters = FILTER_TYPES.filter((type) => state.filters[type]);
    const tags = filters
      .map(
        (type) =>
          `<span class="filter-tag">${FILTER_TYPE_NAMES[type]} <b>${escapeHtml(state.filterLabels[type] || state.filters[type])}</b><button type="button" data-remove-filter="${type}" aria-label="Remove ${FILTER_TYPE_NAMES[type]} filter">×</button></span>`,
      )
      .join("");
    elements.activeFilters.innerHTML = tags + (filters.length > 1
      ? '<button type="button" class="text-button" data-remove-filter="">Clear all</button>' : "");
  }

  async function loadFilterLabels() {
    await Promise.all(
      FILTER_TYPES.filter((type) => state.filters[type] && !state.filterLabels[type]).map(async (type) => {
        const value = state.filters[type];
        try {
          const response = await requestData(`api/label?type=${type}&value=${encodeURIComponent(value)}`);
          if (!response.ok) return;
          const data = await response.json();
          if (state.filters[type] === value) state.filterLabels[type] = data.label;
        } catch {
          // The chip falls back to the filter value.
        }
      }),
    );
    renderFilterChips();
  }

  function searchDate(query) {
    return query.toLowerCase() === "today" ? { day: state.maxDay - 0.5, spanDays: 1 } : Calendar.parseJump(query);
  }

  function jumpOptionHtml(query) {
    const target = searchDate(query);
    if (!target || target.day - target.spanDays / 2 >= state.maxDay || target.day + target.spanDays / 2 <= state.minDay) return "";
    return `<div class="search-group">Go to</div><button type="button" role="option" class="search-option is-jump" data-jump-day="${target.day}" data-jump-span="${target.spanDays}"><span class="option-label">${escapeHtml(query)}</span><span class="option-meta">↵</span></button>`;
  }

  function facetOptionsHtml(data) {
    const query = elements.searchInput.value.trim().toLowerCase().replace(/\s+/g, " ");
    const count = (item) => `${item.count.toLocaleString("en-US")} ${item.count === 1 ? "event" : "events"}`;
    const parents = new Set(data.parents.map((item) => item.label.toLowerCase()));
    const periods = data.periods.filter((item) => !parents.has(item.label.toLowerCase()));
    const periodIds = new Set(periods.map((item) => item.value));
    const events = data.events.filter((item) => !periodIds.has(item.value) && !parents.has(item.label.toLowerCase()));
    const broad = data.topics.length > 0 || query.length < 3;
    const limit = broad ? 2 : query.includes(" ") ? 6 : 4;
    const discover = data.discover || [];
    const onlineIds = new Set(discover.map((item) => item.value));
    const local = (items) => items.filter((item) => !onlineIds.has(item.value)).slice(0, limit);
    const groups = [
      ["Topics", data.topics.filter((item) => item.type === "topic"), count],
      ["History by country", data.topics.filter((item) => item.type === "history"), count],
      ["Larger events", data.parents.slice(0, limit), count],
      ["People", local(data.people), count],
      ["Subjects", local(data.subjects || []), count],
      ["From Wikidata", discover, () => "Load dates"],
      ["Periods", periods.slice(0, limit), (item) => item.detail],
      ["Events", events.slice(0, limit), (item) => item.detail],
    ];
    const rank = ([, items]) => {
      if (items[0]?.type === "discover" && data.topics.length) return 1;
      if (items.some((item) => item.label.toLowerCase() === query)) return 4;
      if (items[0]?.type === "topic" || items[0]?.type === "history") return items[0] === data.topics[0] ? 3.5 : 3;
      if (items[0]?.type === "discover") return 1.5;
      if (items.some((item) => item.label.toLowerCase().startsWith(query))) return 2;
      return items.some((item) => item.label.toLowerCase().includes(" " + query)) ? 1 : 0;
    };
    groups.sort((a, b) => rank(b) - rank(a));
    const html = [];
    if (data.alternatives?.length) {
      html.push('<div class="search-group">Did you mean</div>');
      for (const name of data.alternatives) {
        html.push(`<button type="button" class="search-option" role="option" data-correction="${escapeHtml(name)}"><span class="option-label">${escapeHtml(name)}</span><span class="option-meta">Search</span></button>`);
      }
    }
    for (const [title, items, meta] of groups) {
      if (!items.length) continue;
      html.push(`<div class="search-group">${title}</div>`);
      for (const item of items) {
        const bounds = item.start !== undefined && item.start !== null ? ` data-start="${item.start}" data-end="${item.end}"` : "";
        const description = item.detail && (item.type === "discover" || (item.count && !broad)) ? `<small>${escapeHtml(item.detail)}</small>` : "";
        html.push(
          `<button type="button" tabindex="-1" role="option" class="search-option" data-filter-type="${item.type}" data-value="${escapeHtml(item.value)}" data-label="${escapeHtml(item.label)}"${bounds}><span class="option-label">${escapeHtml(item.label)}${description}</span><span class="option-meta">${escapeHtml(meta(item))}</span></button>`,
        );
      }
    }
    return html.join("");
  }

  function canSuggest(query) {
    return state.online && elements.liveSearch.checked && !document.hidden && query.length >= 3 && query.length <= 100
      && /\p{L}/u.test(query) && !/@|:\/\//.test(query) && !searchDate(query);
  }

  async function searchRequest(path, q) {
    const controller = new AbortController();
    const timeout = setTimeout(() => controller.abort(), path === "suggest" ? 15000 : 65000);
    try {
      const response = await requestData(`api/${path}`, {
        method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ q }), signal: controller.signal,
      });
      if (!response.ok) throw new Error();
      return await response.json();
    } finally {
      clearTimeout(timeout);
    }
  }

  function showSuggestions(html, chooseFirst = false) {
    elements.searchResults.innerHTML = html || '<div class="search-empty">No matches. Try another name or date.</div>';
    elements.searchInput.removeAttribute("aria-activedescendant");
    const options = elements.searchResults.querySelectorAll(".search-option");
    options.forEach((option, index) => {
      option.id = `search-option-${index}`;
      option.tabIndex = -1;
    });
    elements.searchResults.scrollTop = 0;
    elements.searchResults.removeAttribute("aria-busy");
    elements.searchResults.hidden = false;
    elements.searchInput.setAttribute("aria-expanded", "true");
    state.activeOption = -1;
    if (chooseFirst && options.length && !options[0].dataset.correction) chooseSearchOption(options[0]);
  }

  async function updateSearchResults(chooseFirst = false) {
    clearTimeout(state.facetTimer);
    const serial = ++state.facetSerial;
    const query = elements.searchInput.value.trim();
    const jump = jumpOptionHtml(query);
    if (jump && chooseFirst) return showSuggestions(jump, true);
    let data = { parents: [], people: [], topics: [], periods: [], events: [] };
    let warning = "";
    state.facetController?.abort();
    const controller = new AbortController();
    state.facetController = controller;
    const timeout = setTimeout(() => controller.abort(), 8000);
    try {
      const response = await requestData(`api/facets?q=${encodeURIComponent(query)}`, { signal: controller.signal });
      if (!response.ok) throw new Error();
      data = await response.json();
      if (serial !== state.facetSerial) return;
    } catch (error) {
      if (serial !== state.facetSerial) return;
      warning = '<div class="search-empty">Local search unavailable.</div>';
    } finally {
      clearTimeout(timeout);
      if (state.facetController === controller) state.facetController = null;
    }
    const local = jump + facetOptionsHtml(data);
    if (!canSuggest(query)) {
      const hint = !query && state.online && elements.liveSearch.checked
        ? '<div class="search-empty">Live suggestions send searches to Wikidata. Change this in Sources &amp; data.</div>' : "";
      return showSuggestions(local + warning + hint, chooseFirst);
    }
    const exact = [...data.parents, ...data.people, ...(data.subjects || []), ...data.events, ...data.periods, ...data.topics]
      .some((item) => item.label.toLowerCase() === query.toLowerCase());
    if (chooseFirst && (exact || data.topics.length)) return showSuggestions(local, true);
    showSuggestions(local + warning + '<div class="search-empty" role="status" data-searching>Searching Wikidata…</div>');
    state.facetTimer = setTimeout(async () => {
      if (serial !== state.facetSerial || !canSuggest(query)) return;
      try {
        const { items } = await searchRequest("suggest", query);
        if (serial !== state.facetSerial) return;
        if (state.activeOption !== -1) return elements.searchResults.querySelector("[data-searching]")?.remove();
        const known = new Set(data.parents.map((item) => item.value));
        data.discover = items.filter((item) => !known.has(item.value)).slice(0, data.topics.length ? 2 : 4);
        if (items.some((item) => item.label.toLowerCase() === query.toLowerCase())) data.alternatives = [];
        showSuggestions(facetOptionsHtml(data) + warning, chooseFirst);
      } catch {
        if (serial !== state.facetSerial) return;
        if (state.activeOption !== -1) return elements.searchResults.querySelector("[data-searching]")?.remove();
        showSuggestions(local + '<div class="search-empty">Wikidata unavailable. Showing saved matches only.</div>');
      }
    }, chooseFirst ? 0 : 380);
  }

  async function discoverSubject(qid, label) {
    const serial = ++state.facetSerial;
    elements.searchResults.querySelector("[data-failure]")?.remove();
    const previous = elements.searchResults.innerHTML;
    const restore = (message) => showSuggestions(`<div class="search-empty" role="status" data-failure>${escapeHtml(message)}</div>` + previous);
    elements.searchInput.removeAttribute("aria-activedescendant");
    showSuggestions(`<div class="search-empty" role="status">Finding dates for ${escapeHtml(label)}…</div>`);
    try {
      const result = await searchRequest("discover", qid);
      if (serial !== state.facetSerial) return;
      if (!result.count) {
        restore(`No usable dates for ${label}. Try a related event or person.`);
        return;
      }
      elements.searchInput.value = "";
      closeSearchResults();
      elements.searchInput.blur();
      if (state.selectedId) closeDetail();
      state.filters = {};
      state.filterLabels = {};
      state.childCounts.key = null;
      state.listKey = null;
      state.overview = null;
      loadMeta();
      applyFilter("subject", qid, label);
      if (result.event) {
        zoomToEvent(result.start, result.end);
        selectEvent(result.event);
      } else {
        showRange(result.start, result.end);
      }
    } catch {
      if (serial === state.facetSerial) restore("Could not load dates. Choose a result to retry.");
    }
  }

  function closeSearchResults() {
    state.facetController?.abort();
    clearTimeout(state.facetTimer);
    state.facetSerial++;
    state.activeOption = -1;
    elements.searchInput.removeAttribute("aria-activedescendant");
    elements.searchResults.removeAttribute("aria-busy");
    elements.searchResults.hidden = true;
    elements.searchInput.setAttribute("aria-expanded", "false");
  }

  function activateFilterButton(button) {
    const start = button.dataset.start !== undefined ? parseFloat(button.dataset.start) : NaN;
    const end = button.dataset.end !== undefined ? parseFloat(button.dataset.end) : NaN;
    applyFilter(button.dataset.filterType, button.dataset.value, button.dataset.label, start, end);
  }

  function chooseSearchOption(option) {
    if (option.dataset.correction) {
      elements.searchInput.value = option.dataset.correction;
      elements.searchInput.focus();
      return updateSearchResults();
    }
    if (option.dataset.filterType === "discover") return discoverSubject(option.dataset.value, option.dataset.label);
    if (state.selectedId) closeDetail();
    if (option.dataset.jumpDay !== undefined) {
      const day = parseFloat(option.dataset.jumpDay);
      const span = parseFloat(option.dataset.jumpSpan);
      const start = day - span / 2;
      animateTo(start, Math.min(span, state.maxDay - start), 700);
    } else if (option.dataset.filterType === "event") {
      const start = Number(option.dataset.start);
      const end = Number(option.dataset.end);
      zoomToEvent(start, end);
      selectEvent(option.dataset.value);
    } else {
      activateFilterButton(option);
    }
    elements.searchInput.value = "";
    closeSearchResults();
    elements.searchInput.blur();
  }

  function overviewRange() {
    const fullSpan = state.maxDay - state.minDay;
    const span = Math.min(fullSpan, state.viewSpan * OVERVIEW_CONTEXT);
    const center = state.viewStart + state.viewSpan / 2;
    const start = Math.min(Math.max(center - span / 2, state.minDay), state.maxDay - span);
    return { start, end: start + span, full: span >= fullSpan };
  }

  function overviewIsStale() {
    const overview = state.overview;
    if (!overview) return true;
    if (overview.filterKey !== filterQuery().toString()) return true;
    if (state.overviewDragging) return false;
    const span = overview.end - overview.start;
    const viewEnd = state.viewStart + state.viewSpan;
    if (state.viewStart <= overview.start && overview.start > state.minDay) return true;
    if (viewEnd >= overview.end && overview.end < state.maxDay) return true;
    if (state.viewSpan > span / 4 && !overview.full) return true;
    return state.viewSpan < span / (OVERVIEW_CONTEXT * 2);
  }

  function refreshOverview() {
    clearTimeout(state.overviewTimer);
    const range = { ...overviewRange(), filterKey: filterQuery().toString() };
    const sameRange = state.overview?.start === range.start && state.overview.end === range.end
      && state.overview.filterKey === range.filterKey;
    if (!sameRange) elements.overviewChart.innerHTML = "";
    state.overview = range;
    state.overviewTimer = setTimeout(async () => {
      const params = filterQuery();
      params.set("start", Math.floor(range.start));
      params.set("end", Math.ceil(range.end));
      params.set("bins", OVERVIEW_BINS);
      try {
        const response = await requestData(`api/density?${params}`);
        const data = await response.json();
        if (state.overview !== range || !response.ok) return;
        drawOverviewChart(data.counts);
      } catch {
        // Keep the current histogram through a temporary outage.
      }
    }, 220);
  }

  function drawOverviewChart(counts) {
    const highest = Math.log1p(Math.max(1, ...counts));
    const bars = counts
      .map((count, index) => {
        if (!count) return "";
        const height = Math.max(6, (Math.log1p(count) / highest) * 100);
        return `M${index} 100V${(100 - height).toFixed(1)}H${index + 0.72}V100Z`;
      })
      .join("");
    elements.overviewChart.setAttribute("viewBox", `0 0 ${counts.length} 100`);
    elements.overviewChart.innerHTML = `<path d="${bars}"/>`;
  }

  function overviewLabel(day, span) {
    return span > 3 * DAYS_PER_YEAR ? Calendar.describeYear(day) : Calendar.describeDay(day);
  }

  function renderOverview() {
    if (overviewIsStale()) refreshOverview();
    const overview = state.overview;
    const span = overview.end - overview.start;
    const left = ((state.viewStart - overview.start) / span) * 100;
    const width = (state.viewSpan / span) * 100;
    const clampedLeft = Math.min(100, Math.max(0, left));
    elements.overviewWindow.style.left = `${clampedLeft}%`;
    elements.overviewWindow.style.width = `${Math.max(0, Math.min(100 - clampedLeft, left + width - clampedLeft))}%`;
    elements.overviewStart.textContent = overviewLabel(overview.start, span);
    elements.overviewEnd.textContent = overviewLabel(Math.ceil(overview.end) - 1, span);
  }

  function resizeViewEdge(edge, day, start = state.viewStart, end = state.viewStart + state.viewSpan) {
    if (edge === "start") start = Math.min(end - MIN_VIEW_DAYS, Math.max(state.minDay, day));
    else end = Math.max(start + MIN_VIEW_DAYS, Math.min(state.maxDay, day));
    setView(start, end - start);
  }

  function attachOverviewHandlers() {
    let drag = null;
    const dayAt = (clientX) => {
      const bounds = elements.overview.getBoundingClientRect();
      const overview = state.overview;
      const offset = clientX - bounds.left - (elements.overview.clientLeft || 0);
      const fraction = offset / (elements.overview.clientWidth || bounds.width);
      return overview.start + Math.max(0, Math.min(1, fraction)) * (overview.end - overview.start);
    };
    elements.overview.addEventListener("pointerdown", (event) => {
      if (drag || !state.overview || (event.button !== 0 && event.pointerType === "mouse")) return;
      stopAnimation();
      elements.overview.setPointerCapture(event.pointerId);
      const edge = event.target.closest("[data-edge]")?.dataset.edge;
      if (!edge && !elements.overviewWindow.contains(event.target)) {
        setView(dayAt(event.clientX) - state.viewSpan / 2, state.viewSpan);
      }
      drag = { edge, pointerId: event.pointerId, startDay: dayAt(event.clientX), startView: state.viewStart, endView: state.viewStart + state.viewSpan };
      state.overviewDragging = true;
      elements.overview.classList.add("is-dragging");
    });
    elements.overview.addEventListener("pointermove", (event) => {
      if (!drag || event.pointerId !== drag.pointerId) return;
      const day = dayAt(event.clientX);
      const delta = day - drag.startDay;
      const { start, end } = state.overview;
      if (drag.edge) {
        const anchor = drag.edge === "start" ? drag.startView : drag.endView;
        const target = day === start || day === end ? day : Math.min(end, Math.max(start, anchor + delta));
        resizeViewEdge(drag.edge, target, drag.startView, drag.endView);
      } else {
        const span = drag.endView - drag.startView;
        setView(Math.min(end - span, Math.max(start, drag.startView + delta)), span);
      }
    });
    const finish = (event) => {
      if (!drag || event.pointerId !== drag.pointerId) return;
      drag = null;
      state.overviewDragging = false;
      elements.overview.classList.remove("is-dragging");
      scheduleRender();
      scheduleFetch(true);
    };
    elements.overview.addEventListener("pointerup", finish);
    elements.overview.addEventListener("pointercancel", finish);
    elements.overview.addEventListener("lostpointercapture", finish);
    elements.overview.addEventListener("keydown", (event) => {
      if (!["ArrowLeft", "ArrowRight"].includes(event.key)) return;
      stopAnimation();
      const edge = event.target.dataset.edge;
      const direction = event.key === "ArrowLeft" ? -1 : 1;
      if (edge) resizeViewEdge(edge, (edge === "start" ? state.viewStart : state.viewStart + state.viewSpan) + direction * state.viewSpan * 0.1);
      else setView(state.viewStart + direction * state.viewSpan * 0.5, state.viewSpan);
      event.preventDefault();
    });
  }

  function setDetail(level) {
    state.detail = level;
    const label = ["Major only", "Less", "Balanced", "More", "Most"][level];
    elements.detailLevel.value = level;
    elements.detailLevel.setAttribute("aria-valuetext", label);
    elements.detailLabel.textContent = label;
  }

  function attachControlHandlers() {
    try { elements.liveSearch.checked = localStorage.getItem("wikitimeline-search") !== "off"; } catch (_) {}
    elements.liveSearch.addEventListener("change", () => {
      try { localStorage.setItem("wikitimeline-search", elements.liveSearch.checked ? "on" : "off"); } catch (_) {}
    });
    try { elements.loadNearby.checked = localStorage.getItem("wikitimeline-nearby") !== "off"; } catch (_) {}
    elements.loadNearby.addEventListener("change", () => {
      try { localStorage.setItem("wikitimeline-nearby", elements.loadNearby.checked ? "on" : "off"); } catch (_) {}
      state.loaded = null;
      scheduleFetch(true);
    });
    window.addEventListener("online", () => {
      state.loaded = null;
      state.failures = 0;
      loadMeta();
      scheduleFetch(true);
    });
    document.addEventListener("visibilitychange", () => {
      clearTimeout(state.fetchTimer);
      if (!document.hidden) {
        if (!state.hasMeta) loadMeta();
        state.loaded = null;
        scheduleFetch(true);
      }
    });
    elements.detailLevel.addEventListener("input", () => {
      setDetail(Number(elements.detailLevel.value));
      scheduleFetch();
      scheduleHashUpdate();
    });
    elements.searchInput.addEventListener("focus", () => updateSearchResults());
    elements.searchInput.addEventListener("input", () => {
      clearTimeout(state.facetTimer);
      state.facetSerial++;
      elements.searchInput.removeAttribute("aria-activedescendant");
      state.facetController?.abort();
      elements.searchResults.setAttribute("aria-busy", "true");
      state.facetTimer = setTimeout(updateSearchResults, 90);
    });
    elements.searchInput.addEventListener("keydown", (event) => {
      const options = [...elements.searchResults.querySelectorAll(".search-option")];
      if (event.key === "Escape") {
        closeSearchResults();
        elements.searchInput.blur();
        return;
      }
      if (elements.searchResults.hidden || elements.searchResults.hasAttribute("aria-busy")) {
        if (event.key === "Enter" && elements.searchInput.value.trim()) {
          event.preventDefault();
          updateSearchResults(true);
        }
        return;
      }
      if (event.key === "Enter" && state.activeOption === -1 && elements.searchResults.querySelector("[data-searching]")) {
        event.preventDefault();
        updateSearchResults(true);
        return;
      }
      if (!options.length) return;
      if (event.key === "ArrowDown" || event.key === "ArrowUp") {
        event.preventDefault();
        const direction = event.key === "ArrowDown" ? 1 : -1;
        state.activeOption = state.activeOption < 0 && direction < 0 ? options.length - 1 : (state.activeOption + direction + options.length) % options.length;
        options.forEach((option, index) => {
          option.classList.toggle("is-active", index === state.activeOption);
          option.setAttribute("aria-selected", String(index === state.activeOption));
        });
        elements.searchInput.setAttribute("aria-activedescendant", options[state.activeOption].id);
        options[state.activeOption].scrollIntoView({ block: "nearest" });
      } else if (event.key === "Enter") {
        event.preventDefault();
        chooseSearchOption(options[Math.max(0, state.activeOption)]);
      }
    });
    elements.searchResults.addEventListener("mousedown", (event) => event.preventDefault());
    elements.searchResults.addEventListener("click", (event) => {
      if (elements.searchResults.hasAttribute("aria-busy")) return;
      const option = event.target.closest(".search-option");
      if (option) chooseSearchOption(option);
    });
    elements.searchInput.addEventListener("blur", closeSearchResults);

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
        focusDate({ start, end, span: elements.detailContent.dataset.span === "true" });
        if (window.matchMedia("(max-width: 860px)").matches) {
          closeDetail();
          setListOpen(false);
        }
      }
    });
    document.addEventListener("keydown", (event) => {
      if (document.querySelector("dialog[open]") || event.defaultPrevented) return;
      const typing = event.target.closest && event.target.closest("input, textarea");
      if (event.key === "/" && !typing && !event.ctrlKey && !event.metaKey && !event.altKey) {
        event.preventDefault();
        elements.searchInput.focus();
      } else if (event.key === "Escape" && !elements.detailPanel.hidden && !typing) {
        closeDetail();
      } else if (event.key === "Escape" && !elements.eventList.hidden && (!typing || event.target === elements.listSearch && !event.target.value)) {
        setListOpen(false);
        elements.listToggle.focus();
      }
    });

    elements.homeLink.addEventListener("click", (event) => {
      event.preventDefault();
      if (state.selectedId) closeDetail();
      if (!elements.eventList.hidden && window.innerWidth <= 860) setListOpen(false);
      setExplorerOpen(false);
      elements.listSearch.value = "";
      setListMode(false);
      elements.searchInput.value = "";
      history.replaceState(null, "", location.pathname + location.search);
      applyHashFromLocation();
    });
    document.querySelectorAll("[data-view]").forEach((button) => {
      button.addEventListener("click", () => {
        showNamedView(button.dataset.view);
        setExplorerOpen(false);
      });
    });

    new ResizeObserver(() => {
      revealCurrentChild();
      scheduleRender();
      scheduleFetch();
    }).observe(elements.stage);
  }

  function namedViewRange(name) {
    const today = state.maxDay;
    if (name === "all") return [state.minDay, state.maxDay];
    if (name === "earth") return [Calendar.daysFromCivil(-4700000000, 1, 1), today];
    if (name === "modern") return [MODERN_START_DAY, today];
    return [HUMAN_HISTORY_START_DAY, today];
  }

  function atNamedView(name) {
    const [start, end] = namedViewRange(name);
    return Math.abs(state.viewStart - start) < 1 && Math.abs(state.viewSpan - (end - start)) < 1;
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

  function renderHistories() {
    const query = elements.countrySearch.value.trim().toLowerCase();
    const names = elements.countrySearch.hidden ? state.histories.slice(0, 3).sort((a, b) => a.name.localeCompare(b.name))
      : state.histories.filter((item) => item.name.toLowerCase().includes(query) || item.country.toLowerCase().includes(query))
        .sort((a, b) => a.country.localeCompare(b.country));
    const buttons = names.map(({ name }) => `<button type="button" data-history="${escapeHtml(name)}" aria-pressed="${state.filters.history === name}">${escapeHtml(name)}</button>`);
    elements.histories.innerHTML = buttons.join("") || '<span class="search-empty">No saved matches. Try the main search.</span>';
    elements.histories.scrollTop = 0;
  }

  async function loadMeta() {
    clearTimeout(state.metaTimer);
    try {
      const response = await requestData("api/meta");
      if (!response.ok) throw new Error();
      const meta = await response.json();
      state.hasMeta = true;
      state.online = !!meta.live;
      elements.liveSearch.parentElement.hidden = !state.online;
      const histories = meta.histories || [];
      elements.histories.parentElement.hidden = !histories.length;
      elements.moreHistories.hidden = histories.length <= 3;
      if (histories.join("|") !== state.histories.map((item) => item.name).join("|")) {
        state.histories = histories.map((name) => ({ name, country: meta.countryNames?.[name] || name }));
        renderHistories();
      }
      elements.loadNearby.parentElement.hidden = !meta.live;
      if (meta.first && state.minDay !== meta.first.day) {
        state.minDay = meta.first.day;
        if (state.viewStart < state.minDay) setView(state.viewStart, state.viewSpan);
      }
      if (meta.totalEvents === 0) {
        elements.summary.textContent = "This timeline has no events yet.";
      } else {
        const pages = meta.yearPages.length;
        elements.summary.textContent = `${meta.totalEvents.toLocaleString("en-US")} events · ${meta.first.label} to ${meta.last.label}`;
        elements.summary.title = `${meta.wikidataItems.toLocaleString("en-US")} Wikidata items, ${meta.timelinePages} Wikipedia timelines and ${pages} year pages`;
      }
      const lastSync = formatTimestamp(meta.lastSync);
      const snapshot = formatTimestamp(meta.starterSnapshot);
      elements.syncStatus.textContent = (lastSync
        ? `Last successful sync with Wikimedia: ${lastSync}`
        : `Not synced yet${snapshot ? ` · starter data captured ${snapshot}` : ""}`)
        + (!meta.live ? " · Offline mode" : meta.staticSite ? " · Wikipedia year pages load on demand"
          : " · Wikipedia timelines and year pages load on demand")
        + ` · ${meta.timelinePages} timelines and ${meta.yearPages.length.toLocaleString("en-US")} year pages saved`;
    } catch (error) {
      state.hasMeta = false;
      elements.summary.textContent = window.timelineRequest ? "Could not load timeline data. Retrying…" : "Could not reach the WikiTimeline server.";
      if (!document.hidden) state.metaTimer = setTimeout(loadMeta, 15000);
    }
  }

  function setExplorerOpen(open) {
    const wasOpen = elements.explorer.classList.contains("is-open");
    elements.explorer.classList.toggle("is-open", open);
    elements.exploreToggle.setAttribute("aria-expanded", String(open));
    elements.explorerScrim.hidden = !open;
    if (open) elements.explorer.querySelector("button").focus();
    else if (wasOpen) elements.exploreToggle.focus();
  }

  function attachExplorerHandlers() {
    let savedTheme;
    try { savedTheme = localStorage.getItem("wikitimeline-theme"); } catch (_) {}
    const applyTheme = (theme) => {
      document.documentElement.dataset.theme = theme;
      const label = `Switch to ${theme === "dark" ? "light" : "dark"} theme`;
      elements.themeToggle.setAttribute("aria-label", label);
      elements.themeToggle.title = label;
      document.querySelector('meta[name="theme-color"]').content = theme === "dark" ? "#111820" : "#ffffff";
    };
    const preference = window.matchMedia("(prefers-color-scheme: dark)");
    applyTheme(["light", "dark"].includes(savedTheme) ? savedTheme : preference.matches ? "dark" : "light");
    elements.themeToggle.addEventListener("click", () => {
      savedTheme = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
      applyTheme(savedTheme);
      try { localStorage.setItem("wikitimeline-theme", savedTheme); } catch (_) {}
    });
    preference.addEventListener("change", () => {
      if (!["light", "dark"].includes(savedTheme)) applyTheme(preference.matches ? "dark" : "light");
    });
    elements.exploreToggle.addEventListener("click", () => setExplorerOpen(!elements.explorer.classList.contains("is-open")));
    elements.explorerScrim.addEventListener("click", () => setExplorerOpen(false));
    document.addEventListener("keydown", (event) => {
      if (event.key === "Escape" && elements.explorer.classList.contains("is-open")) {
        event.preventDefault();
        setExplorerOpen(false);
      }
    });
    window.matchMedia("(max-width: 860px)").addEventListener("change", () => setExplorerOpen(false));
    const extraTopics = document.getElementById("extra-topics");
    const primary = new Set([...document.querySelectorAll("[data-topic]")].map((button) => button.dataset.topic));
    extraTopics.innerHTML = Object.keys(TOPIC_COLOR_VARIABLES).filter((topic) => !primary.has(topic))
      .map((topic) => `<button type="button" data-topic="${escapeHtml(topic)}"><i class="topic-dot" aria-hidden="true" style="background:${topicColor(topic)}"></i>${escapeHtml(topic)}</button>`).join("");
    document.querySelectorAll("[data-topic]").forEach((button) => {
      button.setAttribute("aria-pressed", "false");
      button.addEventListener("click", () => {
        const topic = button.dataset.topic;
        if (state.filters.topic === topic) removeFilter("topic");
        else applyFilter("topic", topic, topic);
        setExplorerOpen(false);
      });
    });
    document.getElementById("more-topics").addEventListener("click", (event) => {
      extraTopics.hidden = !extraTopics.hidden;
      event.currentTarget.setAttribute("aria-expanded", String(!extraTopics.hidden));
      event.currentTarget.textContent = extraTopics.hidden ? "Show all topics" : "Fewer topics";
      if (!extraTopics.hidden) extraTopics.querySelector("button").focus();
    });
    elements.histories.addEventListener("click", (event) => {
      const name = event.target.closest("[data-history]")?.dataset.history;
      if (!name) return;
      if (state.filters.history === name) removeFilter("history");
      else applyFilter("history", name, name);
      setExplorerOpen(false);
    });
    elements.countrySearch.addEventListener("input", renderHistories);
    elements.moreHistories.addEventListener("click", () => {
      const expanded = elements.countrySearch.hidden;
      elements.countrySearch.hidden = !expanded;
      elements.countrySearch.value = "";
      elements.moreHistories.setAttribute("aria-expanded", String(expanded));
      elements.moreHistories.textContent = expanded ? "Fewer countries" : "Find a country";
      renderHistories();
      if (expanded) elements.countrySearch.focus();
    });
    document.querySelectorAll("[data-dialog]").forEach((button) => {
      button.addEventListener("click", () => document.getElementById(button.dataset.dialog).showModal());
    });
    document.querySelectorAll("[data-close-dialog]").forEach((button) => {
      button.addEventListener("click", () => button.closest("dialog").close());
    });
  }

  function start() {
    if (window.timelineRequest) window.addEventListener("timeline-update", () => {
      state.loaded = null;
      scheduleFetch(true);
    });
    attachExplorerHandlers();
    attachPeriodHandlers();
    attachPointerHandlers();
    attachControlHandlers();
    attachOverviewHandlers();
    attachNavigatorHandlers();
    loadMeta();
    state.width = Math.max(1, elements.stage.clientWidth);
    state.height = Math.max(1, elements.stage.clientHeight);
    applyHashFromLocation();
    window.addEventListener("hashchange", applyHashFromLocation);
  }

  function applyHashFromLocation() {
    clearTimeout(state.hashTimer);
    stopAnimation();
    const saved = readHash();
    state.filters = saved.filters;
    setDetail(saved.detail);
    state.organization = saved.organization;
    state.regions = saved.regions;
    state.periodFocus = saved.periodFocus;
    state.periodLevel = saved.periodLevel;
    state.listKey = null;
    updatePeriodControls();
    state.filterLabels = {};
    state.loaded = null;
    loadFilterLabels();
    if (saved.start !== undefined) setView(saved.start, saved.span);
    else {
      const [start, end] = namedViewRange("human");
      setView(start, end - start);
    }
    scheduleFetch(true);
    if (saved.event && saved.event !== state.selectedId) selectEvent(saved.event);
    if (!saved.event && state.selectedId) closeDetail();
  }

  start();
})();
