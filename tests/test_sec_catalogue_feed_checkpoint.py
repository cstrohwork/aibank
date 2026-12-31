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




    def test_npx_atom_literal_date_and_provisional_fallback(self):
        def parse(summary, form='N-PX/A'):
            atom = ('<feed xmlns="http://www.w3.org/2005/Atom"><entry>'
                    '<id>0000000003-26-000002</id><title>' + form + ' - Test</title>'
                    '<category term="' + form + '"/>'
                    '<updated>2027-01-02T15:00:00Z</updated>'
                    '<link href="https://www.sec.gov/Archives/edgar/data/3/000000000326000002/index.html"/>'
                    '<summary>' + summary + '</summary></entry></feed>')
            return history.parse_current_feed(atom.encode())[0]
        row = parse('Filed: 2026-12-31')
        self.assertEqual(row['filing_date'], '2026-12-31')
        self.assertEqual(row['filing_date_source'], 'atom_summary_filed')
        self.assertFalse(row['filing_date_provisional'])
        self.assertEqual(row['atom_updated'], '2027-01-02T15:00:00Z')
        for summary in ('No filed date', 'Filed: 2026-02-30',
                        'Filed: 2026-12-31 Filed: 2027-01-01',
                        'Filed: 2026-12-31 Filed: unknown'):
            with self.subTest(summary=summary):
                provisional = parse(summary)
                self.assertEqual(provisional['filing_date'], '2027-01-02')
                self.assertTrue(provisional['filing_date_provisional'])
                self.assertEqual(provisional['filing_date_source'], 'atom_fallback_unverified')
        unrelated = parse('Filed: 2026-12-31', '13F-HR')
        self.assertEqual(unrelated['filing_date'], '2027-01-02')
        self.assertNotIn('filing_date_provisional', unrelated)
        with tempfile.TemporaryDirectory() as directory:
            root = pathlib.Path(directory)
            q4 = root / 'history/catalogue/2026Q4.json.gz'
            q1 = root / 'history/catalogue/2027Q1.json.gz'
            for path in (q4, q1):
                history.save(path, [])
                history.save(path.with_name(path.name.replace('.json.gz', '.meta.json')),
                             {'fetched_date': '2027-01-02', 'filings': 0})
            with mock.patch.object(history, 'fetch', side_effect=AssertionError('unexpected acquisition')), \
                 mock.patch.object(history, 'current_feed_rows', side_effect=[[row], []]):
                rows, errors = history.catalogue(root, '2026-10-01', dt.date(2027, 1, 2))
                self.assertEqual(errors, [])
                self.assertEqual(rows, [row])
                self.assertEqual(history.load(q4, []), [row])
                self.assertEqual(history.load(q1, []), [])
                before = (q4.read_bytes(), q1.read_bytes())
                self.assertEqual(history.catalogue(root, '2026-10-01',
                    dt.date(2027, 1, 2)), ([row], []))
                self.assertEqual((q4.read_bytes(), q1.read_bytes()), before)


    def test_adjacent_master_resolves_provisional_without_duplicate_acquisition(self):
        for authority_date, fallback_date in (('2026-12-31', '2027-01-02'),
                                               ('2027-01-02', '2026-12-31')):
            with self.subTest(authority_date=authority_date), tempfile.TemporaryDirectory() as directory:
                root = pathlib.Path(directory)
                base = root / 'history/catalogue'
                q4, q1 = base / '2026Q4.json.gz', base / '2027Q1.json.gz'
                authority_path = q4 if authority_date.startswith('2026') else q1
                atom_path = q1 if authority_path == q4 else q4
                authority = dict(accession='0000000003-26-000002', form='N-PX/A',
                                 filing_date=authority_date, cik='0000000003')
                atom = dict(authority, filing_date=fallback_date,
                            discovery_source='sec_latest_filings_atom',
                            filing_date_provisional=True, atom_updated=fallback_date+'T15:00:00Z')
                control = dict(accession='0000000001-27-000001', form='13F-HR',
                               filing_date=fallback_date, cik='0000000001')
                for path in (q4, q1):
                    history.save(path, [authority] if path == authority_path else [atom, control])
                    history.save(path.with_name(path.name.replace('.json.gz', '.meta.json')),
                                 {'fetched_date': '2027-01-02', 'filings': 1})
                archive = root / 'history/raw/original.gz'
                archive.parent.mkdir(parents=True)
                archive.write_bytes(b'immutable fixture')
                state = {authority['accession']: {'status': 'archived', 'raw_path': str(archive)}}
                with mock.patch.object(history, 'fetch', side_effect=AssertionError('unexpected acquisition')), mock.patch.object(history, 'current_feed_rows', return_value=[]) as live:
                    rows, errors = history.catalogue(root, '2026-10-01', dt.date(2027, 1, 2))
                    self.assertEqual(errors, [])
                    self.assertCountEqual(rows, [authority, control])
                    self.assertEqual(history.load(authority_path), [authority])
                    self.assertEqual(history.load(atom_path), [control])
                    self.assertEqual(live.call_args.args[1], {authority['accession'], control['accession']})
                    self.assertEqual(history.investor_filing_period(rows, state,
                        '2026-10-01', '2027-01-02')['archived'], 1)
                    self.assertEqual(history.investor_filing_period(rows, state,
                        '2026-10-01', '2026-12-31')['archived'], int(authority_date.startswith('2026')))
                    receipt = base / 'reconciliation/npx-adjacent.json.gz'
                    saved = list(history.load(receipt).values())
                    self.assertEqual(len(saved), 1)
                    self.assertIn(atom, [item['row'] for item in saved[0]['evidence']])
                    before = tuple(path.read_bytes() for path in (q4, q1, receipt, archive))
                    replay, errors = history.catalogue(root, '2026-10-01', dt.date(2027, 1, 2))
                    self.assertEqual(errors, [])
                    self.assertEqual(replay, rows)
                    self.assertEqual(tuple(path.read_bytes() for path in (q4, q1, receipt, archive)), before)

    def test_adjacent_conflicting_or_provisional_only_duplicates_held(self):
        for case in ('two_masters', 'two_provisional', 'literal_conflict', 'identity_conflict'):
            with self.subTest(case=case), tempfile.TemporaryDirectory() as directory:
                root = pathlib.Path(directory)
                base = root / 'history/catalogue'
                q4, q1 = base / '2026Q4.json.gz', base / '2027Q1.json.gz'
                first = dict(accession='0000000003-26-000002', form='N-PX/A',
                             filing_date='2026-12-31', cik='0000000003')
                second = dict(first, filing_date='2027-01-02')
                if case == 'two_provisional':
                    first.update(discovery_source='sec_latest_filings_atom', filing_date_provisional=True)
                    second.update(discovery_source='sec_latest_filings_atom', filing_date_provisional=True)
                if case == 'literal_conflict':
                    second.update(discovery_source='sec_latest_filings_atom', filing_date_provisional=False)
                if case == 'identity_conflict':
                    second.update(discovery_source='sec_latest_filings_atom',
                                  filing_date_provisional=True, cik='0000000004')
                for path, row in ((q4, first), (q1, second)):
                    history.save(path, [row])
                    history.save(path.with_name(path.name.replace('.json.gz', '.meta.json')),
                                 {'fetched_date': '2027-01-02', 'filings': 1})
                before = (q4.read_bytes(), q1.read_bytes())
                with mock.patch.object(history, 'fetch', side_effect=AssertionError('unexpected acquisition')), mock.patch.object(history, 'current_feed_rows', return_value=[]) as live:
                    rows, errors = history.catalogue(root, '2026-10-01', dt.date(2027, 1, 2))
                    self.assertEqual(rows, [])
                    self.assertEqual(len(errors), 1)
                    self.assertIn('duplicate held', errors[0]['error'])
                    self.assertEqual(live.call_args.args[1], {first['accession']})
                    self.assertEqual((q4.read_bytes(), q1.read_bytes()), before)


    def test_unrelated_feed_append_preserves_held_same_quarter_observations(self):
        for reverse in (False, True):
            with self.subTest(reverse=reverse), tempfile.TemporaryDirectory() as directory:
                root = pathlib.Path(directory)
                base = root / 'history/catalogue'
                path = base / '2026Q4.json.gz'
                master = dict(accession='0000000003-26-000002', form='N-PX/A',
                              filing_date='2026-12-30', cik='0000000003')
                atom = dict(master, filing_date='2026-12-31',
                            discovery_source='sec_latest_filings_atom',
                            filing_date_provisional=False)
                addition = dict(accession='0000000001-26-000001', form='13F-HR',
                                filing_date='2026-12-31', cik='0000000001',
                                discovery_source='sec_latest_filings_atom')
                original = [master, atom] if not reverse else [atom, master]
                history.save(path, original)
                history.save(base / '2026Q4.meta.json',
                             {'fetched_date': '2026-12-31', 'filings': 1})
                receipt = base / 'reconciliation/npx-adjacent.json.gz'
                with mock.patch.object(history, 'fetch', side_effect=AssertionError('unexpected acquisition')), \
                     mock.patch.object(history, 'current_feed_rows',
                                       side_effect=[[addition], []]) as live:
                    rows, errors = history.catalogue(root, '2026-10-01', dt.date(2026, 12, 31))
                    self.assertEqual(rows, [addition])
                    self.assertEqual(len(errors), 1)
                    self.assertIn('duplicate held', errors[0]['error'])
                    self.assertCountEqual(history.load(path), [master, atom, addition])
                    self.assertFalse(receipt.exists())
                    self.assertEqual(live.call_args.args[1], {master['accession']})
                    before = path.read_bytes()
                    replay, errors = history.catalogue(root, '2026-10-01', dt.date(2026, 12, 31))
                    self.assertEqual(replay, [addition])
                    self.assertEqual(len(errors), 1)
                    self.assertIn('duplicate held', errors[0]['error'])
                    self.assertEqual(live.call_args.args[1], {master['accession'], addition['accession']})
                    self.assertEqual(path.read_bytes(), before)
                    self.assertFalse(receipt.exists())

    def test_duplicate_live_accession_rejected_before_any_quarter_write(self):
        for known_overlap in (False, True):
            with self.subTest(known_overlap=known_overlap), tempfile.TemporaryDirectory() as directory:
                root = pathlib.Path(directory)
                base = root / 'history/catalogue'
                q4, q1 = base / '2026Q4.json.gz', base / '2027Q1.json.gz'
                original = dict(accession='0000000003-26-000002', form='N-PX/A',
                                filing_date='2026-12-30', cik='0000000003')
                addition = dict(accession='0000000001-27-000001', form='13F-HR',
                                filing_date='2027-01-02', cik='0000000001')
                for path, retained in ((q4, [original]), (q1, [])):
                    history.save(path, retained)
                    history.save(path.with_name(path.name.replace('.json.gz', '.meta.json')),
                                 {'fetched_date': '2027-01-02', 'filings': len(retained)})
                before = (q4.read_bytes(), q1.read_bytes())
                duplicate = dict(original if known_overlap else addition)
                with mock.patch.object(history, 'fetch', side_effect=AssertionError('unexpected acquisition')), \
                     mock.patch.object(history, 'current_feed_rows', return_value=[addition, duplicate]):
                    rows, errors = history.catalogue(root, '2026-10-01', dt.date(2027, 1, 2))
                    self.assertEqual(rows, [original])
                    self.assertEqual(len(errors), 1)
                    self.assertIn('duplicate live filing accession', errors[0]['error'])
                    self.assertEqual((q4.read_bytes(), q1.read_bytes()), before)
                    self.assertEqual(history.LIVE_FEED_STATUS['status'], 'error')

if __name__ == '__main__':
    unittest.main()
