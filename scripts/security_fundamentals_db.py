#!/usr/bin/env python3
"""Build and query a standalone, source-backed security fundamentals SQLite store.

The database is an independently rebuildable read model. It never reads holdings.
Input caches remain the source of truth and are replaced per issuer transactionally.
"""
import argparse
import datetime as dt
from decimal import Decimal
import gzip
import fcntl
import os
import tempfile
from contextlib import closing
import hashlib
import math
import re
import json
import pathlib
import sqlite3

ROOT = pathlib.Path(__file__).resolve().parents[1]
SOURCE = ROOT / 'CapitalSignal/data/fundamentals'
SCHEMA = '''
PRAGMA foreign_keys=ON;
CREATE TABLE IF NOT EXISTS issuer (
 cik TEXT PRIMARY KEY, name TEXT NOT NULL, companyfacts_url TEXT NOT NULL,
 retrieved_at TEXT NOT NULL, source_sha256 TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS source_file (
 cik TEXT NOT NULL, kind TEXT NOT NULL, sha256 TEXT NOT NULL,
 PRIMARY KEY(cik,kind), FOREIGN KEY(cik) REFERENCES issuer(cik)
);
CREATE TABLE IF NOT EXISTS ticker_observation (
 cik TEXT NOT NULL, ticker TEXT NOT NULL COLLATE NOCASE, observed_at TEXT NOT NULL,
 source_sha256 TEXT NOT NULL, source_url TEXT NOT NULL,
 PRIMARY KEY(cik,ticker,observed_at), FOREIGN KEY(cik) REFERENCES issuer(cik)
);
CREATE INDEX IF NOT EXISTS ticker_lookup ON ticker_observation(ticker,observed_at DESC);
CREATE INDEX IF NOT EXISTS issuer_name_lookup ON issuer(name COLLATE NOCASE);
CREATE TABLE IF NOT EXISTS fact (
 cik TEXT NOT NULL, metric TEXT NOT NULL, taxonomy TEXT NOT NULL, tag TEXT NOT NULL,
 unit TEXT NOT NULL, start_date TEXT NOT NULL DEFAULT '', end_date TEXT NOT NULL,
 filed TEXT NOT NULL, accession TEXT NOT NULL, form TEXT NOT NULL,
 fiscal_year INTEGER, fiscal_period TEXT, frame TEXT NOT NULL DEFAULT '',
 value REAL NOT NULL, source_url TEXT NOT NULL,
 PRIMARY KEY(cik,metric,taxonomy,tag,unit,start_date,end_date,filed,accession,form,frame,value),
 FOREIGN KEY(cik) REFERENCES issuer(cik)
);
CREATE INDEX IF NOT EXISTS fact_lookup ON fact(cik,metric,end_date DESC,filed DESC);
CREATE INDEX IF NOT EXISTS fact_vintage ON fact(cik,filed,accession);
-- Preserve observations removed or corrected by a subsequent cache version.
-- They are audit evidence, not active facts or an inferred SEC amendment.
CREATE TABLE IF NOT EXISTS fact_archive (
 cik TEXT NOT NULL, metric TEXT NOT NULL, taxonomy TEXT NOT NULL, tag TEXT NOT NULL,
 unit TEXT NOT NULL, start_date TEXT NOT NULL, end_date TEXT NOT NULL,
 filed TEXT NOT NULL, accession TEXT NOT NULL, form TEXT NOT NULL,
 fiscal_year INTEGER, fiscal_period TEXT, frame TEXT NOT NULL,
 value REAL NOT NULL, source_url TEXT NOT NULL,
 cache_sha256 TEXT NOT NULL, cache_retrieved_at TEXT NOT NULL,
 FOREIGN KEY(cik) REFERENCES issuer(cik)
);
CREATE INDEX IF NOT EXISTS archived_fact_lookup ON fact_archive(cik,metric,end_date,filed);
CREATE UNIQUE INDEX IF NOT EXISTS archived_fact_identity ON fact_archive(
 cik,metric,taxonomy,tag,unit,start_date,end_date,filed,accession,form,frame,value,cache_sha256
);
CREATE TABLE IF NOT EXISTS filed_statement (
 cik TEXT NOT NULL, period_type TEXT NOT NULL, statement TEXT NOT NULL,
 accession TEXT NOT NULL, form TEXT NOT NULL, period_end TEXT NOT NULL,
 filed TEXT NOT NULL, title TEXT NOT NULL, source_url TEXT NOT NULL,
 rows_json TEXT NOT NULL,
 PRIMARY KEY(cik,period_type,statement,accession),
 FOREIGN KEY(cik) REFERENCES issuer(cik)
);
CREATE INDEX IF NOT EXISTS statement_lookup ON filed_statement(cik,period_type,statement,period_end DESC);
CREATE TABLE IF NOT EXISTS market_input (
 cik TEXT NOT NULL, price_date TEXT NOT NULL, disclosed_date TEXT NOT NULL,
 source_sha256 TEXT NOT NULL, record_json TEXT NOT NULL,
 PRIMARY KEY(cik,price_date), FOREIGN KEY(cik) REFERENCES issuer(cik)
);
'''


def connect(path):
    path = pathlib.Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(path)
    db.row_factory = sqlite3.Row
    db.executescript(SCHEMA)
    return db


def read(path):
    raw = path.read_bytes()
    content = gzip.decompress(raw) if path.suffix == '.gz' else raw
    return json.loads(content), hashlib.sha256(raw).hexdigest()


def ingest(db, cache, statement_path=None):
    record, digest = read(cache)
    cik = cache.name.split('.')[0]
    if not cik.isdigit() or len(cik) != 10 or record.get('cik') != cik:
        raise ValueError(f'CIK mismatch: {cache}')
    if not record.get('source_url', '').startswith('https://data.sec.gov/api/xbrl/companyfacts/'):
        raise ValueError(f'Unverified companyfacts source: {cache}')
    if not isinstance(record.get('fields'), dict) or not record.get('retrieved_at'):
        raise ValueError(f'Invalid companyfacts cache: {cache}')
    statement, statement_digest = (read(statement_path) if statement_path else (None, None))
    if statement is not None and statement.get('cik') != cik:
        raise ValueError(f'Filed statement CIK mismatch: {statement_path}')
    old = dict(db.execute('SELECT kind,sha256 FROM source_file WHERE cik=?', (cik,)))
    # Older pilot databases must backfill the ticker observation even when the
    # cached financial facts and original tables have not changed.
    ticker = statement.get('ticker') if statement else None
    observed_at = statement.get('retrieved_at') if statement else None
    ticker_missing = bool(ticker and observed_at and not db.execute(
        'SELECT 1 FROM ticker_observation WHERE cik=? AND ticker=? AND observed_at=?',
        (cik, ticker, observed_at)).fetchone())
    if not ticker_missing and old.get('companyfacts') == digest and (statement is None or old.get('filed_statements') == statement_digest):
        return {'cik': cik, 'changed': False, 'facts': 0, 'statements': 0}
    count = statements = archived = 0
    with db:
        prior_cache_time = db.execute('SELECT retrieved_at FROM issuer WHERE cik=?', (cik,)).fetchone()
        db.execute('INSERT INTO issuer VALUES (?,?,?,?,?) ON CONFLICT(cik) DO UPDATE SET '
                   'name=excluded.name,companyfacts_url=excluded.companyfacts_url,'
                   'retrieved_at=excluded.retrieved_at,source_sha256=excluded.source_sha256',
                   (cik, record['entity_name'], record['source_url'], record['retrieved_at'],
                    record.get('source_sha256', digest)))
        if ticker_missing:
            # A current collector observation is NOT an effective-dated listing
            # history. Keep the original observation, source and CIK together.
            dt.datetime.fromisoformat(observed_at)
            db.execute('INSERT OR IGNORE INTO ticker_observation VALUES (?,?,?,?,?)',
                       (cik, ticker, observed_at, statement_digest,
                        'CapitalSignal/data/fundamentals/filed_statements/' + cik + '.json'))
        if old.get('companyfacts') != digest:
            if old.get('companyfacts'):
                # Stage only this changed issuer, inside the same transaction.
                db.execute('CREATE TEMP TABLE prior_fact AS SELECT * FROM fact WHERE cik=?', (cik,))
            db.execute('DELETE FROM fact WHERE cik=?', (cik,))
            for metric, observations in record['fields'].items():
                if not isinstance(observations, list):
                    raise ValueError(f'Invalid observations: {metric}')
                for p in observations:
                    value = p.get('val')
                    if isinstance(value, bool) or not isinstance(value, (int, float)):
                        continue
                    required = ('taxonomy', 'tag', 'unit', 'end', 'filed', 'accn', 'form')
                    if any(not p.get(k) for k in required):
                        continue
                    db.execute('INSERT OR IGNORE INTO fact VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
                               (cik, metric, p['taxonomy'], p['tag'], p['unit'], p.get('start') or '',
                                p['end'], p['filed'], p['accn'], p['form'], p.get('fy'), p.get('fp'),
                                p.get('frame') or '', value, record['source_url']))
                    count += 1
            if old.get('companyfacts'):
                # Set difference is null-safe for optional fiscal metadata.
                # Preserve replaced or withdrawn rows, not unchanged observations.
                cursor = db.execute(
                    'INSERT OR IGNORE INTO fact_archive SELECT missing.*,?,? FROM '
                    '(SELECT * FROM prior_fact EXCEPT SELECT * FROM fact WHERE cik=?) AS missing',
                    (old['companyfacts'], prior_cache_time[0], cik))
                archived = cursor.rowcount
                db.execute('DROP TABLE prior_fact')
            db.execute('INSERT INTO source_file VALUES (?,?,?) ON CONFLICT(cik,kind) DO UPDATE SET sha256=excluded.sha256',
                       (cik, 'companyfacts', digest))
        if statement is not None and old.get('filed_statements') != statement_digest:
            # The collector holds only the newest annual and quarterly filing.
            # Keep earlier accessions in an incremental snapshot for as-of reads.
            for period_type, period in statement.get('periods', {}).items():
                if period_type not in ('annual', 'quarterly'):
                    continue
                for name, table in period.get('statements', {}).items():
                    url = table.get('source_url', '')
                    if not url.startswith('https://www.sec.gov/Archives/edgar/data/') or not table.get('rows'):
                        raise ValueError(f'Unverified filed statement: {cik}/{name}')
                    db.execute('INSERT INTO filed_statement VALUES (?,?,?,?,?,?,?,?,?,?) '
                               'ON CONFLICT(cik,period_type,statement,accession) DO UPDATE SET '
                               'form=excluded.form,period_end=excluded.period_end,filed=excluded.filed,'
                               'title=excluded.title,source_url=excluded.source_url,rows_json=excluded.rows_json',
                               (cik, period_type, name, period['accession'], period['form'],
                                period['period_end'], period['filed'], table.get('title', ''), url,
                                json.dumps(table['rows'], separators=(',', ':'))))
                    statements += 1
            db.execute('INSERT INTO source_file VALUES (?,?,?) ON CONFLICT(cik,kind) DO UPDATE SET sha256=excluded.sha256',
                       (cik, 'filed_statements', statement_digest))
    return {'cik': cik, 'changed': True, 'facts': count, 'statements': statements, 'archived_facts': archived}


PROXY_TICKER_SOURCE = 'CapitalSignal/data/fundamentals/universe.json'
SUPPLEMENTAL_TICKER_SOURCE = 'CapitalSignal/data/fundamentals/large_megacap_outside_proxies.json'


def refresh_proxy_tickers(db, path):
    """Load current uniquely SEC-mapped proxy observations, not listing history."""
    path = pathlib.Path(path)
    old = set(tuple(r) for r in db.execute(
        'SELECT * FROM ticker_observation WHERE source_url=?', (PROXY_TICKER_SOURCE,)))
    if not path.is_file():
        if old:
            raise ValueError('source checkout lost prior proxy ticker mapping')
        return 0
    record, digest = read(path)
    observed = record['retrieved_at']
    dt.datetime.fromisoformat(observed)
    dt.date.fromisoformat(record['as_of'])
    members = record['securities']
    if not isinstance(members, list) or not members:
        raise ValueError('invalid proxy mapping')
    from ingest_sp1500_fundamentals import key
    mapped = {}
    for member in members:
        if member.get('mapping_status') != 'unique_sec_ticker_match_current':
            continue
        cik, ticker = member.get('cik'), member.get('ticker')
        if not isinstance(cik, str) or len(cik) != 10 or not cik.isascii() or not cik.isdigit():
            raise ValueError('invalid mapped CIK')
        if not isinstance(ticker, str) or not ticker.strip() or len(ticker) > 32:
            raise ValueError('invalid mapped ticker')
        mapped.setdefault(key(ticker), set()).add(cik)
    if not mapped or any(len(ciks) != 1 for ciks in mapped.values()):
        raise ValueError('empty or conflicting proxy ticker mapping')
    covered = {r[0] for r in db.execute('SELECT cik FROM issuer')}
    rows = {(cik, ticker, observed, digest, PROXY_TICKER_SOURCE)
            for ticker, ciks in mapped.items() for cik in ciks if cik in covered}
    if old == rows:
        return 0
    with db:
        db.execute('DELETE FROM ticker_observation WHERE source_url=?', (PROXY_TICKER_SOURCE,))
        db.executemany('INSERT OR REPLACE INTO ticker_observation VALUES (?,?,?,?,?)', sorted(rows))
    return len(old.symmetric_difference(rows))


