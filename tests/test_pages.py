import gzip
import json
import shutil
import subprocess
import tempfile
import unittest
from argparse import Namespace
from pathlib import Path
from unittest.mock import patch

from wikitimeline import database, pages, server, starter


class PagesTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.target = Path(temp.name) / "preview"
        self.args = Namespace(output=self.target, database=None, refresh=False, queue=None, offline=True)

    def test_bundle(self):
        pages.build(self.args)
        manifest = json.loads((self.target / "manifest.json").read_text())
        self.assertFalse(manifest["live"])
        self.assertIsNone(manifest["queue"])
        html = (self.target / "index.html").read_text(encoding="utf8")
        self.assertLess(html.index("browser.js"), html.index("app.js"))
        self.assertNotIn("this server", html)
        self.assertFalse(list(self.target.rglob("*.db")))

        def read(name):
            return json.loads(gzip.decompress((self.target / "data" / name).read_bytes()))

        index = read(manifest["index"])
        details = [read(f) for f in index["shards"]]
        self.assertEqual(len(index["events"]), index["meta"]["totalEvents"])
        for event in index["events"]:
            detail = details[event["shard"]][event["id"]]
            self.assertEqual(detail["date"], event["date"])
            self.assertIn("license", detail)
        with self.assertRaises(ValueError):
            pages.build(self.args)

    def test_failed_build_keeps_destination_absent(self):
        with patch.object(pages, "MAX_INDEX", 1), self.assertRaises(ValueError):
            pages.build(self.args)
        self.assertFalse(self.target.exists())

    @unittest.skipUnless(shutil.which("node"), "Node required for browser comparison")
    def test_browser_matches_server(self):
        db = database.connect(self.target.parent / "test.db")
        self.addCleanup(db.close)
        starter.load_starter(db)
        index = pages.export(db, self.target)
        script = """
          const fs = require('node:fs'), vm = require('node:vm');
          for (const f of ['web/calendar.js', 'pages/catalog.js', 'pages/live.js'])
            vm.runInThisContext(fs.readFileSync(f, 'utf8'));
          const index = JSON.parse(require('node:zlib').gunzipSync(fs.readFileSync(process.argv[1])));
          const catalog = new Catalog(index);
          console.log(JSON.stringify(JSON.parse(fs.readFileSync(0, 'utf8')).map(p => {
            const {inView, points, spans} = catalog.view(p);
            return [inView, ...[points, spans].map(rows => rows.map(e => e.id).sort())];
          })));
        """
        queries = [dict(start=a, end=b) for a, b in [(-5100000000000, 21000), (-2000000, 21000),
                                                     (-25000, 0), (-500, 500)]]
        queries.append(dict(start=-25000, end=0, topic="Lives"))
        output = subprocess.check_output(["node", "-e", script, str(self.target / index)],
                                         input=json.dumps(queries).encode(), cwd=pages.ROOT)
        for query, actual in zip(queries, json.loads(output), strict=True):
            with self.subTest(query=query):
                result = server.events_in_view(db, {k: [str(v)] for k, v in query.items()})
                self.assertEqual(result["inView"], actual[0])
                for name, ids in zip(("points", "spans"), actual[1:]):
                    self.assertSetEqual({row["id"] for row in result[name]}, set(ids))
