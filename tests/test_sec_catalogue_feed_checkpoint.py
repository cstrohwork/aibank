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


    def test_year_boundary_live_feed_preserves_source_quarter_and_replay(self):
        with tempfile.TemporaryDirectory() as directory:
            root = pathlib.Path(directory)
            q4 = root / 'history/catalogue/2026Q4.json.gz'
            q1 = root / 'history/catalogue/2027Q1.json.gz'
            original = dict(accession='0000000001-26-000001', form='13F-HR',
                            filing_date='2026-12-30', cik='0000000001')
            current = dict(accession='0000000002-27-000001', form='NPORT-P',
                           filing_date='2027-01-02', cik='0000000002')
            late = dict(accession='0000000003-26-000001', form='N-PX',
                        filing_date='2026-12-31', cik='0000000003',
                        discovery_source='sec_latest_filings_atom')
            amendment = dict(late, accession='0000000003-26-000002', form='N-PX/A')
            new = dict(current, accession='0000000002-27-000002',
                       discovery_source='sec_latest_filings_atom')
            for path, row in ((q4, original), (q1, current)):
                history.save(path, [row])
                history.save(path.with_name(path.name.replace('.json.gz', '.meta.json')),
                             {'fetched_date': '2027-01-02', 'filings': 1})
            with mock.patch.object(history, 'fetch', side_effect=AssertionError('unexpected acquisition')), \
                 mock.patch.object(history, 'current_feed_rows',
                                   side_effect=[[late, amendment, new], []]):
                rows, errors = history.catalogue(root, '2026-10-01', dt.date(2027, 1, 2))
                self.assertEqual(errors, [])
                self.assertEqual(len({r['accession'] for r in rows}), 5)
                self.assertEqual(history.load(q4, []), [original, late, amendment])
                self.assertEqual(history.load(q1, []), [current, new])
                before = (q4.read_bytes(), q1.read_bytes())
                replay, errors = history.catalogue(root, '2026-10-01', dt.date(2027, 1, 2))
                self.assertEqual(errors, [])
                self.assertEqual({r['accession'] for r in replay},
                                 {r['accession'] for r in rows})
                self.assertEqual((q4.read_bytes(), q1.read_bytes()), before)

    def test_invalid_live_date_does_not_write_either_quarter(self):
        with tempfile.TemporaryDirectory() as directory:
            root = pathlib.Path(directory)
            path = root / 'history/catalogue/2026Q4.json.gz'
            original = dict(accession='0000000001-26-000001', form='13F-HR',
                            filing_date='2026-12-30', cik='0000000001')
            history.save(path, [original])
            history.save(path.with_name('2026Q4.meta.json'),
                         {'fetched_date': '2026-12-31', 'filings': 1})
            before = path.read_bytes()
            good = dict(original, accession='0000000002-26-000001', filing_date='2026-12-31')
            invalid = dict(good, accession='0000000002-26-000002', filing_date='20261231')
            with mock.patch.object(history, 'current_feed_rows', return_value=[good, invalid]), \
                 mock.patch.object(history, 'fetch', side_effect=AssertionError('unexpected acquisition')):
                rows, errors = history.catalogue(root, '2026-10-01', dt.date(2026, 12, 31))
            self.assertEqual(rows, [original])
            self.assertEqual(len(errors), 1)
            self.assertEqual(errors[0]['source'], 'sec_latest_filings_atom')
            self.assertEqual(path.read_bytes(), before)
            self.assertEqual(history.LIVE_FEED_STATUS['status'], 'error')



if __name__ == '__main__':
    unittest.main()
