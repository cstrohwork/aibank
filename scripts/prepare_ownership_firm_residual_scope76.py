"""Private 13F normalization remainder and separate whole-filing value veto.

Usage: script SCOPE75_HELPER INPUT SCOPE68_TRANSPORT SCOPE72_OUT SCOPE71_RECEIPT
              SCOPE75_FINAL RAW_RECEIPT NEW
INPUT contains pins.json, norm/ and the current market manifest.json.
"""
from collections import Counter, defaultdict
from hashlib import sha1, sha256
from pathlib import Path
from types import ModuleType
import gzip
import json
import re
import sys

HELPER = 'f092f2bd5e41331d875a09a389bfb2e78d20c6bd0e5a6817b3f45f7c5d25a438'
PINS = '3417d0056e76cd381aac40234c6aec09909a384803c5052dd88a44f5e8c1a635'
FIRST = '6f40415495a5a6acb149cfcb1a66ddc0886376065e1dd328fc572562a0bcb057'
SECOND = '506f410560bff0891f4dfa4e207aa9aefe12cb4f642fbd580e8c7ab236b0f711'
RAW = 'ed9aa90af7b876e4fd98e3c939adf77b65c9c8e73b9b8da77ad914f14573f469'
TARGET = '0000891943-26-000012'


def need(ok, why):
    if not ok:
        raise ValueError(why)


def helper(path):
    b = path.read_bytes()
    need(sha256(b).hexdigest()==HELPER,'helper pin')
    mod = ModuleType('scope75')
    exec(compile(b,str(path),'exec'),mod.__dict__)
    return mod


def partition(keys, old, middle, new):
    groups = [set(keys)&set(old),set(middle),set(new)]
    need([len(g) for g in groups]==[17,48,228] and
         set.union(*groups)==set(keys) and len(keys)==293,'partition')
    return groups


def cover(proof,ledger,reverse):
    need(proof['accession']==TARGET and proof['portfolio_date']=='2026-09-30'
         and proof['table_rows']==proof['matched_ordinals']==proof['cover_rows']==1119
         and proof['cover_value_literal']==1000*proof['table_value_literal']>0,'cover')
    selected = {j:(sec,cik,pin) for sec,cik,a,j,pin in reverse if a==TARGET}
    need(len(selected)==1119,'reverse')
    veto, amount = [], 0
    for a,j,c,issuer,cls,unit,opt,qty,usd,status,tags,pin in ledger:
        if a!=TARGET:
            continue
        need(selected.pop(j,None)==('cusip:'+c,'cik:'+proof['cik'],pin)
             and pin and status in ('flag','other_candidate'),'cover key')
        veto.append([a,j,c,pin,status=='flag',tags])
        amount += usd
    need(not selected and amount==proof['table_value_literal'] and
         sum(row[4] for row in veto)==1018,'filing totals')
    return veto


def option_review(h):
    return (not h['put_call'] and h['share_type']=='SH' and
            bool(re.search(r'\b(PUTS?|CALLS?|OPTIONS?)\b',h['class'].upper())))


def triage(tags):
    if 'different_class' in tags:
        return 'class_review'
    if 'different_issuer' in tags:
        return 'issuer_label_review'
    return 'other'


def identifier(h, candidate, status):
    if h['cusip']=='000000000':
        need(not candidate,'sentinel identity')
        if status=='unmatched_share_review':
            return 'sentinel_cusip'
    return status


def reconcile(mod,d,a,cik,i,block,pending):
    need(d['form']=='13F-HR' and d['accession']==a and
         cik=='cik:'+d['cik']=='cik:'+d['manager_cik'] and
         d['report_date']=='2026-09-30' and d['value_unit']=='USD','metadata')
    groups, matches = defaultdict(list), {}
    for raw in block:
        r = json.loads(raw)
        j = r[7]
        need(r[6]==a and 1<=j<=len(d['holdings']) and j not in matches,'key')
        h = d['holdings'][j-1]
        mod.match(d,h,r)
        digest = sha256(raw).hexdigest()
        flag = pending.pop((a,j),None)
        if flag:
            need(flag==(cik,r[0],i,'low_1000',digest),'flag')
        matches[j] = (digest,bool(flag))
        groups[h['cusip']].append(h)
    for j,h in enumerate(d['holdings'],1):
        pin,flagged = matches.get(j,(None,False))
        status = ('flag' if flagged else 'other_candidate') if pin else mod.reason(h)
        status = identifier(h,pin,status)
        tags = mod.holds(h,groups[h['cusip']]) if pin else []
        if pin and option_review(h):
            tags.append('option_text_blank_indicator')
        yield [a,j,h['cusip'],h['issuer'],h['class'],h['share_type'],h['put_call'],
               h['shares'],h['value_usd'],status,tags,pin]


