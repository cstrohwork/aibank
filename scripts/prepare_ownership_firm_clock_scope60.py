"""One firm clock-only review delta on sealed scope59. No database mutation."""
import csv
from decimal import Decimal

if __package__:
    from . import prepare_ownership_firm_seal_scope59 as seal
else:
    import prepare_ownership_firm_seal_scope59 as seal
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


def filing(root, record):
    acc = record['accession']
    cik = record['cik']
    raw = (root/(acc+'.txt.gz')).read_bytes()
    need(sha(raw)=='be5931f33011b4bac904c1e1a30971debf86f2acdf60b6f76e7486fc1a669f71', 'member')
    norm = (root/(acc+'.json.gz')).read_bytes()
    doc = json.loads(gzip.decompress(norm))
    data = gzip.decompress(raw)
    need(sha(data) == record['sha256'] and len(data) == record['raw_bytes'], 'native pin')
    day = record['filing_date']
    header, body = data.decode().split('</SEC-HEADER>')
    page, table = [ET.fromstring(s.strip()) for s in re.findall(r'<XML>(.*?)</XML>', body, re.S)]
    form = '13F-HR'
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
    need(field(page, 'amendmentType', '') == doc['amendment_type'] == ''
         and field(page, 'amendmentNo', '') == ''
         and field(page, 'isAmendment', 'false') == 'false', 'revision')
    lines = {}
    for n, (x, h) in enumerate(zip(table, doc['holdings'], strict=True), 1):
        for tag, key in [('nameOfIssuer','issuer'), ('titleOfClass','class'), ('cusip','cusip'),
                         ('sshPrnamt','shares'), ('sshPrnamtType','share_type'), ('value','value_usd'),
                         ('putCall','put_call')]:
            native = field(x, tag, '')
            if tag == 'cusip':
                h['raw_cusip'] = native
                need(native.isascii(), 'non-ASCII')
                native = native.upper()
            need(native == str(h[key]), acc+' '+str(n)+' '+tag)
        votes = [int(field(x, k)) for k in ['Sole','Shared','None']]
        need(field(x, 'investmentDiscretion') == 'SOLE' and not x.findall('.//{*}otherManager')
             and h['share_type'] == 'SH' and h['put_call'] in ('','Call','Put')
             and votes == [0,0,0] and int(h['shares']) > 0 and h['value_usd'] > 0, 'attribution')
        h.pop('value_thousands', None)  # legacy field contains USD
        key = h['cusip'].upper(), h['put_call']
        need(key not in lines, 'duplicate instrument')
        lines[key] = dict(h, votes=votes, discretion='SOLE', source_row=n, accession=acc,
                          security_id=identifier(h['cusip'].upper()))
    total = sum(x['value_usd'] for x in lines.values())
    count, usd = (int(field(page, t)) for t in ('tableEntryTotal','tableValueTotal'))
    need((len(lines), total) == (count, usd) == (97, 243115155), 'unexpected cover reconciliation')
    return dict(accession=acc, source=record['source'], reporter_id='cik:'+cik, name=doc['manager_name'],
                number=field(page,'form13FFileNumber'), accepted=accepted.isoformat(), public=day,
                header_effective=day, portfolio=PERIOD, kind='original',
                form=form, amendment_no=None, confidential_omitted=False,
                table_rows=len(lines), table_usd=total, cover_rows=count, cover_usd=usd,
                source_sha256=sha(data), member_sha256=sha(raw), normalized_blob=blob(norm)), lines


ACC = '0001509550-26-000013'
CIK = '0001509550'
DAY = '2026-12-28'
MARKET = '62c2ca2b4d48ff81fef176790933c56368db4db2dcb8619f1909de70f077409c'
STATE = '99239ff9bd2ef3822e607391b9b3e50ebe244690cecfa0f5d98baf262b9c6332'
CHAIN = '8934a7ebd679e403223fe41783a15120691e48c48448190ebcbb9fc77671c537'


def extract(state):
    seal.pin(state, STATE)
    with gzip.open(state) as f:
        records = json.load(f)
    chain = {k:r for k,r in records.items() if r.get('cik') == CIK
             and r.get('form','').startswith('13F')}
    data = json.dumps(chain, sort_keys=True).encode()
    need(sha(data) == CHAIN, 'chain pin')
    return data


