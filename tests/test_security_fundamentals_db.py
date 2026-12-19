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
        for cik in ('0001045810', '0000320193', '0001418135', '0000064040'):
            cache = source / 'companyfacts' / (cik + '.json.gz')
            statement = source / 'filed_statements' / (cik + '.json')
            if not cache.is_file() or not statement.is_file():
                self.fail(f'Pinned pilot source files unavailable: {cik}')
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
            for frequency in ('annual', 'quarterly'):
                normalized = sf.normalized_statements(self.db, cik, frequency)
                self.assertEqual(set(normalized['statements']), set(sf.NORMALIZED_CATALOG))
                self.assertGreater(normalized['coverage']['available'], 0)
                self.assertEqual(normalized['coverage']['catalog_metrics'], 9)
                for table in normalized['statements'].values():
                    for row in table:
                        if row['status'] == 'available':
                            observation = row['observation']
                            self.assertEqual(observation['end_date'], normalized['period_end'])
                            self.assertTrue(all(p['accession'] and p['source_url'] for p in observation['inputs']))
        self.assertEqual(self.db.execute('select count(*) from issuer').fetchone()[0], 4)
        self.assertEqual(self.db.execute('select count(*) from filed_statement').fetchone()[0], 24)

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


    def test_cash_flow_ytd_derivation_and_point_in_time(self):
        cik = '0000000001'
        path = pathlib.Path(self.temp.name) / (cik + '.json.gz')
        def point(end, filed, value, accession, start='2025-01-01',
                  tag='NetCashProvidedByUsedInOperatingActivities'):
            return {'taxonomy': 'us-gaap', 'tag': tag, 'unit': 'USD',
                    'start': start, 'end': end, 'filed': filed,
                    'val': value, 'accn': accession, 'form': '10-Q'}
        points = [point('2025-03-31', '2025-05-01', 100, 'q1'),
                  point('2025-06-30', '2025-08-01', 250, 'q2'),
                  point('2025-03-31', '2025-09-01', 110, 'late')]
        record = {'cik': cik, 'entity_name': 'Example Corp',
                  'retrieved_at': '2026-01-01T00:00:00+00:00',
                  'source_url': 'https://data.sec.gov/api/xbrl/companyfacts/CIK0000000001.json',
                  'fields': {'operating_cash_flow': points}}
        def refresh():
            with gzip.open(path, 'wt') as handle:
                json.dump(record, handle)
            sf.ingest(self.db, path)
        refresh()
        self.assertIsNone(sf.quarter_cash_flow(self.db, cik, 'operating_cash_flow',
                                              '2025-06-30', '2025-07-31'))
        derived = sf.quarter_cash_flow(self.db, cik, 'operating_cash_flow',
                                       '2025-06-30', '2025-10-01')
        self.assertEqual(derived['value'], 150)
        self.assertEqual(derived['start_date'], '2025-04-01')
        self.assertEqual(derived['method'], 'cumulative_difference')
        self.assertEqual([p['accession'] for p in derived['inputs']], ['q2', 'q1'])
        self.assertTrue(derived['mixed_filing_vintages'])
        normalized = sf.normalized_statements(self.db, cik, 'quarterly',
                                               '2025-10-01', '2025-06-30')
        self.assertEqual(normalized['coverage']['available'], 1)
        points.append(point('2025-06-30', '2025-08-01', 145, 'q2', '2025-04-01'))
        refresh()
        direct = sf.quarter_cash_flow(self.db, cik, 'operating_cash_flow',
                                      '2025-06-30', '2025-10-01')
        self.assertEqual(direct['value'], 145)
        self.assertEqual(direct['method'], 'reported_discrete')
        with self.assertRaises(ValueError):
            sf.quarter_cash_flow(self.db, cik, 'eps_diluted', '2025-06-30', '2025-10-01')


if __name__ == '__main__':
    unittest.main()
