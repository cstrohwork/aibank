"""Offline firm-only hold overlay. Usage: script SCOPE73 RAW_RECEIPT NEW_DIR.

Never append rows or derive dates from SEC acceptance. Flags overlap. Cover
differences veto completeness claims, not evidence of individual errors.
"""
from collections import Counter, defaultdict
from datetime import datetime
from hashlib import sha256, sha1
from pathlib import Path
import json
import sys

RAW = '18281bde5003d7de9fe8c7fa4becfc1b9f6eab0131724f9a02cd6766dccb5d40'
PARENT = '8e617eed6923ea6302ce32ccbfe9309580e088b1eba30b27dbe133fbc2847bc2'
PERIOD = '2026-09-30'
ANCHORS = ['cusip:'+s for s in ('037833100','49271V100','67066G104','78409V104')]


def require(ok, msg):
    if not ok:
        raise ValueError(msg)


def read(path, pin):
    b = path.read_bytes()
    require(sha256(b).hexdigest() == pin, path.name)
    return b


def line(obj):
    return (json.dumps(obj, sort_keys=True, separators=(',', ':'), allow_nan=False)+'\n').encode()


def cover(doc, proof, totals):
    for old, new in [('accession','accession'), ('cik','cik'), ('source','source'),
                     ('form','form'), ('amendment_type','amendment_type'),
                     ('report_date','portfolio_date'), ('filing_date','filed_as_of')]:
        require(doc[old] == proof[new], 'filing identity')
    require(doc['report_date'] == PERIOD and doc['value_unit'] == 'USD', 'scope')
    datetime.strptime(proof['sec_acceptance_header'], '%Y%m%d%H%M%S')
    count, value = totals
    require(count == proof['verified_ordinal_count'] == proof['table_rows']
            and value == proof['table_value_literal'], 'table totals')
    diff = [count-proof['cover_rows'], value-proof['cover_value_literal']]
    require(diff == [proof['table_rows_less_cover'],proof['table_value_less_cover']], 'delta')
    return diff


def bind(entry, proof, delta):
    r = entry['candidate']['row']
    require(r[6:8] == entry['key'] and r[6] == proof['accession'] and
            r[2] == 'cik:'+proof['cik'] and r[0] == 'cusip:'+entry['normalized']['cusip']
            and r[8:11] == [proof['filed_as_of'], proof['source'], PERIOD]
            and r[12:] == [None]*4, 'candidate mismatch')
    return dict(key=entry['key'], reporter_id=r[2], security_id=r[0],
                candidate_sha256=entry['candidate']['sha256'], revision=r[11],
                report_period=PERIOD, filed_as_of=r[8], raw_sha256=proof['raw_sha256'],
                sec_acceptance_header=proof['sec_acceptance_header'],
                first_public_filed_on=None, latest_public_update_on=None,
                effective_date=None, trade_date=None,
                cover_hold=any(delta), lineage_hold=bool(entry['lineage_holds']),
                valuation_flag=bool(entry['candidate']['flag']))


def build(root, raw_path, dest):
    raw = json.loads(read(raw_path, RAW))
    base = root/'final'
    parent = json.loads(read(base/'receipt.json', PARENT))
    require(raw['scope73_receipt'] == PARENT and parent['domain']=='firm', 'parent')
    proofs = {k:v for k,v in raw['filings'].items() if v['portfolio_date']==PERIOD}
    require(proofs.keys() == parent['filings'].keys(), 'period boundary')

    def stream(name):
        return map(json.loads, read(base/name, parent['files'][name]).splitlines())

    groups = defaultdict(list)
    for entry in stream('ledger.jsonl'):
        groups[entry['key'][0]].append(entry)
    require(groups.keys()==proofs.keys(), 'ledger')
    bindings, deltas, impact, counts = {}, {}, defaultdict(list), Counter()
    for a, group in sorted(groups.items()):
        doc, proof = parent['filings'][a], proofs[a]
        b = read(root/'norm'/(a+'.json.gz'), doc['normalized_sha256'])
        require(sha1(f'blob {len(b)}\0'.encode()+b).hexdigest()==proof['normalized_git_blob'],
                'normalized git pin')
        require([e['key'][1] for e in group]==list(range(1,len(group)+1)), 'ordinals')
        totals = (len(group), sum(e['normalized']['value_usd'] for e in group))
        deltas[a] = cover(doc,proof,totals)
        for e in group:
            if e['candidate'] is None:
                counts[e['disposition']] += 1
                continue
            row = bind(e, proof, deltas[a])
            key = tuple(row['key'])
            require(key not in bindings, 'duplicate key')
            bindings[key] = row
            signature = '+'.join(k for k in ('cover_hold','lineage_hold','valuation_flag')
                                 if row[k]) or 'unassessed'
            counts[signature] += 1
            if row['cover_hold']:
                impact[row['security_id']].append(key)
    pending = bindings.copy()
    reverse = []
    for sec, cik, a, j, pin in stream('security.jsonl'):
        row = pending.pop((a,j))
        require((sec,cik,pin)==(row['security_id'],row['reporter_id'],row['candidate_sha256']),
                'reverse mismatch')
        reverse.append([sec,cik,a,j,pin,row['cover_hold']])
    require(not pending and len(reverse)==raw['confirmed_current_candidate_reverse_count'],
            'reverse coverage')
    require(sum(map(len, impact.values())) == 194 and len(impact)==193, 'cover scope')
    receipt = dict(parent=PARENT, raw=RAW, domain='firm', portfolio=PERIOD, deltas=deltas,
                   counts=counts, cover_security_count=len(impact), keys=len(bindings),
                   anchors={s:impact.get(s,[]) for s in ANCHORS}, files={},
                   admitted=0, approved=False, position_specific_dates_assigned=0)
    dest.mkdir()
    for name, rows in [('keys',bindings.values()), ('reverse',reverse),
                       ('cover_routes',sorted(impact.items()))]:
        p = dest/(name+'.jsonl')
        b = b''.join(map(line,rows))
        p.write_bytes(b)
        receipt['files'][p.name] = sha256(b).hexdigest()
        read(p, receipt['files'][p.name])
    (dest/'receipt.json').write_bytes(line(receipt))


if __name__ == '__main__':
    build(*map(Path, sys.argv[1:]))
