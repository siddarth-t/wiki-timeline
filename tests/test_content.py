import gzip
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import timeline
from wikitimeline import cache, classify, database, derive, importer, live, milestones, server, starter, timescale


class TopicTests(unittest.TestCase):
    def test_topic_terms_start_at_word_boundaries(self):
        self.assertEqual(classify.topics_for_texts(["political revolution"]), ["Politics & government"])
        self.assertIn("Earth & life", classify.topics_for_texts(["evolutionary biology"]))

    def test_incidents_are_not_aircraft_technology(self):
        self.assertEqual(classify.topics_for_texts(["aircraft hijacking"]), ["War & conflict"])
        self.assertEqual(classify.topics_for_texts(["helicopter crash"]), ["Disasters & disease"])
        self.assertIn("Science & technology", classify.topics_for_texts(["aircraft prototype"]))

    def test_contradictory_publication_classes(self):
        labels = ["business newspaper", "scientific journal"]
        self.assertNotIn("Science & technology", classify.topics_for_texts(labels))
        self.assertIn("Science & technology", classify.topics_for_texts(["scientific journal"]))

    def test_space_missions_match_both_topics(self):
        self.assertEqual(classify.topics_for_texts(["space mission"]), ["Space & astronomy", "Science & technology"])


class ContentTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.path = Path(self.directory.name) / 'test.db'
        self.connection = database.connect(self.path)

    def tearDown(self):
        self.connection.close()
        self.directory.cleanup()

    def store(self, key, year=1900, title='Example', qid=None):
        event = dict(id=key + ':event', source_key=key, title=title, kind='point', subject_qid=qid,
                     start=timescale.HistoricalDate(year, None, None, 9), source_url='https://example.org',
                     links=[(qid, 'subject')] if qid else [])
        database.replace_source_events(self.connection, key, 'wikidata' if key.startswith('wikidata:') else 'enwiki_year',
                                       key.split(':', 1)[1], 1, [event], document='source text' * 100)
        return event['id']

    def test_only_new_automatic_content_is_disposable(self):
        self.store('enwiki:1900')
        database.upsert_entity(self.connection, {'qid': 'Q1', 'label': 'Saved'})
        self.connection.cache_fetch = True
        self.store('enwiki:1900', title='Refreshed')
        self.store('enwiki:1901', qid='Q2')
        database.upsert_entity(self.connection, {'qid': 'Q1', 'label': 'Updated saved entity'})
        database.upsert_entity(self.connection, {'qid': 'Q2', 'label': 'Disposable'})
        database.store_title_qids(self.connection, {'Disposable': 'Q2'})
        derive.rebuild_derived(self.connection, lambda _: None)
        cache.prune(self.connection, 0)
        self.assertEqual([row[0] for row in self.connection.execute('SELECT source_key FROM sources')], ['enwiki:1900'])
        self.assertEqual([row[0] for row in self.connection.execute('SELECT qid FROM entities')], ['Q1'])
        for table in ('event_links', 'event_topics', 'event_people', 'event_parents', 'live_cache', 'wiki_titles'):
            self.assertEqual(self.connection.execute(f'SELECT COUNT(*) FROM {table}').fetchone()[0], 0)
        self.assertEqual(self.connection.execute('SELECT COUNT(*) FROM source_documents').fetchone()[0], 1)

    def test_oldest_source_evicted_first_and_current_batch_protected(self):
        self.connection.cache_fetch = True
        self.store('enwiki:1900')
        first_size = cache.payload_bytes(self.connection)
        self.store('enwiki:1901')
        with self.connection:
            self.connection.execute("UPDATE live_cache SET last_used = 1 WHERE record_key = 'enwiki:1900'")
        self.assertEqual(cache.prune(self.connection, first_size, {'enwiki:1900'}), 1)
        self.assertIsNotNone(self.connection.execute("SELECT 1 FROM sources WHERE source_key = 'enwiki:1900'").fetchone())
        self.store('enwiki:1901')
        self.assertEqual(cache.prune(self.connection, first_size), 1)
        self.assertIsNotNone(self.connection.execute("SELECT 1 FROM sources WHERE source_key = 'enwiki:1901'").fetchone())
        self.assertLessEqual(cache.payload_bytes(self.connection), first_size)

    def test_shared_metadata_and_ancestors_survive_eviction(self):
        self.store('enwiki:1900', qid='Q2')
        self.connection.cache_fetch = True
        self.store('enwiki:1901', qid='Q2')
        with self.connection:
            database.upsert_entity(self.connection, {'qid': 'Q2', 'label': 'Shared', 'parents': ['Q3'], 'classes': ['Q4']})
            database.upsert_entity(self.connection, {'qid': 'Q3', 'label': 'Parent'})
            database.upsert_entity(self.connection, {'qid': 'Q9', 'label': 'Orphan'})
        database.store_class_labels(self.connection, {'Q4': 'Shared class', 'Q8': 'Unused class'})
        cache.prune(self.connection, 0)
        self.assertEqual(set(database.load_entities(self.connection)), {'Q2', 'Q3'})
        self.assertEqual(database.load_class_labels(self.connection), {'Q4': 'Shared class'})

    def test_explicit_import_pins_cached_items(self):
        self.connection.cache_fetch = True
        self.store('wikidata:Q1')
        self.connection.cache_fetch = False
        self.connection.pin_imports = True
        self.store('wikidata:Q1')
        cache.prune(self.connection, 0)
        self.assertIsNotNone(self.connection.execute("SELECT 1 FROM sources WHERE source_key = 'wikidata:Q1'").fetchone())

    def test_cli_import_pins_even_an_already_cached_year(self):
        self.connection.cache_fetch = True
        self.store('enwiki:1900')
        self.connection.cache_fetch = False
        arguments = timeline.build_parser().parse_args(['--database', str(self.path), 'import', '--years', '1900'])
        with patch.object(importer, 'run_import'), patch.object(timeline, 'print_stats'), patch.object(timeline, 'open_database', return_value=self.connection):
            self.assertEqual(timeline.command_import(arguments), 0)
        cache.prune(self.connection, 0)
        self.assertEqual(self.connection.execute('SELECT COUNT(*) FROM sources').fetchone()[0], 1)

    def test_missing_pages_are_bounded_too(self):
        self.connection.cache_fetch = True
        importer.mark_unavailable_page(self.connection, '1900', 'missing')
        self.assertGreater(cache.payload_bytes(self.connection), 0)
        cache.prune(self.connection, 0)
        self.assertEqual(live.title_statuses(self.connection, ['1900']), {})

    def test_evicted_decade_can_be_requested_again_after_restart(self):
        self.connection.cache_fetch = True
        for title in live.tile_titles(1900, 2026):
            importer.mark_unavailable_page(self.connection, title, 'missing')
        fetcher = live.LiveFetcher(self.path)
        start, end = timescale.days_from_gregorian(1901, 1, 1), timescale.days_from_gregorian(1902, 1, 1)
        self.assertEqual(fetcher.request(self.connection, start, end), 0)
        self.connection.close()
        self.connection = database.connect(self.path)
        cache.prune(self.connection, 0)
        with patch.object(fetcher, 'start'):
            self.assertEqual(fetcher.request(self.connection, start, end), 1)
        self.assertEqual(fetcher.jobs[0]['stage'], 0)

    def test_fresh_online_start_keeps_anchors_and_builds_on_demand(self):
        args = timeline.build_parser().parse_args(['--database', str(self.path), 'serve'])
        with patch.object(server, 'serve'):
            timeline.command_serve(args)
        info = server.meta(self.connection)
        self.assertGreater(info["totalEvents"], len(milestones.catalog()))
        self.assertLessEqual(info["wikidataItems"], len(timeline.STARTER_ITEMS))
        self.assertEqual(info["yearPages"], [])
        self.assertFalse(self.connection.execute("SELECT 1 FROM event_links WHERE event_id NOT IN (SELECT id FROM events)").fetchone())
        self.store('enwiki:1900')
        with patch.object(server, 'serve'):
            timeline.command_serve(args)
        self.assertIn("1900", server.meta(self.connection)["yearPages"])

    def test_online_start_applies_a_lower_cache_budget(self):
        self.connection.cache_fetch = True
        self.store('enwiki:1900')
        with self.connection:
            self.connection.execute("UPDATE source_documents SET content = ?", ('x' * 2_000_000,))
        args = timeline.build_parser().parse_args(['--database', str(self.path), 'serve', '--cache-mb', '1'])
        with patch.object(server, 'serve'):
            timeline.command_serve(args)
        self.assertLessEqual(cache.payload_bytes(self.connection), 1024 * 1024)
        self.assertEqual(self.connection.execute("SELECT COUNT(*) FROM events WHERE kind = 'milestone'").fetchone()[0], len(milestones.catalog()))

    def test_catalog_is_small_sourced_and_idempotent(self):
        self.store('enwiki:1900')
        self.assertTrue(milestones.load(self.connection, lambda _: None))
        self.assertFalse(milestones.load(self.connection, lambda _: None))
        derive.rebuild_derived(self.connection, lambda _: None)
        self.assertEqual(self.connection.execute("SELECT COUNT(*) FROM events WHERE kind = 'milestone'").fetchone()[0], len(milestones.catalog()))
        self.assertLess(milestones.PATH.stat().st_size, 25000)
        self.assertEqual(len(milestones.catalog()), 53)
        for event_id, item in milestones.catalog().items():
            self.assertGreater(item['scope_years'], 0)
            detail = server.event_detail(self.connection, {'id': [event_id]})
            self.assertEqual(detail['topics'], [item['topic']])
            self.assertEqual(detail['date'], item['date'])
            self.assertTrue(detail['sourceUrl'].startswith('https://'))
            self.assertEqual(detail['sourceName'], item['source_name'])
            self.assertEqual(detail['license']['name'], '')
        cache.prune(self.connection, 0)
        self.assertEqual(self.connection.execute('SELECT COUNT(*) FROM events').fetchone()[0], len(milestones.catalog()) + 1)

    def test_milestone_alias_preserves_both_sources_without_hiding_unrelated_events(self):
        milestones.load(self.connection, lambda _: None)
        matching = self.store('wikidata:Q1', -372_000_000, 'Late Devonian extinction')
        unrelated = self.store('wikidata:Q2', -10_000, 'Late Devonian extinction')
        derive.rebuild_derived(self.connection, lambda _: None)
        detail = server.event_detail(self.connection, {'id': ['milestone:devonian-extinction']})
        self.assertEqual(detail['id'], matching)
        self.assertEqual(detail['alsoDescribed'][0]['sourceName'], 'US National Park Service')
        self.assertEqual(detail['alsoDescribed'][0]['license'], '')
        self.assertIsNone(self.connection.execute('SELECT duplicate_of FROM events WHERE id = ?', (unrelated,)).fetchone()[0])

    def test_export_and_bundled_snapshot_include_reuse_terms(self):
        snapshot = Path(self.directory.name) / 'starter.gz'
        starter.export_starter(self.connection, snapshot)
        for path in (snapshot, starter.STARTER_PATH):
            with gzip.open(path, 'rt', encoding='utf-8') as handle:
                payload = json.load(handle)
            attribution = payload['attribution']
            self.assertEqual(attribution, starter.ATTRIBUTION)
            self.assertIn('source_url', attribution['events'])
            licenses = attribution['licenses']
            self.assertIn('by-sa/4.0', licenses['CC-BY-SA-4.0']['url'])
            self.assertIn('markup', licenses['CC-BY-SA-4.0']['changes'])
            self.assertIn('publicdomain/zero', licenses['CC0-1.0']['url'])

    def test_starter_reload_clears_ownership_and_includes_milestones(self):
        self.connection.cache_fetch = True
        self.store('enwiki:1900')
        snapshot = Path(self.directory.name) / 'starter.gz'
        starter.export_starter(self.connection, snapshot)
        self.connection.cache_fetch = False
        starter.load_starter(self.connection, snapshot, lambda _: None)
        self.assertEqual(self.connection.execute('SELECT COUNT(*) FROM live_cache').fetchone()[0], 0)
        self.assertEqual(self.connection.execute("SELECT COUNT(*) FROM events WHERE kind = 'milestone'").fetchone()[0], len(milestones.catalog()))


if __name__ == '__main__':
    unittest.main()
