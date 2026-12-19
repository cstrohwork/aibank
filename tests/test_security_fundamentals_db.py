"""Source-backed checks for the isolated security fundamentals read model."""
import gzip
import json
import pathlib
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import security_fundamentals_db as sf


class FundamentalsDatabaseTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.db = sf.connect(pathlib.Path(self.temp.name) / 'fundamentals.sqlite')
        self.addCleanup(self.db.close)

    def test_real_pilot_filing_statements_and_replay(self):
        source = ROOT / 'CapitalSignal/data/fundamentals'
        # Pinned SEC caches and original filing tables, including the KDP test case.
        for cik in ('0001045810', '0000320193', '0001418135'):
            cache = source / 'companyfacts' / (cik + '.json.gz')
            statement = source / 'filed_statements' / (cik + '.json')
            if not cache.is_file() or not statement.is_file():
                self.skipTest('Pinned pilot source files unavailable in this checkout')
            first = sf.ingest(self.db, cache, statement)
            self.assertGreater(first['facts'], 0)
            self.assertEqual(first['statements'], 6)
            self.assertFalse(sf.ingest(self.db, cache, statement)['changed'])
            self.assertEqual(len(sf.statements(self.db, cik, 'annual')), 3)
            revenue = sf.history(self.db, cik, 'revenue')
            self.assertTrue(revenue)
            self.assertEqual(revenue[0]['unit'], 'USD')
            self.assertTrue(revenue[0]['accession'])
            self.assertIn('net_margin', sf.metrics(self.db, cik)['derived'])
        self.assertEqual(self.db.execute('select count(*) from issuer').fetchone()[0], 3)
        self.assertEqual(self.db.execute('select count(*) from filed_statement').fetchone()[0], 18)

    def test_vintage_selection_and_transactional_refresh(self):
        source = pathlib.Path(self.temp.name) / '0000000001.json.gz'
        record = {'cik': '0000000001', 'entity_name': 'Example Corp',
                  'retrieved_at': '2026-01-01T00:00:00+00:00',
                  'source_url': 'https://data.sec.gov/api/xbrl/companyfacts/CIK0000000001.json',
                  'fields': {'revenue': [
                      {'taxonomy': 'us-gaap', 'tag': 'Revenues', 'unit': 'USD',
                       'start': '2024-01-01', 'end': '2024-12-31', 'val': 100,
                       'filed': '2025-02-01', 'accn': 'a', 'form': '10-K'},
                      {'taxonomy': 'us-gaap', 'tag': 'Revenues', 'unit': 'USD',
                       'start': '2024-01-01', 'end': '2024-12-31', 'val': 120,
                       'filed': '2025-05-01', 'accn': 'b', 'form': '10-K/A'}]}}
        def write():
            with gzip.open(source, 'wt') as handle:
                json.dump(record, handle)
        write()
        sf.ingest(self.db, source)
        self.assertEqual(sf.history(self.db, record['cik'], 'revenue', asof='2025-03-01')[0]['value'], 100)
        self.assertEqual(sf.history(self.db, record['cik'], 'revenue', asof='2025-06-01')[0]['value'], 120)
        self.assertEqual(sf.metrics(self.db, record['cik'])['multiples']['pe'], None)
        record['fields']['revenue'] = {'invalid': 'shape'}
        write()
        with self.assertRaises(ValueError):
            sf.ingest(self.db, source)
        # A failed refresh must leave the earlier complete issuer snapshot intact.
        self.assertEqual(sf.history(self.db, record['cik'], 'revenue', asof='2025-06-01')[0]['value'], 120)


if __name__ == '__main__':
    unittest.main()
