import collections
import pathlib
import re
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / 'scripts'))
import rebuild_history as rebuild
from sec_history import ROOT, load, save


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


# Frozen reference from main blob ee90455196c16d57de6c7bc3fc5dc1cb03780722.
# Deliberately not shared with the implementation: byte-parity oracle only.
def legacy_choose_13f(versions):
    holdings, sources, latest = None, [], None
    unresolved = False
    for item in sorted(versions, key=lambda x: (x['filing_date'], x['accession'])):
        amendment = item.get('form') == '13F-HR/A'
        kind = item.get('amendment_type', '').upper()
        if not amendment or kind == 'RESTATEMENT':
            holdings = list(item['holdings'])
            sources = [item['source']]
            latest = item
            unresolved = False
        elif kind == 'NEW HOLDINGS' and holdings is not None:
            holdings += item['holdings']
            sources.append(item['source'])
            latest = item
        else:
            unresolved = True
    if latest is None:
        return None
    output = dict(latest, holdings=holdings, source_filings=sources,
                  amendment_review_required=unresolved)
    return output

def legacy_rebuild(root):
    history = root / 'history'
    # Seed from current cached periods; retain accessions and never discard history.
    managers = {}
    for entry in load(root / '13f' / 'index.json', {}).get('managers', []):
        data = load(root / '13f' / entry['file'])
        if data:
            managers[(entry['manager_cik'], entry['report_date'])] = data
    grouped = collections.defaultdict(list)
    for path in (history / 'normalized' / '13f').glob('*.json.gz'):
        d = load(path)
        grouped[(d['manager_cik'], d['report_date'])].append(d)
    for key, versions in grouped.items():
        existing = managers.get(key)
        if existing and existing.get('accession') not in {x['accession'] for x in versions}:
            versions.append(dict(existing, form='13F-HR'))
        selected = legacy_choose_13f(versions)
        if selected:
            managers[key] = selected
    entries = []
    for (cik, date), data in sorted(managers.items()):
        if date < '2025-09-30':
            continue
        filename = f'{cik}-{date}.json'
        save(root / '13f' / filename, data)
        entries.append(dict(manager_cik=cik, manager_name=data['manager_name'],
            report_date=date, filing_date=data['filing_date'],
            holdings_count=len(data['holdings']), file=filename))
    save(root / '13f' / 'index.json', {'start_report_date': '2025-09-30', 'managers': entries,
        'value_unit': 'USD', 'limitations': 'Incomplete backfill. Latest-restated periods; original accessions retained separately. Legacy value_thousands field contains USD for this 2025+ history. See history/status.json.'})

    funds = {}
    for entry in load(root / 'funds' / 'history_index.json', {}).get('funds', []) + load(root / 'funds' / 'index.json', {}).get('funds', []):
        data = load(root / 'funds' / entry['file'])
        if data:
            funds[(data.get('fund_id') or data['series_id'], data['report_date'])] = data
    for path in (history / 'normalized' / 'funds').glob('*.json.gz'):
        data = load(path)
        key = (data.get('fund_id') or data['series_id'], data['report_date'])
        old = funds.get(key, {})
        if (data['filing_date'], data['accession']) >= (old.get('filing_date', ''), old.get('accession', '')):
            funds[key] = data
    entries = []
    for (series, date), data in sorted(funds.items()):
        if date < '2025-09-30':
            continue
        data['fund_id'] = series
        filename = f'{series}-{date}.json'
        save(root / 'funds' / filename, data)
        entries.append({k: data.get(k) for k in ('fund_id', 'series_id', 'identity_basis', 'fund_name', 'registrant_cik',
            'registrant_name', 'report_date', 'filing_date', 'accession', 'source', 'position_coverage')} |
            {'file': filename, 'holdings_count': len(data['holdings'])})
    save(root / 'funds' / 'history_index.json', {'funds': entries, 'start_report_date': '2025-09-30',
        'basis': 'Latest filed version per series/report date; original accessions retained in history/normalized. Not an as-known-on-report-date dataset.'})
    latest = {}
    for entry in sorted(entries, key=lambda x: (x['report_date'], x['filing_date'])):
        latest[entry['fund_id']] = entry
    save(root / 'funds' / 'index.json', {'funds': list(latest.values()),
        'filings_parsed': len(entries), 'errors': [], 'limitations': 'Incomplete all-market backfill; latest period per fund. See history/status.json for archive/parse errors.'})
    # Keep registrant history grouped by exact report date; never add quarters together.
    by_period = collections.defaultdict(dict)
    for data in funds.values():
        key, date = data['registrant_cik'], data['report_date']
        firm = by_period[date].setdefault(key, {'registrant_cik': key, 'registrant_name': data['registrant_name'],
            'equity_assets_usd': 0, 'passive_equity_assets_usd': 0, 'active_equity_assets_usd': 0,
            'unclassified_equity_assets_usd': 0, 'funds': [], 'institution_wide_equity_aum_usd': None})
        amount = sum(max(0, float(h['reported_value_usd'])) for h in data['holdings'] if h['asset_category'] in ('EC', 'EP'))
        orientation = 'passive' if re.search(r'\b(index fund|index etf|index portfolio)\b', data['fund_name'], re.I) else 'unclassified'
        firm['equity_assets_usd'] += amount
        firm[orientation + '_equity_assets_usd'] += amount
        firm['funds'].append({'fund_id': data.get('fund_id') or data['series_id'], 'series_id': data['series_id'], 'equity_assets_usd': amount,
            'orientation': orientation, 'source': data['source']})
    for date, firms in by_period.items():
        for firm in firms.values():
            total = firm['equity_assets_usd']
            for kind in ('active', 'passive', 'unclassified'):
                firm[kind + '_pct_of_disclosed_sample_equity_assets'] = round(100 * firm[kind + '_equity_assets_usd'] / total, 2) if total else None
        save(history / 'registrants' / (date + '.json'), {'report_date': date, 'firms': list(firms.values()),
            'coverage': 'Sampled disclosed funds only; registrants are not assumed to be ultimate advisers.'})
    dates = sorted({date for cik, date in managers} | {date for series, date in funds})
    save(history / 'index.json', {'start_report_date': '2025-09-30',
        'reporting_periods': [{'report_date': date,
            'manager_count': sum(d == date for cik, d in managers),
            'fund_count': sum(d == date for series, d in funds),
            'investor_profiles': 'investor_profiles/' + date + '.json' if any(d == date for cik, d in managers) else None,
            'registrant_profiles': 'registrants/' + date + '.json' if date in by_period else None} for date in dates],
        'filing_archive_status': 'status.json',
        'basis': 'Latest-restated reporting periods; incomplete backfill, not as-known-at-report-date history.'})
    print('Historical manager periods:', len(managers), 'fund periods:', len(funds))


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


    def test_registrant_order_stable_after_sorted_seed_replay(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            entries = []
            for series, cik, value in [('S3', '3', 30), ('S2', '1', 20), ('S1', '1', 10)]:
                row = fund(series, series, value)
                row['registrant_cik'] = cik
                row['registrant_name'] = 'Trust ' + cik
                file = series + '.json'
                save(root/'funds'/file, row)
                entries.append({'file': file})
            save(root/'funds'/'history_index.json', {'funds': entries})
            rebuild.rebuild(root)
            firms = load(root/'history'/'registrants'/'2026-06-30.json')['firms']
            self.assertEqual([f['registrant_cik'] for f in firms], ['1', '3'])
            self.assertEqual([f['fund_id'] for f in firms[0]['funds']], ['S1', 'S2'])
            self.assertEqual(firms[0]['equity_assets_usd'], 30)
            before = outputs(root)
            with mock.patch.object(rebuild, 'save', wraps=save) as writer:
                rebuild.rebuild(root)
                writer.assert_not_called()
            self.assertEqual(outputs(root), before)

    def test_registrant_published_label_retained_only_if_selected_source_witnesses_it(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            date = '2026-09-30'
            first = fund('S000004544', 'f01', 27, date)
            second = fund('S000004564', 'f02', 82, date)
            for row in (first, second):
                row['registrant_cik'] = '0000315774'
            first['registrant_name'] = 'NPORT-P - FORUM FUNDS (0000315774) (Filer)'
            second['registrant_name'] = 'FORUM FUNDS'
            original(root, 'funds', first)
            original(root, 'funds', second)
            target = root/'history'/'registrants'/(date + '.json')
            save(target, {'report_date': date, 'firms': [
                {'registrant_cik': '0000315774', 'registrant_name': 'FORUM FUNDS'}]})
            rebuild.rebuild(root)
            firm = load(target)['firms'][0]
            self.assertEqual(firm['registrant_name'], 'FORUM FUNDS')
            self.assertEqual(firm['equity_assets_usd'], 109)
            self.assertEqual([x['fund_id'] for x in firm['funds']],
                             ['S000004544', 'S000004564'])
            before = outputs(root)
            with mock.patch.object(rebuild, 'save', wraps=save) as writer:
                rebuild.rebuild(root)
                writer.assert_not_called()
            self.assertEqual(outputs(root), before)
            # A newer selected version removes the witness for the old label.
            changed = dict(second, accession='f03', filing_date='2026-08-03',
                           registrant_name='New source label')
            original(root, 'funds', changed)
            rebuild.rebuild(root)
            firm = load(target)['firms'][0]
            self.assertEqual(firm['registrant_name'], first['registrant_name'])
            self.assertEqual(firm['equity_assets_usd'], 109)
            before = outputs(root)
            rebuild.rebuild(root)
            self.assertEqual(outputs(root), before)

    def test_duplicate_fund_seed_reads_preserve_last_file_precedence(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            first = root/'funds'/'first.json'
            alternate = root/'funds'/'alternate.json'
            save(first, fund('S1', 'f01', 10))
            save(alternate, fund('S1', 'f02', 20))
            save(root/'funds'/'history_index.json',
                 {'funds': [{'file': first.name}, {'file': alternate.name}]})
            save(root/'funds'/'index.json', {'funds': [{'file': first.name}]})
            with mock.patch.object(rebuild, 'load', wraps=load) as reader:
                rebuild.rebuild(root)
            # Once during seed collection, once during selected materialization.
            self.assertEqual(sum(c.args[0] == first for c in reader.call_args_list), 2)
            self.assertEqual(sum(c.args[0] == alternate for c in reader.call_args_list), 1)
            selected = load(root/'funds'/'S1-2026-06-30.json')
            self.assertEqual(selected['accession'], 'f01')
            self.assertEqual(load(root/'history'/'registrants'/'2026-06-30.json')['firms'][0]['equity_assets_usd'], 10)
            before = outputs(root)
            rebuild.rebuild(root)
            self.assertEqual(outputs(root), before)

    def test_actual_retained_sample_matches_pinned_legacy_bytes(self):
        # Read-only repository source; both writers operate only in temp dirs.
        # Select bounded, evenly spaced paths across both retained source kinds.
        sources = []
        for kind in ('13f', 'funds'):
            paths = sorted((ROOT/'history'/'normalized'/kind).glob('*.json.gz'))
            if not paths:
                self.skipTest('retained cache not present in this checkout')
            indexes = sorted({i*(len(paths)-1)//11 for i in range(12)})
            sources.extend(paths[i] for i in indexes)
        with tempfile.TemporaryDirectory() as a, tempfile.TemporaryDirectory() as b:
            previous, candidate = pathlib.Path(a), pathlib.Path(b)
            count = 0
            for source in sources:
                raw = source.read_bytes()
                item = load(source)
                count += len(item['holdings'])
                for dest in (previous, candidate):
                    target = dest/source.relative_to(ROOT)
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_bytes(raw)
            # Include real legacy seed cache entries where present.
            for kind, index, entries in (
                ('13f', 'index.json', 'managers'),
                ('funds', 'history_index.json', 'funds'),
                ('funds', 'index.json', 'funds')):
                selected = []
                for entry in load(ROOT/kind/index, {}).get(entries, [])[:3]:
                    source = ROOT/kind/entry['file']
                    if not source.is_file():
                        continue
                    selected.append(entry)
                    for dest in (previous, candidate):
                        target = dest/kind/entry['file']
                        target.parent.mkdir(parents=True, exist_ok=True)
                        target.write_bytes(source.read_bytes())
                for dest in (previous, candidate):
                    save(dest/kind/index, {entries: selected})
            legacy_rebuild(previous)
            rebuild.rebuild(candidate)
            expected, actual = outputs(previous), outputs(candidate)
            self.assertEqual(set(expected), set(actual))
            # The legacy writer aggregates registrants in insertion order,
            # which changes when its first output becomes the next seed index.
            # All other files must match the first legacy pass exactly.
            for name in sorted(expected):
                if name.parts[:2] != ('history', 'registrants'):
                    self.assertEqual(expected[name], actual[name], str(name))
            # The sorted legacy seed is the canonical ordering oracle. Compare
            # every byte including registrant amounts and fund membership.
            legacy_rebuild(previous)
            expected = outputs(previous)
            self.assertEqual(set(expected), set(actual))
            for name in sorted(expected):
                self.assertEqual(expected[name], actual[name], str(name))
            before = outputs(candidate)
            rebuild.rebuild(candidate)
            self.assertEqual(outputs(candidate), before)
            print(f'Pinned legacy parity: {len(sources)} normalized source files, '
                  f'{count} source holdings, {len(actual)} byte-identical JSON outputs')


if __name__ == '__main__':
    unittest.main()
