import pathlib
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / 'scripts'))
import rebuild_history as rebuild
from sec_history import load, save


def manager(cik, accession, date='2026-06-30', kind='', holdings=None):
    return dict(manager_cik=cik, manager_name='Manager '+cik, report_date=date,
                accession=accession, filing_date='2026-08-'+accession[-2:],
                form='13F-HR/A' if kind else '13F-HR', amendment_type=kind,
                source=accession, holdings=holdings if holdings is not None else [accession])


def fund(series, accession, amount, date='2026-06-30'):
    return dict(series_id=series, fund_name='Example Index Fund', report_date=date,
                registrant_cik='1', registrant_name='Trust', accession=accession,
                filing_date='2026-08-'+accession[-2:], source=accession,
                holdings=[dict(asset_category='EC', reported_value_usd=amount),
                          dict(asset_category='DBT', reported_value_usd=1000)])


def original(root, kind, row):
    save(root/'history'/'normalized'/kind/(row['accession']+'.json.gz'), row)


def outputs(root):
    return {p.relative_to(root): p.read_bytes() for p in root.rglob('*.json')}


class ResourceTests(unittest.TestCase):
    def test_amendment_and_fund_replay_and_unchanged_writes(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            for row in [manager('1', 'm01'), manager('1', 'm02', kind='RESTATEMENT'),
                        manager('1', 'm03', kind='NEW HOLDINGS'),
                        manager('1', 'm04', kind='UNKNOWN'), manager('2', 'm05', kind='NEW HOLDINGS')]:
                original(root, '13f', row)
            for row in [fund('S1', 'f01', 20), fund('S1', 'f02', 30),
                        fund('S1', 'f03', 70, '2026-09-30')]:
                original(root, 'funds', row)
            rebuild.rebuild(root)
            item = load(root/'13f'/'1-2026-06-30.json')
            self.assertEqual(item['holdings'], ['m02', 'm03'])
            self.assertEqual(item['source_filings'], ['m02', 'm03'])
            self.assertTrue(item['amendment_review_required'])
            self.assertFalse((root/'13f'/'2-2026-06-30.json').exists())
            self.assertEqual(load(root/'history'/'registrants'/'2026-06-30.json')['firms'][0]['equity_assets_usd'], 30)
            self.assertEqual(load(root/'history'/'registrants'/'2026-09-30.json')['firms'][0]['equity_assets_usd'], 70)
            before = outputs(root)
            with mock.patch.object(rebuild, 'save', wraps=save) as writer:
                rebuild.rebuild(root)
                writer.assert_not_called()
            self.assertEqual(outputs(root), before)

    def test_legacy_seed_and_pre_cutoff_count(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            seed = manager('3', 'm01')
            save(root/'13f'/'seed.json', seed)
            save(root/'13f'/'index.json', {'managers': [dict(manager_cik='3', report_date='2026-06-30', file='seed.json')]})
            original(root, '13f', manager('3', 'm02', kind='NEW HOLDINGS'))
            original(root, '13f', manager('4', 'm03', date='2025-06-30'))
            rebuild.rebuild(root)
            self.assertEqual(load(root/'13f'/'3-2026-06-30.json')['holdings'], ['m01', 'm02'])
            self.assertFalse((root/'13f'/'4-2025-06-30.json').exists())
            self.assertEqual(load(root/'history'/'index.json')['reporting_periods'][0]['manager_count'], 1)

    def test_interrupted_worktree_replay(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            original(root, '13f', manager('1', 'm01'))
            original(root, '13f', manager('2', 'm02'))
            original(root, 'funds', fund('S1', 'f01', 10))
            def stop_at_index(path, data):
                if path == root/'13f'/'index.json':
                    raise RuntimeError('simulated interruption')
                save(path, data)
            with mock.patch.object(rebuild, 'save', side_effect=stop_at_index):
                with self.assertRaisesRegex(RuntimeError, 'simulated interruption'):
                    rebuild.rebuild(root)
            self.assertFalse((root/'13f'/'index.json').exists())
            rebuild.rebuild(root)
            self.assertEqual(len(load(root/'13f'/'index.json')['managers']), 2)
            before = outputs(root)
            rebuild.rebuild(root)
            self.assertEqual(outputs(root), before)

    def test_loaded_full_record_objects_do_not_scale_with_universe(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            for n in range(60):
                original(root, '13f', manager(str(n), f'm{n:02}'))
                original(root, 'funds', fund(f'S{n:02}', f'f{n:02}', n))
            live = peak = 0
            class Record(dict):
                def __init__(self, data):
                    nonlocal live, peak
                    super().__init__(data)
                    live += 1
                    peak = max(peak, live)
                def __del__(self):
                    nonlocal live
                    live -= 1
            def tracked(path, default=None):
                item = load(path, default)
                return Record(item) if isinstance(item, dict) and 'holdings' in item else item
            with mock.patch.object(rebuild, 'load', side_effect=tracked):
                rebuild.rebuild(root)
            self.assertLessEqual(peak, 6)
            self.assertEqual(live, 0)
            self.assertEqual(len(load(root/'13f'/'index.json')['managers']), 60)
            self.assertEqual(len(load(root/'funds'/'history_index.json')['funds']), 60)


if __name__ == '__main__':
    unittest.main()
