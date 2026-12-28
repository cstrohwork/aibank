#!/usr/bin/env python3
"""Build a bounded, immutable website read projection from a pinned fundamentals API.

The projection is not the authoritative database or a live API. No network,
repository writes or hosting changes are performed. Use a new staging directory;
the caller/release engineer controls promotion of the returned manifest.
"""
import argparse
import datetime as dt
import hashlib
import json
import pathlib
import re
import sqlite3
import shutil
import tempfile
from urllib.parse import urlencode

from security_fundamentals_api import create_app
import security_fundamentals_db as sf

MAX_ISSUERS = 12000
MAX_BUNDLE = 4 * 1024 * 1024
HISTORY_LIMIT = 8
EXTRA_HISTORY = {'income_statement': ('dividends_per_share',),
                 'balance_sheet': ('shares_outstanding',), 'cash_flow': ()}
DERIVED_HISTORY = ('net_margin', 'operating_margin', 'gross_margin', 'current_ratio',
                   'cash_ratio', 'liabilities_to_assets', 'reported_long_term_debt_total',
                   'reported_long_term_debt_less_cash', 'free_cash_flow',
                   'ttm_revenue', 'ttm_net_income', 'ttm_operating_income')
CIK = re.compile(r'[0-9]{10}\Z')



def observed_periods(db, cik, asof):
    """Observed normalized duration contexts, including ambiguous periods.

    Annual statement ends are potential fourth quarters, not inferred income
    or cash flow. Exact-date normalization determines each available cell.
    """
    catalog = {m for names in sf.NORMALIZED_CATALOG.values() for m in names}
    catalog.update(m for names in EXTRA_HISTORY.values() for m in names)
    result = {'annual': set(), 'quarterly': set()}
    fallback = {'annual': set(), 'quarterly': set()}
    anchors = {'revenue','net_income','operating_income','operating_cash_flow'}
    for metric, unit, start, end in db.execute(
            "SELECT DISTINCT metric,unit,start_date,end_date FROM fact "
            "WHERE cik=? AND filed<=? AND end_date<=? AND start_date<>''",
            (cik, asof, asof)):
        if metric not in catalog or unit != sf.UNITS.get(metric, 'USD'):
            continue
        days = (dt.date.fromisoformat(end)-dt.date.fromisoformat(start)).days
        for freq, (low, high) in sf.FORMATS.items():
            if low <= days <= high:
                (result if metric in anchors else fallback)[freq].add(end)
    for frequency, end in db.execute(
            "SELECT DISTINCT period_type,period_end FROM filed_statement "
            "WHERE cik=? AND filed<=? AND period_end<=?", (cik, asof, asof)):
        if frequency in result:
            result[frequency].add(end)
    for frequency in result:
        if not result[frequency]:
            result[frequency] = fallback[frequency]
    result['quarterly'].update(result['annual'])
    return result


