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
import shutil
import tempfile
from urllib.parse import urlencode

from security_fundamentals_api import create_app

MAX_ISSUERS = 12000
MAX_BUNDLE = 4 * 1024 * 1024
HISTORY_METRICS = ('revenue', 'net_income', 'operating_income', 'eps_diluted',
                   'operating_cash_flow', 'capital_expenditure')
CIK = re.compile(r'[0-9]{10}\Z')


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
    entries = []
    temp = pathlib.Path(tempfile.mkdtemp(prefix='.fundamentals-stage-', dir=output.parent))
    try:
        for cik in ciks:
            matches = request('search', q=cik, limit=10)['results']
            issuer = next((row for row in matches if row['cik'] == cik), None)
            if not issuer:
                raise ValueError(f'issuer not covered: {cik}')
            views = {}
            for frequency in ('annual', 'quarterly'):
                params = dict(cik=cik, frequency=frequency, asof=asof)
                normalized = request('normalized', **params)
                filed = request('filed', **params)
                # History is reported duration facts only; do not imply YTD
                # differences are included in historical chart series.
                history = {metric: request('history', metric=metric, limit=8, **params)
                           for metric in HISTORY_METRICS}
                views[frequency] = {
                    'normalized': normalized, 'filed': filed,
                    'summary': request('summary', **params), 'history': history,
                    'cash_flow_history': {metric: request('cash-flow-history', metric=metric, limit=8, **params)
                                          for metric in ('operating_cash_flow', 'capital_expenditure')},
                    'multiples': request('multiples', **params),
                }
            historical = (request('multiples', cik=cik, asof=asof,
                                  price_date=price_dates[cik])
                          if cik in price_dates else None)
            bundle = {'schema_version': 1, 'generation': generation, 'as_of': asof,
                      'issuer': issuer, 'views': views,
                      'historical_fiscal_multiples': historical,
                      'scope': 'bounded static projection; raw duration history and separate normalized cash-flow history'}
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
