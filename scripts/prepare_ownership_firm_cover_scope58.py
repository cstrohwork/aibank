"""Bounded, offline firm 13F restatement evidence. No admission."""
from collections import Counter
from datetime import datetime
import gzip
import hashlib
import json
from pathlib import Path
import re
import sys
import xml.etree.ElementTree as ET

from zoneinfo import ZoneInfo

PERIOD = '2026-09-30'
COLUMNS = 'lane security_id issuer_name reporter_id reporter_name shares value_usd accession source_row filing_date source_url report_period'.split()


def need(ok, label):
    if not ok:
        raise ValueError(label)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def blob(data):
    return hashlib.sha1(b'blob %d\0' % len(data) + data).hexdigest()


def field(node, tag, fallback=None):
    matches = node.findall('.//{*}'+tag)
    if not matches and fallback is not None:
        return fallback
    item, = matches
    return item.text.strip()


def identifier(code):
    if re.fullmatch('[A-Z0-9]{8}[0-9]', code):
        digits = (str(int(v, 36) * (1 + i % 2)) for i, v in enumerate(code))
        if sum(int(d) for group in digits for d in group) % 10 == 0:
            return 'cusip:' + code
    return None


def filing(root, record, revision):
    acc = record['accession']
    cik = record['cik']
    raw = (root/(acc+'.txt.gz')).read_bytes()
    norm = (root/(acc+'.json.gz')).read_bytes()
    doc = json.loads(gzip.decompress(norm))
    data = gzip.decompress(raw)
    need(sha(data) == record['sha256'] and len(data) == record['raw_bytes'], 'native pin')
    day = record['filing_date']
    header, body = data.decode().split('</SEC-HEADER>')
    page, table = [ET.fromstring(s.strip()) for s in re.findall(r'<XML>(.*?)</XML>', body, re.S)]
    form = '13F-HR/A' if revision else '13F-HR'
    for tag, value in [('ACCESSION NUMBER', acc), ('CENTRAL INDEX KEY', cik),
                       ('CONFORMED SUBMISSION TYPE', form), ('CONFORMED PERIOD OF REPORT', '20260930'),
                       ('FILED AS OF DATE', day.replace('-', '')), ('EFFECTIVENESS DATE', day.replace('-', ''))]:
        need(re.findall(r'^\s*'+tag+r':\s*(\S+)\s*$', header, re.M) == [value], tag)
    stamp, = re.findall(r'<ACCEPTANCE-DATETIME>(\d{14})', header)
    accepted = datetime.strptime(stamp, '%Y%m%d%H%M%S').replace(tzinfo=ZoneInfo('America/New_York'))
    manager, = page.findall('.//{*}filingManager')
    need(accepted.date().isoformat() == day == doc['filing_date'] and not doc.get('accepted_at')
         and field(manager, 'name') == doc['manager_name'] and doc['source'] == record['source']
         and field(page, 'cik') == doc['manager_cik'] == cik == doc['cik']
         and field(page, 'submissionType') == doc['form'] == record['form'] == form
         and field(page, 'reportType') == '13F HOLDINGS REPORT'
         and field(page, 'otherIncludedManagersCount') == '0'
         and field(page, 'isConfidentialOmitted') == 'false'
         and field(page, 'periodOfReport') == field(page, 'reportCalendarOrQuarter') == '09-30-2026'
         and doc['report_date'] == PERIOD and doc['accession'] == acc and doc['value_unit'] == 'USD', 'cover')
    need(field(page, 'amendmentType', '') == doc['amendment_type'] == ('RESTATEMENT' if revision else '')
         and field(page, 'amendmentNo', '') == ('1' if revision else '')
         and field(page, 'isAmendment', 'false') == ('true' if revision else 'false'), 'revision')
    lines = {}
    for n, (x, h) in enumerate(zip(table, doc['holdings'], strict=True), 1):
        for tag, key in [('nameOfIssuer','issuer'), ('titleOfClass','class'), ('cusip','cusip'),
                         ('sshPrnamt','shares'), ('sshPrnamtType','share_type'), ('value','value_usd'),
                         ('putCall','put_call')]:
            need(field(x, tag, '') == str(h[key]), acc+' '+str(n)+' '+tag)
        votes = [int(field(x, k)) for k in ['Sole','Shared','None']]
        need(field(x, 'investmentDiscretion') == 'SOLE' and not x.findall('.//{*}otherManager')
             and h['share_type'] == 'SH' and h['put_call'] in ('','Call','Put')
             and int(h['shares']) == sum(votes) > 0 and h['value_usd'] > 0, 'attribution')
        key = h['cusip'], h['put_call']
        need(key not in lines, 'duplicate instrument')
        lines[key] = dict(h, votes=votes, discretion='SOLE', source_row=n, accession=acc,
                          security_id=identifier(h['cusip']))
    total = sum(x['value_usd'] for x in lines.values())
    count, usd = (int(field(page, t)) for t in ('tableEntryTotal','tableValueTotal'))
    need(((len(lines), total) == (count, usd)) == revision, 'unexpected cover reconciliation')
    return dict(accession=acc, source=record['source'], reporter_id='cik:'+cik, name=doc['manager_name'],
                number=field(page,'form13FFileNumber'), accepted=accepted.isoformat(), public=day,
                header_effective=day, portfolio=PERIOD, kind='replace' if revision else 'original',
                form=form, amendment_no=int(revision) or None, confidential_omitted=False,
                table_rows=len(lines), table_usd=total, cover_rows=count, cover_usd=usd,
                source_sha256=sha(data), member_sha256=sha(raw), normalized_blob=blob(norm)), lines