def refresh_supplemental_tickers(db, path, proxy_path):
    """Older screened observations are fallback only for non-proxy CIKs.

    Reserve aliases from the full current proxy mapping, even for uncached
    issuers. No assertion of effective dates, share class or market price.
    """
    path = pathlib.Path(path)
    old = set(tuple(r) for r in db.execute(
        'SELECT * FROM ticker_observation WHERE source_url=?',
        (SUPPLEMENTAL_TICKER_SOURCE,)))
    if not path.is_file():
        if old:
            raise ValueError('source checkout lost prior supplemental ticker mapping')
        return 0
    if not pathlib.Path(proxy_path).is_file():
        raise ValueError('supplemental mapping requires current proxy mapping')
    from ingest_sp1500_fundamentals import key
    proxy, _ = read(pathlib.Path(proxy_path))
    proxy_members = [m for m in proxy['securities']
                     if m.get('mapping_status') == 'unique_sec_ticker_match_current']
    proxy_ciks = {m['cik'] for m in proxy_members}
    proxy_aliases = {key(m['ticker']) for m in proxy_members}
    record, digest = read(path)
    observed = record['retrieved_at']
    dt.datetime.fromisoformat(observed)
    dt.date.fromisoformat(record['as_of'])
    members = record['securities']
    if not isinstance(members, list) or not members:
        raise ValueError('invalid supplemental mapping')
    mapped = {}
    for member in members:
        if member.get('mapping_status') != 'unique_sec_ticker_match_current':
            continue
        cik, ticker = member.get('cik'), member.get('ticker')
        if not isinstance(cik, str) or len(cik) != 10 or not cik.isascii() or not cik.isdigit():
            raise ValueError('invalid supplemental CIK')
        if not isinstance(ticker, str) or not ticker.strip() or len(ticker) > 32:
            raise ValueError('invalid supplemental ticker')
        mapped.setdefault(key(ticker), set()).add(cik)
    if not mapped or any(len(ciks) != 1 for ciks in mapped.values()):
        raise ValueError('empty or conflicting supplemental ticker mapping')
    covered = {r[0] for r in db.execute('SELECT cik FROM issuer')}
    rows = {(cik, ticker, observed, digest, SUPPLEMENTAL_TICKER_SOURCE)
            for ticker, ciks in mapped.items() for cik in ciks
            if cik in covered and cik not in proxy_ciks and ticker not in proxy_aliases}
    if rows == old:
        return 0
    with db:
        db.execute('DELETE FROM ticker_observation WHERE source_url=?',
                   (SUPPLEMENTAL_TICKER_SOURCE,))
        db.executemany('INSERT INTO ticker_observation VALUES (?,?,?,?,?)', sorted(rows))
    return len(old.symmetric_difference(rows))



def refresh_market_inputs(db, path):
    """Materialize manually reviewed SEC issuer-disclosed historical closes.

    No network, live quote, interpolation, or vendor redistribution. Each
    input is explicitly linked to the fiscal-period EPS filing it is paired with.
    """
    path = pathlib.Path(path)
    old = set(tuple(row) for row in db.execute('SELECT * FROM market_input'))
    if not path.is_file():
        if old:
            raise ValueError('source checkout lost reviewed market inputs')
        return 0
    payload, digest = read(path)
    if payload.get('version') != 1 or not isinstance(payload.get('observations'), list):
        raise ValueError('invalid market input catalog')
    covered = {row[0] for row in db.execute('SELECT cik FROM issuer')}
    seen, new = set(), set()
    for p in payload['observations']:
        cik = p['cik']
        if not re.fullmatch(r'[0-9]{10}', cik):
            raise ValueError('invalid market input CIK')
        dates = [p[k] for k in ('price_date', 'fiscal_period_end', 'eps_filed_date', 'disclosed_date')]
        if any(dt.date.fromisoformat(v).isoformat() != v for v in dates):
            raise ValueError('invalid market input date')
        close, period, eps_filed, disclosed = map(dt.date.fromisoformat, dates)
        if not 0 <= (period-close).days <= 4 or not period < eps_filed <= disclosed:
            raise ValueError('historical fiscal close/filing mismatch')
        if p['currency'] != 'USD' or p['price_basis'] != 'issuer_reported_unadjusted_common_stock_close':
            raise ValueError('unsupported market input basis')
        for name in ('close_price', 'reported_diluted_eps', 'weighted_average_diluted_shares'):
            if type(p[name]) not in (float, int) or not math.isfinite(p[name]) or p[name] <= 0:
                raise ValueError('invalid positive market input: ' + name)
        for accession_key, url_key in (('price_accession', 'price_source_url'),
                                       ('eps_accession', 'eps_source_url')):
            accession = p[accession_key]
            if not re.fullmatch(r'[0-9]{10}-[0-9]{2}-[0-9]{6}', accession):
                raise ValueError('invalid market input accession')
            prefix = 'https://www.sec.gov/Archives/edgar/data/' + str(int(cik)) + '/' + accession.replace('-', '') + '/'
            if not p[url_key].startswith(prefix) or not p[url_key].endswith('.htm'):
                raise ValueError('invalid SEC market input source')
        identity = (cik, p['price_date'])
        if identity in seen:
            raise ValueError('duplicate market input')
        seen.add(identity)
        if cik in covered:
            new.add((cik, p['price_date'], p['disclosed_date'], digest,
                     json.dumps(p, sort_keys=True, separators=(',', ':'))))
    if old == new:
        return 0
    with db:
        db.execute('DELETE FROM market_input')
        db.executemany('INSERT INTO market_input VALUES (?,?,?,?,?)', sorted(new))
    return len(old.symmetric_difference(new))


def historical_fiscal_multiples(db, cik, price_date, asof=None):
    """Retrospective fiscal-year-end P/E, never a contemporaneous/TTM quote."""
    asof = asof or dt.date.today().isoformat()
    for date in (price_date, asof):
        if dt.date.fromisoformat(date).isoformat() != date:
            raise ValueError('ISO date required')
    result = {'cik': cik, 'frequency': 'annual', 'as_of': asof, 'price_date': price_date,
              'multiples': {'pe': None, 'ev_revenue': None, 'ev_ebitda': None},
              'multiples_status': 'unavailable_no_reviewed_historical_close',
              'basis': 'retrospective_fiscal_year_end_not_point_in_time_or_current',
              'inputs': None}
    # Old retained read generations are valid rollbacks, but lack this catalog.
    if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='market_input'").fetchone():
        return result
    row = db.execute('SELECT * FROM market_input WHERE cik=? AND price_date=? AND disclosed_date<=?',
                     (cik, price_date, asof)).fetchone()
    if row is None:
        return result
    p = json.loads(row['record_json'])
    if p['eps_filed_date'] > asof:
        return result
    result['inputs'] = {'market': p, 'catalog_sha256': row['source_sha256']}
    facts = [dict(r) for r in db.execute(
        "SELECT * FROM fact WHERE cik=? AND metric='eps_diluted' AND unit='USD/shares' "
        "AND taxonomy='us-gaap' AND tag='EarningsPerShareDiluted' AND accession=? "
        "AND form='10-K' AND end_date=? AND filed=?",
        (cik, p['eps_accession'], p['fiscal_period_end'], p['eps_filed_date']))]
    facts = [f for f in facts if f['start_date'] and 330 <= (
        dt.date.fromisoformat(f['end_date']) - dt.date.fromisoformat(f['start_date'])).days <= 400]
    if (len({(f['start_date'], f['value']) for f in facts}) != 1 or
            facts[0]['value'] != p['reported_diluted_eps']):
        result['multiples_status'] = 'unavailable_missing_or_unreconciled_original_eps'
        return result
    result['multiples']['pe'] = p['close_price'] / facts[0]['value']
    result['multiples_status'] = 'historical_pe_available_ev_inputs_unavailable'
    result['formula_version'] = 'fiscal_close_divided_by_original_fy_diluted_eps_v1'
    result['inputs']['eps_fact'] = facts[0]
    return result


def build(db, folder, limit=None):
    folder = pathlib.Path(folder)
    results = []
    for cache in sorted((folder / 'companyfacts').glob('[0-9]*.json.gz')):
        cik = cache.name.split('.')[0]
        statement = folder / 'filed_statements' / (cik + '.json')
        results.append(ingest(db, cache, statement if statement.is_file() else None))
        if limit is not None and len(results) >= limit:
            break
    identity_changes = refresh_proxy_tickers(db, folder / 'universe.json')
    identity_changes += refresh_supplemental_tickers(
        db, folder / 'large_megacap_outside_proxies.json', folder / 'universe.json')
    market_changes = refresh_market_inputs(db, folder / 'market_inputs.json')
    return {'scanned': len(results), 'changed': sum(x['changed'] for x in results),
            'market_changes': market_changes,
            'stored_market_inputs': db.execute('SELECT count(*) FROM market_input').fetchone()[0],
            'identity_changes': identity_changes,
            'facts_written': sum(x['facts'] for x in results),
            'statements_written': sum(x['statements'] for x in results),
            'archived_facts_written': sum(x.get('archived_facts', 0) for x in results),
            'stored_archived_facts': db.execute('SELECT count(*) FROM fact_archive').fetchone()[0],
            'issuers': db.execute('SELECT count(*) FROM issuer').fetchone()[0],
            'stored_facts': db.execute('SELECT count(*) FROM fact').fetchone()[0],
            'stored_statements': db.execute('SELECT count(*) FROM filed_statement').fetchone()[0]}


from ingest_sp1500_fundamentals import INSTANT, SHARE_UNITS, PER_SHARE_UNITS
UNITS = {**dict.fromkeys(SHARE_UNITS, 'shares'), **dict.fromkeys(PER_SHARE_UNITS, 'USD/shares')}
FORMATS = {'annual': (330, 400), 'quarterly': (65, 110)}


def history(db, cik, metric, frequency='annual', asof=None, limit=20, period_end=None):
    """Latest filed version per period, optionally restricted to one exact end date."""
    if frequency not in FORMATS and frequency != 'instant':
        raise ValueError('frequency must be annual, quarterly or instant')
    if not 1 <= limit <= 100:
        raise ValueError('limit must be 1..100')
    if asof is None:
        asof = dt.date.today().isoformat()
    dt.date.fromisoformat(asof)
    unit = UNITS.get(metric, 'USD')
    points = []
    sql = 'SELECT * FROM fact WHERE cik=? AND metric=? AND unit=? AND filed<=? AND end_date<=?'
    args = [cik, metric, unit, asof, asof]
    if period_end is not None:
        dt.date.fromisoformat(period_end)
        if period_end > asof:
            raise ValueError('period_end cannot follow asof')
        sql += ' AND end_date=?'
        args.append(period_end)
    # ProfitLoss includes noncontrolling interests; retain it in raw facts
    # but never substitute it in the parent-attributable earnings series.
    if metric == 'net_income':
        sql += " AND taxonomy='us-gaap' AND tag='NetIncomeLoss'"
    sql += ' ORDER BY end_date DESC,filed DESC,accession DESC'
    for p in db.execute(sql, args):
        p = dict(p)
        if frequency == 'instant':
            if metric not in INSTANT or p['start_date']:
                continue
        else:
            if metric in INSTANT or not p['start_date']:
                continue
            days = (dt.date.fromisoformat(p['end_date']) - dt.date.fromisoformat(p['start_date'])).days
            low, high = FORMATS[frequency]
            if not low <= days <= high:
                continue
        points.append(p)
    # Primary tags follow the existing extraction order. Newer filings supersede
    # older observations of the same period, but remain available for as-of reads.
    from ingest_sp1500_fundamentals import TAGS
    preference = {tag: i for i, tag in enumerate(TAGS.get(metric, ()))}
    chosen = {}
    for p in points:
        key = (p['start_date'], p['end_date'])
        priority = (-int(p['filed'].replace('-', '')), preference.get(p['tag'], 999),
                    p['accession'])
        if key not in chosen or priority < chosen[key][0]:
            chosen[key] = (priority, p)
    return [chosen[k][1] for k in sorted(chosen, key=lambda k: k[1], reverse=True)[:limit]]


