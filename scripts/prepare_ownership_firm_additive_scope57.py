"""Reconcile one pinned firm NEW HOLDINGS chain. Private evidence only."""
from collections import Counter
from datetime import datetime
import gzip
import hashlib
import json
from pathlib import Path
import re
import sys
import xml.etree.ElementTree as ET

CIK = '0001940272'
NAME = 'ADAR1 Capital Management, LLC'
ACC = [CIK+'-26-000033', CIK+'-26-000034']
DAY, PERIOD = '2026-11-16', '2026-09-30'
PINS = [
    ('e7c2589d668c65268572bc71833598406f39c99ccbf0bb21254acc5c35aa06ae',
     '6788bf08d8e5b479e3b585e984eca5338210af53'),
    ('6164fe69747ed7f7ee4aa0ff6d17b10717a1715aa1ef7e2de112f36c0b817307',
     '484ac96823375c82a968dc16a2ba073cdbf61a34')]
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


def filing(root, index, rows):
    acc = ACC[index]
    raw = (root/(acc+'.txt.gz')).read_bytes()
    norm = (root/(acc+'.json.gz')).read_bytes()
    need((sha(raw), blob(norm)) == PINS[index], 'input pin')
    doc = json.loads(gzip.decompress(norm))
    data = gzip.decompress(raw)
    header, body = data.decode().split('</SEC-HEADER>')
    page, table = [ET.fromstring(xml.strip()) for xml in re.findall(r'<XML>(.*?)</XML>', body, re.S)]
    form = ['13F-HR','13F-HR/A'][index]
    for tag, value in [('ACCESSION NUMBER',acc), ('CENTRAL INDEX KEY',CIK),
                       ('CONFORMED SUBMISSION TYPE',form), ('CONFORMED PERIOD OF REPORT','20260930'),
                       ('FILED AS OF DATE','20261116'), ('EFFECTIVENESS DATE','20261116')]:
        need(re.findall(r'^\s*'+tag+r':\s*(\S+)\s*$',header,re.M)==[value], tag)
    stamp, = re.findall(r'<ACCEPTANCE-DATETIME>(\d{14})',header)
    accepted = datetime.strptime(stamp+'-0500','%Y%m%d%H%M%S%z')
    manager, = page.findall('.//{*}filingManager')
    need(field(manager,'name')==doc['manager_name']==NAME and field(page,'cik')==doc['manager_cik']==CIK
         and field(page,'form13FFileNumber')=='028-23931' and field(page,'submissionType')==doc['form']==form
         and field(page,'reportType')=='13F HOLDINGS REPORT' and field(page,'otherIncludedManagersCount')=='0'
         and field(page,'periodOfReport')==field(page,'reportCalendarOrQuarter')=='09-30-2026'
         and doc['report_date']==PERIOD and doc['accession']==acc and doc['filing_date']==DAY
         and doc['value_unit']=='USD' and not doc.get('accepted_at'), 'cover')
    need(field(page,'amendmentType','')==doc['amendment_type']==['','NEW HOLDINGS'][index]
         and field(page,'amendmentNo','')==['','1'][index]
         and field(page,'isAmendment','false')==['false','true'][index], 'revision')
    confidential = field(page,'isConfidentialOmitted','unreported')
    need(confidential==['false','unreported'][index], 'confidential flag')
    need(len(rows)==int(field(page,'tableEntryTotal')) and
         sum(int(r['value_usd']) for r in rows)==int(field(page,'tableValueTotal')), 'totals')
    for n,(x,h,r) in enumerate(zip(table,doc['holdings'],rows,strict=True),1):
        need(r['ordinal']==n and r['accession']==acc and r['family']=='firm'
             and r['reporter_id_candidate']=='cik:'+CIK and r['source_sha256']==sha(data)
             and r['normalized_sha256']==sha(norm) and r['source_url']==doc['source']
             and r['accepted_at']==accepted.isoformat() and r['public_filing_date']==DAY
             and r['portfolio_date']==PERIOD and not r['holds'] and not r['pair_holds'], 'source')
        for tag,cache,key in [('nameOfIssuer','issuer','issuer'),('titleOfClass','class','class'),
                              ('cusip','cusip','cusip_reported'),('sshPrnamt','shares','quantity'),
                              ('sshPrnamtType','share_type','quantity_unit'),('value','value_usd','value_usd'),
                              ('putCall','put_call','put_call_reported')]:
            need(field(x,tag,'')==str(h[cache])==r[key],tag)
        c = h['cusip']
        need(re.fullmatch('[A-Z0-9]{8}[0-9]',c) and r['security_id_candidate']=='cusip:'+c and
             sum(sum(map(int,str(int(v,36)*(1+i%2)))) for i,v in enumerate(c))%10==0,'cusip')
        need(field(x,'investmentDiscretion')=='SOLE' and not x.findall('.//{*}otherManager')
             and r['put_call']==h['put_call'].upper() and int(h['shares'])>0,'role')
        votes = {k:[field(x,k)] for k in ['Sole','Shared','None']}
        need([votes]==r['voting_authority_reported'],'votes')
        if not h['put_call']:
            need(sum(int(v[0]) for v in votes.values())==int(h['shares']),'vote total')
    return dict(accession=acc, accepted_et=accepted.isoformat(), public_date=DAY,
                header_effectiveness=DAY, confidential_omitted=confidential,
                kind=['original','add'][index], rows=len(rows), usd=int(field(page,'tableValueTotal')),
                raw_sha256=sha(data), normalized_blob=blob(norm), member_sha256=sha(raw))