def compact_history(db, cik, frequency, asof, periods, latest, latest_summary):
    """Bounded period-aligned statements with deduplicated source references.

    Cell shape: [value, unit, start_date, method, source_indexes] or null.
    Source: [accession, filed, form, taxonomy, tag, start_date, end_date,
             source_value, unit, nonstandard_source_url].
    The issuer-level companyfacts URL remains the default source URL.
    """
    dates = set(periods)
    if latest['period_end']:
        dates.add(latest['period_end'])
    dates = sorted(dates, reverse=True)[:HISTORY_LIMIT]
    statements = {group: {m: [] for m in names + EXTRA_HISTORY[group]}
                  for group, names in sf.NORMALIZED_CATALOG.items()}
    derived = {m: [] for m in DERIVED_HISTORY if frequency == 'quarterly' or not m.startswith('ttm_')}
    sources, lookup = [], {}
    default_url = 'https://data.sec.gov/api/xbrl/companyfacts/CIK' + cik + '.json'

    def cell(obs, calculated=False):
        if obs is None:
            return None
        refs = []
        for source in obs['inputs']:
            url = source.get('source_url')
            record = (source.get('accession'), source.get('filed'), source.get('form'),
                      source.get('taxonomy'), source.get('tag'), source.get('start_date'),
                      source.get('end_date'), source.get('value'), source.get('unit'),
                      url if url != default_url else None)
            if record not in lookup:
                lookup[record] = len(sources)
                sources.append(record)
            refs.append(lookup[record])
        method = ('derived: ' + obs['formula']) if calculated else obs['method']
        return [obs['value'], obs['unit'], obs['start_date'], method, refs]

    for end in dates:
        same = end == latest['period_end']
        period = latest if same else sf.normalized_statements(db, cik, frequency, asof, end)
        summary = latest_summary if same else sf.metrics(
            db, cik, frequency, asof, end, normalized_view=period)
        for group, rows in period['statements'].items():
            for row in rows:
                statements[group][row['metric']].append(cell(row['observation']))
            for metric in EXTRA_HISTORY[group]:
                points = sf.history(db, cik, metric, 'instant' if metric in sf.INSTANT
                                    else frequency, asof, 2, period_end=end)
                obs = None
                if len(points) == 1:
                    p = points[0]
                    obs = {'value': p['value'], 'unit': p['unit'],
                           'start_date': p['start_date'], 'method': 'reported', 'inputs': [p]}
                statements[group][metric].append(cell(obs))
        for metric, history in derived.items():
            history.append(cell(summary['derived'].get(metric), calculated=True))
    return {'schema_version': 1, 'periods': dates, 'statements': statements,
            'derived': derived, 'sources': sources,
            'scope': 'up to eight observed report ends; explicit missing cells; parent-attributable net income; dated price multiples not inferred'}


