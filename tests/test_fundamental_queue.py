import datetime as dt
import gzip
import json
import pathlib
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / 'scripts'))
from ingest_sp1500_fundamentals import work_queue, TAGS, CONCEPT_CATALOG_VERSION, PILOT_CIKS, has_current_catalog, cache_age, extract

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
