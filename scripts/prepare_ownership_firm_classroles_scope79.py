"""Bounded 13F source reconciliation. No inferred owner, aggregation or admission.

Arguments: retained TAR, normalized gzip, Scope76/review, Scope78/out,
Scope68/transport, new private directory.
"""
from collections import Counter, defaultdict
from datetime import datetime
from decimal import Decimal
from hashlib import sha256
from pathlib import Path
from xml.etree import ElementTree as ET
import gzip
import json
import re
import sys
import tarfile

ACC = '0001193125-26-451241'
CIK = '0001692234'
REPORTER = 'cik:'+CIK
DATE = '2026-09-30'
FILED = '2026-11-06'
TAR = 'aab42f2b705f737bdedcf07f0eef3df2a76ba766328966ffe7645dc3081cb26f'
RAW = 'e2ece8cb5fac95bf1a9eb4fc45a754f9fbc29e6e539072b199b83fc3bd30087d'
BASE = 'fc7b70f48ad0342b1be63dec0684ebf1ca4fac889b98e704b929695d912ba2b5'
LEDGER = '48bd96b3ea167cb5709b58850cf9c914dbc0db6a1260d07ecdec60d8437ee190'
HOLDS = 'ddf593c5dcdeb688406d88ea581c6f14fd7b29621cf36cad7783989ebc9bd202'
AXES = ('security_id','reporter_id')


def need(ok, message):
    if not ok:
        raise ValueError(message)


def line(x):
    return (json.dumps(x,sort_keys=True,allow_nan=False,separators=(',',':'))+'\n').encode()


def read(p, digest):
    b = p.read_bytes()
    need(sha256(b).hexdigest()==digest,p.name)
    return b


def literal(node, path):
    found = node.findall('/'.join('{*}'+k for k in path.split('/')))
    need(len(found)<=1,'ambiguous '+path)
    return (found[0].text or '').strip() if found else ''


def references(value, managers):
    ids = [s.strip() for s in value.split(',')]
    need(len(ids)==len(set(ids)) and all(k in managers for k in ids),'manager references')
    return ids


def header(raw, name):
    h, = re.findall(rb'<SEC-HEADER>(.*?)</SEC-HEADER>',raw,re.S)
    value, = re.findall(r'^\s*'+re.escape(name)+r'[ \t]*(\S+)',h.decode('ascii'),re.M)
    return value


def original(path, source):
    member = f'history/raw/2026/{CIK}/{ACC}.txt.gz'
    with path.open('rb') as f:
        need(sha256(f.read()).hexdigest()==TAR,'shard')
        f.seek(0)
        with tarfile.open(fileobj=f,mode='r:') as t:
            need(t.getnames().count(member)==1 and t.getmember(member).isfile(),'member')
            entries = json.load(t.extractfile('MANIFEST.json'))
            need([x for x in entries if x['accession']==ACC]==[
                dict(accession=ACC,member=member,source=source,sha256=RAW)],'manifest')
            raw = gzip.decompress(t.extractfile(member).read())
    need(sha256(raw).hexdigest()==RAW and header(raw,'ACCESSION NUMBER:')==ACC
         and header(raw,'CENTRAL INDEX KEY:')==CIK and header(raw,'CONFORMED SUBMISSION TYPE:')=='13F-HR'
         and header(raw,'CONFORMED PERIOD OF REPORT:')=='20260930'
         and header(raw,'FILED AS OF DATE:')=='20261106','SEC header')
    accepted = header(raw,'<ACCEPTANCE-DATETIME>')
    datetime.strptime(accepted,'%Y%m%d%H%M%S')
    cover,table = [ET.fromstring(b) for b in re.findall(rb'<XML>\s*(.*?)\s*</XML>',raw,re.S)]
    need(literal(cover,'formData/coverPage/reportCalendarOrQuarter')=='09-30-2026'
         and literal(cover,'formData/coverPage/isAmendment')=='false'
         and literal(cover,'headerData/filerInfo/filer/credentials/cik')==CIK,'cover')
    managers = {}
    for m in cover.findall('.//{*}otherManager2'):
        seq = literal(m,'sequenceNumber')
        need(seq.isdigit() and seq not in managers,'manager sequence')
        managers[seq] = {k:literal(m,'otherManager/'+k) or None for k in
                         ('name','form13FFileNumber','crdNumber','secFileNumber','cik')}
    def summary(key):
        return int(literal(cover,'formData/summaryPage/'+key))
    rows = table.findall('{*}infoTable')
    need(len(managers)==summary('otherIncludedManagersCount') and len(rows)==summary('tableEntryTotal')
         and sum(int(literal(r,'value')) for r in rows)==summary('tableValueTotal'),'cover totals')
    return rows, managers, dict(accession=ACC,reporter_id=REPORTER,source=source,form='13F-HR',
        portfolio=DATE,filed_as_of=FILED,sec_acceptance_header=accepted,
        submission_effectiveness_header=header(raw,'EFFECTIVENESS DATE:'),
        first_position_public=None,latest_position_update=None,position_effective=None,trade_date=None,
        raw_sha256=RAW,shard_sha256=TAR,member=member,cover_value_literal=summary('tableValueTotal'))