def metrics(db, cik, frequency='annual', asof=None):
    """Period-aligned summary; never silently substitute a different quarter."""
    view = normalized_statements(db, cik, frequency, asof)
    names = ('revenue', 'net_income', 'operating_income', 'operating_cash_flow',
             'capital_expenditure', 'assets', 'liabilities', 'equity', 'eps_diluted',
             'gross_profit', 'current_assets', 'current_liabilities')
    available = {row['metric']: row['observation']
                 for table in view['statements'].values() for row in table}
    observations = {name: available[name] for name in names}
    # Keep the raw-fact compatibility field strictly source facts. A derived
    # quarterly cash flow is not a SEC fact; consumers use observations.
    facts = {name: (o['inputs'][0] if o and o['method'] == 'reported' and len(o['inputs']) == 1 else None)
             for name, o in observations.items()}

    def calculation(numerator, denominator, operation):
        a, b = observations[numerator], observations[denominator]
        if not a or not b or a['unit'] != 'USD' or b['unit'] != 'USD':
            return None
        if (a['start_date'], a['end_date']) != (b['start_date'], b['end_date']):
            return None
        if operation == 'divide' and not b['value']:
            return None
        inputs = a['inputs'] + b['inputs']
        value = a['value'] / b['value'] if operation == 'divide' else a['value'] - b['value']
        if not math.isfinite(value):
            return None
        return {'value': value, 'unit': 'ratio' if operation == 'divide' else 'USD',
                'formula': numerator + ('/' if operation == 'divide' else '-') + denominator,
                'formula_version': '1.1' if numerator == 'net_income' else '1.0',
                'input_accessions': [p['accession'] for p in inputs],
                'inputs': inputs, 'start_date': a['start_date'], 'period_end': a['end_date']}

    return {'cik': cik, 'frequency': frequency, 'as_of': view['as_of'],
            'period_end': view['period_end'], 'period_selection_basis': view['period_selection_basis'],
            'facts': facts, 'observations': observations,
            'net_income_scope': 'parent_attributable_only',
            'derived': {'net_margin': calculation('net_income', 'revenue', 'divide'),
                        'operating_margin': calculation('operating_income', 'revenue', 'divide'),
                        'gross_margin': calculation('gross_profit', 'revenue', 'divide'),
                        'current_ratio': calculation('current_assets', 'current_liabilities', 'divide'),
                        'free_cash_flow': calculation('operating_cash_flow', 'capital_expenditure', 'subtract')},
            'multiples': {'pe': None, 'ev_revenue': None, 'ev_ebitda': None},
            'multiples_status': 'unavailable_without_dated_price_and_share_count_source'}


def statements(db, cik, period_type='annual', asof=None, period_end=None):
    """Return one eligible original filing, never mix tables across accessions."""
    if period_type not in ('annual', 'quarterly'):
        raise ValueError('period_type must be annual or quarterly')
    asof = asof or dt.date.today().isoformat()
    dt.date.fromisoformat(asof)
    sql = ('SELECT accession FROM filed_statement WHERE cik=? AND period_type=? '
           'AND filed<=? AND period_end<=?')
    args = [cik, period_type, asof, asof]
    if period_end is not None:
        dt.date.fromisoformat(period_end)
        if period_end > asof:
            raise ValueError('period_end cannot follow asof')
        sql += ' AND period_end=?'
        args.append(period_end)
    # Filing dates (not acceptance times) are available in the existing cache.
    # Accession is a deterministic tie break; no intraday ordering is claimed.
    latest = db.execute(sql + ' ORDER BY period_end DESC,filed DESC,accession DESC LIMIT 1',
                        args).fetchone()
    if not latest:
        return []
    return [dict(row, rows=json.loads(row['rows_json'])) for row in
            db.execute('SELECT * FROM filed_statement WHERE cik=? AND period_type=? '
                       'AND accession=? AND filed<=? AND period_end<=? ORDER BY statement',
                       (cik, period_type, latest[0], asof, asof))]



# Only additive cash-flow amounts can be differenced. EPS and balance-sheet
# snapshots must never be inferred by subtracting cumulative observations.
NORMALIZED_CATALOG = {
    'income_statement': ('revenue', 'cost_of_revenue', 'gross_profit', 'research_and_development',
                         'selling_general_administrative', 'operating_income', 'interest_expense',
                         'pretax_income', 'income_tax_expense', 'net_income', 'eps_basic',
                         'eps_diluted', 'weighted_average_diluted_shares'),
    'balance_sheet': ('assets', 'liabilities', 'equity', 'current_assets', 'current_liabilities', 'cash_and_equivalents', 'inventory', 'accounts_receivable', 'property_plant_equipment', 'goodwill', 'accounts_payable', 'long_term_debt', 'current_long_term_debt', 'retained_earnings'),
    'cash_flow': ('operating_cash_flow', 'capital_expenditure', 'investing_cash_flow', 'financing_cash_flow', 'operating_cash_flow_continuing', 'operating_cash_flow_discontinued', 'investing_cash_flow_continuing', 'investing_cash_flow_discontinued', 'financing_cash_flow_continuing', 'financing_cash_flow_discontinued', 'depreciation_amortization', 'dividends_paid', 'share_repurchases'),
}
ADDITIVE_CASH_FLOW = {'operating_cash_flow', 'capital_expenditure', 'investing_cash_flow', 'financing_cash_flow', 'operating_cash_flow_continuing', 'operating_cash_flow_discontinued', 'investing_cash_flow_continuing', 'investing_cash_flow_discontinued', 'financing_cash_flow_continuing', 'financing_cash_flow_discontinued', 'depreciation_amortization', 'dividends_paid', 'share_repurchases'}
NORMALIZATION_VERSION = '2.8'


def quarter_cash_flow(db, cik, metric, period_end, asof):
    """Derive a discrete quarter from compatible cumulative observations.

    Prefer direct quarter facts. A derived value requires the same taxonomy,
    tag, unit and fiscal start, a contiguous quarter-sized residual and a prior
    observation available when the later cumulative number was filed.
    """
    if metric not in ADDITIVE_CASH_FLOW:
        raise ValueError('not an additive cash flow metric')
    from ingest_sp1500_fundamentals import TAGS
    preference = {tag: i for i, tag in enumerate(TAGS.get(metric, ()))}
    # Only the target quarter end and an immediately preceding quarter end
    # (at most 110 days earlier) can contribute to this calculation.
    earliest_end = (dt.date.fromisoformat(period_end) - dt.timedelta(days=110)).isoformat()
    rows = [dict(r) for r in db.execute(
        'SELECT * FROM fact WHERE cik=? AND metric=? AND unit=? AND filed<=? '
        'AND end_date BETWEEN ? AND ? AND start_date<>? AND form IN (?, ?, ?, ?) '
        'ORDER BY filed DESC, accession DESC',
        (cik, metric, 'USD', asof, earliest_end, period_end, '', '10-K', '10-K/A', '10-Q', '10-Q/A'))]
    def days(a, b):
        return (dt.date.fromisoformat(b) - dt.date.fromisoformat(a)).days
    # Select the latest visible target-period filing vintage before choosing
    # a direct or cumulative observation. An older direct quarter must not
    # silently override a newer corrected YTD figure.
    target = [p for p in rows if p['end_date'] == period_end
              and (65 <= days(p['start_date'], period_end) <= 110
                   or 130 <= days(p['start_date'], period_end) <= 400)]
    if not target:
        return None
    latest = max(p['filed'] for p in target)
    target = [p for p in target if p['filed'] == latest]
    # Date-only SEC facts cannot order conflicting same-day accessions.
    if len({p['accession'] for p in target}) != 1:
        return None
    direct = [p for p in target if 65 <= days(p['start_date'], period_end) <= 110]
    def rank(p):
        return (-int(p['filed'].replace('-', '')), preference.get(p['tag'], 999),
                p['accession'])
    if direct:
        # Distinct duration contexts cannot safely be collapsed into one quarter.
        if len({p['start_date'] for p in direct}) != 1:
            return None
        p = min(direct, key=rank)
        if len({q['value'] for q in direct if q['taxonomy'] == p['taxonomy']
                and q['tag'] == p['tag']}) != 1:
            return None
        return {'value': p['value'], 'unit': p['unit'], 'start_date': p['start_date'],
                'end_date': period_end, 'method': 'reported_discrete', 'inputs': [p]}
    candidates = []
    for current in target:
        if not 130 <= days(current['start_date'], period_end) <= 400:
            continue
        previous = [p for p in rows if p['start_date'] == current['start_date']
                    and p['taxonomy'] == current['taxonomy'] and p['tag'] == current['tag']
                    and p['unit'] == current['unit'] and p['filed'] <= current['filed']
                    and 65 <= days(p['start_date'], p['end_date']) <= 310
                    and 65 <= days(p['end_date'], period_end) <= 110
                    and (p['filed'] != current['filed'] or p['accession'] == current['accession'])]
        if not previous or len({p['end_date'] for p in previous}) != 1:
            continue
        prior = min(previous, key=lambda p: (p['accession'] != current['accession'], rank(p)))
        same_vintage = [p for p in previous if p['filed'] == prior['filed']
                        and (p['accession'] == current['accession']) ==
                            (prior['accession'] == current['accession'])]
        if len({(p['accession'], p['value']) for p in same_vintage}) != 1:
            continue
        start = (dt.date.fromisoformat(prior['end_date']) + dt.timedelta(days=1)).isoformat()
        candidates.append((current, prior, start))
    if not candidates or len({c[2] for c in candidates}) != 1:
        return None
    current, prior, start = min(candidates, key=lambda c: rank(c[0]))
    if len({(c['value'], p['value']) for c, p, _ in candidates
            if c['taxonomy'] == current['taxonomy'] and c['tag'] == current['tag']}) != 1:
        return None
    return {'value': current['value'] - prior['value'], 'unit': current['unit'],
            'start_date': start, 'end_date': period_end, 'method': 'cumulative_difference',
            'formula': 'current_ytd_minus_prior_ytd', 'inputs': [current, prior],
            'mixed_filing_vintages': current['accession'] != prior['accession']}


def quarter_total_after_scope_change(db, cik, metric, period_end, asof):
    """Combine explicit same-filing split YTD amounts, then subtract prior total."""
    if metric not in ('operating_cash_flow', 'investing_cash_flow', 'financing_cash_flow'):
        return None
    earliest = (dt.date.fromisoformat(period_end) - dt.timedelta(days=110)).isoformat()
    rows = [dict(r) for r in db.execute(
        'SELECT * FROM fact WHERE cik=? AND metric IN (?,?,?) AND unit=? '
        'AND filed<=? AND end_date BETWEEN ? AND ? AND start_date<>? '
        'AND form IN (?,?,?,?)',
        (cik, metric, metric+'_continuing', metric+'_discontinued', 'USD',
         asof, earliest, period_end, '', '10-K', '10-K/A', '10-Q', '10-Q/A'))]
    def days(a,b):
        return (dt.date.fromisoformat(b)-dt.date.fromisoformat(a)).days
    if any(p['metric']==metric and p['end_date']==period_end for p in rows):
        return None
    current = [p for p in rows if p['end_date']==period_end
               and 130<=days(p['start_date'],period_end)<=400]
    if not current:
        return None
    latest = max(p['filed'] for p in current)
    current = [p for p in current if p['filed']==latest]
    if len({(p['start_date'],p['accession'],p['taxonomy'],p['frame']) for p in current})!=1:
        return None
    continuing = [p for p in current if p['metric']==metric+'_continuing']
    discontinued = [p for p in current if p['metric']==metric+'_discontinued']
    if len(continuing)!=1 or len(discontinued)!=1:
        return None
    a,b=continuing[0],discontinued[0]
    prior = [p for p in rows if p['metric']==metric and p['start_date']==a['start_date']
             and p['taxonomy']==a['taxonomy'] and p['filed']<latest
             and 65<=days(p['end_date'],period_end)<=110
             and 65<=days(p['start_date'],p['end_date'])<=310]
    if not prior or len({p['end_date'] for p in prior})!=1:
        return None
    prior_date=max(p['filed'] for p in prior)
    prior=[p for p in prior if p['filed']==prior_date]
    if len(prior)!=1:
        return None
    c=prior[0]
    value=a['value']+b['value']-c['value']
    if not math.isfinite(value):
        return None
    return {'value':value,'unit':'USD',
            'start_date':(dt.date.fromisoformat(c['end_date'])+dt.timedelta(days=1)).isoformat(),
            'end_date':period_end,'method':'scope_aligned_cumulative_difference',
            'formula':'continuing_ytd_plus_discontinued_ytd_minus_prior_consolidated_ytd',
            'inputs':[a,b,c],'mixed_filing_vintages':True}



# Bounded, reviewed filed-table bridge for SPGI's July 2026 separation.
# The June values are transcribed from the consolidated cash-flow statement in
# the original June 10-Q, not represented as Companyfacts/XBRL observations.
# The September split values must also match the actual retained SEC R6 table.
REVIEWED_SPGI_CASH_FLOW = {
    'operating_cash_flow': (
        ('Cash provided by operating activities from continuing operations', 3661),
        ('Cash provided by operating activities', 371),
        ('Cash provided by operating activities', 2476)),
    'investing_cash_flow': (
        ('Cash provided by (used for) investing activities from continuing operations', 340),
        ('Cash used for investing activities', -15),
        ('Cash provided by (used for) investing activities', 252)),
    'financing_cash_flow': (
        ('Cash used for financing activities from continuing operations', -3617),
        ('Cash used for financing activities', 0),
        ('Cash used for financing activities', -292)),
}


