"""Offline 13F amendment flag lineage. Usage: script INPUT SCOPE68/transport SCOPE72/out NEW.

INPUT contains norm/*.json.gz and catalogue.gz. No inferred clocks, corrections,
rollups or admissions. Changes are differences between observed normalized
vintages, never evidence of a transaction. Ordinals identify source rows only.
"""
from collections import Counter, defaultdict
from decimal import Decimal
from hashlib import sha256
from pathlib import Path
import gzip
import json
import sys

BASE = 'fc7b70f48ad0342b1be63dec0684ebf1ca4fac889b98e704b929695d912ba2b5'
FLAGS = '69b9830f252c867b31bd25c3bf384390a3ff15e9c86c8d5a3b88958d8514a84c'
SEAL = '70ef5b1fd4082ee6dab7b98a92f10f00d984246ed0efd589d112d3c01d3cc2f9'
CAT = '3e6fd14b055c92ca2a5201ab6f6fe1b46a437d26c2c9223d69748d2bae1b84b4'
DATE = '2026-09-30'
KINDS = {('13F-HR', ''): 'original', ('13F-HR/A', 'NEW HOLDINGS'): 'add',
         ('13F-HR/A', 'RESTATEMENT'): 'replace'}
ANCHORS = ('037833100', '49271V100', '67066G104', '78409V104')


def need(ok, msg):
    if not ok:
        raise ValueError(msg)


def digest(b):
    return sha256(b).hexdigest()


def read(path, pin):
    b = path.read_bytes()
    need(digest(b) == pin, path.name)
    return b


def encode(obj):
    return (json.dumps(obj, sort_keys=True, separators=(',', ':'), allow_nan=False) + '\n').encode()


def load(root):
    blobs = {p.name: p.read_bytes() for p in sorted((root/'norm').glob('*.json.gz'))}
    seal = ''.join(f'{digest(b)}  norm/{n}\n' for n, b in blobs.items())
    need(digest(seal.encode()) == SEAL, 'normalized set')
    docs = {}
    for name, b in blobs.items():
        d = json.loads(gzip.decompress(b))
        a = d['accession']
        need(name == a+'.json.gz' and d['manager_cik'] == d['cik'] and
             d['report_date'] == DATE and d['value_unit'] == 'USD', 'filing')
        d['revision'] = KINDS[d['form'], d['amendment_type']]
        d['normalized_sha256'] = digest(b)
        d['catalogue_match'] = False
        docs[a] = d
    ids = {d['cik'] for d in docs.values()}
    for item in json.loads(gzip.decompress(read(root/'catalogue.gz', CAT))):
        if item['cik'] in ids and item['form'].startswith('13F-HR'):
            d = docs[item['accession']]
            need(not d['catalogue_match'] and all(item[k] == d[k] for k in
                 ('form','source','filing_date','cik')), 'catalogue drift')
            d['catalogue_match'] = True
    return docs


def classify(before, after, revision):
    """Lists of normalized holdings sharing a reported CUSIP. Never pair by index."""
    if revision == 'add':
        need(not before, 'overlapping addition')
    if len(before) > 1 or len(after) > 1:
        return 'multiple_lines_hold'
    if not before:
        return 'original' if revision == 'original' else 'new_key'
    if not after:
        need(revision == 'replace', 'invalid removal')
        return 'removed_key'
    p, q = before[0], after[0]
    if any(p[k] != q[k] for k in ('issuer', 'class', 'share_type', 'put_call')):
        return 'identity_change_hold'
    if p == q:
        return 'unchanged'
    return 'amount_changed' if p['shares'] == q['shares'] else 'quantity_changed'


def history(chain):
    state, rows, events = {}, {}, []
    day = ''
    for i, d in enumerate(chain):
        a, rev = d['accession'], d['revision']
        need(d['filing_date'] > day and (rev == 'original') == (i == 0), 'chain')
        day = d['filing_date']
        block = defaultdict(list)
        for j, h in enumerate(d['holdings'], 1):
            key = (a, j)
            need(key not in rows, 'duplicate source key')
            rows[key] = h
            block[h['cusip']].append(key)
        keys = set(block)
        if rev == 'replace':
            keys.update(state)
        for c in sorted(keys):
            prev, now = state.get(c, []), block.get(c, [])
            label = classify([rows[k] for k in prev], [rows[k] for k in now], rev)
            events.append(dict(accession=a, cusip=c, event=label, before=prev, after=now))
        if rev == 'replace':
            state.clear()
        state.update(block)
    return rows, events, {k for group in state.values() for k in group}


def lineage(events):
    """Carry prior conflicts across exact re-filings, including duplicate groups."""
    result = {}
    for e in events:
        origins = set()
        for k in e['before']:
            origins.update(result[k])
        if e['event'].endswith('_hold'):
            origins.add((e['accession'], e['event']))
        for k in e['after']:
            need(k not in result, 'event reuse')
            result[k] = sorted(origins)
    return result


