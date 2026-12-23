import datetime as dt
import gzip
import json
import pathlib
import sys
import tempfile
import unittest
import urllib.error
from unittest.mock import patch

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / 'scripts'))
from ingest_sp1500_fundamentals import work_queue, TAGS, CONCEPT_CATALOG_VERSION, PILOT_CIKS, has_current_catalog, cache_age, extract, recover_pilot_caches

class FundamentalQueueTests(unittest.TestCase):
    def test_missing_precedes_stale_and_fresh_is_skipped(self):
        with tempfile.TemporaryDirectory() as directory:
            root = pathlib.Path(directory)
            for cik, age in [('1', 48), ('2', 1)]:
                record = {'cik': cik, 'fields': {k: [] for k in TAGS}, 'concept_catalog_version': CONCEPT_CATALOG_VERSION, 'retrieved_at': (dt.datetime.now(dt.timezone.utc)-dt.timedelta(hours=age)).isoformat()}
                (root/(cik+'.json.gz')).write_bytes(gzip.compress(json.dumps(record).encode()))
            self.assertEqual(work_queue(['1','2','3'], root, 24), ['3','1'])

    def test_corrupt_wrong_identity_and_unknown_timestamp_are_reacquired(self):
        with tempfile.TemporaryDirectory() as directory:
            root = pathlib.Path(directory)
            (root/'1.json.gz').write_bytes(b'broken')
            for cik, record in [('2', {'cik':'wrong','fields':{}}), ('3', {'cik':'3','fields':{},'retrieved_at':'2026-01-01'})]:
                (root/(cik+'.json.gz')).write_bytes(gzip.compress(json.dumps(record).encode()))
            self.assertEqual(work_queue(['1','2','3'], root, 24), ['1','2','3'])

    def test_catalog_upgrade_preserves_old_cache_and_prioritizes_four_pilots(self):
        with tempfile.TemporaryDirectory() as directory:
            root = pathlib.Path(directory)
            now = dt.datetime.now(dt.timezone.utc)
            def write(cik, age, version=None, fields=None):
                record = {'cik': cik, 'fields': fields if fields is not None else {k: [] for k in TAGS},
                          'retrieved_at': (now - dt.timedelta(hours=age)).isoformat()}
                if version is not None:
                    record['concept_catalog_version'] = version
                path = root / (cik + '.json.gz')
                path.write_bytes(gzip.compress(json.dumps(record).encode()))
                return path
            nvda, kdp, aapl, spgi = PILOT_CIKS
            old = write(nvda, 1, fields={'revenue': []})
            before = old.read_bytes()
            write(kdp, 1, CONCEPT_CATALOG_VERSION)
            write(spgi, 1, CONCEPT_CATALOG_VERSION, {'revenue': []})
            write('1', 48, CONCEPT_CATALOG_VERSION)
            write('2', 1, 1)
            write('3', 1, CONCEPT_CATALOG_VERSION)
            ciks = [*PILOT_CIKS, '1', '2', '3', '4', nvda]
            self.assertEqual(work_queue(ciks, root, 24), [nvda, aapl, spgi, '4', '1', '2'])
            self.assertEqual(old.read_bytes(), before)
            self.assertIsNotNone(cache_age(old, nvda))
            write(nvda, 0, CONCEPT_CATALOG_VERSION)
            self.assertEqual(work_queue(ciks, root, 24), [aapl, spgi, '4', '1', '2'])

    def test_empty_observations_are_valid_extraction_not_financial_coverage(self):
        record = extract({'cik': 1, 'entityName': 'Example', 'facts': {}}, 'https://data.sec.gov/example')
        self.assertTrue(has_current_catalog(record))
        self.assertTrue(all(points == [] for points in record['fields'].values()))
        record['fields']['assets'] = None
        self.assertFalse(has_current_catalog(record))
        record['fields']['assets'] = []
        record['concept_catalog_version'] = True
        self.assertFalse(has_current_catalog(record))

    def test_pilot_recovery_is_bounded_readback_and_stops_on_throttle(self):
        with tempfile.TemporaryDirectory() as directory:
            root = pathlib.Path(directory)
            nvda, kdp, aapl, spgi = PILOT_CIKS
            existing = {'cik': nvda, 'fields': {'revenue': []},
                        'retrieved_at': dt.datetime.now(dt.timezone.utc).isoformat()}
            (root / (nvda+'.json.gz')).write_bytes(gzip.compress(json.dumps(existing).encode()))
            def source(url):
                cik = url.split('CIK')[-1].split('.')[0]
                if cik == aapl:
                    raise urllib.error.HTTPError(url, 429, 'Too Many Requests', {}, None)
                return json.dumps({'cik': int(cik), 'entityName': 'Fixture',
                    'facts': {'us-gaap': {'Assets': {'units': {'USD': [
                        {'end': '2025-12-31', 'filed': '2026-02-01', 'val': 10}
                    ]}}}}}).encode()
            with patch('ingest_sp1500_fundamentals.get', side_effect=source) as get:
                result = recover_pilot_caches(root, 24)
                self.assertEqual(get.call_count, 3)
            self.assertEqual([x['cik'] for x in result['attempts']], [nvda,kdp,aapl])
            self.assertEqual([x['status'] for x in result['attempts']], ['stored','stored','failed'])
            self.assertEqual(result['current_catalog_ciks'], [nvda,kdp])
            self.assertTrue(result['stopped_for_provider_limit'])
            self.assertEqual(result['attempts'][0]['observations'], 1)
            self.assertEqual(len(result['attempts'][0]['source_sha256']), 64)
            self.assertFalse((root/(spgi+'.json.gz')).exists())
            with patch('ingest_sp1500_fundamentals.get', side_effect=source) as get:
                again = recover_pilot_caches(root,24,limit=1)
                self.assertEqual(get.call_count,1)
                self.assertEqual(again['attempts'][0]['cik'],aapl)

    def test_etf_provider_denial_does_not_block_known_sec_pilot_repair(self):
        from ingest_sp1500_fundamentals import main, TICKERS, HOLDINGS, HOLDINGS_RUSSELL
        for blocked, expected_stage, recover in (
                (TICKERS, 'sec_tickers', False),
                (HOLDINGS, 'sp_proxy', True),
                (HOLDINGS_RUSSELL, 'russell_proxy', True)):
            for code in (403, 429):
                with self.subTest(blocked=blocked, code=code), tempfile.TemporaryDirectory() as directory:
                    root = pathlib.Path(directory)
                    # Only a successful independent provider can reach the next step.
                    def source(url):
                        if url == blocked:
                            raise urllib.error.HTTPError(url, code, 'Denied', {}, None)
                        return b'{}'
                    with patch('ingest_sp1500_fundamentals.OUT', root), \
                         patch('sys.argv', ['ingest', '--limit', '2', '--max-seconds', '30']), \
                         patch('ingest_sp1500_fundamentals.get', side_effect=source) as request, \
                         patch('ingest_sp1500_fundamentals.parse_universe', return_value={}), \
                         patch('ingest_sp1500_fundamentals.recover_pilot_caches', return_value={'attempts': []}) as repair:
                        with self.assertRaises(urllib.error.HTTPError):
                            main()
                        if recover:
                            repair.assert_called_once_with(root/'companyfacts', 24, 2, 30)
                        else:
                            repair.assert_not_called()
                        self.assertEqual(sum(c.args[0] == blocked for c in request.call_args_list), 1)
                    checkpoint = json.loads((root/'last_attempt.json').read_text())
                    self.assertEqual(checkpoint['stage'], expected_stage)
                    self.assertEqual(checkpoint['status'], 'universe_source_failed')
                    self.assertFalse((root/'universe.json').exists())
                    if not recover:
                        self.assertEqual(checkpoint['pilot_recovery']['status'], 'skipped_sec_provider_limit')

    def test_pilot_recovery_preserves_prior_cache_on_empty_or_wrong_identity(self):
        with tempfile.TemporaryDirectory() as directory:
            root = pathlib.Path(directory)
            nvda = PILOT_CIKS[0]
            path = root/(nvda+'.json.gz')
            path.write_bytes(gzip.compress(json.dumps({'cik':nvda,'fields':{'assets':[{'val':10}]},
                'retrieved_at':'2020-01-01T00:00:00+00:00'}).encode()))
            before = path.read_bytes()
            for cik in (int(nvda), 1):
                blob=json.dumps({'cik':cik,'entityName':'Fixture','facts':{}}).encode()
                with patch('ingest_sp1500_fundamentals.get',return_value=blob):
                    result=recover_pilot_caches(root,24,limit=1)
                self.assertEqual(result['attempts'][0]['status'],'failed')
                self.assertEqual(path.read_bytes(),before)

    def test_checkpoint_catalog_coverage_recomputed_after_fresh_head_union(self):
        from publish_fundamental_checkpoint import merge_inputs, summarize
        with tempfile.TemporaryDirectory() as directory:
            root = pathlib.Path(directory)
            target, incoming = root/'target', root/'incoming'
            for folder in (target, incoming):
                (folder/'companyfacts').mkdir(parents=True)
            nvda, kdp, aapl, spgi = PILOT_CIKS
            now = dt.datetime.now(dt.timezone.utc)
            (target/'universe.json').write_text(json.dumps({
                'as_of': now.date().isoformat(), 'retrieved_at': now.isoformat(),
                'securities': [{'cik': cik} for cik in (nvda, kdp, aapl, '0000000001')]
            }))
            def cache(folder, cik, hours, current):
                record = {'cik': cik, 'retrieved_at': (now-dt.timedelta(hours=hours)).isoformat(),
                          'fields': {key: [] for key in TAGS} if current else {'revenue': []}}
                if current:
                    record['concept_catalog_version'] = CONCEPT_CATALOG_VERSION
                (folder/'companyfacts'/(cik+'.json.gz')).write_bytes(gzip.compress(json.dumps(record).encode()))
            cache(target, nvda, 1, True)
            cache(incoming, nvda, 3, False)  # older checkpoint must not overwrite
            cache(target, kdp, 3, False)
            cache(incoming, kdp, 1, True)   # fresher checkpoint adds upgrade
            cache(target, aapl, 1, False)   # valid legacy extraction
            cache(incoming, spgi, 1, True)  # required pilot outside mapped universe
            self.assertEqual(merge_inputs(incoming, target), 2)
            result = summarize(target, {'concept_catalog_current_issuers': 999,
                'concept_catalog_upgrade_pending_issuers': [], 'pilot_catalog_current_ciks': []})
            self.assertEqual(result['fundamental_ingestion_unique_issuers'], 4)
            self.assertEqual(result['fundamental_ingestion_ingested_issuers'], 3)
            self.assertEqual(result['concept_catalog_current_issuers'], 2)
            self.assertEqual(result['concept_catalog_upgrade_pending_issuers'], [aapl])
            self.assertEqual(result['pilot_catalog_current_ciks'], [nvda, kdp, spgi])
            self.assertEqual(result['pilot_catalog_denominator'], 4)
            self.assertEqual(result['fundamental_ingestion_pending_issuers'], ['0000000001'])
            self.assertEqual(result['field_issuer_coverage'], {})
            self.assertEqual(json.loads((target/'status.json').read_text()), result)