def check_chain(root):
    seal.pin(root/'chain.json', CHAIN)
    chain = json.loads((root/'chain.json').read_bytes())
    observed = []
    for a,r in chain.items():
        data = (root/(a+'.json.gz')).read_bytes()
        doc = json.loads(gzip.decompress(data))
        need(r['status']=='archived' and doc['manager_cik']==CIK==doc['cik']
             and a==doc['accession']==r['accession'] and doc['form']==r['form']=='13F-HR'
             and doc['filing_date']==r['filing_date'] and not doc['amendment_type'], 'chain')
        observed.append([a,doc['report_date'],blob(data)])
    need(sorted(d for _,d,_ in observed)==['2025-09-30','2025-12-31','2026-03-31',
                                         '2026-06-30',PERIOD], 'vintage conflict')
    need([x[2] for x in observed] == ['8507a3893b567b357ae9606875e858838dbe0779', '54867774a23133b55057423c9cf8b0e88d61e95b', 'b8e264c85e1474a4c62a4cff810c1bcdc07c7426', '2f62774114dbbd7106da0036cba195184f2bea33', '266d6dc6ad0ed1fda4e839829dd13676eca247ff'], 'normalized pins')
    return chain[ACC], observed


def match(row, h, info):
    sid, issuer, reporter, name, shares, usd, acc, n, filed, url, period = row
    need(acc == ACC and type(n) is int and n == h['source_row'], 'source key')
    need(reporter == info['reporter_id'] == 'cik:'+CIK and name == info['name']
         and filed == info['public'] == DAY and url == info['source'] and period == PERIOD,
         'reporter or date')
    need(sid and sid == h['security_id'] and issuer == h['issuer'] and h['class']
         and not h['put_call'] and Decimal(shares)==Decimal(h['shares'])
         and Decimal(usd)==h['value_usd'], 'instrument or economics')
    return dict(domain='firm', accession=acc, source_row=n, reporter_id=reporter, security_id=sid,
                portfolio_date=period, filing_date=filed, position_first_public_filed_on=filed,
                position_latest_public_update_on=None, sec_accepted_at=info['accepted'],
                raw_sha256=info['source_sha256'])


def read_market(market):
    import duckdb
    seal.pin(market, MARKET)
    rel = duckdb.read_parquet(str(market))
    need(rel.columns == COLUMNS, 'schema')
    return rel.filter(f"accession='{ACC}' OR reporter_id='cik:{CIK}'").order('source_row').fetchall()


def prepare(root, market, out):
    record, chain = check_chain(root)
    info, lines = filing(root, record)
    need(info['accepted']=='2026-12-28T12:12:20-05:00', 'acceptance')
    variance = root/'firm-checkpoint-variance.tsv.gz'
    seal.pin(variance, seal.PINS[variance.name])
    with gzip.open(variance,'rt') as f:
        held = list(csv.DictReader(f,delimiter='\t'))
    need(len(held)==9294 and all(h['accession']!=ACC for h in held), 'hold')
    records = seal.reference(root,'all')
    before, = [r for r in records if r[0]==ACC or r[1]=='cik:'+CIK]
    need(before[:6]==(ACC,'cik:'+CIK,DAY,'original',97,0), 'prior')
    old, new, clocks = [], [], []
    for row,h in zip(read_market(market),lines.values(),strict=True):
        need(row[0]=='firm', 'domain')
        c = match(row[1:], h, info)
        clocks.append(c)
        base = row[1:]+('original',)
        old.append(base+seal.NULLS)
        new.append(base+(DAY,None,c['sec_accepted_at'],c['raw_sha256']))
    seal.compare(old,[before])
    after, = seal.leaves(new)
    need(after[4:6]==(97,97), 'incomplete')
    window, window_rows = next((i,w) for i,w in enumerate(seal.windows(records),1) if before in w)
    successor = [after if r==before else r for r in window_rows]
    def encode(rows):
        return b''.join(map(seal.line,rows))
    files = {'disclosure.jsonl':encode(clocks), 'original.jsonl':encode(lines.values()),
             'prior.jsonl':encode(old), 'proposed.jsonl':encode(new),
             'issuer.jsonl':encode(sorted(new,key=lambda r:(r[0],r[2],r[6],r[7]))),
             'attribution_holds.jsonl':encode(dict(accession=ACC, source_row=h['source_row'],
                 reason='zero_voting_authority_positive_shares', votes=h['votes'], shares=h['shares'])
                 for h in lines.values())}
    receipt = dict(domain='firm', prior_reference=seal.TARGET, source=info, state=STATE,
                   chain=chain, market=MARKET, scope59=seal.RECEIPT, window=window,
                   window_before=sha(encode(window_rows)), window_after=sha(encode(successor)),
                   before=before, after=after, native=97, clock_candidates=97, clock_mismatches=0,
                   held_for_attribution=97, admitted=0,
                   prior_unclocked=3426626, if_accepted_unclocked=3426529,
                   position_effective_on=None, trade_date=None,
                   files={k:sha(v) for k,v in files.items()})
    out.mkdir()
    for k,v in files.items():
        (out/k).write_bytes(v)
    (out/'receipt.json').write_bytes(seal.line(receipt))
    print(sha(seal.line(receipt)))


if __name__=='__main__':
    if sys.argv[1]=='extract':
        sys.stdout.buffer.write(extract(Path(sys.argv[2])))
    else:
        prepare(*map(Path,sys.argv[1:]))
