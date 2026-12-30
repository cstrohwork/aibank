"""Private Sep30 13F complement to Scope69. No staging or admission.

python -m scripts.prepare_ownership_firm_overlap_scope70 build INPUT SCOPE68_TRANSPORT DEST
python -m scripts.prepare_ownership_firm_overlap_scope70 check DEST PIN BINDING < replies.jsonl
"""
from collections import Counter, defaultdict
from decimal import Decimal
from pathlib import Path
import gzip
import json
import sys

from scripts.build_identity_master import cusip_valid
from scripts import prepare_ownership_firm_challenge_scope69 as c
from scripts.prepare_ownership_firm_challenge_scope69 import digest, line, need, pinned, strict

BUNDLE = '9e5a3bcf3a6bfad38badd4247abc0b52b828eae356e8c7ac48ec18fdeb4d8b2d'
PRIOR = '44448d2da929c54638413851440b224c5b3fb58ae740939d13b271ae7c49ad4f'
CONTROLS = '1cdc0b033ab3629e04672892871ec507b61a83f65bf5abd7ea303def8cb5cd3d'
MARKET = 'cc7f34de86f30fd11e882d313f02b27c636985246b207b40d759da3ff6c41d42'
PERIOD = '2026-09-30'
OVERLAP = 'ambiguous_additive_overlap'


def sources(root):
    blobs = {p.name:p.read_bytes() for p in sorted((root/'normalized').glob('*.json.gz'))}
    seal = ''.join(f'{digest(b)}  input/normalized/{name}\n' for name,b in blobs.items())
    need(len(blobs) == 42 and digest(seal.encode()) == BUNDLE, 'source drift')
    groups = defaultdict(dict)
    for name,raw in blobs.items():
        d = strict(gzip.decompress(raw))
        a, manager = d['accession'], d['manager_cik']
        need(name == a+'.json.gz' and manager == d['cik'] and d['report_date'] == PERIOD
             and d['value_unit'] == 'USD' and d['source'] ==
             f'https://www.sec.gov/Archives/edgar/data/{int(manager)}/{a}.txt', 'identity')
        leg = {('13F-HR',''):'original',('13F-HR/A','NEW HOLDINGS'):'add'}[
            d['form'],d['amendment_type']]
        group = groups['cik:'+manager]
        need(leg not in group, 'competing revision')
        group[leg] = d
    need(len(groups) == 21, 'chain count')
    return groups


def eligibility(h):
    if not cusip_valid(h['cusip']) or h['cusip'] == '000000000':
        return 'unresolved_security_identifier'
    if h['share_type'] != 'SH' or h['put_call']:
        return 'ineligible_instrument'
    q,v = Decimal(h['shares']),Decimal(str(h['value_usd']))
    need(q.is_finite() and v.is_finite() and q > 0 and v >= 0, 'unexpected economics')
    return (h['cusip'],h['class'].strip().upper(),q,v)


def classify(group):
    need(set(group) == {'original','add'} and PERIOD < group['original']['filing_date']
         < group['add']['filing_date'] <= '2026-12-29', 'incomplete or unordered')
    index = defaultdict(lambda: defaultdict(list))
    for leg,d in group.items():
        for n,h in enumerate(d['holdings'],1):
            key = eligibility(h)
            if isinstance(key,tuple):
                index[key][leg].append(n)
    for leg,d in group.items():
        other = 'original' if leg == 'add' else 'add'
        for n,h in enumerate(d['holdings'],1):
            key = eligibility(h)
            partner = None
            if isinstance(key,str):
                reason = key
            elif other in index[key]:
                need(len(index[key][leg]) == len(index[key][other]) == 1, 'ambiguous pairing')
                peer = index[key][other][0]
                partner = [group[other]['accession'],peer,
                           group[other]['holdings'][peer-1]['issuer'] == h['issuer']]
                reason = OVERLAP
            else:
                reason = 'published'
            yield leg,d,n,h,reason,partner,index[key][leg] if isinstance(key,tuple) else []


def selected(root,info,reporters,accessions):
    rows = {}
    count = 0
    for part in info['parts']:
        for chunk in part['chunks']:
            raw = gzip.decompress(pinned(root/chunk['file'],chunk['sha256_gz']))
            need(digest(raw) == chunk['sha256_plain'], 'plain stream')
            for record in raw.splitlines():
                count += 1
                r = json.loads(record)
                if r[2] in reporters or r[6] in accessions:
                    k = r[6],r[7]
                    need(k not in rows, 'duplicate candidate key')
                    rows[k] = r
    need(count == 3426412, 'candidate census')
    return rows