def role(node, h, managers):
    fields = ('cusip','nameOfIssuer','titleOfClass','shrsOrPrnAmt/sshPrnamtType','putCall')
    need([literal(node,k) for k in fields]==[h[k] for k in ('cusip','issuer','class','share_type','put_call')]
         and Decimal(literal(node,'shrsOrPrnAmt/sshPrnamt'))==Decimal(h['shares'])
         and int(literal(node,'value'))==h['value_usd'],'normalized tuple')
    raw = literal(node,'otherManager')
    votes = [literal(node,'votingAuthority/'+k) for k in ('Sole','Shared','None')]
    return dict(discretion=literal(node,'investmentDiscretion'),manager_literal=raw,
                references=references(raw,managers),votes=votes,
                vote_difference=str(sum(map(Decimal,votes))-Decimal(h['shares'])))


def join(root, positions, holds):
    info = json.loads(read(root/'receipt.json',BASE))
    need(info['domain']=='firm' and info['period']==DATE,'scope')
    sizes = Counter()
    found, total = set(),0
    for part in info['parts']:
        offset = 0
        for chunk in part['chunks']:
            raw = gzip.decompress(read(root/chunk['file'],chunk['sha256_gz']))
            need(sha256(raw).hexdigest()==chunk['sha256_plain'] and offset==chunk['offset'],'stream')
            for b in raw.splitlines(keepends=True):
                offset += 1
                r = json.loads(b.decode())
                if r[6]==ACC or r[2]==REPORTER:
                    j = r[7]
                    need(r[6]==ACC and r[2]==REPORTER and j not in found and j in positions,'filing scope')
                    x = positions[j]
                    need(x['sha256']==sha256(b).hexdigest() and x['security_id']==r[0]
                         and r[8:12]==[FILED,x['source'],DATE,'original']
                         and Decimal(r[4])==Decimal(x['shares']) and Decimal(r[5])==x['value'],'line')
                    x['pages'] = [list(divmod(sizes[k],137)) for k in (r[0],r[2])]
                    if j in holds:
                        old = holds.pop(j)
                        need(old[2:5]==[r[2],r[0],x['sha256']] and [old[7],old[6]]==x['pages'],'hold drift')
                        x['prior_reasons'] = old[5]
                    found.add(j)
                sizes[r[0]] += 1
                sizes[r[2]] += 1
            need(offset==chunk['offset']+chunk['rows'],'offset')
        need(offset==part['rows'],'part')
        total += offset
    need(found==positions.keys() and not holds and total==3426412,'missing candidate')
    return sizes


