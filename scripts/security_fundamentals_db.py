#!/usr/bin/env python3
"""Build and query a standalone, source-backed security fundamentals SQLite store.

The database is an independently rebuildable read model. It never reads holdings.
Input caches remain the source of truth and are replaced per issuer transactionally.
"""
import argparse
import datetime as dt
import gzip
import hashlib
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
CREATE TABLE IF NOT EXISTS filed_statement (
 cik TEXT NOT NULL, period_type TEXT NOT NULL, statement TEXT NOT NULL,
 accession TEXT NOT NULL, form TEXT NOT NULL, period_end TEXT NOT NULL,
 filed TEXT NOT NULL, title TEXT NOT NULL, source_url TEXT NOT NULL,
 rows_json TEXT NOT NULL,
 PRIMARY KEY(cik,period_type,statement,accession),
 FOREIGN KEY(cik) REFERENCES issuer(cik)
);
CREATE INDEX IF NOT EXISTS statement_lookup ON filed_statement(cik,period_type,statement,period_end DESC);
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
    if old.get('companyfacts') == digest and (statement is None or old.get('filed_statements') == statement_digest):
        return {'cik': cik, 'changed': False, 'facts': 0, 'statements': 0}
    count = statements = 0
    with db:
        db.execute('INSERT INTO issuer VALUES (?,?,?,?,?) ON CONFLICT(cik) DO UPDATE SET '
                   'name=excluded.name,companyfacts_url=excluded.companyfacts_url,'
                   'retrieved_at=excluded.retrieved_at,source_sha256=excluded.source_sha256',
                   (cik, record['entity_name'], record['source_url'], record['retrieved_at'],
                    record.get('source_sha256', digest)))
        if old.get('companyfacts') != digest:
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
            db.execute('INSERT INTO source_file VALUES (?,?,?) ON CONFLICT(cik,kind) DO UPDATE SET sha256=excluded.sha256',
                       (cik, 'companyfacts', digest))
        if statement is not None and old.get('filed_statements') != statement_digest:
            db.execute('DELETE FROM filed_statement WHERE cik=?', (cik,))
            for period_type, period in statement.get('periods', {}).items():
                if period_type not in ('annual', 'quarterly'):
                    continue
                for name, table in period.get('statements', {}).items():
                    url = table.get('source_url', '')
                    if not url.startswith('https://www.sec.gov/Archives/edgar/data/') or not table.get('rows'):
                        raise ValueError(f'Unverified filed statement: {cik}/{name}')
                    db.execute('INSERT INTO filed_statement VALUES (?,?,?,?,?,?,?,?,?,?)',
                               (cik, period_type, name, period['accession'], period['form'],
                                period['period_end'], period['filed'], table.get('title', ''), url,
                                json.dumps(table['rows'], separators=(',', ':'))))
                    statements += 1
            db.execute('INSERT INTO source_file VALUES (?,?,?) ON CONFLICT(cik,kind) DO UPDATE SET sha256=excluded.sha256',
                       (cik, 'filed_statements', statement_digest))
    return {'cik': cik, 'changed': True, 'facts': count, 'statements': statements}


def build(db, folder, limit=None):
    folder = pathlib.Path(folder)
    results = []
    for cache in sorted((folder / 'companyfacts').glob('[0-9]*.json.gz')):
        cik = cache.name.split('.')[0]
        statement = folder / 'filed_statements' / (cik + '.json')
        results.append(ingest(db, cache, statement if statement.is_file() else None))
        if limit is not None and len(results) >= limit:
            break
    return {'scanned': len(results), 'changed': sum(x['changed'] for x in results),
            'facts_written': sum(x['facts'] for x in results),
            'statements_written': sum(x['statements'] for x in results),
            'issuers': db.execute('SELECT count(*) FROM issuer').fetchone()[0],
            'stored_facts': db.execute('SELECT count(*) FROM fact').fetchone()[0],
            'stored_statements': db.execute('SELECT count(*) FROM filed_statement').fetchone()[0]}


UNITS = {'eps_diluted': 'USD/shares', 'dividends_per_share': 'USD/shares',
         'shares_outstanding': 'shares'}