def classify(rows):
    seen, owners, result = set(), {}, []
    for r in rows:
        c, a = r['cusip_reported'], r['accession']
        need(owners.setdefault(c,a)==a, 'additive overlap')
        key = (c,r['put_call'])
        need(key not in seen, 'ambiguous instrument')
        seen.add(key)
        if r['put_call']:
            result.append('option')
        elif r['quantity_unit']!='SH':
            result.append('non_share')
        elif int(r['value_usd'])<=0:
            result.append('nonpositive_value')
        else:
            result.append('retained_original' if a==ACC[0] else 'new')
    return result


def build(root, out):
    path = Path(__file__).with_name('reconcile_us_snapshot.py')
    need(blob(path.read_bytes())=='6d966351176e8e073542ab3e8e13b8b31b47a368','593 pin')
    from reconcile_us_snapshot import resolve
    need(Path(sys.modules['reconcile_us_snapshot'].__file__).resolve()==path.resolve(),'resolver')
    witness = (root/'witness.json').read_bytes()
    need(sha(witness)=='23600865a2fc3cb23f1a8441ad577c4d594d7a7c8067dde28327b4f8381ca9b7','scope49')
    rows = json.loads(witness)
    filings = [filing(root,i,[r for r in rows if r['accession']==a]) for i,a in enumerate(ACC)]
    events = [(f['accession'],DAY,datetime.fromisoformat(f['accepted_et']).timestamp(),f['kind']) for f in filings]
    baseline = resolve([(a,d,None,k) for a,d,t,k in events])
    ordered = resolve(reversed(events))
    need(events[0][2]<events[1][2] and baseline==dict.fromkeys(ACC,'ambiguous_order')
         and ordered==dict.fromkeys(ACC,'effective'), 'ordering')
    ledger, review, holds, rollback = [], [], [], []
    for r,reason in zip(rows,classify(rows),strict=True):
        ok = reason in ('retained_original','new')
        a,n = r['accession'],r['ordinal']
        line = dict(accession=a, source_row=n, scope49=r['review_disposition'], evidence=reason,
                    first_public_candidate=DAY if ok else None, latest_position_update=None,
                    trade_date=None, position_effective=None, canonical_eligible=False,
                    source_key=r['security_id_candidate'], title=r['class'], put_call=r['put_call'],
                    unit=r['quantity_unit'], quantity=r['quantity'], value_usd=r['value_usd'])
        ledger.append(line)
        rollback.append([a,n,r['review_disposition'],r['review_event']])
        if not ok:
            holds.append(line)
            continue
        review.append(dict(zip(COLUMNS,('firm',line['source_key'],r['issuer'],'cik:'+CIK,NAME,
            str(int(r['quantity']))+'.000000000000',str(int(r['value_usd']))+'.000000000000',
            a,n,DAY,r['source_url'],PERIOD),strict=True)))
    security = sorted(review,key=lambda r:r['security_id'])
    reporter = sorted(review,key=lambda r:(r['reporter_id'],r['accession'],r['source_row']))
    need(len({r['security_id'] for r in review})==len(review)==261 and len(holds)==11,'partition')
    files = dict(ledger=ledger, holds=holds, by_security=security, by_reporter=reporter, rollback=rollback)
    out.mkdir()
    hashes = {}
    for name,records in files.items():
        data = b''.join((json.dumps(r,sort_keys=True,separators=(',',':'))+'\n').encode() for r in records)
        (out/(name+'.jsonl')).write_bytes(data)
        hashes[name] = sha(data)
    by_id = {r['security_id']:r for r in map(json.loads,(out/'by_security.jsonl').read_bytes().splitlines())}
    back = list(map(json.loads,(out/'by_reporter.jsonl').read_bytes().splitlines()))
    need(back==reporter and all(by_id[r['security_id']]==r for r in back),'reciprocal')
    pilots = dict(AAPL='037833100',KDP='49271V100',NVDA='67066G104',SPGI='78409V104')
    receipt = dict(firm_source_rows=len(rows),filings=filings,portfolio=PERIOD,baseline=baseline,
        native_order_only=ordered,admissions=0,review=len(review),held=len(holds),target_checked=False,
        dispositions=Counter(r['evidence'] for r in ledger),hashes=hashes,
        pilots={k:int('cusip:'+v in by_id) for k,v in pilots.items()},
        daily_review={d:sum(r['filing_date']<=d for r in back) for d in ('2026-11-15',DAY,'2026-12-29')},
        supersede_only=[r['source_row'] for r in ledger if r['scope49']!='current_review'
                        and r['evidence']=='retained_original'])
    (out/'receipt.json').write_text(json.dumps(receipt,sort_keys=True,indent=2)+'\n')


if __name__=='__main__':
    build(Path(sys.argv[1]),Path(sys.argv[2]))