def event(a, b):
    if a is None:
        return 'new_in_table'
    if b is None:
        return 'removed_from_table'
    if any(a[k] != b[k] for k in ('issuer','class')):
        return 'attribute_conflict'
    if any(a[k] != b[k] for k in ('shares','value_usd')):
        return 'amended'
    return 'unchanged' if a['votes'] == b['votes'] else 'votes_changed'


def project(f, row):
    return dict(zip(COLUMNS, ('firm', row['security_id'], row['issuer'], f['reporter_id'], f['name'],
        str(int(row['shares']))+'.000000000000', str(row['value_usd'])+'.000000000000',
        f['accession'], row['source_row'], f['public'], f['source'], PERIOD), strict=True))


def census(path, screen, asset):
    import pyarrow as pa
    import pyarrow.compute as pc
    import pyarrow.parquet as pq
    with path.open('rb') as file:
        need(hashlib.file_digest(file, 'sha256').hexdigest() == asset['sha256'], 'market pin')
    ids = ['cik:'+c for c in screen]
    accs = [r['accession'] for pair in screen.values() for r in pair]
    count = 0
    for rows in pq.ParquetFile(path).iter_batches(columns=['lane','reporter_id','accession','report_period']):
        for i, value in [(0,'firm'), (3,PERIOD)]:
            need(pc.sum(pc.equal(rows.column(i), value)).as_py() == rows.num_rows, 'population')
        for i, keys in [(1,ids), (2,accs)]:
            need(not pc.any(pc.is_in(rows.column(i), value_set=pa.array(keys))).as_py(),
                 'collision')
        count += rows.num_rows
    need(count == asset['rows'], 'market count')
    return dict(rows=count, accession_or_reporter_matches=0, sha256=asset['sha256'])