INSTANT = {'equity', 'assets', 'liabilities', 'shares_outstanding'}
FORMATS = {'annual': (330, 400), 'quarterly': (65, 110)}


def history(db, cik, metric, frequency='annual', asof=None, limit=20):
    """Latest filed version per financial period, filtered by point-in-time availability."""
    if frequency not in FORMATS and frequency != 'instant':
        raise ValueError('frequency must be annual, quarterly or instant')
    if not 1 <= limit <= 100:
        raise ValueError('limit must be 1..100')
    if asof is None:
        asof = dt.date.today().isoformat()
    dt.date.fromisoformat(asof)
    unit = UNITS.get(metric, 'USD')
    points = []
    for p in db.execute('SELECT * FROM fact WHERE cik=? AND metric=? AND unit=? AND filed<=? AND end_date<=? '
                        'ORDER BY end_date DESC,filed DESC,accession DESC', (cik, metric, unit, asof, asof)):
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
        priority = (preference.get(p['tag'], 999), -int(p['filed'].replace('-', '')),
                    p['accession'])
        if key not in chosen or priority < chosen[key][0]:
            chosen[key] = (priority, p)
    return [chosen[k][1] for k in sorted(chosen, key=lambda k: k[1], reverse=True)[:limit]]


def metrics(db, cik, frequency='annual', asof=None):
    names = ('revenue', 'net_income', 'operating_income', 'operating_cash_flow',
             'capital_expenditure', 'assets', 'liabilities', 'equity', 'eps_diluted')
    result = {name: (history(db, cik, name, 'instant' if name in INSTANT else frequency,
                             asof, 1) or [None])[0] for name in names}
    def ratio(numerator, denominator):
        a, b = result[numerator], result[denominator]
        if not a or not b or a['end_date'] != b['end_date'] or not b['value']:
            return None
        if a['start_date'] != b['start_date']:
            return None
        return {'value': a['value'] / b['value'], 'formula': f'{numerator}/{denominator}',
                'input_accessions': [a['accession'], b['accession']], 'period_end': a['end_date']}
    return {'cik': cik, 'frequency': frequency, 'as_of': asof or dt.date.today().isoformat(),
            'facts': result, 'derived': {'net_margin': ratio('net_income', 'revenue'),
                                       'operating_margin': ratio('operating_income', 'revenue')},
            'multiples': {'pe': None, 'ev_revenue': None, 'ev_ebitda': None},
            'multiples_status': 'unavailable_without_dated_price_and_share_count_source'}


def statements(db, cik, period_type='annual', asof=None):
    if period_type not in ('annual', 'quarterly'):
        raise ValueError('period_type must be annual or quarterly')
    asof = asof or dt.date.today().isoformat()
    dt.date.fromisoformat(asof)
    return [dict(row, rows=json.loads(row['rows_json'])) for row in
            db.execute('SELECT * FROM filed_statement WHERE cik=? AND period_type=? AND filed<=? '
                       'AND period_end<=? ORDER BY period_end DESC,statement',
                       (cik, period_type, asof, asof))]


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--db', type=pathlib.Path, required=True)
    commands = p.add_subparsers(dest='command', required=True)
    build_p = commands.add_parser('build')
    build_p.add_argument('--source', type=pathlib.Path, default=SOURCE)
    build_p.add_argument('--limit', type=int)
    for name in ('history', 'metrics', 'statements'):
        q = commands.add_parser(name)
        q.add_argument('cik')
        q.add_argument('--asof')
        if name == 'history':
            q.add_argument('metric')
            q.add_argument('--frequency', default='annual')
        if name == 'metrics':
            q.add_argument('--frequency', default='annual')
        if name == 'statements':
            q.add_argument('--period', default='annual')
    args = p.parse_args()
    with connect(args.db) as db:
        if args.command == 'build':
            output = build(db, args.source, args.limit)
        elif args.command == 'history':
            output = history(db, args.cik, args.metric, args.frequency, args.asof)
        elif args.command == 'metrics':
            output = metrics(db, args.cik, args.frequency, args.asof)
        else:
            output = statements(db, args.cik, args.period, args.asof)
    print(json.dumps(output, separators=(',', ':')))


if __name__ == '__main__':
    main()
