#!/usr/bin/env python3
"""Build an audited, additive D1 release from pinned normalized SEC archives.

Usage: python ownership-pilot/build_next_release.py --out /tmp/ownership-next
The generated SQL is staged only; activation requires a separate verified step.
"""
import argparse
from decimal import Decimal
import gzip
import hashlib
import json
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[1]
PILOT = json.loads((Path(__file__).with_name('pilot-audit.json')).read_text())
SECURITIES = {'NVDA': '67066G104', 'KDP': '49271V100', 'AAPL': '037833100'}


def sql(value):
    if value is None:
        return 'NULL'
    return "'" + str(value).replace("'", "''") + "'"


def source(accession):
    family = 'firm' if accession in {
        r[7] for r in PILOT['rows'] if r[0] == 'firm'
    } else 'fund'
    directory = '13f' if family == 'firm' else 'funds'
    name = f'CapitalSignal/data/history/normalized/{directory}/{accession}.json.gz'
    compressed = subprocess.check_output(['git', '-C', str(ROOT), 'show', f'{PILOT["source_commit"]}:{name}'])
    raw = gzip.decompress(compressed)
    return family, json.loads(raw), hashlib.sha256(raw).hexdigest()


def build(out):
    out.mkdir(parents=True, exist_ok=True)
    rows = []
    seen = set()
    for f in PILOT['filings']:
        family, doc, digest = source(f['accession'])
        if digest != f['sha256'] or len(doc['holdings']) != f['rows']:
            raise ValueError('Pinned archive mismatch: ' + f['accession'])
        field = 'value_usd' if family == 'firm' else 'reported_value_usd'
        total = sum((Decimal(str(h.get(field) or 0)) for h in doc['holdings']), Decimal(0))
        if total != Decimal(f['usd']):
            raise ValueError('Archive total mismatch: ' + f['accession'])
        if doc['report_date'] != PILOT['period']:
            continue
        reporter = ('cik:' + str(doc['manager_cik']).zfill(10) if family == 'firm'
                    else 'series:' + doc['series_id'] if doc.get('series_id') else
                    'fund:registrant:' + str(doc['registrant_cik']).zfill(10))
        name = doc['manager_name'] if family == 'firm' else doc['fund_name']
        for i, h in enumerate(doc['holdings'], 1):
            if str(h.get('cusip', '')).upper() not in SECURITIES.values():
                continue
            if family == 'firm' and (h.get('put_call') or h.get('share_type') != 'SH'):
                continue
            if family == 'fund' and (h.get('asset_category') != 'EC' or h.get('balance_units') != 'NS'):
                continue
            value = h.get(field)
            shares = h.get('shares') if family == 'firm' else h.get('balance')
            if value is None or shares is None:
                continue
            key = (family, f['accession'], i)
            if key in seen:
                raise ValueError('Duplicate source row')
            seen.add(key)
            rows.append([family, 'cusip:' + h['cusip'].upper(), reporter, name, PILOT['period'],
                         str(Decimal(str(shares))), str(Decimal(str(value))), f['accession'], i,
                         doc['filing_date'], f['url']])
    # Existing live release must be reproduced exactly before adding securities.
    def signature(r):
        return tuple(str(Decimal(str(v)).normalize()) if i in (5, 6) else str(v)
                     for i, v in enumerate(r))
    old = {signature(r) for r in PILOT['rows']}
    new = {signature(r) for r in rows}
    if not old.issubset(new):
        raise ValueError(f'Pilot rows missing: {len(old - new)}')
    rows.sort(key=lambda r: (r[0], r[1], r[7], r[8]))
    audit = {'source_commit': PILOT['source_commit'], 'period': PILOT['period'],
             'filings': PILOT['filings'], 'rows': rows,
             'summary': {f'{lane}:{cusip}': sum(r[0] == lane and r[1] == 'cusip:' + cusip for r in rows)
                         for lane in ('firm', 'fund') for cusip in SECURITIES.values()}}
    canonical = json.dumps(audit, sort_keys=True, separators=(',', ':')).encode()
    audit_sha = hashlib.sha256(canonical).hexdigest()
    release = 'expanded-20261219-' + audit_sha[:12]
    (out / 'audit.json').write_text(json.dumps(audit, indent=2) + '\n')
    (out / 'stage.sql').write_text(
        'INSERT INTO ownership_releases VALUES (' + ','.join(map(sql, [release, audit_sha,
           audit_sha, PILOT['period'], '2026-12-19', 'staged'])) + ');\n' +
        ''.join('INSERT INTO ownership_positions VALUES (' + ','.join(map(sql, [release, *r[:8], r[8], *r[9:]])) + ');\n'
                for r in rows))
    # Retirement and activation are a single transaction in SQLite/D1.
    checks = ' AND '.join("(SELECT count(*) FROM ownership_positions WHERE release_id=" + sql(release) +
                          ' AND lane=' + sql(lane) + ' AND security_id=' + sql('cusip:' + cusip) + ')=' + str(count)
                          for (lane, cusip), count in ((tuple(k.split(':')), v) for k, v in audit['summary'].items()))
    (out / 'activate.sql').write_text('BEGIN TRANSACTION;\n'
        "UPDATE ownership_releases SET status='retired' WHERE status='active' AND EXISTS (SELECT 1 FROM ownership_releases WHERE release_id=" + sql(release) + " AND status='staged') AND " + checks + ';\n'
        "UPDATE ownership_releases SET status='active' WHERE release_id=" + sql(release) +
        " AND status='staged' AND NOT EXISTS (SELECT 1 FROM ownership_releases WHERE status='active') AND " + checks + ';\nCOMMIT;\n')
    print(json.dumps({'release': release, 'rows': len(rows), 'summary': audit['summary'], 'out': str(out)}))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--out', type=Path, required=True)
    build(parser.parse_args().out)
