const Calendar = (() => {
  const MONTH_NAMES = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"];
  const MONTH_SHORT = MONTH_NAMES.map((name) => name.slice(0, 3));
  const DAYS_PER_YEAR = 365.2425;
  const DAYS_PER_MONTH = DAYS_PER_YEAR / 12;
  const PRESENT_YEAR = new Date().getUTCFullYear();

  function daysFromCivil(year, month, day) {
    const shiftedYear = month <= 2 ? year - 1 : year;
    const era = Math.floor(shiftedYear / 400);
    const yearOfEra = shiftedYear - era * 400;
    const shiftedMonth = (month + 9) % 12;
    const dayOfYear = Math.floor((153 * shiftedMonth + 2) / 5) + day - 1;
    const dayOfEra = yearOfEra * 365 + Math.floor(yearOfEra / 4) - Math.floor(yearOfEra / 100) + dayOfYear;
    return era * 146097 + dayOfEra - 719468;
  }

  function civilFromDays(days) {
    const shifted = Math.floor(days) + 719468;
    const era = Math.floor(shifted / 146097);
    const dayOfEra = shifted - era * 146097;
    const yearOfEra = Math.floor((dayOfEra - Math.floor(dayOfEra / 1460) + Math.floor(dayOfEra / 36524) - Math.floor(dayOfEra / 146096)) / 365);
    const dayOfYear = dayOfEra - (365 * yearOfEra + Math.floor(yearOfEra / 4) - Math.floor(yearOfEra / 100));
    const shiftedMonth = Math.floor((5 * dayOfYear + 2) / 153);
    const day = dayOfYear - Math.floor((153 * shiftedMonth + 2) / 5) + 1;
    const month = shiftedMonth < 10 ? shiftedMonth + 3 : shiftedMonth - 9;
    const year = yearOfEra + era * 400 + (month <= 2 ? 1 : 0);
    return { year, month, day };
  }

  function historicalFromAstronomical(year) {
    return year <= 0 ? year - 1 : year;
  }

  function astronomicalFromHistorical(year) {
    return year < 0 ? year + 1 : year;
  }

  function trimmedNumber(value, digits) {
    return Number(value.toFixed(digits)).toString();
  }

  function formatYearsAgo(yearsAgo, compact) {
    if (yearsAgo >= 1e9) {
      return `${trimmedNumber(yearsAgo / 1e9, 3)}${compact ? "B" : " billion"} years ago`;
    }
    if (yearsAgo >= 1e6) {
      return `${trimmedNumber(yearsAgo / 1e6, 3)}${compact ? "M" : " million"} years ago`;
    }
    if (yearsAgo >= 1e5 && compact) {
      return `${trimmedNumber(yearsAgo / 1e3, 1)}K years ago`;
    }
    return `${Math.round(yearsAgo).toLocaleString("en-US")} years ago`;
  }

  function formatHistoricalYear(historical) {
    if (historical < -99999) {
      return formatYearsAgo(-historical + PRESENT_YEAR, true);
    }
    if (historical < 0) {
      const magnitude = -historical;
      return `${magnitude >= 10000 ? magnitude.toLocaleString("en-US") : magnitude} BCE`;
    }
    if (historical < 1000) {
      return `${historical} CE`;
    }
    return String(historical);
  }

  function describeDay(days) {
    const { year, month, day } = civilFromDays(days);
    const historical = historicalFromAstronomical(year);
    if (historical < -99999) {
      return formatHistoricalYear(historical);
    }
    return `${day} ${MONTH_SHORT[month - 1]} ${formatHistoricalYear(historical)}`;
  }

  function describeYear(days) {
    return formatHistoricalYear(historicalFromAstronomical(civilFromDays(days).year));
  }

  function describeRange(startDay, endDay) {
    const spanYears = (endDay - startDay) / DAYS_PER_YEAR;
    const start = civilFromDays(startDay);
    const end = civilFromDays(endDay);
    if (spanYears > 3) {
      return `${formatHistoricalYear(historicalFromAstronomical(start.year))} – ${formatHistoricalYear(historicalFromAstronomical(end.year))}`;
    }
    return `${describeDay(startDay)} – ${describeDay(endDay)}`;
  }

  const TICK_UNITS = [
    { kind: "day", size: 1 },
    { kind: "day", size: 2 },
    { kind: "day", size: 5 },
    { kind: "day", size: 10 },
    { kind: "month", size: 1 },
    { kind: "month", size: 2 },
    { kind: "month", size: 3 },
    { kind: "month", size: 6 },
  ];
  for (let exponent = 0; exponent <= 10; exponent += 1) {
    for (const multiplier of [1, 2, 5]) {
      TICK_UNITS.push({ kind: "year", size: multiplier * 10 ** exponent });
    }
  }

  function approximateDays(unit) {
    if (unit.kind === "day") return unit.size;
    if (unit.kind === "month") return unit.size * DAYS_PER_MONTH;
    return unit.size * DAYS_PER_YEAR;
  }

  function chooseTickUnit(daysPerPixel, minimumPixels) {
    for (const unit of TICK_UNITS) {
      if (approximateDays(unit) / daysPerPixel >= minimumPixels) {
        return unit;
      }
    }
    return TICK_UNITS[TICK_UNITS.length - 1];
  }

  function yearTickLabel(historical, unitSize) {
    if (unitSize >= 100000 || historical < -99999) {
      const yearsAgo = historical > 0 ? Math.max(0, PRESENT_YEAR - historical) : -historical;
      if (yearsAgo === 0) return "Today";
      return formatYearsAgo(yearsAgo, true);
    }
    return formatHistoricalYear(historical);
  }

  function ticks(startDay, endDay, daysPerPixel, minimumPixels) {
    const unit = chooseTickUnit(daysPerPixel, minimumPixels);
    const result = [];
    if (unit.kind === "year") {
      const firstHistorical = historicalFromAstronomical(civilFromDays(startDay).year);
      const lastHistorical = historicalFromAstronomical(civilFromDays(endDay).year);
      let value = Math.ceil(firstHistorical / unit.size) * unit.size;
      let guard = 0;
      while (value <= lastHistorical && guard < 400) {
        guard += 1;
        if (value !== 0) {
          const day = daysFromCivil(astronomicalFromHistorical(value), 1, 1);
          result.push({ day, label: yearTickLabel(value, unit.size), major: value % (unit.size * 5) === 0 });
        }
        value += unit.size;
      }
      return { unit, ticks: result };
    }
    if (unit.kind === "month") {
      let { year, month } = civilFromDays(startDay);
      let guard = 0;
      while (guard < 400) {
        guard += 1;
        const day = daysFromCivil(year, month, 1);
        if (day > endDay) break;
        if (day >= startDay && (month - 1) % unit.size === 0) {
          const label = month === 1 ? formatHistoricalYear(historicalFromAstronomical(year)) : `${MONTH_SHORT[month - 1]} ${formatHistoricalYear(historicalFromAstronomical(year))}`;
          result.push({ day, label, major: month === 1 });
        }
        month += 1;
        if (month > 12) {
          month = 1;
          year += 1;
        }
      }
      return { unit, ticks: result };
    }
    let day = Math.ceil(startDay);
    let guard = 0;
    while (day <= endDay && guard < 800) {
      guard += 1;
      const civil = civilFromDays(day);
      if ((civil.day - 1) % unit.size === 0 && !(unit.size > 1 && civil.day > 28)) {
        const label = civil.day === 1 ? `${MONTH_SHORT[civil.month - 1]} ${formatHistoricalYear(historicalFromAstronomical(civil.year))}` : `${civil.day} ${MONTH_SHORT[civil.month - 1]}`;
        result.push({ day, label, major: civil.day === 1 });
      }
      day += 1;
    }
    return { unit, ticks: result };
  }

  const MONTH_LOOKUP = new Map();
  MONTH_NAMES.forEach((name, index) => {
    MONTH_LOOKUP.set(name.toLowerCase(), index + 1);
    MONTH_LOOKUP.set(name.slice(0, 3).toLowerCase(), index + 1);
  });

  function yearFromParts(numberText, eraText) {
    const value = parseInt(numberText.replace(/,/g, ""), 10);
    if (!Number.isFinite(value) || value === 0) return null;
    const era = (eraText || "").toLowerCase().replace(/\./g, "");
    if (era === "bce" || era === "bc") return -value;
    return value;
  }

  function parseJump(text) {
    const input = text.trim().toLowerCase().replace(/\s+/g, " ");
    if (!input) return null;
    let match = input.match(/^([\d.,]+) ?(billion|bn|b|million|m|thousand|k|ga|ma|ka|bya|mya|kya)( years?)?( ago)?$/);
    if (match) {
      const amount = parseFloat(match[1].replace(/,/g, ""));
      const scale = { billion: 1e9, bn: 1e9, b: 1e9, ga: 1e9, bya: 1e9, million: 1e6, m: 1e6, ma: 1e6, mya: 1e6, thousand: 1e3, k: 1e3, ka: 1e3, kya: 1e3 }[match[2]];
      const yearsAgo = amount * scale;
      const day = daysFromCivil(Math.round(PRESENT_YEAR - yearsAgo), 1, 1);
      return { day, spanDays: Math.max(yearsAgo * 0.25, 2000) * DAYS_PER_YEAR };
    }
    match = input.match(/^([\d,]+) years ago$/);
    if (match) {
      const yearsAgo = parseInt(match[1].replace(/,/g, ""), 10);
      const day = daysFromCivil(PRESENT_YEAR - yearsAgo, 1, 1);
      return { day, spanDays: Math.max(yearsAgo * 0.25, 20) * DAYS_PER_YEAR };
    }
    match = input.match(/^(-?\d{1,6})-(\d{1,2})-(\d{1,2})$/);
    if (match) {
      const year = parseInt(match[1], 10);
      if (year === 0) return null;
      return dayTarget(year, parseInt(match[2], 10), parseInt(match[3], 10));
    }
    match = input.match(/^(\d{1,2}) ([a-z]+)\.? ([\d,]+) ?(bce|bc|ce|ad)?$/);
    if (match && MONTH_LOOKUP.has(match[2])) {
      return dayTarget(yearFromParts(match[3], match[4]), MONTH_LOOKUP.get(match[2]), parseInt(match[1], 10));
    }
    match = input.match(/^([a-z]+)\.? (\d{1,2}),? ([\d,]+) ?(bce|bc|ce|ad)?$/);
    if (match && MONTH_LOOKUP.has(match[1])) {
      return dayTarget(yearFromParts(match[3], match[4]), MONTH_LOOKUP.get(match[1]), parseInt(match[2], 10));
    }
    match = input.match(/^([a-z]+)\.? ([\d,]+) ?(bce|bc|ce|ad)?$/);
    if (match && MONTH_LOOKUP.has(match[1])) {
      const year = yearFromParts(match[2], match[3]);
      if (year === null) return null;
      const start = daysFromCivil(astronomicalFromHistorical(year), MONTH_LOOKUP.get(match[1]), 1);
      return { day: start + 15, spanDays: 75 };
    }
    match = input.match(/^(ad |ce )?([\d,]+) ?(bce|bc|ce|ad|b\.c\.|b\.c\.e\.)?$/);
    if (match) {
      const year = yearFromParts(match[2], match[3]);
      if (year === null) return null;
      const start = daysFromCivil(astronomicalFromHistorical(year), 1, 1);
      return { day: start + 182, spanDays: 3 * DAYS_PER_YEAR };
    }
    match = input.match(/^-(\d+)$/);
    if (match) {
      const year = -parseInt(match[1], 10);
      const start = daysFromCivil(astronomicalFromHistorical(year), 1, 1);
      return { day: start + 182, spanDays: 3 * DAYS_PER_YEAR };
    }
    return null;
  }

  function dayTarget(year, month, day) {
    if (year === null || month < 1 || month > 12 || day < 1 || day > 31) return null;
    return { day: daysFromCivil(astronomicalFromHistorical(year), month, day) + 0.5, spanDays: 21 };
  }

  return {
    DAYS_PER_YEAR,
    PRESENT_YEAR,
    daysFromCivil,
    civilFromDays,
    astronomicalFromHistorical,
    describeDay,
    describeYear,
    describeRange,
    ticks,
    parseJump,
  };
})();
