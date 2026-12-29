"""Offline firm exception supplement. Never supply as a replacement manager-role list."""
import argparse
import ast
from collections import Counter, defaultdict
from datetime import date, datetime
from decimal import Decimal
from unittest.mock import Mock
import gzip
import hashlib
import json
from pathlib import Path
import re
from zoneinfo import ZoneInfo

PERIOD = '2026-09-30'
PINS = {
    '50.filings.gz': '07da1c6be304deed23ce20ace17d937396b0540b60797fd11af1fd60c3a07b0c',
    '51.filings.gz': '0bb71d8b260e698798870155192a22e880a0137329e6078203e6a18e8aac2de6',
    '50.rows.gz': 'd41ef9e1bfb565ee7039a8952761c2bc45447c74186fe2ae78ab4c581a7a54ca',
    '51.rows.gz': 'a10dd3d7924020ebef0b38a64a26a284fa1f46388c4643d526f19546aa31abab',
    'reconcile_us_snapshot.py': 'ae5f5751407b0015238d5148446497db935f4aab7402d7dee5a5c828d0b9544c',
    'ownership_store.py': '2c2dc94eb7a70e757519a4b55419e07976a8d6f6b206ef0a0871e9e616a6cfa5',
    'market.py': '828229fbfc17e68baf58196b35287577fc104d47d4ba22eaeda751ca2f18ee2a',
    'roles.json': '54a1063f7ff199fbf190708880b89f7e177966e3baf23dc727a81701035d35ff',
    'main-blobs.json': '4df24fdfee0181f6b2c45526363aec0ab05209031c60d2133256fd6b4ea047b2',
    'manifest.json': 'cc7f34de86f30fd11e882d313f02b27c636985246b207b40d759da3ff6c41d42',
    'current.json': '4aafc05e3b5204ab83f2389642c1ee7a4f3a1fc8b576894a32213281930d4763',
}
PILOTS = dict(AAPL='037833100', KDP='49271V100', NVDA='67066G104', SPGI='78409V104')


def need(ok, why):
    if not ok:
        raise ValueError(why)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def pinned(root, name):
    data = (root/name).read_bytes()
    need(sha(data) == PINS[name], name)
    return data


def reference(root, file, name):
    # Extract only the named, digest-pinned pure function. No DB imports or CLI.
    tree = ast.parse(pinned(root, file))
    node, = [x for x in tree.body if isinstance(x, ast.FunctionDef) and x.name == name]
    env = dict(defaultdict=defaultdict, json=json, hashlib=hashlib, re=re,
               ACC=re.compile(r'[0-9]{10}-[0-9]{2}-[0-9]{6}'))
    exec(compile(ast.Module([node], []), file, 'exec'), env)
    return env[name]


def identify(row):
    return row['accession'], row['source_row']


def unique(rows):
    index = {}
    for row in rows:
        key = identify(row)
        need(type(key[1]) is int and key[1] > 0 and key not in index, 'ordinal')
        index[key] = row
    return index


def compare(p, r):
    need(p['report_period'] == r['portfolio_date'] == PERIOD and p['lane'] == 'firm'
         and p['security_id'] == r['security_id_candidate']
         and p['filing_date'] == r['ledger_filing_date']
         and p['issuer_name'] == r['issuer']
         and all(p[k] == r[k] for k in ('source_url', 'reporter_id', 'accession'))
         and p['source_row'] == r['ordinal']
         and Decimal(p['shares']) == Decimal(r['quantity'])
         and Decimal(p['value_usd']) == Decimal(r['value_usd']), 'projection')


def scenario(before, after):
    if before == 'effective':
        need(after == before, 'unexpected state transition')
        return 'incremental_hold'
    if after == 'effective':
        need(before == 'ambiguous_order', 'unexpected unblocking')
        return 'preserve_hold_after_enrichment'
    return 'already_blocked'