def build(root, out, market=None):
    need(not out.exists(), 'immutable')
    path = Path(__file__).with_name('reconcile_us_snapshot.py')
    need(blob(path.read_bytes()) == '6d966351176e8e073542ab3e8e13b8b31b47a368', '593 pin')
    from reconcile_us_snapshot import resolve
    need(Path(sys.modules['reconcile_us_snapshot'].__file__).resolve() == path.resolve(), 'resolver')
    screen = (root/'screen.json').read_bytes()
    previous = (root/'previous.json').read_bytes()
    manifest = (root/'manifest.json').read_bytes()
    need(sha(screen) == '1810658bbedf071e2b608627481400d4b39e89e9bcbfbc43065a7e97ed5c0fed'
         and sha(previous) == 'f871697d3c0d4423f078ed93b22540da49bbb1148ebb9445ad370eb59247eb2e'
         and blob(manifest) == '53a0719b2bf99fa0ec87d10ce6b5ce833dc0bd18', 'checkpoint')
    need(sha(b''.join(p.read_bytes() for p in sorted(root.glob('*.gz')))) ==
         '9cd7994b685b87a91e8bc6d2922b0f57bcea57dd4aeb71b427478604ab5835a5', 'member pin')
    screen = json.loads(screen)
    asset = json.loads(manifest)['assets']['ownership-firm.parquet']
    scan = census(market, screen, asset) if market else None
    filings, lineage, review, holds, rollback = [], [], [], [], []
    for cik, pair in screen.items():
        (f, old), (g, new) = [filing(root, r, bool(i)) for i, r in enumerate(pair)]
        need(all(f[k] == g[k] for k in ['reporter_id','number','name','public'])
             and f['reporter_id'] == 'cik:'+cik and f['accepted'] < g['accepted'], 'identity/order')
        chain = [(r['accession'], r['public'], datetime.fromisoformat(r['accepted']).timestamp(),
                  r['kind']) for r in (f,g)]
        need(set(resolve([(a,d,None,k) for a,d,t,k in chain]).values()) == {'ambiguous_order'}
             and resolve(reversed(chain)) == {f['accession']:'superseded',g['accession']:'effective'}, 'order')
        for entry in (f,g):
            entry['without_acceptance'] = 'ambiguous_order'
            entry['order_only'] = resolve(chain)[entry['accession']]
        filings.extend([f,g])
        for key in sorted(old.keys() | new.keys()):
            a, b = old.get(key), new.get(key)
            kind = event(a,b)
            reason = ('absent_from_revision' if not b else 'invalid_identifier' if not b['security_id']
                      else 'option' if b['put_call'] else kind if kind in ('attribute_conflict','votes_changed','new_in_table')
                      else None)
            line = dict(portfolio=PERIOD, reporter_id=f['reporter_id'], original=a, restatement=b, event=kind,
                        changed_fields=[t for t in ('issuer','class','shares','value_usd','votes')
                                        if a and b and a[t] != b[t]],
                        first_public_candidate=(f if a else g)['public'] if not reason else None,
                        first_accession_candidate=(f if a else g)['accession'] if not reason else None,
                        latest_position_update_candidate=g['public'] if not reason and kind=='amended' else None,
                        position_effective=None, trade_date=None, admission=False, exception=reason)
            lineage.append(line)
            if a:
                holds.append([a['accession'],a['source_row'],'original_cover_mismatch'])
            if b and reason:
                holds.append([b['accession'],b['source_row'],reason])
            if not reason:
                row = project(g,b)
                review.append(row)
                rollback.append([g['accession'],b['source_row'],sha(json.dumps(row,sort_keys=True).encode())])
    prior = Counter((a,n) for a,n,status,_,errors in json.loads(previous)
                    if status=='hold_pair' and errors==['cover_count_value'])
    need(prior == Counter((a,n) for a,n,_ in holds+rollback) and len(prior)==993, 'partition')
    reporter = sorted(review, key=lambda x:(x['reporter_id'],x['source_row']))
    security = sorted(review, key=lambda x:(x['security_id'],x['reporter_id']))
    out.mkdir()
    hashes = {}
    for key, rows in dict(filings=filings, lineage=lineage, by_reporter=reporter, by_security=security,
                          exclusions=holds, rollback=rollback).items():
        data = b''.join((json.dumps(r, sort_keys=True, separators=(',',':'))+'\n').encode() for r in rows)
        (out/(key+'.jsonl')).write_bytes(data)
        hashes[key] = sha(data)
    def index(name):
        rows = list(map(json.loads,(out/(name+'.jsonl')).read_bytes().splitlines()))
        mapping = {(r['security_id'],r['reporter_id']):r for r in rows}
        need(len(mapping)==len(rows)==len(review), 'reciprocal cardinality')
        return mapping
    need(index('by_reporter')==index('by_security'), 'reciprocal mismatch')
    pilots = dict(AAPL='037833100',KDP='49271V100',NVDA='67066G104',SPGI='78409V104')
    days = sorted({x['public'] for x in filings} | {'2026-10-20', '2026-12-29'})
    receipt = dict(review_at_close={day:sum(r['filing_date']<=day for r in review) for day in days},
                   scan=scan, domain='firm', native=len(prior), review=len(review), admissions=0,
                   all_prior_holds_retained=True, exclusions=Counter(x[2] for x in holds), hashes=hashes,
                   events=Counter(x['event'] for x in lineage), review_by_reporter=Counter(x['reporter_id'] for x in review),
                   pilots={k:sum(r['security_id']=='cusip:'+v for r in review) for k,v in pilots.items()})
    (out/'receipt.json').write_text(json.dumps(receipt,sort_keys=True,indent=2)+'\n')


if __name__ == '__main__':
    build(*map(Path, sys.argv[1:]))
