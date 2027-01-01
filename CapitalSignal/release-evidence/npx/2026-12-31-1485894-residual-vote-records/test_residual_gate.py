"""Replay the pinned strict parser on the exact retained review-only ballot trees."""
import collections,hashlib,json,pathlib,sqlite3,xml.etree.ElementTree as ET
import npx_voting as parser
def tree(t):
    node=ET.Element(t[0],dict(t[1])); node.text=t[2]
    for c in t[3]: node.append(tree(c))
    return node
p=pathlib.Path('retained/review.sqlite')
db=sqlite3.connect(p.resolve().as_uri()+'?mode=ro&immutable=1',uri=True)
assert db.execute('pragma integrity_check').fetchone()==('ok',)
rows=[];counts=collections.Counter()
for acc,o,payload in db.execute('select accession,ordinal,payload from ballot order by accession,ordinal'):
    q=json.loads(payload); n=tree(q['tree']); d=parser.direct(n)
    splits=[parser.direct(c) for c in n.iter() if parser.local(c.tag)=='voteRecord']
    m=parser.vote_metrics(d.get('sharesVoted'),d.get('sharesOnLoan'),splits)
    error=None
    try:
        assert parser.proposal(n,o) is not None
        gate='accepted_single_row'
    except ValueError as e:
        gate='rejected_single_row';error=str(e)
    if m['status']=='numeric_mismatch':
        assert gate=='rejected_single_row' and 'split shares do not reconcile' in error and m['trusted_voted'] is None
    else:
        assert m['status']=='reconciled' and gate=='accepted_single_row'
    assert not m['explicit_no_vote'] and q['eligible_shares'] is None and q['nonvoted_shares'] is None
    assert not any(q[k] for k in ('canonical_admission','annual_admission'))
    counts[gate,m['status']]+=1
    rows.append(dict(accession=acc,ordinal=o,gate=gate,error=error,metrics=m,eligible_shares=None,nonvoted_shares=None,canonical_admission=False,annual_admission=False))
assert counts=={('rejected_single_row','numeric_mismatch'):9,('accepted_single_row','reconciled'):22}
print(json.dumps(dict(parser_sha256=hashlib.sha256(pathlib.Path('npx_voting.py').read_bytes()).hexdigest(),counts=[[*k,v] for k,v in sorted(counts.items())],rows=rows),sort_keys=True))
