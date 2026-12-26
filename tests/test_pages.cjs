const assert = require("node:assert/strict");
const { test } = require("node:test");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const read = name => fs.readFileSync(path.resolve(__dirname, "..", name), "utf8");

const env = vm.createContext({});
for (const file of ["web/calendar.js", "pages/catalog.js", "pages/live.js"]) vm.runInContext(read(file), env);
const { yearEntries, wikiTime, Calendar } = vm.runInContext("({ yearEntries, wikiTime, Calendar })", env);

test("year pages preserve ranges, nested dates, article links and section boundaries", () => {
  const entries = yearEntries({ text: [
    "== Events ==", "=== January ===", "* January 1–3 – [[New Year]] festivities.",
    "* January 7:", "** A ceremony is held.", "* February 31 – Invalid date.",
    "== Births ==", "* January 2 – Someone."
  ].join("\n") }, 1999);
  assert.equal(entries.length, 2);
  assert.equal(entries[0].links[0], "New Year");
  assert.equal(entries[0].end.start - entries[0].start.start, 2);
  assert.equal(entries[1].start.key, "1999-01-07");
});

test("Wikidata dates respect BCE, Julian dates and leap years", () => {
  const time = date => wikiTime({ time: date + "T00:00:00Z", precision: 11 });
  assert.equal(time("-0044-03-15").start, Calendar.daysFromCivil(-43, 3, 15));
  assert.equal(time("+1900-02-29"), null);
  assert.equal(time("+2000-02-29").key, "2000-02-29");
  assert.equal(wikiTime({ time: "+1917-10-25T00:00:00Z", precision: 11,
    calendarmodel: "http://www.wikidata.org/entity/Q1985786" }).start, time("+1917-11-07").start);
});

test("optional queue validates submissions, protects reads and caps storage", async () => {
  const { DatabaseSync } = require("node:sqlite");
  const { default: worker } = await import("../sharing/worker.mjs");
  const db = new DatabaseSync(":memory:");
  db.exec(read("sharing/schema.sql"));
  const settings = { SITE_ORIGIN: "https://example.org", TIMELINE_QUEUE_TOKEN: "test", DB: {
    prepare(sql) {
      const stmt = db.prepare(sql);
      return { bind: id => ({ run: () => stmt.run(id) }), run: () => stmt.run(), all: () => ({ results: stmt.all() }) };
    },
    batch: statements => statements.forEach(stmt => stmt.run())
  }};
  const request = (route, options) => worker.fetch(new Request("https://queue.example/" + route, options), settings);
  const submit = (body, origin = settings.SITE_ORIGIN) => request("suggest", { method: "POST", body,
    headers: { origin, "Content-Length": String(body.length) } });
  const pending = () => request("pending", { headers: { Authorization: "Bearer test" } }).then(r => r.json());
  assert.equal((await request("pending")).status, 403);
  assert.equal((await submit("search text")).status, 400);
  assert.equal((await submit("Q42", "https://elsewhere.example")).status, 403);
  assert.equal((await submit("Q42")).status, 204);
  await submit("Q42");
  await submit("Q23");
  assert.deepEqual(await pending(), ["Q42", "Q23"]);
  db.exec("WITH RECURSIVE nums(n) AS (VALUES(100) UNION ALL SELECT n+1 FROM nums WHERE n<1100) INSERT INTO suggestions SELECT 'Q'||n,unixepoch(),1 FROM nums");
  await submit("Q1");
  assert.equal((await pending()).length, 100);
  assert.equal(db.prepare("SELECT count(*) AS n FROM suggestions").get().n, 1000);
  db.close();
});
