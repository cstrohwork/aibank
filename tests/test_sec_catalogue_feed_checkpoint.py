"""Cache-only regression for the master/Atom reconciliation boundary."""
import datetime as dt
import pathlib
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / 'scripts'))
import sec_history as history


class CatalogueFeedCheckpointTests(unittest.TestCase):
    def test_master_lag_retains_feed_only_then_accepts_master_correction(self):
        with tempfile.TemporaryDirectory() as directory:
            root = pathlib.Path(directory)
            path = root / 'history/catalogue/2026Q4.json.gz'
            meta = root / 'history/catalogue/2026Q4.meta.json'
            original = dict(accession='0000000001-26-000001', form='13F-HR',
                            filing_date='2026-12-28', cik='0000000001')
            removed_master = dict(original, accession='0000000001-26-000002')
            feed = dict(original, accession='0000000002-26-000003',
                        form='NPORT-P', cik='0000000002',
                        discovery_source='sec_latest_filings_atom',
                        feed_observed_at='2026-12-28T15:00:00+00:00')
            history.save(path, [original, removed_master, feed])
            history.save(meta, {'fetched_date': '2026-12-28', 'filings': 2})
            state = {row['accession']: {'status': 'archived'}
                     for row in (original, removed_master, feed)}
            with mock.patch.object(history, 'fetch', return_value=b'fixture'), \
                 mock.patch.object(history, 'parse_master', return_value=[original]), \
                 mock.patch.object(history, 'current_feed_rows', return_value=[]) as atom:
                rows, errors = history.catalogue(root, '2026-10-01', dt.date(2026, 12, 29))
                self.assertEqual(errors, [])
                self.assertEqual(rows, [original, feed])
                self.assertEqual(history.load(path, []), rows)
                self.assertEqual(history.load(meta, {})['filings'], 1)
                self.assertEqual(history.load(meta, {})['retained_feed_only_at_master_refresh'], 1)
                self.assertEqual(atom.call_args.args[1], {original['accession'], feed['accession']})
                self.assertEqual(history.investor_filing_period(
                    rows, state, '2026-10-01', '2026-12-29')['archived'], 2)
                self.assertEqual(history.catalogue(root, '2026-10-01',
                    dt.date(2026, 12, 29)), (rows, []))
            confirmed = dict(original, accession=feed['accession'], cik=feed['cik'],
                             form='NPORT-P/A', filing_date='2026-12-29')
            with mock.patch.object(history, 'fetch', return_value=b'fixture'), \
                 mock.patch.object(history, 'parse_master', return_value=[original, confirmed]), \
                 mock.patch.object(history, 'current_feed_rows', return_value=[]):
                rows, errors = history.catalogue(root, '2026-10-01', dt.date(2026, 12, 30))
                self.assertEqual(errors, [])
                self.assertEqual(rows, [original, confirmed])
                self.assertEqual(history.load(meta, {})['filings'], 2)
                self.assertEqual(history.load(meta, {})['retained_feed_only_at_master_refresh'], 0)
                self.assertEqual(len({r['accession'] for r in rows}), 2)


if __name__ == '__main__':
    unittest.main()