class ListedCatalogUpgradeTests(unittest.TestCase):
    def test_fresh_checkpoint_recheck_avoids_redundant_sec_requests(self):
        from ingest_sec_listed_fundamentals import due_for_acquisition
        now = dt.datetime.now(dt.timezone.utc)
        current = {'current': True, 'state': 'supported_observations', 'retrieved': now}
        legacy = dict(current, current=False)
        recent_404 = {'status': 'companyfacts_not_found', 'at': now.isoformat()}
        old_404 = dict(recent_404, at=(now-dt.timedelta(days=31)).isoformat())
        self.assertFalse(due_for_acquisition(current, {}))
        self.assertFalse(due_for_acquisition(None, recent_404))
        self.assertFalse(due_for_acquisition(legacy, recent_404))
        self.assertTrue(due_for_acquisition(None, old_404))
        self.assertTrue(due_for_acquisition(legacy, {}))
        self.assertTrue(due_for_acquisition(None, {'status': 'failed'}))

    def test_interleaves_missing_with_legacy_catalog_and_defers_recent_404(self):
        from ingest_sec_listed_fundamentals import acquisition_queue
        now = dt.datetime.now(dt.timezone.utc)
        current = {'current': True, 'state': 'supported_observations', 'retrieved': now}
        legacy = dict(current, current=False, retrieved=now-dt.timedelta(days=3))
        states = {'a': None, 'b': None, 'c': None, 'd': None, 'e': None,
                  'f': legacy, 'g': dict(legacy, retrieved=now-dt.timedelta(days=5)),
                  'h': current, 'i': legacy}
        prior = {'e': {'status': 'companyfacts_not_found', 'at': now.isoformat()},
                 'i': {'status': 'companyfacts_not_found', 'at': now.isoformat()}}
        self.assertEqual(acquisition_queue(states, prior), ['a','b','c','g','d','f'])
        self.assertEqual(acquisition_queue({'f': legacy, 'h': current}, {}), ['f'])

    def test_fresh_head_replacement_never_downgrades_or_erases_supported_data(self):
        from ingest_sec_listed_fundamentals import eligible_replacement
        now = dt.datetime.now(dt.timezone.utc)
        legacy = {'current': False, 'state': 'supported_observations',
                  'retrieved': now-dt.timedelta(days=1)}
        candidate = dict(legacy, current=True, retrieved=now)
        self.assertTrue(eligible_replacement(None, candidate))
        self.assertTrue(eligible_replacement(legacy, candidate))
        self.assertFalse(eligible_replacement(candidate, candidate))
        self.assertFalse(eligible_replacement(dict(legacy, retrieved=now), candidate))
        self.assertFalse(eligible_replacement(legacy, dict(candidate, current=False)))
        self.assertFalse(eligible_replacement(legacy, dict(candidate, state='no_supported_observations')))
        self.assertTrue(eligible_replacement(dict(legacy, state='no_supported_observations'),
                                             dict(candidate, state='no_supported_observations')))

    def test_summary_separates_catalog_coverage_and_availability(self):
        from ingest_sec_listed_fundamentals import summarize, SOURCE
        import time
        with tempfile.TemporaryDirectory() as location:
            folder = pathlib.Path(location)
            (folder/'companyfacts').mkdir()
            now = dt.datetime.now(dt.timezone.utc)
            ids = ['0000000001','0000000002','0000000003','0000000004']
            directory = {'schema_version':1, 'source_url':SOURCE, 'source_sha256':'a'*64,
                         'retrieved_at':now.isoformat(), 'unique_listed_issuers':4,
                         'listed_association_count':4, 'securities':[{'cik':c} for c in ids]}
            def write(cik, current, supported):
                fields = {k: [] for k in TAGS} if current else {'revenue': []}
                if supported: fields['revenue'] = [{'val':1}]
                record = {'cik':cik,'fields':fields,'retrieved_at':now.isoformat(),
                          'concept_catalog_version':CONCEPT_CATALOG_VERSION if current else 1}
                (folder/'companyfacts'/(cik+'.json.gz')).write_bytes(gzip.compress(json.dumps(record).encode()))
            write(ids[0], True, True)
            write(ids[1], False, True)
            write(ids[2], True, False)
            failures = {ids[1]:{'status':'companyfacts_not_found','at':now.isoformat()}}
            report = summarize(folder,directory,failures,3,1,'available',time.monotonic(),upgraded=1,skipped=2)
            self.assertEqual(report['skipped_satisfied_or_deferred_this_run'],2)
            self.assertEqual(report['cached_listed_issuers'],3)
            self.assertEqual(report['issuers_with_supported_observations'],2)
            self.assertEqual(report['concept_catalog_current_issuers'],2)
            self.assertEqual(report['concept_catalog_upgrade_pending_issuers'],[ids[1]])
            self.assertEqual(report['concept_catalog_upgrade_not_found_deferred'],[ids[1]])
            self.assertEqual(report['pending_issuers'],[ids[3]])
            self.assertEqual(report['catalog_upgraded_files_this_checkpoint'],1)
            self.assertEqual(report['status'],'partial')
            self.assertEqual(report['cache_reused'],1)
            write(ids[3],True,True)
            report=summarize(folder,directory,failures,4,1,'available',time.monotonic())
            self.assertEqual(report['status'],'source_unavailable_with_gaps')
            write(ids[1],True,True)
            report=summarize(folder,directory,failures,4,0,'available',time.monotonic(),upgraded=1)
            self.assertEqual(report['status'],'complete_available_caches')
            self.assertEqual(report['concept_catalog_current_issuers'],4)
            self.assertFalse(report['failures'])