def reviewed_spgi_cash_flow(db, cik, metric, period_end, asof):
    """Source-linked discrete consolidated quarter; exact reviewed filings only."""
    if (cik, period_end) != ('0000064040', '2026-09-30') or asof < '2026-10-28':
        return None
    spec = REVIEWED_SPGI_CASH_FLOW.get(metric)
    if not spec:
        return None
    current_accession, prior_accession = '0000064040-26-000058', '0000064040-26-000045'
    current_url = 'https://www.sec.gov/Archives/edgar/data/64040/000006404026000058/R6.htm'
    prior_url = 'https://www.sec.gov/Archives/edgar/data/64040/000006404026000045/spgi-20260630.htm'
    # Refuse to reuse this reviewed bridge after a later filing/amendment of
    # either period is visible. It is not a general extraction rule.
    if db.execute(
            'SELECT 1 FROM filed_statement WHERE cik=? AND period_end IN (?,?) '
            'AND filed<=? AND ((period_end=? AND (filed>? OR (filed=? AND accession<>?))) '
            'OR (period_end=? AND (filed>? OR (filed=? AND accession<>?)))) LIMIT 1',
            (cik, period_end, '2026-06-30', asof, period_end, '2026-10-28',
             '2026-10-28', current_accession, '2026-06-30', '2026-07-28',
             '2026-07-28', prior_accession)).fetchone():
        return None
    if db.execute(
            'SELECT 1 FROM fact WHERE cik=? AND metric IN (?,?,?) AND end_date IN (?,?) '
            'AND filed<=? AND ((end_date=? AND filed>?) OR (end_date=? AND filed>?)) LIMIT 1',
            (cik, metric, metric+'_continuing', metric+'_discontinued', period_end,
             '2026-06-30', asof, period_end, '2026-10-28', '2026-06-30', '2026-07-28')).fetchone():
        return None
    row = db.execute(
        'SELECT rows_json FROM filed_statement WHERE cik=? AND period_type=? AND statement=? '
        'AND accession=? AND period_end=? AND filed=? AND form=? AND source_url=?',
        (cik, 'quarterly', 'cash_flow', current_accession, period_end, '2026-10-28',
         '10-Q', current_url)).fetchone()
    if not row:
        return None
    rows = [[cell['text'] for cell in r] for r in json.loads(row[0])]
    if rows[:2] != [['Consolidated Statements of Cash Flows - USD ($) $ in Millions',
                     '9 Months Ended'], ['Sep. 30, 2026', 'Sep. 30, 2025']]:
        return None
    sections = [i for i,r in enumerate(rows) if r and r[0] == 'Discontinued Operations:']
    if len(sections) != 1:
        return None
    split = sections[0]

    def checked_value(label, expected, section):
        matches = [r for r in section if r and r[0] == label]
        if len(matches) != 1 or len(matches[0]) != 3:
            return None
        s = matches[0][1].strip()
        # Exact integer millions, parentheses for negatives. Blank is not zero.
        if not re.fullmatch(r'\(?[0-9,]+\)?', s) or s.startswith('(') != s.endswith(')'):
            return None
        value = int(s.strip('()').replace(',', '')) * (-1 if s.startswith('(') else 1)
        return value if value == expected else None

    a = checked_value(*spec[0], rows[2:split])
    b = checked_value(*spec[1], rows[split+1:])
    if a is None or b is None:
        return None
    c = spec[2][1]
    # If cached XBRL observations exist for these reviewed YTD contexts, they
    # must agree. Never paper over a source disagreement or restatement.
    for name, end, acc, expected in (
            (metric+'_continuing', period_end, current_accession, a),
            (metric+'_discontinued', period_end, current_accession, b),
            (metric, period_end, current_accession, a+b),
            (metric, '2026-06-30', prior_accession, c)):
        if any(p[0] != expected*1000000 for p in db.execute(
                'SELECT value FROM fact WHERE cik=? AND metric=? AND unit=? AND start_date=? '
                'AND end_date=? AND accession=?',
                (cik, name, 'USD', '2026-01-01', end, acc))):
            return None

    def source_input(label, value, end, filed, accession, url, scope):
        return {'cik': cik, 'metric': metric, 'taxonomy': 'filed_table', 'tag': label,
                'source_kind': 'reviewed_original_filing_row', 'scope': scope,
                'value': value*1000000, 'reported_value': value, 'reported_scale': 1000000,
                'unit': 'USD', 'start_date': '2026-01-01', 'end_date': end, 'filed': filed,
                'accession': accession, 'form': '10-Q', 'source_url': url}
    inputs = [
        source_input(spec[0][0], a, period_end, '2026-10-28', current_accession, current_url, 'continuing'),
        source_input(spec[1][0], b, period_end, '2026-10-28', current_accession, current_url, 'discontinued'),
        source_input(spec[2][0], c, '2026-06-30', '2026-07-28', prior_accession, prior_url, 'consolidated')]
    return {'value': (a+b-c)*1000000, 'unit': 'USD', 'start_date': '2026-07-01',
            'end_date': period_end, 'method': 'reviewed_filed_scope_difference',
            'formula': 'continuing_ytd_plus_discontinued_ytd_minus_prior_consolidated_ytd',
            'inputs': inputs, 'mixed_filing_vintages': True,
            'review_scope': 'consolidated as originally filed; not a continuing-only comparison'}



# Bounded pilot mapping of unambiguous consolidated balance-sheet line items.
# Do not guess total debt, equity scope, or absent rows from adjacent labels.
FILED_BALANCE_LABELS = {
    'current_assets': ('total current assets',),
    'current_liabilities': ('total current liabilities',),
    'cash_and_equivalents': ('cash and cash equivalents', 'cash and cash equivalent'),
    'inventory': ('inventories',),
    'accounts_receivable': ('accounts receivable, net', 'trade accounts receivable, net'),
    'property_plant_equipment': ('property and equipment, net', 'property, plant and equipment, net',
                                 'property, plant, and equipment, net'),
    'goodwill': ('goodwill',),
    'accounts_payable': ('accounts payable',),
    'retained_earnings': ('retained earnings', 'retained income',
                          'retained earnings/(accumulated deficit)'),
}
FILED_BALANCE_PILOTS = {'0001045810', '0000320193', '0001418135', '0000064040'}


def filed_balance_observations(db, cik, frequency, period_end, asof):
    """Parse only reviewed pilot table layouts with an exact date and USD scale.

    This is rendered-row provenance, not a reconstruction of XBRL tags.
    Original filing selection is shared with the filed view.
    """
    if cik not in FILED_BALANCE_PILOTS:
        return {}
    report = next((r for r in statements(db, cik, frequency, asof, period_end)
                   if r['statement'] == 'balance_sheet'), None)
    if not report or report['form'] != ('10-K' if frequency == 'annual' else '10-Q'):
        return {}
    accession = report['accession']
    prefix = ('https://www.sec.gov/Archives/edgar/data/' + str(int(cik)) + '/'
              + accession.replace('-', '') + '/')
    if (not re.fullmatch(r'[0-9]{10}-[0-9]{2}-[0-9]{6}', accession)
            or not report['source_url'].startswith(prefix)
            or not re.fullmatch(r'R[0-9]+\.htm', report['source_url'][len(prefix):])):
        return {}
    # Do not fall back through a visible later amendment, even when it
    # supplies no usable rendered balance sheet.
    if db.execute("SELECT 1 FROM fact WHERE cik=? AND end_date=? AND filed<=? "
                  "AND form IN ('10-K/A','10-Q/A') AND filed>=? AND accession<>? LIMIT 1",
                  (cik, period_end, asof, report['filed'], accession)).fetchone():
        return {}
    rows = report['rows']
    if not rows or len(rows[0]) != 3:
        return {}
    header = rows[0]
    if not all(c.get('header') is True and c.get('rowspan') == 1 for c in header):
        return {}
    title = header[0]['text'].strip().lower()
    match = re.fullmatch(r'(?:condensed )?consolidated balance sheets(?: \(unaudited\))? - usd \(\$\)(?: \$ in (millions|thousands))?', title)
    if not match:
        return {}
    scale = {'millions': 1000000, 'thousands': 1000, None: 1}[match[1]]
    try:
        if dt.datetime.strptime(header[1]['text'], '%b. %d, %Y').date().isoformat() != period_end:
            return {}
        prior = dt.datetime.strptime(header[2]['text'], '%b. %d, %Y').date().isoformat()
        if prior >= period_end:
            return {}
    except ValueError:
        return {}
    label_width = header[0].get('colspan')
    if label_width not in (1, 2) or any(c.get('colspan') != 1 for c in header[1:]):
        return {}
    # Only KDP's reviewed annual layout has a separate footnote column.
    if label_width == 2 and (cik, frequency) != ('0001418135', 'annual'):
        return {}
    output = {}
    for metric, aliases in FILED_BALANCE_LABELS.items():
        matches = [row for row in rows[1:] if row and row[0]['text'].strip().lower() in aliases]
        if len(matches) != 1:
            continue
        row = matches[0]
        if (len(row) != label_width + 2 or
                any(c.get('colspan') != 1 or c.get('rowspan') != 1 or c.get('header') for c in row)):
            continue
        if label_width == 2 and not re.fullmatch(r'(?:\[[0-9]+\])?', row[1]['text'].strip()):
            continue
        raw = row[label_width]['text'].strip()
        # Exact signed integers with optional currency mark/grouping. A dash,
        # blank, malformed grouping, or text footnote is not zero.
        number = raw.replace('$ ', '', 1) if raw.startswith('$ ') else raw
        if not re.fullmatch(r'(?:\([0-9]+(?:,[0-9]{3})*\)|-?[0-9]+(?:,[0-9]{3})*)', number):
            continue
        digits = number.strip('()-')
        if ',' in digits and not re.fullmatch(r'[0-9]{1,3}(?:,[0-9]{3})+', digits):
            continue
        reported = int(digits.replace(',', '')) * (-1 if number.startswith(('(', '-')) else 1)
        value = reported * scale
        item = {'cik': cik, 'metric': metric, 'taxonomy': 'filed_table',
                'tag': row[0]['text'], 'source_kind': 'original_filing_row',
                'value': value, 'reported_value': reported, 'reported_scale': scale,
                'unit': 'USD', 'start_date': '', 'end_date': period_end,
                'filed': report['filed'], 'accession': accession, 'form': report['form'],
                'source_url': report['source_url'], 'reported_text': raw}
        output[metric] = {'value': value, 'unit': 'USD', 'start_date': '',
                          'end_date': period_end, 'method': 'filed_balance_sheet_row',
                          'inputs': [item]}
    return output



# Only exact consolidated USD lines, not EPS, shares, interest or net-income scope.
FILED_INCOME_LABELS = {
    'cost_of_revenue': ('cost of revenue', 'cost of sales'),
    'gross_profit': ('gross profit', 'gross margin'),
    'research_and_development': ('research and development',),
    'selling_general_administrative': ('sales, general and administrative',
        'selling, general and administrative', 'selling, general, and administrative expenses',
        'selling and general expenses'),
    'pretax_income': ('income before income tax', 'income before provision for income taxes',
        'income before taxes on income'),
    'income_tax_expense': ('income tax expense', 'provision for income taxes',
        'income tax expense (benefit)', 'provision for taxes on income'),
}