def build(script,inp,root,flags,first,second,raw,out):
    mod = helper(script)
    def get(path,pin):
        return json.loads(mod.read(path,pin))
    def entries(path,pin):
        return map(json.loads,mod.read(path,pin).splitlines())
    meta=get(root/'receipt.json',mod.BASE)
    market=get(inp/'manifest.json',mod.MARKET)
    mod.validate(market,meta)
    screen=get(flags/'receipt.json',mod.FLAGS)
    old=get(first,FIRST)
    middle=get(second/'receipt.json',SECOND)
    source=get(raw,RAW)
    pins=get(inp/'pins.json',PINS)
    need(source['scope75_receipt']==SECOND and
         middle['scope68']==screen['scope68']==old['scope68']==mod.BASE,'parent')
    proof=source['source_filings'][TARGET]
    need(proof['normalized_git_blob']==middle['filings'][TARGET]['git_blob'],'source')
    veto=cover(proof,*(entries(second/f,middle['files'][f]) for f in ('ledger.jsonl','reverse.jsonl')))
    keys=list(entries(flags/'keys.jsonl',screen['files']['keys.jsonl']))
    counts=Counter(r[0] for r in keys)
    groups=partition(counts,old['normalized_checks'],middle['filings'],pins)
    need([sum(counts[k] for k in g) for g in groups]==[53342,51311,24281],'flags')
    pending={(a,j):(c,s,i,flag,pin) for a,j,c,s,i,flag,pin in keys if a in pins}
    ids={c:a for c,a,*_ in entries(flags/'accessions.jsonl',screen['files']['accessions.jsonl'])
         if a in pins}
    need(len(ids)==228 and len(pending)==24281,'input')
    ledger,reverse,conflicts,filings,totals,anchors=[],[],[],{},Counter(),defaultdict(Counter)
    for cik,i,block in mod.blocks(root,meta,ids):
        a=ids[cik]
        b=(inp/'norm'/(a+'.json.gz')).read_bytes()
        need(sha1(f'blob {len(b)}\0'.encode()+b).hexdigest()==pins[a] and a not in filings,'git')
        d=json.loads(gzip.decompress(b))
        stats=Counter()
        for row in reconcile(mod,d,a,cik,i,block,pending):
            ledger.append(row)
            _,j,c,issuer,cls,*_,status,tags,pin=row
            stats[status]+=1
            stats.update(tags)
            if pin:
                reverse.append(['cusip:'+c,cik,a,j,pin])
                if c in mod.ANCHORS:
                    anchors[c][status]+=1
                if triage(tags)!='other':
                    stats[triage(tags)]+=1
                    conflicts.append([a,j,cik,c,issuer,cls,tags,pin,status=='flag'])
        need(stats['flag']==counts[a],'per accession')
        filings[a]=dict(reporter=cik,source=d['source'],filing_date=d['filing_date'],
                        sha256=sha256(b).hexdigest(),git_blob=pins[a],counts=stats)
        totals.update(stats)
    need(not totals['unmatched_share_review'],'unclassified')
    need(not pending and len(filings)==228 and len(ledger)==54888 and len(reverse)==54346,'coverage')
    option_keys=[r for r in ledger if 'option_text_blank_indicator' in r[10]]
    receipt=dict(domain='firm',portfolio=meta['period'],market=mod.MARKET,source=market['source_revision'],
                 pins=PINS,scope68=mod.BASE,scope71=FIRST,scope72=mod.FLAGS,scope75=SECOND,raw=RAW,
                 filings=filings,counts=totals,anchors=anchors,cover_proof=proof,
                 cover_security_count=len({r[2] for r in veto}),files={},new_admissions=0,approved=False)
    out.mkdir()
    for name,rows in [('ledger',ledger),('reverse',sorted(reverse)),('conflicts',conflicts),
                      ('valuation_veto',veto),('option_review',option_keys)]:
        p=out/(name+'.jsonl')
        payload=b''.join(map(mod.line,rows))
        p.write_bytes(payload)
        receipt['files'][p.name]=sha256(payload).hexdigest()
        mod.read(p,receipt['files'][p.name])
    (out/'receipt.json').write_bytes(mod.line(receipt))


if __name__=='__main__':
    build(*map(Path,sys.argv[1:]))