def match(d, h, r):
    need(len(r) == 16 and r[12:] == [None]*4, 'clock drift')
    need((r[0], r[2], r[3], r[6], *r[8:12]) ==
         ('cusip:'+h['cusip'], 'cik:'+d['cik'], d['manager_name'], d['accession'],
          d['filing_date'], d['source'], DATE, d['revision']), 'identity')
    need(h['share_type'] == 'SH' and not h['put_call'] and
         Decimal(r[4]) == Decimal(str(h['shares'])) and
         Decimal(r[5]) == Decimal(str(h['value_usd'])), 'economics')


def extract(root, flags, ids):
    meta = json.loads(read(root/'receipt.json', BASE))
    screens = json.loads(read(flags/'receipt.json', FLAGS))
    pending = {}
    for a, j, cik, sec, part, reason, pin in map(json.loads, read(
            flags/'keys.jsonl', screens['files']['keys.jsonl']).splitlines()):
        if cik in ids:
            need((a,j) not in pending, 'duplicate flag')
            pending[a,j] = (cik, sec, part, reason, pin)
    routes = read(root/'reporters.jsonl', meta['routing']['reporters.jsonl'])
    selected = {}
    seen = set()
    chunks = {}
    for cik, part, off, n, pin in map(json.loads, routes.splitlines()):
        if cik not in ids:
            continue
        need(cik not in seen, 'duplicate route')
        seen.add(cik)
        block = []
        for chunk in meta['parts'][part]['chunks']:
            start = chunk['offset']
            lo, hi = max(0,off-start), min(chunk['rows'],off+n-start)
            if hi <= lo:
                continue
            name = chunk['file']
            if name not in chunks:
                raw = gzip.decompress(read(root/name, chunk['sha256_gz']))
                need(digest(raw) == chunk['sha256_plain'], 'transport')
                chunks[name] = raw.splitlines(keepends=True)
            block.extend(chunks[name][lo:hi])
        need(len(block) == n and digest(b''.join(block)) == pin, 'reporter digest')
        for idx, b in enumerate(block):
            r = json.loads(b)
            key = tuple(r[6:8])
            need(r[2] == cik and key not in selected, 'route')
            flag = pending.pop(key, None)
            if flag:
                need(flag == (cik, r[0], part, flag[3], digest(b)), 'flag drift')
            selected[key] = dict(row=r, part=part, offset=off+idx,
                                 sha256=digest(b), flag=flag[3] if flag else None)
    need(seen == ids and not pending, 'coverage')
    return selected


def build(root, transport, flags, out):
    docs = load(root)
    chains = defaultdict(list)
    for d in docs.values():
        chains['cik:'+d['cik']].append(d)
    selected = extract(transport, flags, set(chains))
    rows, events, current = {}, [], set()
    for chain in chains.values():
        data, changes, keys = history(sorted(chain, key=lambda d: d['filing_date']))
        rows.update(data)
        events.extend(changes)
        current.update(keys)
    eligible = {k for k in current if not rows[k]['put_call'] and rows[k]['share_type']=='SH'}
    need(eligible == selected.keys(), 'current source key mismatch')
    by_acc = defaultdict(Counter)
    conflicts = Counter()
    ledger, reverse = [], []
    holds = lineage(events)
    for k, h in sorted(rows.items()):
        a, j = k
        if k in selected:
            item = selected[k]
            match(docs[a], h, item['row'])
            status = 'flag' if item['flag'] else 'unscreened_or_other'
            if holds[k]:
                conflicts[a] += 1
            reverse.append([item['row'][0], item['row'][2], a, j, item['sha256']])
        else:
            status = 'instrument_excluded' if k in current else 'superseded'
        by_acc[a][status] += 1
        ledger.append(dict(key=k, normalized=h, lineage_holds=holds[k], disposition=status, candidate=selected.get(k)))
    need(len(selected) == 2887 and sum(v['flag'] is not None and v['row'][11]!='original'
                                      for v in selected.values()) == 893, 'amendment denominator')
    filings = {}
    for a, d in docs.items():
        filings[a] = {k:v for k,v in d.items() if k!='holdings'}
        filings[a].update(counts=by_acc[a], current_lineage_hold_subset=conflicts[a],
                          events=Counter(e['event'] for e in events
                          if e['accession']==a), holdings_sha256=digest(encode(d['holdings'])))
    receipt = dict(domain='firm', period=DATE, normalized_set=SEAL, catalogue=CAT,
                   scope68=BASE, scope72=FLAGS, filings=filings, admitted=0,
                   production_approved=False, verified_public_clocks=0, files={},
                   anchors={s:[r[2:4] for r in sorted(reverse) if r[0]=='cusip:'+s]
                            for s in ANCHORS})
    out.mkdir()
    for name, entries in [('ledger', ledger), ('events', events), ('security', sorted(reverse))]:
        p = out/(name+'.jsonl')
        b = b''.join(map(encode, entries))
        p.write_bytes(b)
        receipt['files'][p.name] = digest(read(p, digest(b)))
    (out/'receipt.json').write_bytes(encode(receipt))


if __name__ == '__main__':
    build(*map(Path, sys.argv[1:]))