def filed_income_observations(db, cik, frequency, period_end, asof):
    """Bounded reviewed pilot columns; never substitute YTD for a quarter."""
    if cik not in FILED_BALANCE_PILOTS:
        return {}
    report = next((r for r in statements(db, cik, frequency, asof, period_end)
                   if r['statement'] == 'income_statement'), None)
    if not report or report['form'] != ('10-K' if frequency == 'annual' else '10-Q'):
        return {}
    acc = report['accession']
    prefix = 'https://www.sec.gov/Archives/edgar/data/' + str(int(cik)) + '/' + acc.replace('-', '') + '/'
    if (not re.fullmatch(r'[0-9]{10}-[0-9]{2}-[0-9]{6}', acc)
            or not report['source_url'].startswith(prefix)
            or not re.fullmatch(r'R[0-9]+\.htm', report['source_url'][len(prefix):])):
        return {}
    if db.execute("SELECT 1 FROM fact WHERE cik=? AND end_date=? AND filed<=? "
                  "AND form IN ('10-K/A','10-Q/A') AND filed>=? AND accession<>? LIMIT 1",
                  (cik, period_end, asof, report['filed'], acc)).fetchone():
        return {}
    # Exact duration anchor, not inferred fiscal start from calendar arithmetic.
    anchors = [dict(r) for r in db.execute(
        "SELECT * FROM fact WHERE cik=? AND accession=? AND end_date=? AND filed=? "
        "AND unit='USD' AND metric IN ('revenue','operating_income','net_income') AND start_date<>''",
        (cik, acc, period_end, report['filed']))]
    lo, hi = FORMATS[frequency]
    anchors = [r for r in anchors if lo <= (dt.date.fromisoformat(period_end)
               - dt.date.fromisoformat(r['start_date'])).days <= hi]
    if len({r['start_date'] for r in anchors}) != 1:
        return {}
    anchor = min(anchors, key=lambda r: (r['metric'] != 'revenue', r['metric'], r['tag']))
    start = anchor['start_date']
    rows = report['rows']
    if len(rows) < 3:
        return {}
    h, dates = rows[:2]
    if len(h) != (2 if frequency == 'annual' else 3) or not all(c.get('header') is True for c in h+dates):
        return {}
    match = re.fullmatch(r'(?:condensed )?consolidated statements of (?:income|operations)(?: \(unaudited\))? - usd \(\$\)(?: shares in (?:millions|thousands), \$ in (millions|thousands))?', h[0]['text'].strip().lower())
    if not match or h[0].get('rowspan') != 2:
        return {}
    scale = {'millions': 1000000, 'thousands': 1000, None: 1}[match[1]]
    kdp_annual = (cik, frequency) == ('0001418135', 'annual')
    width = 2 if kdp_annual else 1
    groups = [('12 Months Ended', 4 if kdp_annual else 3)] if frequency == 'annual' else [
        ('3 Months Ended', 2), ('9 Months Ended', 2)]
    if h[0].get('colspan') != width or [(c['text'],c.get('colspan')) for c in h[1:]] != groups:
        return {}
    if any(c.get('rowspan') != 1 for c in h[1:]+dates):
        return {}
    if [c.get('colspan') for c in dates] != ([1,2,1] if kdp_annual else [1]*sum(n for _,n in groups)):
        return {}
    try:
        parsed = [dt.datetime.strptime(c['text'], '%b. %d, %Y').date().isoformat() for c in dates]
    except ValueError:
        return {}
    if parsed[0] != period_end or parsed[1] >= period_end:
        return {}
    if frequency == 'quarterly' and parsed[2:] != parsed[:2]:
        return {}
    if frequency == 'annual' and not parsed[2] < parsed[1]:
        return {}
    body = []
    for row in rows[2:]:
        if row and row[0]['text'].strip().lower() in ('products', 'u.s. refreshment beverages',
                'amounts attributable to s&p global inc. common shareholders:'):
            break
        body.append(row)
    output = {}
    for metric, aliases in FILED_INCOME_LABELS.items():
        if (cik, frequency, metric) == ('0000064040','quarterly','income_tax_expense'):
            continue
        matches = [r for r in body if r and r[0]['text'].strip().lower() in aliases]
        if len(matches) != 1:
            continue
        row = matches[0]
        if len(row) != width + sum(n for _,n in groups) or any(
                c.get('header') or c.get('rowspan') != 1 or c.get('colspan') != 1 for c in row):
            continue
        if kdp_annual and row[1]['text'].strip():
            continue
        raw = row[width]['text'].strip()
        number = raw[2:] if raw.startswith('$ ') else raw
        if not re.fullmatch(r'(?:\([0-9]+(?:,[0-9]{3})*\)|-?[0-9]+(?:,[0-9]{3})*)', number):
            continue
        digits = number.strip('()-')
        if ',' in digits and not re.fullmatch(r'[0-9]{1,3}(?:,[0-9]{3})+', digits):
            continue
        reported = int(digits.replace(',', '')) * (-1 if number.startswith(('(', '-')) else 1)
        value = reported * scale
        item = {'cik': cik, 'metric': metric, 'taxonomy': 'filed_table',
                'tag': row[0]['text'], 'source_kind': 'original_filing_row',
                'value': value, 'reported_value': reported, 'reported_scale': scale,
                'unit': 'USD', 'start_date': start, 'end_date': period_end,
                'filed': report['filed'], 'accession': acc, 'form': report['form'],
                'source_url': report['source_url'], 'reported_text': raw,
                'duration_basis': {'source_url': anchor['source_url'], 'accession': acc,
                                   'tag': anchor['tag'], 'start_date': start, 'end_date': period_end}}
        output[metric] = {'value': value, 'unit': 'USD', 'start_date': start,
                          'end_date': period_end, 'method': 'filed_income_statement_row',
                          'inputs': [item]}
    # EPS is dollars per share, independent of the financial dollar scale.
    # Weighted-average shares use the separate share scale in the header;
    # KDP's unscaled quarterly table reports actual share counts.
    share_header = re.search(r'shares in (millions|thousands)', h[0]['text'].lower())
    share_scale = {'millions': 1000000, 'thousands': 1000}[share_header[1]] if share_header else 1
    # SPGI has separate continuing/discontinued EPS sections in Q3 2026.
    # Only its explicit total net-income section is eligible.
    eps_sections = {
        '0001045810': 'net income per share:',
        '0000320193': 'earnings per share:',
        '0001418135': 'earnings per common share:',
        '0000064040': 'net income:',
    }
    share_sections = {
        '0001045810': 'weighted average shares used in per share computation:',
        '0000320193': 'shares used in computing earnings per share:',
        '0001418135': 'weighted average common shares outstanding:',
        '0000064040': 'weighted-average number of common shares outstanding:',
    }
    expected_width = width + sum(n for _, n in groups)

    def plain_row(row):
        return len(row) == expected_width and all(
            not c.get('header') and c.get('rowspan') == 1 and c.get('colspan') == 1
            for c in row)

    def section_pair(section, label_pattern):
        matches = [i for i, row in enumerate(rows[2:], 2)
                   if row and row[0]['text'].strip().lower() == section]
        if len(matches) != 1:
            return {}
        i = matches[0]
        if (i + 2 >= len(rows) or not plain_row(rows[i])
                or any(c['text'].strip() for c in rows[i][1:])):
            return {}
        pair = {}
        for kind, row in zip(('basic', 'diluted'), rows[i+1:i+3]):
            if (not plain_row(row)
                    or not re.fullmatch(kind + label_pattern, row[0]['text'].strip().lower())
                    or (kdp_annual and row[1]['text'].strip())):
                return {}
            pair[kind] = row
        return pair

    eps_pair = section_pair(eps_sections[cik], r' \((?:in )?(?:usd|dollars) per share\)')
    shares_pair = section_pair(share_sections[cik], r' \((?:in )?shares\)')
    for metric, row, unit, factor, section in (
            ('eps_basic', eps_pair.get('basic'), 'USD/shares', 1, eps_sections[cik]),
            ('eps_diluted', eps_pair.get('diluted'), 'USD/shares', 1, eps_sections[cik]),
            ('weighted_average_diluted_shares', shares_pair.get('diluted'),
             'shares', share_scale, share_sections[cik])):
        if row is None:
            continue
        raw = row[width]['text'].strip()
        if unit == 'shares' and raw.startswith(' Payments use positive amounts
# in the normalized catalog; net operating/investing/financing flows retain
# the displayed sign. Do not map combined PPE/intangible purchases to PPE.
FILED_ANNUAL_CASH_LABELS = {
    'operating_cash_flow': ('net cash provided by operating activities',
                            'cash generated by operating activities',
                            'cash provided by operating activities'),
    'investing_cash_flow': ('net cash used in investing activities',
                            'cash generated by/(used in) investing activities',
                            'cash (used for) provided by investing activities'),
    'financing_cash_flow': ('net cash used in financing activities',
                            'cash used in financing activities',
                            'cash used for financing activities'),
    'depreciation_amortization': ('depreciation and amortization',),
    'capital_expenditure': ('payments for acquisition of property, plant and equipment',
                            'purchases of property, plant, and equipment',
                            'capital expenditures'),
}


def filed_annual_cash_observations(db, cik, period_end, asof):
    """Exact annual original rows; never use a cumulative quarterly table.

    Use the reviewed current column and a same-accession fiscal-duration
    anchor. An ambiguous scope, date, layout or sign remains unavailable.
    """
    if cik not in FILED_BALANCE_PILOTS:
        return {}
    report = next((r for r in statements(db, cik, 'annual', asof, period_end)
                   if r['statement'] == 'cash_flow'), None)
    if not report or report['form'] != '10-K':
        return {}
    acc = report['accession']
    prefix = 'https://www.sec.gov/Archives/edgar/data/' + str(int(cik)) + '/' + acc.replace('-', '') + '/'
    if (not re.fullmatch(r'[0-9]{10}-[0-9]{2}-[0-9]{6}', acc)
            or not report['source_url'].startswith(prefix)
            or not re.fullmatch(r'R[0-9]+\.htm', report['source_url'][len(prefix):])):
        return {}
    if db.execute("SELECT 1 FROM fact WHERE cik=? AND end_date=? AND filed<=? "
                  "AND form='10-K/A' AND filed>=? AND accession<>? LIMIT 1",
                  (cik, period_end, asof, report['filed'], acc)).fetchone():
        return {}
    anchors = [dict(r) for r in db.execute(
        "SELECT * FROM fact WHERE cik=? AND accession=? AND end_date=? AND filed=? "
        "AND unit='USD' AND metric IN ('revenue','net_income','operating_income','operating_cash_flow') "
        "AND start_date<>''", (cik, acc, period_end, report['filed']))]
    lo, hi = FORMATS['annual']
    anchors = [r for r in anchors if lo <= (dt.date.fromisoformat(period_end)
               - dt.date.fromisoformat(r['start_date'])).days <= hi]
    if len({r['start_date'] for r in anchors}) != 1:
        return {}
    anchor = min(anchors, key=lambda r: (r['metric'] != 'revenue', r['metric'], r['tag']))
    start = anchor['start_date']
    rows = report['rows']
    if len(rows) < 3:
        return {}
    h, dates = rows[:2]
    kdp = cik == '0001418135'
    width = 4 if kdp else 3
    if len(h) != 2 or len(dates) != 3 or not all(c.get('header') is True for c in h+dates):
        return {}
    if (h[0]['text'].strip().lower() != 'consolidated statements of cash flows - usd ($) $ in millions'
            or h[0].get('rowspan') != 2 or h[0].get('colspan') != 1
            or h[1]['text'] != '12 Months Ended' or h[1].get('colspan') != width
            or any(c.get('rowspan') != 1 for c in h[1:]+dates)
            or [c.get('colspan') for c in dates] != ([1,2,1] if kdp else [1,1,1])):
        return {}
    try:
        parsed = [dt.datetime.strptime(c['text'], '%b. %d, %Y').date().isoformat() for c in dates]
    except ValueError:
        return {}
    if parsed[0] != period_end or not parsed[2] < parsed[1] < parsed[0]:
        return {}
    # No silent combination of continuing/discontinued sections or
    # differently scoped capital expenditure.
    if any(row and ('discontinued operations' in row[0]['text'].strip().lower()
                    or 'from continuing operations' in row[0]['text'].strip().lower())
           for row in rows[2:]):
        return {}
    output = {}
    for metric, aliases in FILED_ANNUAL_CASH_LABELS.items():
        matches = [row for row in rows[2:] if row and row[0]['text'].strip().lower() in aliases]
        if len(matches) != 1:
            continue
        row = matches[0]
        if len(row) != width + 1 or any(c.get('header') or c.get('rowspan') != 1
                                       or c.get('colspan') != 1 for c in row):
            continue
        if kdp and not re.fullmatch(r'(?:\[[0-9]+\])?', row[3]['text'].strip()):
            continue
        raw = row[1]['text'].strip()
        number = raw[2:] if raw.startswith('$ ') else raw
        if not re.fullmatch(r'(?:\([0-9]+(?:,[0-9]{3})*\)|-?[0-9]+(?:,[0-9]{3})*)', number):
            continue
        digits = number.strip('()-')
        if ',' in digits and not re.fullmatch(r'[0-9]{1,3}(?:,[0-9]{3})+', digits):
            continue
        reported = int(digits.replace(',', '')) * (-1 if number.startswith(('(', '-')) else 1)
        # KDP renders the PPE payment as positive; AAPL and SPGI as negative.
        # Refuse a reversal rather than taking an unconditional absolute value.
        sign = -1 if metric == 'capital_expenditure' and not kdp else 1
        if metric in ('capital_expenditure', 'depreciation_amortization') and reported * sign < 0:
            continue
        value = reported * sign * 1000000
        item = {'cik': cik, 'metric': metric, 'taxonomy': 'filed_table',
                'tag': row[0]['text'], 'source_kind': 'original_filing_row',
                'value': value, 'reported_value': reported, 'reported_scale': 1000000,
                'sign_multiplier': sign, 'unit': 'USD', 'start_date': start,
                'end_date': period_end, 'filed': report['filed'], 'accession': acc,
                'form': report['form'], 'source_url': report['source_url'], 'reported_text': raw,
                'duration_basis': {'source_url': anchor['source_url'], 'accession': acc,
                                   'tag': anchor['tag'], 'start_date': start, 'end_date': period_end}}
        output[metric] = {'value': value, 'unit': 'USD', 'start_date': start,
                          'end_date': period_end, 'method': 'filed_annual_cash_flow_row',
                          'inputs': [item]}
    return output


def normalized_statements(db, cik, period_type='annual', asof=None, period_end=None):
    """Return a period-aligned, explicitly incomplete normalized statement view."""
    if period_type not in FORMATS:
        raise ValueError('period_type must be annual or quarterly')
    asof = asof or dt.date.today().isoformat()
    dt.date.fromisoformat(asof)
    period_basis = 'explicit_period_end' if period_end is not None else 'unavailable'
    if period_end is None:
        row = db.execute(
            'SELECT max(period_end) FROM filed_statement WHERE cik=? AND period_type=? '
            'AND filed<=? AND period_end<=?', (cik, period_type, asof, asof)).fetchone()
        period_end = row[0]
        if period_end is not None:
            period_basis = 'filed_statement_period'
        # Original rendered tables and companyfacts refresh independently.
        # A stale original table must not pin newer eligible normalized facts.
        # Select only from reported duration anchors, never from an instant
        # balance-sheet fact or cumulative quarter cash flow.
        anchors = ('revenue', 'net_income', 'operating_income', 'operating_cash_flow')
        ends = [p['end_date'] for metric in anchors
                for p in history(db, cik, metric, period_type, asof, 1)]
        if ends and (period_end is None or max(ends) > period_end):
            period_end = max(ends)
            period_basis = 'reported_duration_fact_period'
    if period_end is not None:
        dt.date.fromisoformat(period_end)
        if period_end > asof:
            raise ValueError('period_end cannot follow asof')
    filed_balance = (filed_balance_observations(db, cik, period_type, period_end, asof)
                     if period_end else {})
    filed_income = (filed_income_observations(db, cik, period_type, period_end, asof)
                    if period_end else {})
    filed_cash = (filed_annual_cash_observations(db, cik, period_end, asof)
                  if period_end and period_type == 'annual' else {})
    tables = {}
    for statement, names in NORMALIZED_CATALOG.items():
        table = []
        for metric in names:
            value = None
            if period_end and period_type == 'quarterly' and metric in ADDITIVE_CASH_FLOW:
                value = quarter_cash_flow(db, cik, metric, period_end, asof)
                if value is None:
                    value = quarter_total_after_scope_change(db, cik, metric, period_end, asof)
                if value is None:
                    value = reviewed_spgi_cash_flow(db, cik, metric, period_end, asof)
            elif period_end:
                frequency = 'instant' if metric in INSTANT else period_type
                # Query the indexed exact date, not a truncated list of recent
                # periods. Two different duration contexts remain ambiguous.
                points = history(db, cik, metric, frequency, asof, 2, period_end=period_end)
                if len(points) == 1:
                    p = points[0]
                    value = {'value': p['value'], 'unit': p['unit'],
                             'start_date': p['start_date'], 'end_date': p['end_date'],
                             'method': 'reported', 'inputs': [p]}
                elif not points and statement == 'balance_sheet':
                    value = filed_balance.get(metric)
                elif not points and statement == 'income_statement':
                    value = filed_income.get(metric)
                elif not points and statement == 'cash_flow':
                    value = filed_cash.get(metric)
            table.append({'metric': metric, 'status': 'available' if value else 'unavailable',
                          'observation': value})
        tables[statement] = table
    available = sum(r['observation'] is not None for table in tables.values() for r in table)
    return {'cik': cik, 'period_type': period_type, 'period_end': period_end, 'as_of': asof,
            'normalization_version': NORMALIZATION_VERSION, 'period_selection_basis': period_basis,
            'net_income_scope': 'parent_attributable_only',
            'statements': tables,
            'coverage': {'available': available,
                         'catalog_metrics': sum(map(len, NORMALIZED_CATALOG.values())),
                         'scope': 'limited cached concept catalog; not full statement coverage'}}


def cash_flow_history(db, cik, metric, frequency='annual', asof=None, limit=8):
    """Bounded normalized cash-flow series with explicit missing periods and lineage.

    Use observed income duration anchors and original statement dates, not an
    arbitrary calendar. Annual ends also identify possible fourth quarters;
    quarter_cash_flow still requires compatible discrete/YTD source inputs.
    """
    if metric not in ADDITIVE_CASH_FLOW or frequency not in FORMATS:
        raise ValueError('cash flow metric and annual or quarterly frequency required')
    if not 1 <= limit <= 20:
        raise ValueError('cash flow history limit must be 1..20')
    asof = asof or dt.date.today().isoformat()
    if dt.date.fromisoformat(asof).isoformat() != asof:
        raise ValueError('ISO date required')
    frequencies = ('annual', 'quarterly') if frequency == 'quarterly' else ('annual',)
    ends = set()
    for f in frequencies:
        for anchor in ('revenue', 'net_income', 'operating_income', metric):
            ends.update(p['end_date'] for p in history(db, cik, anchor, f, asof, 100))
        ends.update(r[0] for r in db.execute(
            'SELECT DISTINCT period_end FROM filed_statement WHERE cik=? '
            'AND period_type=? AND filed<=? AND period_end<=? ORDER BY period_end DESC LIMIT 100',
            (cik, f, asof, asof)))
    result = []
    for end in sorted(ends, reverse=True)[:limit]:
        if frequency == 'quarterly':
            value = quarter_cash_flow(db, cik, metric, end, asof)
            if value is None:
                value = quarter_total_after_scope_change(db, cik, metric, end, asof)
            if value is None:
                value = reviewed_spgi_cash_flow(db, cik, metric, end, asof)
        else:
            points = history(db, cik, metric, frequency, asof, 2, period_end=end)
            value = None
            if len(points) == 1:
                p = points[0]
                value = {'value': p['value'], 'unit': p['unit'],
                         'start_date': p['start_date'], 'end_date': end,
                         'method': 'reported', 'inputs': [p]}
            elif not points:
                value = filed_annual_cash_observations(db, cik, end, asof).get(metric)
        result.append({'end_date': end, 'observation': value,
                       'status': 'available' if value is not None else 'unavailable'})
    return result


def search(db, query, limit=20):
    """Bounded issuer CIK, name-prefix and observed-ticker-prefix lookup.

    Ticker observations are collector snapshot metadata, not proof of listing
    effective dates. Never collapse multiple CIKs sharing a ticker.
    """
    if not 1 <= limit <= 100:
        raise ValueError('limit must be 1..100')
    query = query.strip()
    if not query or len(query) > 128:
        raise ValueError('query length must be 1..128')
    prefix = query.replace('!', '!!').replace('%', '!%').replace('_', '!_') + '%'
    cik = query.zfill(10) if query.isascii() and query.isdigit() and len(query) <= 10 else ''
    rows = db.execute(
        "WITH eligible AS (SELECT t.* FROM ticker_observation t WHERE "
        "t.source_url IN (?,?) OR (NOT EXISTS (SELECT 1 FROM ticker_observation p "
        "WHERE p.cik=t.cik AND p.source_url IN (?,?)) AND t.observed_at="
        "(SELECT max(observed_at) FROM ticker_observation WHERE cik=t.cik))), "
        "ranked AS (SELECT e.*,row_number() OVER (PARTITION BY cik ORDER BY "
        "CASE WHEN ticker=? COLLATE NOCASE THEN 0 WHEN ticker LIKE ? ESCAPE '!' THEN 1 ELSE 2 END,"
        "observed_at DESC,ticker) AS rn FROM eligible e) "
        "SELECT i.cik,i.name,i.retrieved_at,i.companyfacts_url,t.ticker,"
        "t.observed_at AS ticker_observed_at,t.source_url AS ticker_source_ref,"
        "t.source_sha256 AS ticker_source_sha256 FROM issuer i LEFT JOIN ranked t "
        "ON t.cik=i.cik AND t.rn=1 WHERE i.cik=? OR i.name LIKE ? ESCAPE '!' COLLATE NOCASE "
        "OR t.ticker LIKE ? ESCAPE '!' COLLATE NOCASE "
        "ORDER BY CASE WHEN i.cik=? THEN 0 WHEN t.ticker=? COLLATE NOCASE THEN 1 ELSE 2 END,"
        "i.name COLLATE NOCASE,i.cik LIMIT ?",
        (PROXY_TICKER_SOURCE, SUPPLEMENTAL_TICKER_SOURCE,
         PROXY_TICKER_SOURCE, SUPPLEMENTAL_TICKER_SOURCE, query, prefix, cik, prefix, prefix, cik, query, limit))
    return {'query': query, 'results': [dict(row) for row in rows],
            'limit': limit, 'ticker_basis': 'current unique SEC-mapped cached proxy or older supplemental screen observation; filed collector fallback; not effective-dated listing history'}



def publish_snapshot(source, destination, source_revision):
    """Build an isolated, immutable read generation and atomically switch its pointer.

    Local persistent filesystem only; callers must provision durable storage.
    Source must be a pinned, complete cache checkout. No network or Git writes.
    """
    source, destination = pathlib.Path(source), pathlib.Path(destination)
    if not source_revision or len(source_revision) > 128:
        raise ValueError('source revision required')
    destination.mkdir(parents=True, exist_ok=True)
    pointer = destination / 'current.json'
    with (destination / '.refresh.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        previous = json.loads(pointer.read_text()) if pointer.exists() else None
        caches = sorted((source / 'companyfacts').glob('[0-9]*.json.gz'))
        if not caches:
            raise ValueError('no companyfacts caches')
        expected = {p.name.split('.')[0] for p in caches}
        with tempfile.TemporaryDirectory(dir=destination, prefix='.staging-') as work:
            stage = pathlib.Path(work) / 'fundamentals.sqlite'
            with closing(connect(stage)) as db:
                if previous:
                    old = destination / previous['database']
                    if old.parent != destination or not old.is_file():
                        raise ValueError('previous snapshot missing')
                    if file_sha256(old) != previous['sha256']:
                        raise ValueError('previous snapshot checksum mismatch')
                    with closing(sqlite3.connect(old.resolve().as_uri() + '?mode=ro', uri=True)) as prior:
                        prior.backup(db)
                    db.executescript(SCHEMA)  # add tables absent in retained older generations
                    old_ciks = {r[0] for r in db.execute('SELECT cik FROM issuer')}
                    if not old_ciks <= expected:
                        raise ValueError('source checkout lost previously covered issuers')
                    for row in db.execute("SELECT cik FROM source_file WHERE kind='filed_statements'"):
                        if not (source / 'filed_statements' / (row[0] + '.json')).is_file():
                            raise ValueError('source checkout lost previously covered filing tables')
                result = build(db, source)
                if result['issuers'] != len(expected) or db.execute('PRAGMA integrity_check').fetchone()[0] != 'ok':
                    raise ValueError('snapshot integrity or issuer coverage mismatch')
                if db.execute('PRAGMA foreign_key_check').fetchone():
                    raise ValueError('snapshot foreign key check failed')
                # Bind the read contract to the database bytes. A normalization-only
                # upgrade must not overwrite a retained manifest with the same DB hash.
                db.execute('CREATE TABLE IF NOT EXISTS snapshot_contract ('
                           'singleton INTEGER PRIMARY KEY CHECK(singleton=1), '
                           'normalization_version TEXT NOT NULL, source_revision TEXT NOT NULL)')
                contract = db.execute('SELECT normalization_version,source_revision '
                                      'FROM snapshot_contract WHERE singleton=1').fetchone()
                unchanged = (previous and not result['changed'] and not result['identity_changes']
                             and not result['market_changes']
                             and previous['normalization_version'] == NORMALIZATION_VERSION
                             and previous['counts'].get('stored_archived_facts') == result['stored_archived_facts'])
                if unchanged and contract is not None and tuple(contract) == (
                        previous['normalization_version'], previous['source_revision']):
                    return dict(previous, published=False, refresh=result)
                db.execute('INSERT OR REPLACE INTO snapshot_contract VALUES (1,?,?)',
                           (NORMALIZATION_VERSION, source_revision))
                db.commit()
            digest = file_sha256(stage)
            filename = 'fundamentals-' + digest + '.sqlite'
            target = destination / filename
            if target.exists():
                if file_sha256(target) != digest:
                    raise ValueError('existing generation checksum mismatch')
            else:
                with stage.open('rb') as handle:
                    os.fsync(handle.fileno())
                os.replace(stage, target)
            manifest = {
                'database': filename, 'sha256': digest, 'bytes': target.stat().st_size,
                'source_revision': source_revision, 'published_at': dt.datetime.now(dt.timezone.utc).isoformat(),
                'normalization_version': NORMALIZATION_VERSION,
                'cache_issuer_denominator': len(expected),
                'counts': {k: result[k] for k in ('issuers', 'stored_facts', 'stored_statements', 'stored_market_inputs', 'stored_archived_facts')},
                'previous_database': previous['database'] if previous else None,
                'scope': 'available local SEC caches; not index universe or production coverage',
            }
            # A content-addressed manifest is immutable. Reuse an already retained
            # identical generation, but refuse conflicting metadata rather than
            # silently destroying the rollback record.
            retained_manifest = destination / (filename + '.json')
            if retained_manifest.exists():
                retained = json.loads(retained_manifest.read_text())
                identity = ('database', 'sha256', 'bytes', 'source_revision',
                            'normalization_version', 'cache_issuer_denominator', 'counts', 'scope')
                if any(retained.get(k) != manifest[k] for k in identity):
                    raise ValueError('retained generation manifest conflict')
                manifest = retained
                paths = (pointer,)
            else:
                paths = (retained_manifest, pointer)
            for path in paths:
                tmp = pathlib.Path(work) / 'manifest.json'
                with tmp.open('w') as handle:
                    json.dump(manifest, handle, sort_keys=True)
                    handle.flush()
                    os.fsync(handle.fileno())
                os.replace(tmp, path)
            fd = os.open(destination, os.O_RDONLY)
            try:
                os.fsync(fd)
            finally:
                os.close(fd)
            return dict(manifest, published=True, refresh=result)


def file_sha256(path):
    digest = hashlib.sha256()
    with pathlib.Path(path).open('rb') as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b''):
            digest.update(chunk)
    return digest.hexdigest()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--db', type=pathlib.Path)
    commands = p.add_subparsers(dest='command', required=True)
    build_p = commands.add_parser('build')
    build_p.add_argument('--source', type=pathlib.Path, default=SOURCE)
    build_p.add_argument('--limit', type=int)
    snapshot_p = commands.add_parser('snapshot')
    snapshot_p.add_argument('--source', type=pathlib.Path, default=SOURCE)
    snapshot_p.add_argument('--destination', type=pathlib.Path, required=True)
    snapshot_p.add_argument('--source-revision', required=True)
    search_p = commands.add_parser('search')
    search_p.add_argument('query')
    search_p.add_argument('--limit', type=int, default=20)
    for name in ('history', 'metrics', 'statements', 'normalized'):
        q = commands.add_parser(name)
        q.add_argument('cik')
        q.add_argument('--asof')
        if name == 'history':
            q.add_argument('metric')
            q.add_argument('--frequency', default='annual')
        if name == 'metrics':
            q.add_argument('--frequency', default='annual')
        if name in ('statements', 'normalized'):
            q.add_argument('--period', default='annual')
        if name in ('statements', 'normalized'):
            q.add_argument('--period-end')
    args = p.parse_args()
    if args.command == 'snapshot':
        print(json.dumps(publish_snapshot(args.source, args.destination, args.source_revision), separators=(',', ':')))
        return
    if args.db is None:
        p.error('--db is required for this command')
    with connect(args.db) as db:
        if args.command == 'build':
            output = build(db, args.source, args.limit)
        elif args.command == 'search':
            output = search(db, args.query, args.limit)
        elif args.command == 'history':
            output = history(db, args.cik, args.metric, args.frequency, args.asof)
        elif args.command == 'metrics':
            output = metrics(db, args.cik, args.frequency, args.asof)
        elif args.command == 'normalized':
            output = normalized_statements(db, args.cik, args.period, args.asof, args.period_end)
        else:
            output = statements(db, args.cik, args.period, args.asof, args.period_end)
    print(json.dumps(output, separators=(',', ':')))


if __name__ == '__main__':
    main()
):
            continue
        number = raw[2:] if raw.startswith('$ ') else raw
        if not re.fullmatch(r'(?:\([0-9,]+(?:\.[0-9]{1,6})?\)|-?[0-9,]+(?:\.[0-9]{1,6})?)', number):
            continue
        digits = number.strip('()-')
        integer = digits.split('.')[0]
        if not re.fullmatch(r'(?:[0-9]+|[0-9]{1,3}(?:,[0-9]{3})+)', integer):
            continue
        reported = Decimal(digits.replace(',', '')) * (-1 if number.startswith(('(', '-')) else 1)
        scaled = reported * factor
        if unit == 'shares':
            if scaled <= 0 or scaled != scaled.to_integral_value():
                continue
            value = int(scaled)
        else:
            value = float(scaled)
        item = {'cik': cik, 'metric': metric, 'taxonomy': 'filed_table',
                'tag': row[0]['text'], 'source_kind': 'original_filing_row',
                'value': value, 'reported_value': float(reported), 'reported_scale': factor,
                'unit': unit, 'start_date': start, 'end_date': period_end,
                'filed': report['filed'], 'accession': acc, 'form': report['form'],
                'source_url': report['source_url'], 'reported_text': raw,
                'reported_section': section,
                'duration_basis': {'source_url': anchor['source_url'], 'accession': acc,
                                   'tag': anchor['tag'], 'start_date': start, 'end_date': period_end}}
        output[metric] = {'value': value, 'unit': unit, 'start_date': start,
                          'end_date': period_end, 'method': 'filed_income_statement_row',
                          'inputs': [item]}
    return output



