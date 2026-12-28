#!/usr/bin/env python3
"""Materialize latest-restated report periods while keeping every accession."""
import collections
import json
import pathlib
import re
import resource
import time
from sec_history import ROOT, load, save

def choose_13f(versions):
    return fold_13f(sorted(versions, key=lambda x: (x['filing_date'], x['accession'])))


def fold_13f(versions):
    holdings, sources, latest = None, [], None
    unresolved = False
    for item in versions:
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

def save_if_changed(path, data):
    raw = json.dumps(data, separators=(',', ':'), allow_nan=False).encode()
    if path.exists() and path.read_bytes() == raw:
        return
    save(path, data)


def progress(phase, count, start):
    print(f'history phase={phase} count={count} elapsed_seconds={time.monotonic()-start:.1f} '
          f'peak_rss_kib={resource.getrusage(resource.RUSAGE_SELF).ru_maxrss}', flush=True)


def aggregate_fund(by_period, data):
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


def rebuild(root=ROOT):
    start = time.monotonic()
    history = root / 'history'
    progress('start', 0, start)
    # Seed from current cached periods; retain accessions and never discard history.
    managers = {}
    for entry in load(root / '13f' / 'index.json', {}).get('managers', []):
        data = load(root / '13f' / entry['file'])
        if data:
            managers[(entry['manager_cik'], entry['report_date'])] = (root / '13f' / entry['file'], data.get('accession'))
    grouped = collections.defaultdict(list)
    for n, path in enumerate((history / 'normalized' / '13f').glob('*.json.gz'), 1):
        d = load(path)
        grouped[(d['manager_cik'], d['report_date'])].append((d['filing_date'], d['accession'], path, False))
        if n % 1000 == 0:
            progress('manager-index', n, start)
    progress('manager-index-complete', len(grouped), start)
    entries = []
    manager_counts = collections.Counter()
    for n, (cik, date) in enumerate(sorted(managers.keys() | grouped.keys()), 1):
        key = (cik, date)
        versions = grouped.get(key, [])
        existing = managers.get(key)
        if versions and existing and existing[1] not in {v[1] for v in versions}:
            seed = load(existing[0])
            versions.append((seed['filing_date'], seed.get('accession'), existing[0], True))
            del seed
        def ordered_records():
            for _, _, path, legacy in sorted(versions, key=lambda v: v[:2]):
                record = load(path)
                yield dict(record, form='13F-HR') if legacy else record
        data = fold_13f(ordered_records()) if versions else None
        if data is None and existing:
            data = load(existing[0])
        if data is None:
            continue
        manager_counts[date] += 1
        if n % 1000 == 0:
            progress('manager-materialize', n, start)
        if date < '2025-09-30':
            continue
        filename = f'{cik}-{date}.json'
        save_if_changed(root / '13f' / filename, data)
        entries.append(dict(manager_cik=cik, manager_name=data['manager_name'],
            report_date=date, filing_date=data['filing_date'],
            holdings_count=len(data['holdings']), file=filename))
    progress('manager-materialize-complete', sum(manager_counts.values()), start)
    save_if_changed(root / '13f' / 'index.json', {'start_report_date': '2025-09-30', 'managers': entries,
        'value_unit': 'USD', 'limitations': 'Incomplete backfill. Latest-restated periods; original accessions retained separately. Legacy value_thousands field contains USD for this 2025+ history. See history/status.json.'})

    funds = {}
    seed_entries = (load(root / 'funds' / 'history_index.json', {}).get('funds', []) +
                    load(root / 'funds' / 'index.json', {}).get('funds', []))
    # The latest index usually points to files already in the history index.
    # Keep each file's LAST occurrence, not its first, so alternate filenames
    # for the same fund-period retain the original last-wins seed precedence.
    seed_files = list(dict.fromkeys(entry['file'] for entry in reversed(seed_entries)))
    progress('fund-seed-duplicates-skipped', len(seed_entries) - len(seed_files), start)
    for filename in reversed(seed_files):
        data = load(root / 'funds' / filename)
        if data:
            funds[(data.get('fund_id') or data['series_id'], data['report_date'])] = (
                data.get('filing_date', ''), data.get('accession', ''), root / 'funds' / filename)
    for n, path in enumerate((history / 'normalized' / 'funds').glob('*.json.gz'), 1):
        data = load(path)
        key = (data.get('fund_id') or data['series_id'], data['report_date'])
        old = funds.get(key, ('', '', None))
        if (data['filing_date'], data['accession']) >= old[:2]:
            funds[key] = (data['filing_date'], data['accession'], path)
        if n % 1000 == 0:
            progress('fund-index', n, start)
    progress('fund-index-complete', len(funds), start)
    fund_counts = collections.Counter(date for _, date in funds)
    by_period = collections.defaultdict(dict)
    # Track only literal selected-source labels, not decoded holdings. A
    # previously published name may be retained only if still witnessed for
    # the same registrant and report date; ordering remains deterministic.
    selected_labels = collections.defaultdict(set)
    entry_by_key = {}
    # Canonical key order makes registrant/fund arrays and floating-point
    # accumulation stable when a subsequent run seeds from the sorted index.
    for n, ((series, date), (_, _, path)) in enumerate(sorted(funds.items()), 1):
        data = load(path)
        if n % 1000 == 0:
            progress('fund-materialize', n, start)
        if date >= '2025-09-30':
            data['fund_id'] = series
            filename = f'{series}-{date}.json'
            save_if_changed(root / 'funds' / filename, data)
            entry_by_key[(series, date)] = ({k: data.get(k) for k in ('fund_id', 'series_id', 'identity_basis', 'fund_name', 'registrant_cik',
                'registrant_name', 'report_date', 'filing_date', 'accession', 'source', 'position_coverage')} |
                {'file': filename, 'holdings_count': len(data['holdings'])})
        aggregate_fund(by_period, data)
        selected_labels[(date, data['registrant_cik'])].add(data['registrant_name'])
    entries = [entry_by_key[key] for key in sorted(entry_by_key)]
    progress('fund-materialize-complete', len(funds), start)
    save_if_changed(root / 'funds' / 'history_index.json', {'funds': entries, 'start_report_date': '2025-09-30',
        'basis': 'Latest filed version per series/report date; original accessions retained in history/normalized. Not an as-known-on-report-date dataset.'})
    latest = {}
    for entry in sorted(entries, key=lambda x: (x['report_date'], x['filing_date'])):
        latest[entry['fund_id']] = entry
    save_if_changed(root / 'funds' / 'index.json', {'funds': list(latest.values()),
        'filings_parsed': len(entries), 'errors': [], 'limitations': 'Incomplete all-market backfill; latest period per fund. See history/status.json for archive/parse errors.'})
    for date, firms in by_period.items():
        registrant_path = history / 'registrants' / (date + '.json')
        prior_names = {firm['registrant_cik']: firm.get('registrant_name')
                       for firm in load(registrant_path, {}).get('firms', [])}
        for cik, firm in firms.items():
            prior = prior_names.get(cik)
            if isinstance(prior, str) and prior and prior in selected_labels[(date, cik)]:
                firm['registrant_name'] = prior
            total = firm['equity_assets_usd']
            for kind in ('active', 'passive', 'unclassified'):
                firm[kind + '_pct_of_disclosed_sample_equity_assets'] = round(100 * firm[kind + '_equity_assets_usd'] / total, 2) if total else None
        save_if_changed(registrant_path, {'report_date': date, 'firms': list(firms.values()),
            'coverage': 'Sampled disclosed funds only; registrants are not assumed to be ultimate advisers.'})
    dates = sorted(manager_counts.keys() | fund_counts.keys())
    save_if_changed(history / 'index.json', {'start_report_date': '2025-09-30',
        'reporting_periods': [{'report_date': date,
            'manager_count': manager_counts[date],
            'fund_count': fund_counts[date],
            'investor_profiles': 'investor_profiles/' + date + '.json' if manager_counts[date] else None,
            'registrant_profiles': 'registrants/' + date + '.json' if date in by_period else None} for date in dates],
        'filing_archive_status': 'status.json',
        'basis': 'Latest-restated reporting periods; incomplete backfill, not as-known-at-report-date history.'})
    progress('complete', sum(manager_counts.values()) + len(funds), start)
    print('Historical manager periods:', sum(manager_counts.values()), 'fund periods:', len(funds))

if __name__ == '__main__':
    rebuild()