def export_projection(snapshot, output, ciks, asof, price_dates=None,
                      manifest_name='current.json'):
    """Export current-at-explicit-cutoff views; never publish or overwrite a generation."""
    ciks = sorted(set(ciks))
    if not 1 <= len(ciks) <= MAX_ISSUERS or any(not CIK.fullmatch(c) for c in ciks):
        raise ValueError('1..12000 distinct ten-digit CIKs required')
    if dt.date.fromisoformat(asof).isoformat() != asof:
        raise ValueError('ISO cutoff required')
    price_dates = price_dates or {}
    if set(price_dates) - set(ciks):
        raise ValueError('price dates must belong to selected issuers')
    for date in price_dates.values():
        if dt.date.fromisoformat(date).isoformat() != date:
            raise ValueError('ISO historical price date required')
    output = pathlib.Path(output).resolve()
    if output.exists():
        raise FileExistsError('use a new staging directory')
    output.parent.mkdir(parents=True, exist_ok=True)
    app = create_app(snapshot, manifest_name)
    generation = None

    def request(route, **params):
        nonlocal generation
        status = []
        body = b''.join(app({'REQUEST_METHOD': 'GET',
                            'PATH_INFO': '/v1/fundamentals/' + route,
                            'QUERY_STRING': urlencode(params)},
                            lambda s, h: status.append(s)))
        if status != ['200 OK']:
            raise ValueError(f'{route} failed: {status}')
        payload = json.loads(body)
        if generation is None:
            generation = payload['generation']
        if payload['generation'] != generation:
            raise ValueError('mixed snapshot generations')
        return payload['data']

    def encoded(value):
        return (json.dumps(value, sort_keys=True, separators=(',', ':'),
                           allow_nan=False) + '\n').encode('utf-8')

    request('coverage')
    # create_app has independently checked the immutable snapshot checksum.
    # Reuse one read-only connection for exact period histories rather than
    # opening/serializing one WSGI request for each historic statement.
    snapshot = pathlib.Path(snapshot).resolve()
    pinned = json.loads((snapshot / manifest_name).read_text())
    if pinned['sha256'] != generation['sha256'] or pinned['database'] != 'fundamentals-' + generation['sha256'] + '.sqlite':
        raise ValueError('history snapshot pointer changed')
    history_db = sqlite3.connect((snapshot / pinned['database']).resolve().as_uri()
                                 + '?mode=ro&immutable=1', uri=True)
    history_db.row_factory = sqlite3.Row
    history_db.execute('PRAGMA query_only=ON')
    entries = []
    temp = pathlib.Path(tempfile.mkdtemp(prefix='.fundamentals-stage-', dir=output.parent))
    try:
        for cik in ciks:
            matches = request('search', q=cik, limit=10)['results']
            issuer = next((row for row in matches if row['cik'] == cik), None)
            if not issuer:
                raise ValueError(f'issuer not covered: {cik}')
            views = {}
            periods = observed_periods(history_db, cik, asof)
            for frequency in ('annual', 'quarterly'):
                params = dict(cik=cik, frequency=frequency, asof=asof)
                normalized = request('normalized', **params)
                filed = request('filed', **params)
                summary = sf.metrics(history_db, cik, frequency, asof,
                                     normalized['period_end'], normalized_view=normalized)
                views[frequency] = {
                    'normalized': normalized, 'filed': filed, 'summary': summary,
                    'statement_history': compact_history(history_db, cik, frequency, asof,
                                                          periods[frequency], normalized, summary),
                    'multiples': {k: summary[k] for k in ('cik', 'frequency', 'as_of', 'multiples', 'multiples_status')},
                }
            historical = (request('multiples', cik=cik, asof=asof,
                                  price_date=price_dates[cik])
                          if cik in price_dates else None)
            bundle = {'schema_version': 1, 'generation': generation, 'as_of': asof,
                      'issuer': issuer, 'views': views,
                      'historical_fiscal_multiples': historical,
                      'scope': 'bounded static projection; normalized aligned history across the cached concept catalog'}
            body = encoded(bundle)
            if len(body) > MAX_BUNDLE:
                raise ValueError(f'issuer bundle exceeds limit: {cik}')
            digest = hashlib.sha256(body).hexdigest()
            name = f'{cik}-{digest}.json'
            (temp / name).write_bytes(body)
            entries.append({'cik': cik, 'ticker': issuer.get('ticker'),
                            'name': issuer['name'], 'file': name, 'bytes': len(body),
                            'sha256': digest,
                            'coverage': {f: v['normalized']['coverage'] for f, v in views.items()}})
        result = {'schema_version': 1, 'generation': generation, 'as_of': asof,
                  'selected_issuer_count': len(entries), 'issuers': entries,
                  'scope': ('all committed SEC cache issuers; static normalized read projection, not a live API' 
                            if len(entries) == generation['cache_issuer_denominator'] else
                            'bounded staging projection; not full universe or live API')}
        (temp / 'manifest.json').write_bytes(encoded(result))
        # No pointer to a half-written bundle: caller receives complete new directory.
        if output.exists():
            raise FileExistsError('staging destination already exists')
        temp.rename(output)
        return result
    finally:
        history_db.close()
        if temp.exists():
            shutil.rmtree(temp)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('snapshot')
    parser.add_argument('output')
    parser.add_argument('--cik', action='append', required=True)
    parser.add_argument('--asof', required=True)
    parser.add_argument('--manifest', default='current.json')
    parser.add_argument('--price-date', action='append', default=[],
                        metavar='CIK=YYYY-MM-DD',
                        help='explicit reviewed fiscal-close date for a selected issuer; repeat per issuer')
    args = parser.parse_args(argv)
    dates = {}
    for entry in args.price_date:
        cik, sep, date = entry.partition('=')
        if not sep or not CIK.fullmatch(cik) or cik not in args.cik or cik in dates:
            parser.error('--price-date requires one selected CIK=YYYY-MM-DD per issuer')
        try:
            valid = dt.date.fromisoformat(date).isoformat() == date
        except ValueError:
            valid = False
        if not valid:
            parser.error('--price-date must use YYYY-MM-DD')
        dates[cik] = date
    print(json.dumps(export_projection(args.snapshot, args.output, args.cik,
                                       args.asof, price_dates=dates,
                                       manifest_name=args.manifest)))


if __name__ == '__main__':
    main()