# Reviewed annual consolidated cash-flow rows. Payments use positive amounts
# in the normalized catalog; net operating/investing/financing flows retain
# the displayed sign. Do not map combined PPE/intangible purchases to PPE.
FILED_ANNUAL_CASH_LABELS = {
    'operating_cash_flow': ('net cash provided by operating activities',
                            'cash generated by operating activities',
                            'cash provided by operating activities'),
    'investing_cash_flow': ('net cash used in investing activities',
                            'cash generated by/(used in) investing activities',
                            'cash (used for) provided by investing activities'),
    'financing_cash_flow': ('net cash used in financing activities',
                            'cash used in financing activities',
                            'cash used for financing activities'),
    'depreciation_amortization': ('depreciation and amortization',),
    'capital_expenditure': ('payments for acquisition of property, plant and equipment',
                            'purchases of property, plant, and equipment',
                            'capital expenditures'),
}


def filed_annual_cash_observations(db, cik, period_end, asof):
    """Exact annual original rows; never use a cumulative quarterly table.

    Use the reviewed current column and a same-accession fiscal-duration
    anchor. An ambiguous scope, date, layout or sign remains unavailable.
    """
    if cik not in FILED_BALANCE_PILOTS:
        return {}
    report = next((r for r in statements(db, cik, 'annual', asof, period_end)
                   if r['statement'] == 'cash_flow'), None)
    if not report or report['form'] != '10-K':
        return {}
    acc = report['accession']
    prefix = 'https://www.sec.gov/Archives/edgar/data/' + str(int(cik)) + '/' + acc.replace('-', '') + '/'
    if (not re.fullmatch(r'[0-9]{10}-[0-9]{2}-[0-9]{6}', acc)
            or not report['source_url'].startswith(prefix)
            or not re.fullmatch(r'R[0-9]+\.htm', report['source_url'][len(prefix):])):
        return {}
    if db.execute("SELECT 1 FROM fact WHERE cik=? AND end_date=? AND filed<=? "
                  "AND form='10-K/A' AND filed>=? AND accession<>? LIMIT 1",
                  (cik, period_end, asof, report['filed'], acc)).fetchone():
        return {}
    anchors = [dict(r) for r in db.execute(
        "SELECT * FROM fact WHERE cik=? AND accession=? AND end_date=? AND filed=? "
        "AND unit='USD' AND metric IN ('revenue','net_income','operating_income','operating_cash_flow') "
        "AND start_date<>''", (cik, acc, period_end, report['filed']))]
    lo, hi = FORMATS['annual']
    anchors = [r for r in anchors if lo <= (dt.date.fromisoformat(period_end)
               - dt.date.fromisoformat(r['start_date'])).days <= hi]
    if len({r['start_date'] for r in anchors}) != 1:
        return {}
    anchor = min(anchors, key=lambda r: (r['metric'] != 'revenue', r['metric'], r['tag']))
    start = anchor['start_date']
    rows = report['rows']
    if len(rows) < 3:
        return {}
    h, dates = rows[:2]
    kdp = cik == '0001418135'
    width = 4 if kdp else 3
    if len(h) != 2 or len(dates) != 3 or not all(c.get('header') is True for c in h+dates):
        return {}
    if (h[0]['text'].strip().lower() != 'consolidated statements of cash flows - usd ($) $ in millions'
            or h[0].get('rowspan') != 2 or h[0].get('colspan') != 1
            or h[1]['text'] != '12 Months Ended' or h[1].get('colspan') != width
            or any(c.get('rowspan') != 1 for c in h[1:]+dates)
            or [c.get('colspan') for c in dates] != ([1,2,1] if kdp else [1,1,1])):
        return {}
    try:
        parsed = [dt.datetime.strptime(c['text'], '%b. %d, %Y').date().isoformat() for c in dates]
    except ValueError:
        return {}
    if parsed[0] != period_end or not parsed[2] < parsed[1] < parsed[0]:
        return {}
    # No silent combination of continuing/discontinued sections or
    # differently scoped capital expenditure.
    if any(row and ('discontinued operations' in row[0]['text'].strip().lower()
                    or 'from continuing operations' in row[0]['text'].strip().lower())
           for row in rows[2:]):
        return {}
    output = {}
    for metric, aliases in FILED_ANNUAL_CASH_LABELS.items():
        matches = [row for row in rows[2:] if row and row[0]['text'].strip().lower() in aliases]
        if len(matches) != 1:
            continue
        row = matches[0]
        if len(row) != width + 1 or any(c.get('header') or c.get('rowspan') != 1
                                       or c.get('colspan') != 1 for c in row):
            continue
        if kdp and not re.fullmatch(r'(?:\[[0-9]+\])?', row[3]['text'].strip()):
            continue
        raw = row[1]['text'].strip()
        number = raw[2:] if raw.startswith('$ ') else raw
        if not re.fullmatch(r'(?:\([0-9]+(?:,[0-9]{3})*\)|-?[0-9]+(?:,[0-9]{3})*)', number):
            continue
        digits = number.strip('()-')
        if ',' in digits and not re.fullmatch(r'[0-9]{1,3}(?:,[0-9]{3})+', digits):
            continue
        reported = int(digits.replace(',', '')) * (-1 if number.startswith(('(', '-')) else 1)
        # KDP renders the PPE payment as positive; AAPL and SPGI as negative.
        # Refuse a reversal rather than taking an unconditional absolute value.
        sign = -1 if metric == 'capital_expenditure' and not kdp else 1
        if metric in ('capital_expenditure', 'depreciation_amortization') and reported * sign < 0:
            continue
        value = reported * sign * 1000000
        item = {'cik': cik, 'metric': metric, 'taxonomy': 'filed_table',
                'tag': row[0]['text'], 'source_kind': 'original_filing_row',
                'value': value, 'reported_value': reported, 'reported_scale': 1000000,
                'sign_multiplier': sign, 'unit': 'USD', 'start_date': start,
                'end_date': period_end, 'filed': report['filed'], 'accession': acc,
                'form': report['form'], 'source_url': report['source_url'], 'reported_text': raw,
                'duration_basis': {'source_url': anchor['source_url'], 'accession': acc,
                                   'tag': anchor['tag'], 'start_date': start, 'end_date': period_end}}
        output[metric] = {'value': value, 'unit': 'USD', 'start_date': start,
                          'end_date': period_end, 'method': 'filed_annual_cash_flow_row',
                          'inputs': [item]}
    return output


