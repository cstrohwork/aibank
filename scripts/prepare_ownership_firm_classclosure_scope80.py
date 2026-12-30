"""Firm-only 13F ordinal reconciliation for the remaining Scope76 class groups.

Pass archive-state gzip, directory of retained TARs named by first eight
SHA256 characters, Scope76 root, Scope78/out, Scope79/final, Scope68/transport,
and a new private output directory. No admission or unit conversion.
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
DATE = '2026-09-30'
BASE = 'fc7b70f48ad0342b1be63dec0684ebf1ca4fac889b98e704b929695d912ba2b5'
LEDGER = '48bd96b3ea167cb5709b58850cf9c914dbc0db6a1260d07ecdec60d8437ee190'
HOLDS = 'ddf593c5dcdeb688406d88ea581c6f14fd7b29621cf36cad7783989ebc9bd202'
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


def header(raw, name):
    h, = re.findall(rb'<SEC-HEADER>(.*?)</SEC-HEADER>',raw,re.S)
    value, = re.findall(r'^\s*'+re.escape(name)+r'[ \t]*(\S+)',h.decode('ascii'),re.M)
    return value


ARCHIVE = 'd3d4004a0d0400c88fa98265300b18f5c6a7c7f859ae3b2df707c14483395516'
PREVIOUS = '4f497797007479777c24cc8762c9754081a0f622dfbfb49c423fcf3ed430f6ab'
TARGET = {'0001281761-26-000067', '0001642274-26-000008',
          '0001694126-26-000008', '0001940660-26-000005'}


def original(root, src, d):
    acc, cik, filed = d['accession'], d['cik'], d['filing_date']
    member = f'history/raw/2026/{cik}/{acc}.txt.gz'
    digest = src['release_asset_sha256']
    need(src['raw_file']==member and src['source']==d['source'] and
         src['form']==d['form']=='13F-HR' and src['filing_date']==filed and
         src['cik']==cik and src['accession']==acc,'archive index')
    path = root/(digest[:8]+'.tar')
    with path.open('rb') as f:
        need(sha256(f.read()).hexdigest()==digest,'shard')
        f.seek(0)
        with tarfile.open(fileobj=f, mode='r:') as t:
            for name in [member,'MANIFEST.json']:
                need(t.getnames().count(name)==1 and t.getmember(name).isfile(),'member')
            entries = json.load(t.extractfile('MANIFEST.json'))
            need([x for x in entries if x['accession']==acc]==[
                dict(accession=acc,member=member,source=d['source'],sha256=src['sha256'])],'manifest')
            raw = gzip.decompress(t.extractfile(member).read())
    need(sha256(raw).hexdigest()==src['sha256'] and header(raw,'ACCESSION NUMBER:')==acc
         and header(raw,'CENTRAL INDEX KEY:')==cik and header(raw,'CONFORMED SUBMISSION TYPE:')=='13F-HR'
         and header(raw,'CONFORMED PERIOD OF REPORT:')=='20260930'
         and header(raw,'FILED AS OF DATE:')==filed.replace('-',''),'SEC header')
    accepted = header(raw,'<ACCEPTANCE-DATETIME>')
    datetime.strptime(accepted,'%Y%m%d%H%M%S')
    cover,table = [ET.fromstring(b) for b in re.findall(rb'<XML>\s*(.*?)\s*</XML>',raw,re.S)]
    amendment = literal(cover,'formData/coverPage/isAmendment')
    need(literal(cover,'formData/coverPage/reportCalendarOrQuarter')=='09-30-2026'
         and amendment in ('','false') and literal(cover,'headerData/submissionType')=='13F-HR'
         and literal(cover,'formData/coverPage/reportType')=='13F HOLDINGS REPORT'
         and literal(cover,'headerData/filerInfo/filer/credentials/cik')==cik,'cover')
    managers = {}
    for m in cover.findall('.//{*}otherManager2'):
        seq = literal(m,'sequenceNumber')
        need(seq.isdigit() and seq not in managers,'manager sequence')
        managers[seq] = {k:literal(m,'otherManager/'+k) or None for k in
                         ('name','form13FFileNumber','crdNumber','secFileNumber','cik')}
    def summary(key):
        return int(literal(cover,'formData/summaryPage/'+key))
    rows = table.findall('{*}infoTable')
    need(len(managers)==summary('otherIncludedManagersCount') and len(rows)==summary('tableEntryTotal'),
         'cover count')
    total = sum(int(literal(r,'value')) for r in rows)
    value = summary('tableValueTotal')
    return rows, dict(source=d['source'],form=d['form'],portfolio=DATE,filed=filed,
        accepted_header=accepted,amendment_element=amendment or None,selection='original',
        submission_effectiveness_header=header(raw,'EFFECTIVENESS DATE:'),
        first_position_public=None,latest_position_update=None,position_effective=None,trade_date=None,
        raw_sha256=src['sha256'],shard_sha256=digest,shard=src['release_asset_url'],member=member,
        managers=managers,rows=len(rows),cover_literal=value,table_literal=total,cover_hold=value!=total)


def manager_ref(raw, managers):
    if raw in ('','NONE'):
        return None
    matches = [k for k,x in managers.items() if x['form13FFileNumber']==raw]
    need(len(matches)==1,'nonunique cover file number')
    return matches[0]


def role(node, h, managers):
    fields = ('cusip','nameOfIssuer','titleOfClass','shrsOrPrnAmt/sshPrnamtType','putCall')
    need([literal(node,k) for k in fields]==[h[k] for k in ('cusip','issuer','class','share_type','put_call')]
         and Decimal(literal(node,'shrsOrPrnAmt/sshPrnamt'))==Decimal(h['shares'])
         and int(literal(node,'value'))==h['value_usd'],'normalized tuple')
    raw = literal(node,'otherManager')
    votes = [literal(node,'votingAuthority/'+k) for k in ('Sole','Shared','None')]
    return dict(discretion=literal(node,'investmentDiscretion'),manager_literal=raw,
                file_number_match=manager_ref(raw,managers),votes=votes,
                vote_difference=str(sum(map(Decimal,votes))-Decimal(h['shares'])))


def reconcile(root, keys, holds, reporters):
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
                if r[6] in TARGET or r[2] in reporters:
                    k = (r[6],r[7])
                    need(k in keys and k not in found,'filing scope')
                    x = keys[k]
                    need(x['sha256']==sha256(b).hexdigest() and [r[0],r[2]]==[x['security'],x['reporter']]
                         and r[8:12]==[x['filed'],x['source'],DATE,'original']
                         and Decimal(r[4])==Decimal(x['shares']) and Decimal(r[5])==x['value'],'line')
                    x['pages'] = [list(divmod(sizes[s],137)) for s in (r[0],r[2])]
                    if k in holds:
                        old = holds.pop(k)
                        need(old[2:5]==[r[2],r[0],x['sha256']] and [old[7],old[6]]==x['pages'],'hold drift')
                        x['prior'] = old[5]
                    found.add(k)
                sizes[r[0]] += 1
                sizes[r[2]] += 1
            need(offset==chunk['offset']+chunk['rows'],'offset')
        need(offset==part['rows'],'part')
        total += offset
    need(found==keys.keys() and not holds and total==3426412,'missing candidate')
    return sizes


def build(archive, shards, previous, gates, russell, transport, dest):
    registry = json.loads(gzip.decompress(read(archive,ARCHIVE)))
    sources = {a:registry[a] for a in TARGET}
    del registry
    review = previous/'review'
    meta = json.loads(read(review/'receipt.json',LEDGER))
    control = json.loads(read(gates/'receipt.json',HOLDS))
    prior = json.loads(read(russell/'receipt.json',PREVIOUS))
    need(prior['generation']==control['generation'],'generation')
    def entries(root, manifest, filename):
        return map(json.loads,read(root/filename,manifest['files'][filename]).splitlines())
    conflicts = {(a,j):pin for a,j,_,_,_,_,tags,pin,_ in entries(review,meta,'conflicts.jsonl')
                 if 'different_class' in tags}
    for x in entries(russell,prior,'keys.jsonl'):
        if x['class_review']:
            need(conflicts.pop((prior['accession'],x['ordinal']))==x['sha256'],'Scope79 pin')
    need(len(conflicts)==19 and {k[0] for k in conflicts}==TARGET,'remaining cohort')
    reverse = {(a,j):(sec,cik,pin) for sec,cik,a,j,pin in entries(review,meta,'reverse.jsonl') if a in TARGET}
    holds = {(r[0],r[1]):r for r in entries(gates,control,'holds.jsonl') if r[0] in TARGET}
    ledgers = defaultdict(list)
    for r in entries(review,meta,'ledger.jsonl'):
        if r[0] in TARGET:
            ledgers[r[0]].append(r)
    reports, keys, outside, groups = {},{},[],defaultdict(list)
    for acc in sorted(TARGET):
        f = meta['filings'][acc]
        d = json.loads(gzip.decompress(read(previous/'norm'/(acc+'.json.gz'),f['sha256'])))
        reporter = f['reporter']
        need(d['accession']==acc and 'cik:'+d['cik']==reporter and d['report_date']==DATE and
             d['source']==f['source'] and d['filing_date']==f['filing_date'],'source')
        rows, doc = original(shards,sources[acc],d)
        doc.update(normalized=f['sha256'],reporter=reporter,git_blob=f['git_blob'])
        reports[acc] = doc
        for j,(node,h,entry) in enumerate(zip(rows,d['holdings'],ledgers[acc],strict=True),1):
            a,n,c,issuer,cls,unit,opt,shares,value,status,tags,pin = entry
            need(n==j and [c,issuer,cls,unit,opt,shares,value]==[h[k] for k in
                 ('cusip','issuer','class','share_type','put_call','shares','value_usd')],'ledger tuple')
            attribution = role(node,h,doc['managers'])
            k = (a,j)
            if not pin:
                need(k not in reverse and k not in holds and status in
                     ('invalid_cusip','nonpositive_shares_or_negative_value'),'prior exclusion')
                outside.append([a,j,status,h,attribution])
                continue
            sec = 'cusip:'+c
            need(reverse.pop(k)==(sec,reporter,pin) and (k in holds)==(status=='flag'),'reverse key')
            keys[k] = dict(accession=a,ordinal=j,reporter=reporter,security=sec,issuer=issuer,
                class_literal=cls,shares=shares,unit=unit,put_call=opt,value=value,sha256=pin,
                role=attribution,prior=[],source=d['source'],filed=d['filing_date'],tags=tags)
            groups[a,sec].append(k)
    need(not reverse and len(keys)==1600,'coverage')
    sizes = reconcile(transport,keys,holds,{r['reporter'] for r in reports.values()})
    routes, classes = defaultdict(list),[]
    for (a,sec),members in groups.items():
        labels = sorted({keys[k]['class_literal'] for k in members})
        if len(labels)>1:
            classes.append([a,sec,labels,[k[1] for k in members]])
        for k in members:
            x = keys[k]
            need((len(labels)>1)==(k in conflicts)==('different_class' in x['tags']),'class')
            reasons = set(x['prior'])
            if len(labels)>1:
                need(conflicts.pop(k)==x['sha256'],'conflict pin')
                reasons.add('class_review')
            if reports[a]['cover_hold']:
                reasons.add('cover_literal_mismatch')
            if Decimal(x['role']['vote_difference']):
                reasons.add('vote_quantity_mismatch')
            need(('option_text_blank_indicator' in x['tags'])==('instrument_review' in reasons),'option veto')
            x['review'] = sorted(reasons)
            if reasons:
                for axis,route in enumerate([sec,x['reporter']]):
                    routes[route].append([a,k[1],x['pages'][axis],x['review']])
    need(not conflicts,'unmatched classes')
    paths = {k:dict(rows=sizes[k],before_paging=True,hits=sorted(v,key=lambda z:z[2])) for k,v in routes.items()}
    files = {'routes.json':line(paths),'keys.jsonl':b''.join(map(line,keys.values())),
             'classes.json':line(classes),'outside.jsonl':b''.join(map(line,outside)),
             'reverse.jsonl':b''.join(line(r) for r in sorted([x['security'],x['reporter'],a,j,x['sha256'],x['pages']]
                                                          for (a,j),x in keys.items()))}
    for a,doc in reports.items():
        xs = [x for (acc,j),x in keys.items() if a==acc]
        doc.update(candidate=len(xs),prior=sum(bool(x['prior']) for x in xs),
                   manager_literals=Counter(x['role']['manager_literal'] for x in xs),
                   sole_equals_literal_value=sum(Decimal(x['role']['votes'][0])==x['value'] for x in xs),
                   reasons=Counter(reason for x in xs for reason in x['review']),
                   added=sum(bool(x['review']) and not x['prior'] for x in xs))
    report = dict(generation=control['generation'],domain='firm',scope76=LEDGER,scope78=HOLDS,scope79=PREVIOUS,
        archive=ARCHIVE,transport=BASE,filings=reports,candidate=len(keys),outside=Counter(x[2] for x in outside),
        class_groups=len(classes),class_rows=sum(len(r[3]) for r in classes),review=sum(bool(x['review']) for x in keys.values()),
        security_routes=len(paths)-len(reports),admitted=0,approved=False,files={k:sha256(v).hexdigest() for k,v in files.items()})
    dest.mkdir(mode=0o700)
    for k,v in files.items():
        (dest/k).write_bytes(v)
    (dest/'receipt.json').write_bytes(line(report))
    print(sha256(line(report)).hexdigest())


if __name__=='__main__':
    build(*map(Path,sys.argv[1:]))