def read_source(root, f, blobs):
    acc = f['accession']
    name = acc + '.json.gz'
    data = (root/'norm'/name).read_bytes()
    blob = hashlib.sha1(b'blob %d\0' % len(data) + data).hexdigest()
    need(blob == blobs[name] == f['normalized_blob'] and sha(data) == f['normalized_sha256'], 'normalized')
    doc = json.loads(gzip.decompress(data))
    need(doc['form'] == f['form'] and f['family'] == 'firm'
         and doc['accession'] == acc and doc['source'] == f['source_uri']
         and doc['report_date'] == f['portfolio_date'] == PERIOD
         and 'cik:' + doc['manager_cik'] == f['reporter_id']
         and not doc.get('accepted_at') and len(doc['holdings']) == f['source_rows'], 'metadata')
    raw = gzip.decompress((root/'raw'/(acc+'.txt.gz')).read_bytes())
    need(sha(raw) == f['source_sha256'], 'original')
    header = raw.split(b'</SEC-HEADER>', 1)[0]
    stamp, = re.findall(rb'<ACCEPTANCE-DATETIME>(\d{14})', header)
    day, = re.findall(rb'FILED AS OF DATE:\s*(\d{8})', header)
    instant = datetime.strptime(stamp.decode(), '%Y%m%d%H%M%S').replace(tzinfo=ZoneInfo('America/New_York'))
    filed = date.fromisoformat(day.decode()).isoformat()
    need(instant.isoformat() == f['accepted_at'] and filed == f.get('header_filed_as_of', f.get('public_filing_date')), 'header')
    return doc, instant.timestamp(), filed


def save(path, value):
    path.write_text(json.dumps(value, sort_keys=True, separators=(',', ':'))+'\n')
    return sha(path.read_bytes())