def normalized_statements(db, cik, period_type='annual', asof=None, period_end=None):
    """Return a period-aligned, explicitly incomplete normalized statement view."""
    if period_type not in FORMATS:
        raise ValueError('period_type must be annual or quarterly')
    asof = asof or dt.date.today().isoformat()
    dt.date.fromisoformat(asof)
    period_basis = 'explicit_period_end' if period_end is not None else 'unavailable'
    if period_end is None:
        row = db.execute(
            'SELECT max(period_end) FROM filed_statement WHERE cik=? AND period_type=? '
            'AND filed<=? AND period_end<=?', (cik, period_type, asof, asof)).fetchone()
        period_end = row[0]
        if period_end is not None:
            period_basis = 'filed_statement_period'
        # Original rendered tables and companyfacts refresh independently.
        # A stale original table must not pin newer eligible normalized facts.
        # Select only from reported duration anchors, never from an instant
        # balance-sheet fact or cumulative quarter cash flow.
        anchors = ('revenue', 'net_income', 'operating_income', 'operating_cash_flow')
        ends = [p['end_date'] for metric in anchors
                for p in history(db, cik, metric, period_type, asof, 1)]
        if ends and (period_end is None or max(ends) > period_end):
            period_end = max(ends)
            period_basis = 'reported_duration_fact_period'
    if period_end is not None:
        dt.date.fromisoformat(period_end)
        if period_end > asof:
            raise ValueError('period_end cannot follow asof')
    filed_balance = (filed_balance_observations(db, cik, period_type, period_end, asof)
                     if period_end else {})
    filed_income = (filed_income_observations(db, cik, period_type, period_end, asof)
                    if period_end else {})
    filed_cash = (filed_annual_cash_observations(db, cik, period_end, asof)
                  if period_end and period_type == 'annual' else {})
    tables = {}
    for statement, names in NORMALIZED_CATALOG.items():
        table = []
        for metric in names:
            value = None
            if period_end and period_type == 'quarterly' and metric in ADDITIVE_CASH_FLOW:
                value = quarter_cash_flow(db, cik, metric, period_end, asof)
                if value is None:
                    value = quarter_total_after_scope_change(db, cik, metric, period_end, asof)
                if value is None:
                    value = reviewed_spgi_cash_flow(db, cik, metric, period_end, asof)
            elif period_end:
                frequency = 'instant' if metric in INSTANT else period_type
                # Query the indexed exact date, not a truncated list of recent
                # periods. Two different duration contexts remain ambiguous.
                points = history(db, cik, metric, frequency, asof, 2, period_end=period_end)
                if len(points) == 1:
                    p = points[0]
                    value = {'value': p['value'], 'unit': p['unit'],
                             'start_date': p['start_date'], 'end_date': p['end_date'],
                             'method': 'reported', 'inputs': [p]}
                elif not points and statement == 'balance_sheet':
                    value = filed_balance.get(metric)
                elif not points and statement == 'income_statement':
                    value = filed_income.get(metric)
                elif not points and statement == 'cash_flow':
                    value = filed_cash.get(metric)
            table.append({'metric': metric, 'status': 'available' if value else 'unavailable',
                          'observation': value})
        tables[statement] = table
    available = sum(r['observation'] is not None for table in tables.values() for r in table)
    return {'cik': cik, 'period_type': period_type, 'period_end': period_end, 'as_of': asof,
            'normalization_version': NORMALIZATION_VERSION, 'period_selection_basis': period_basis,
            'net_income_scope': 'parent_attributable_only',
            'statements': tables,
            'coverage': {'available': available,
                         'catalog_metrics': sum(map(len, NORMALIZED_CATALOG.values())),
                         'scope': 'limited cached concept catalog; not full statement coverage'}}