def reconcile(groups,prior,holds,rows):
    for reporter,group in sorted(groups.items()):
        for leg,d,n,h,reason,partner,same in classify(group):
            key = d['accession'],n
            old = prior.pop(key,None)
            if old:
                need(old['holding'] == h and old['paired_accession_ordinal_same_label'] == partner
                     and old['reporter_id'] == reporter, 'prior source mismatch')
            hold = holds.pop(key,None)
            row = rows.pop(key,None)
            if reason == 'published':
                if hold:
                    need(row is None and hold in ('partial_add_portfolio',
                         'additive_chain_review_hold'), 'wrong market exclusion')
                    result = hold
                else:
                    need(row is not None and old and row == old['proposal_tuple'], 'review tuple')
                    result = 'retained_review'
            else:
                need(not hold and row is None, 'pre-market key in market')
                result = reason
            yield dict(accession=key[0],source_row=n,reporter_id=reporter,
                       manager=d['manager_name'],revision=leg,portfolio_date=PERIOD,
                       source=d['source'],normalized_filing_date=d['filing_date'],
                       first_public_filed_on=None,latest_public_update_on=None,
                       sec_accepted_at=None,effective_date=None,trade_date=None,
                       same_leg_repeats=[i for i in same if i != n],
                       holding=h,security_id=None if result=='unresolved_security_identifier'
                       else 'cusip:'+h['cusip'],market=reason,disposition=result,
                       paired_accession_ordinal_same_label=partner,scope67=bool(old))
    need(not prior and not holds and not rows, 'unmatched input')


def build(root,transport,dest):
    groups = sources(root)
    market = strict(pinned(root/'market.json',MARKET))
    info = strict(pinned(transport/'receipt.json',c.SOURCE))
    oracle = strict(pinned(transport/'oracle.json',c.ORACLE))
    accessions = {d['accession'] for group in groups.values() for d in group.values()}
    holds = {(a,n):s for a,n,s in oracle['holds'] if a in accessions}
    prior = {(r['accession'],r['source_row']):r for r in
             map(strict,pinned(root/'ledger.jsonl',PRIOR).splitlines())}
    rows = selected(transport,info,groups,accessions)
    ledger = list(reconcile(groups,prior,holds,rows))
    totals = Counter(r['disposition'] for r in ledger)
    need(totals[OVERLAP] == market['outcomes_firm'][OVERLAP] == 8952
         and totals['retained_review'] == 5455 and totals['partial_add_portfolio'] == 215
         and totals['additive_chain_review_hold'] == 1126, 'denominator')
    negatives = sorted([r['accession'],r['source_row'],r['market']] for r in ledger
                       if r['market'] != 'published')
    controls = pinned(root/'controls.jsonl',CONTROLS)
    blocks = [negatives[i:i+c.WIDTH] for i in range(0,len(negatives),c.WIDTH)]
    targets = [[] for _ in blocks]
    offsets = Counter()
    for part,row in map(strict,controls.splitlines()):
        targets[offsets[part] % len(blocks)].append((part,row))
        offsets[part] += 1
    plan = [c.challenge(block,targets[i],p,i) for i,block in enumerate(blocks) for p in range(3)]
    files = {'controls.jsonl':controls,'queries.jsonl':b''.join(map(line,plan)),
             'ledger.jsonl':b''.join(map(line,ledger)),'holds.jsonl':b''.join(map(line,negatives))}
    receipt = dict(domain='firm',period=PERIOD,admitted=0,observed_host=False,
                   source=info['source'],scope68=c.SOURCE,oracle=c.ORACLE,cold_reference=c.COLD,
                   bulk=c.BULK,market=MARKET,normalized=BUNDLE,prior=PRIOR,
                   positions_scanned=3426412,source_rows=len(ledger),counts=totals,
                   by_manager={m:Counter(r['disposition'] for r in ledger if r['reporter_id']==m)
                               for m in groups},
                   queries=len(plan),max_bytes=max(len(q['sql'].encode()) for q in plan),
                   checks={k:sum(q[k] for q in plan) for k in ('held','positive','foreign','rows')},
                   files={name:digest(raw) for name,raw in files.items()})
    dest.mkdir()
    for name,raw in files.items():
        (dest/name).write_bytes(raw)
    (dest/'receipt.json').write_bytes(line(receipt))
    print(digest(line(receipt)))


def check(dest,pin,identity):
    receipt = strict(pinned(dest/'receipt.json',pin))
    need(receipt['normalized']==BUNDLE and receipt['scope68']==c.SOURCE, 'source')
    for name,sha in receipt['files'].items():
        raw = pinned(dest/name,sha)
        if name == 'queries.jsonl':
            plan = list(map(strict,raw.splitlines()))
    need(len(plan)==receipt['queries']==72, 'plan')
    c.compare(plan,strict(identity.read_bytes()),map(strict,sys.stdin.buffer))
    print('firm pre-market challenge content matched only')


if __name__ == '__main__':
    mode,*args = sys.argv[1:]
    if mode == 'build':
        build(*map(Path,args))
    elif mode == 'check':
        check(Path(args[0]),args[1],Path(args[2]))
    else:
        raise ValueError(mode)