def build(tar, norm, previous, gates, transport, dest):
    meta = json.loads(read(previous/'receipt.json',LEDGER))
    control = json.loads(read(gates/'receipt.json',HOLDS))
    def selected(folder, receipt, name, column=0):
        for b in read(folder/name,receipt['files'][name]).splitlines():
            r = json.loads(b)
            if r[column]==ACC:
                yield r
    filing = meta['filings'][ACC]
    d = json.loads(gzip.decompress(read(norm,filing['sha256'])))
    rows, managers, report = original(tar,filing['source'])
    need(d['cik']==CIK and d['accession']==ACC and d['report_date']==DATE and
         d['filing_date']==FILED and d['source']==report['source'],'source')
    reverse = {j:(sec,cik,pin) for sec,cik,a,j,pin in selected(previous,meta,'reverse.jsonl',2)}
    holds = {r[1]:r for r in selected(gates,control,'holds.jsonl')}
    keys, groups, roles, outside = {},defaultdict(list),Counter(),[]
    used = set()
    ledger = selected(previous,meta,'ledger.jsonl')
    for j,(node,h,entry) in enumerate(zip(rows,d['holdings'],ledger,strict=True),1):
        a,n,c,issuer,cls,unit,opt,shares,value,status,tags,pin = entry
        need(n==j and [c,issuer,cls,unit,opt,shares,value]==[h[k] for k in
             ('cusip','issuer','class','share_type','put_call','shares','value_usd')],'ledger tuple')
        attribution = role(node,h,managers)
        used.update(attribution['references'])
        roles[attribution['discretion']] += 1
        if not pin:
            need(j not in reverse and j not in holds and status in
                 ('outside_share_instrument','nonpositive_shares_or_negative_value'),'prior exclusion')
            outside.append([j,status,h,attribution])
            continue
        sec = 'cusip:'+c
        need(reverse.pop(j)==(sec,REPORTER,pin) and (j in holds)==(status=='flag'),'reverse key')
        keys[j] = dict(ordinal=j,security_id=sec,issuer=issuer,class_literal=cls,shares=shares,
                       unit=unit,put_call=opt,value=value,sha256=pin,attribution=attribution,
                       prior_reasons=[],source=d['source'],class_review='different_class' in tags)
        groups[sec].append(j)
    need(not reverse and len(keys)==23855,'coverage')
    sizes = join(transport,keys,holds)
    classes, kinds, references_by_class = {},Counter(),defaultdict(Counter)
    for sec,ordinals in sorted(groups.items()):
        members = [keys[j] for j in ordinals]
        labels = sorted({m['class_literal'] for m in members})
        need(all(m['class_review']==(len(labels)>1) for m in members),'class mismatch')
        if len(labels)<2:
            continue
        kinds[' / '.join(labels)] += 1
        for x in members:
            references_by_class[x['class_literal']][x['attribution']['manager_literal']] += 1
        classes[sec] = dict(labels=labels,ordinals=ordinals,route_rows=sizes[sec],
            security_pages=sorted({x['pages'][0][0] for x in members}),
            reporter_pages=sorted({x['pages'][1][0] for x in members}),
            distinct_role_sets=len({tuple(sorted(x['attribution']['references'])) for x in members}),
            before_paging='hold_class_and_manager_aggregation')
    need(sum(len(x['ordinals']) for x in classes.values())==634,'review denominator')
    cautions = defaultdict(list)
    deltas = Counter()
    for j,x in keys.items():
        delta = x['attribution']['vote_difference']
        reasons = []
        if Decimal(delta):
            deltas[delta] += 1
            reasons.append('voting_quantity_review')
        if x['class_review']:
            reasons.append('class_review')
        if reasons:
            for i,k in enumerate((x['security_id'],REPORTER)):
                cautions[k].append([j,x['pages'][i],reasons])
    routes = {k:dict(rows=sizes[k],before_paging=True,hits=sorted(v,key=lambda x:x[1]))
              for k,v in cautions.items()}
    files = {'review_routes.json':line(routes), 'keys.jsonl':b''.join(map(line,keys.values())), 'classes.json':line(classes),
             'managers.json':line(managers), 'outside.jsonl':b''.join(map(line,outside)),
             'reverse.jsonl':b''.join(line([k,j,keys[j]['sha256'],keys[j]['pages']])
                                      for k in sorted(groups) for j in groups[k])}
    report.update(scope76=LEDGER,scope78=HOLDS,transport=BASE,normalized=filing['sha256'],
        generation=control['generation'],manager_count=len(managers),unused=sorted(set(managers)-used),
        discretion=roles,vote_deltas=deltas,review_keys=len(cautions[REPORTER]),
        review_securities=len(routes)-1,all_rows=len(rows),candidate=len(keys),outside=Counter(x[1] for x in outside),
        multi_manager=sum(len(x['attribution']['references'])>1 for x in keys.values()),
        vote_differences=sum(Decimal(x['attribution']['vote_difference'])!=0 for x in keys.values()),
        class_groups=kinds,role_sets_by_class=references_by_class,
        prior_overlaps=sum(bool(x['prior_reasons']) and x['class_review'] for x in keys.values()),
        different_roles=sum(v['distinct_role_sets']>1 for v in classes.values()),
        security_first_page_misses=sum(0 not in v['security_pages'] for v in classes.values()),
        reporter_pages=sorted({p for v in classes.values() for p in v['reporter_pages']}),
        anchors={c:len(groups.get('cusip:'+c,[])) for c in ('037833100','67066G104','49271V100','78409V104')},
        approved=False,admitted=0,files={k:sha256(v).hexdigest() for k,v in files.items()})
    dest.mkdir(mode=0o700)
    for k,v in files.items():
        (dest/k).write_bytes(v)
    (dest/'receipt.json').write_bytes(line(report))
    print(sha256(line(report)).hexdigest())


if __name__=='__main__':
    build(*map(Path,sys.argv[1:]))