def build(root, out, parquet=None):
    manifest = json.loads(pinned(root, 'manifest.json'))
    blobs = json.loads(pinned(root, 'main-blobs.json'))
    roles = {f['accession'] for f in json.loads(pinned(root, 'roles.json'))['filings']}
    resolve = reference(root, 'reconcile_us_snapshot.py', 'resolve')
    kind = reference(root, 'ownership_store.py', 'revision_kind')
    reader = reference(root, 'market.py', 'read_firm_role_holds')
    filings, rows, chains = {}, [], defaultdict(list)
    for scope in ('50', '51'):
        def records(k):
            return map(json.loads, gzip.decompress(pinned(root, scope+'.'+k+'.gz')).splitlines())
        for f in records('filings'):
            a = f['accession']
            need(a not in roles and a not in filings, 'duplicate hold')
            doc, stamp, filed = read_source(root, f, blobs)
            chains[f['reporter_id']].append((a, doc['filing_date'], stamp, kind(doc)))
            filings[a] = dict(accession=a, normalized_archive_sha256=f['normalized_sha256'],
                source_rows=f['source_rows'], raw_source_sha256=f['source_sha256'],
                source_url=f['source_uri'], reporter_id=f['reporter_id'], source_scope=scope,
                revision=kind(doc), accepted_at=f['accepted_at'], header_filed_as_of=filed,
                knowledge_date=None if filed != doc['filing_date'] else filed,
                normalized_filing_date=doc['filing_date'], date_conflict=filed != doc['filing_date'],
                reporting_period=PERIOD, form=f['form'])
        rows.extend(records('rows'))
    for chain in chains.values():
        # Only change the acceptance field. Preserve disputed ledger dates for this sensitivity test.
        baseline = resolve([(a,d,None,k) for a,d,t,k in chain])
        enriched = resolve(chain)
        for a, state in baseline.items():
            filings[a].update(normalized_state=state, with_acceptance=enriched[a],
                              disposition=scenario(state, enriched[a]))
    current = json.loads(pinned(root, 'current.json'))
    asset = manifest['assets']['ownership-firm.parquet']
    if parquet:
        import pyarrow.parquet as pq
        with parquet.open('rb') as stream:
            need(hashlib.file_digest(stream, 'sha256').hexdigest() == asset['sha256'], 'parquet')
        table = pq.ParquetFile(parquet)
        need(table.metadata.num_rows == manifest['published']['firm']['position_rows'], 'denominator')
        selected = pq.read_table(parquet, filters=[('reporter_id','in',sorted(chains))])
        need(sorted(selected.to_pylist(), key=identify) == current, 'market drift')
    index = unique(current)
    rejected, counts, pilots = {}, Counter(), Counter()
    for r in rows:
        a, n = r['accession'], r['ordinal']
        f = filings[a]
        need(r['chain_holds'] and not r['canonical_eligible'] and r['reporter_id'] == f['reporter_id']
             and r['accepted_at'] == f['accepted_at'] and all(r[k] is None for k in
             ('effective_date','first_public_disclosure','latest_position_specific_update','trade_date')),
             'unsafe lineage')
        need((a,n) not in rejected and ((a,n) in index) == r['projected'], 'key mismatch')
        rejected[a,n] = dict(r, source_row=n, disposition=f['disposition'])
        if (a,n) in index:
            p = index[a,n]
            compare(p,r)
            counts[f['disposition']] += 1
            pilots.update(k for k,v in PILOTS.items() if p['security_id'] == 'cusip:'+v)
    need(set(rejected) == {(a,n) for a,f in filings.items() for n in range(1,f['source_rows']+1)}
         and set(index) <= set(rejected), 'incomplete ledger')
    for a,f in filings.items():
        f['projected_rows'] = sum(k[0] == a for k in index)
        f['holds'] = sorted({h for k,r in rejected.items() if k[0] == a for h in r['chain_holds']})
    need(counts == Counter(incremental_hold=515, preserve_hold_after_enrichment=180,
                           already_blocked=82), 'disposition drift')
    out.mkdir(exist_ok=False)
    evidence = save(out/'rejections.json', [rejected[k] for k in sorted(rejected)])
    # Separate review envelope. Never label an amendment ambiguity a manager attribution decision.
    supplement = dict(schema_version=1, report_period=PERIOD, archive_evidence_sha256=evidence,
                      purpose='firm amendment review only', production_approved=False,
                      existing_roles_sha256=PINS['roles.json'], filings=[filings[a] for a in sorted(filings)])
    # Exercise the schema only in memory. The saved envelope cannot replace the role list.
    payload = json.dumps(supplement, sort_keys=True).encode()
    holds, pin = reader(Mock(read_bytes=lambda: payload), sha(payload), date.fromisoformat(PERIOD))
    digest = save(out/'supplement.json', {'amendment_review_only': supplement})
    need(holds == {a:(f['normalized_archive_sha256'],f['source_rows']) for a,f in filings.items()}
         and evidence == pin, 'reader')
    hashes = {}
    for key in ('reporter_id', 'security_id'):
        view = [dict(p, disposition=filings[p['accession']]['disposition']) for p in current]
        view.sort(key=lambda p:(p[key], identify(p)))
        path = out/(key+'.json')
        hashes[key] = save(path, view)
        need(unique(json.loads(path.read_bytes())) == {k:dict(p, disposition=filings[k[0]]['disposition'])
             for k,p in index.items()}, 'reciprocal')
    return save(out/'receipt.json', dict(domain='firm', tag=manifest['tag'], parquet=asset['sha256'],
        population_scan=bool(parquet), projected_population=asset['rows'], projected=len(index),
        dispositions=counts, pilots={k:pilots[k] for k in PILOTS}, accepted=0, rejected=len(rows),
        reporters=len(chains), accessions=len(filings), existing_role_accessions=len(roles),
        supplement=digest, reciprocal=hashes, inputs=PINS, canonical_writes=0))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('input', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--parquet', type=Path)
    args = parser.parse_args()
    print(build(args.input, args.output, args.parquet))
