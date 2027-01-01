"""Extract compact exact ordinal-level review-only numeric mismatches from persisted SQL."""
import sqlite3,json,gzip,hashlib,pathlib,collections,sys
db=sqlite3.connect(pathlib.Path(sys.argv[1]).resolve().as_uri()+'?mode=ro&immutable=1',uri=True)
out=[]
for a,o,sha,g,e,ms,iden,n,lit,m in db.execute("select accession,ordinal,content_sha256,gate,gate_error,metric,identifier,split_n,literal,metrics from ballot where gate='reject' order by accession,ordinal"):
    s=json.loads(lit);q=json.loads(m);p={k:[v[2] for v in s[k] if not v[3]] for k in ('issuerName','cusip','isin','meetingDate','sharesVoted','sharesOnLoan','voteSource')};splits=[{k:[v[2] for v in rec[3] if v[0]==k and not v[3]] for k in ('howVoted','sharesVoted','managementRecommendation')} for rec in s['voteRecords']]
    out.append(dict(accession=a,ordinal=o,content_sha256=sha.hex(),gate=g,gate_error=e,metric=ms,identifier_status=iden,split_count=n,proposal=p,splits=splits,eligible_shares=None,nonvoted_shares=None,admission=False))
assert len(out)==1235
b=json.dumps(out,sort_keys=True,separators=(',',':')).encode();p=pathlib.Path(sys.argv[2]);p.write_bytes(gzip.compress(b,mtime=0))
print(len(b),hashlib.sha256(b).hexdigest(),p.stat().st_size,hashlib.sha256(p.read_bytes()).hexdigest());print(collections.Counter(x['accession'] for x in out))