def cash_flow_history(db, cik, metric, frequency='annual', asof=None, limit=8):
    """Bounded normalized cash-flow series with explicit missing periods and lineage.

    Use observed income duration anchors and original statement dates, not an
    arbitrary calendar. Annual ends also identify possible fourth quarters;
    quarter_cash_flow still requires compatible discrete/YTD source inputs.
    """
    if metric not in ADDITIVE_CASH_FLOW or frequency not in FORMATS:
        raise ValueError('cash flow metric and annual or quarterly frequency required')
    if not 1 <= limit <= 20:
        raise ValueError('cash flow history limit must be 1..20')
    asof = asof or dt.date.today().isoformat()
    if dt.date.fromisoformat(asof).isoformat() != asof:
        raise ValueError('ISO date required')
    frequencies = ('annual', 'quarterly') if frequency == 'quarterly' else ('annual',)
    ends = set()
    for f in frequencies:
        for anchor in ('revenue', 'net_income', 'operating_income', metric):
            ends.update(p['end_date'] for p in history(db, cik, anchor, f, asof, 100))
        ends.update(r[0] for r in db.execute(
            'SELECT DISTINCT period_end FROM filed_statement WHERE cik=? '
            'AND period_type=? AND filed<=? AND period_end<=? ORDER BY period_end DESC LIMIT 100',
            (cik, f, asof, asof)))
    result = []
    for end in sorted(ends, reverse=True)[:limit]:
        if frequency == 'quarterly':
            value = quarter_cash_flow(db, cik, metric, end, asof)
            if value is None:
                value = quarter_total_after_scope_change(db, cik, metric, end, asof)
            if value is None:
                value = reviewed_spgi_cash_flow(db, cik, metric, end, asof)
        else:
            points = history(db, cik, metric, frequency, asof, 2, period_end=end)
            value = None
            if len(points) == 1:
                p = points[0]
                value = {'value': p['value'], 'unit': p['unit'],
                         'start_date': p['start_date'], 'end_date': end,
                         'method': 'reported', 'inputs': [p]}
            elif not points:
                value = filed_annual_cash_observations(db, cik, end, asof).get(metric)
        result.append({'end_date': end, 'observation': value,
                       'status': 'available' if value is not None else 'unavailable'})
    return result


def search(db, query, limit=20):
    """Bounded issuer CIK, name-prefix and observed-ticker-prefix lookup.

    Ticker observations are collector snapshot metadata, not proof of listing
    effective dates. Never collapse multiple CIKs sharing a ticker.
    """
    if not 1 <= limit <= 100:
        raise ValueError('limit must be 1..100')
    query = query.strip()
    if not query or len(query) > 128:
        raise ValueError('query length must be 1..128')
    prefix = query.replace('!', '!!').replace('%', '!%').replace('_', '!_') + '%'
    cik = query.zfill(10) if query.isascii() and query.isdigit() and len(query) <= 10 else ''
    rows = db.execute(
        "WITH eligible AS (SELECT t.* FROM ticker_observation t WHERE "
        "t.source_url IN (?,?) OR (NOT EXISTS (SELECT 1 FROM ticker_observation p "
        "WHERE p.cik=t.cik AND p.source_url IN (?,?)) AND t.observed_at="
        "(SELECT max(observed_at) FROM ticker_observation WHERE cik=t.cik))), "
        "ranked AS (SELECT e.*,row_number() OVER (PARTITION BY cik ORDER BY "
        "CASE WHEN ticker=? COLLATE NOCASE THEN 0 WHEN ticker LIKE ? ESCAPE '!' THEN 1 ELSE 2 END,"
        "observed_at DESC,ticker) AS rn FROM eligible e) "
        "SELECT i.cik,i.name,i.retrieved_at,i.companyfacts_url,t.ticker,"
        "t.observed_at AS ticker_observed_at,t.source_url AS ticker_source_ref,"
        "t.source_sha256 AS ticker_source_sha256 FROM issuer i LEFT JOIN ranked t "
        "ON t.cik=i.cik AND t.rn=1 WHERE i.cik=? OR i.name LIKE ? ESCAPE '!' COLLATE NOCASE "
        "OR t.ticker LIKE ? ESCAPE '!' COLLATE NOCASE "
        "ORDER BY CASE WHEN i.cik=? THEN 0 WHEN t.ticker=? COLLATE NOCASE THEN 1 ELSE 2 END,"
        "i.name COLLATE NOCASE,i.cik LIMIT ?",
        (PROXY_TICKER_SOURCE, SUPPLEMENTAL_TICKER_SOURCE,
         PROXY_TICKER_SOURCE, SUPPLEMENTAL_TICKER_SOURCE, query, prefix, cik, prefix, prefix, cik, query, limit))
    return {'query': query, 'results': [dict(row) for row in rows],
            'limit': limit, 'ticker_basis': 'current unique SEC-mapped cached proxy or older supplemental screen observation; filed collector fallback; not effective-dated listing history'}



def publish_snapshot(source, destination, source_revision):
    """Build an isolated, immutable read generation and atomically switch its pointer.

    Local persistent filesystem only; callers must provision durable storage.
    Source must be a pinned, complete cache checkout. No network or Git writes.
    """
    source, destination = pathlib.Path(source), pathlib.Path(destination)
    if not source_revision or len(source_revision) > 128:
        raise ValueError('source revision required')
    destination.mkdir(parents=True, exist_ok=True)
    pointer = destination / 'current.json'
    with (destination / '.refresh.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        previous = json.loads(pointer.read_text()) if pointer.exists() else None
        caches = sorted((source / 'companyfacts').glob('[0-9]*.json.gz'))
        if not caches:
            raise ValueError('no companyfacts caches')
        expected = {p.name.split('.')[0] for p in caches}
        with tempfile.TemporaryDirectory(dir=destination, prefix='.staging-') as work:
            stage = pathlib.Path(work) / 'fundamentals.sqlite'
            with closing(connect(stage)) as db:
                if previous:
                    old = destination / previous['database']
                    if old.parent != destination or not old.is_file():
                        raise ValueError('previous snapshot missing')
                    if file_sha256(old) != previous['sha256']:
                        raise ValueError('previous snapshot checksum mismatch')
                    with closing(sqlite3.connect(old.resolve().as_uri() + '?mode=ro', uri=True)) as prior:
                        prior.backup(db)
                    db.executescript(SCHEMA)  # add tables absent in retained older generations
                    old_ciks = {r[0] for r in db.execute('SELECT cik FROM issuer')}
                    if not old_ciks <= expected:
                        raise ValueError('source checkout lost previously covered issuers')
                    for row in db.execute("SELECT cik FROM source_file WHERE kind='filed_statements'"):
                        if not (source / 'filed_statements' / (row[0] + '.json')).is_file():
                            raise ValueError('source checkout lost previously covered filing tables')
                result = build(db, source)
                if result['issuers'] != len(expected) or db.execute('PRAGMA integrity_check').fetchone()[0] != 'ok':
                    raise ValueError('snapshot integrity or issuer coverage mismatch')
                if db.execute('PRAGMA foreign_key_check').fetchone():
                    raise ValueError('snapshot foreign key check failed')
                # Bind the read contract to the database bytes. A normalization-only
                # upgrade must not overwrite a retained manifest with the same DB hash.
                db.execute('CREATE TABLE IF NOT EXISTS snapshot_contract ('
                           'singleton INTEGER PRIMARY KEY CHECK(singleton=1), '
                           'normalization_version TEXT NOT NULL, source_revision TEXT NOT NULL)')
                contract = db.execute('SELECT normalization_version,source_revision '
                                      'FROM snapshot_contract WHERE singleton=1').fetchone()
                unchanged = (previous and not result['changed'] and not result['identity_changes']
                             and not result['market_changes']
                             and previous['normalization_version'] == NORMALIZATION_VERSION
                             and previous['counts'].get('stored_archived_facts') == result['stored_archived_facts'])
                if unchanged and contract is not None and tuple(contract) == (
                        previous['normalization_version'], previous['source_revision']):
                    return dict(previous, published=False, refresh=result)
                db.execute('INSERT OR REPLACE INTO snapshot_contract VALUES (1,?,?)',
                           (NORMALIZATION_VERSION, source_revision))
                db.commit()
            digest = file_sha256(stage)
            filename = 'fundamentals-' + digest + '.sqlite'
            target = destination / filename
            if target.exists():
                if file_sha256(target) != digest:
                    raise ValueError('existing generation checksum mismatch')
            else:
                with stage.open('rb') as handle:
                    os.fsync(handle.fileno())
                os.replace(stage, target)
            manifest = {
                'database': filename, 'sha256': digest, 'bytes': target.stat().st_size,
                'source_revision': source_revision, 'published_at': dt.datetime.now(dt.timezone.utc).isoformat(),
                'normalization_version': NORMALIZATION_VERSION,
                'cache_issuer_denominator': len(expected),
                'counts': {k: result[k] for k in ('issuers', 'stored_facts', 'stored_statements', 'stored_market_inputs', 'stored_archived_facts')},
                'previous_database': previous['database'] if previous else None,
                'scope': 'available local SEC caches; not index universe or production coverage',
            }
            # A content-addressed manifest is immutable. Reuse an already retained
            # identical generation, but refuse conflicting metadata rather than
            # silently destroying the rollback record.
            retained_manifest = destination / (filename + '.json')
            if retained_manifest.exists():
                retained = json.loads(retained_manifest.read_text())
                identity = ('database', 'sha256', 'bytes', 'source_revision',
                            'normalization_version', 'cache_issuer_denominator', 'counts', 'scope')
                if any(retained.get(k) != manifest[k] for k in identity):
                    raise ValueError('retained generation manifest conflict')
                manifest = retained
                paths = (pointer,)
            else:
                paths = (retained_manifest, pointer)
            for path in paths:
                tmp = pathlib.Path(work) / 'manifest.json'
                with tmp.open('w') as handle:
                    json.dump(manifest, handle, sort_keys=True)
                    handle.flush()
                    os.fsync(handle.fileno())
                os.replace(tmp, path)
            fd = os.open(destination, os.O_RDONLY)
            try:
                os.fsync(fd)
            finally:
                os.close(fd)
            return dict(manifest, published=True, refresh=result)


def file_sha256(path):
    digest = hashlib.sha256()
    with pathlib.Path(path).open('rb') as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b''):
            digest.update(chunk)
    return digest.hexdigest()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--db', type=pathlib.Path)
    commands = p.add_subparsers(dest='command', required=True)
    build_p = commands.add_parser('build')
    build_p.add_argument('--source', type=pathlib.Path, default=SOURCE)
    build_p.add_argument('--limit', type=int)
    snapshot_p = commands.add_parser('snapshot')
    snapshot_p.add_argument('--source', type=pathlib.Path, default=SOURCE)
    snapshot_p.add_argument('--destination', type=pathlib.Path, required=True)
    snapshot_p.add_argument('--source-revision', required=True)
    search_p = commands.add_parser('search')
    search_p.add_argument('query')
    search_p.add_argument('--limit', type=int, default=20)
    for name in ('history', 'metrics', 'statements', 'normalized'):
        q = commands.add_parser(name)
        q.add_argument('cik')
        q.add_argument('--asof')
        if name == 'history':
            q.add_argument('metric')
            q.add_argument('--frequency', default='annual')
        if name == 'metrics':
            q.add_argument('--frequency', default='annual')
        if name in ('statements', 'normalized'):
            q.add_argument('--period', default='annual')
        if name in ('statements', 'normalized'):
            q.add_argument('--period-end')
    args = p.parse_args()
    if args.command == 'snapshot':
        print(json.dumps(publish_snapshot(args.source, args.destination, args.source_revision), separators=(',', ':')))
        return
    if args.db is None:
        p.error('--db is required for this command')
    with connect(args.db) as db:
        if args.command == 'build':
            output = build(db, args.source, args.limit)
        elif args.command == 'search':
            output = search(db, args.query, args.limit)
        elif args.command == 'history':
            output = history(db, args.cik, args.metric, args.frequency, args.asof)
        elif args.command == 'metrics':
            output = metrics(db, args.cik, args.frequency, args.asof)
        elif args.command == 'normalized':
            output = normalized_statements(db, args.cik, args.period, args.asof, args.period_end)
        else:
            output = statements(db, args.cik, args.period, args.asof, args.period_end)
    print(json.dumps(output, separators=(',', ':')))


if __name__ == '__main__':
    main()
