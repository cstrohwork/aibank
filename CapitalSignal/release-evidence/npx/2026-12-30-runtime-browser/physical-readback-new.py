"""Read-only raw source XML, exact retained SQLite and immutable serving pin."""
import base64, gzip, hashlib, json, re, sqlite3
from pathlib import Path
from datetime import datetime
from contextlib import closing
from decimal import Decimal
from xml.etree import ElementTree as E
from collections import Counter
root=Path(__file__).parent
sha=lambda b:hashlib.sha256(b).hexdigest()
git=lambda b:hashlib.sha1(f"blob {len(b)}\0".encode()+b).hexdigest()
p=lambda x:root/x
m=json.loads(p("artifact-manifest.json").read_text())
# Connector text is written via heredoc, remove only the extra newline if
# independently pinned Git blob identifies the original exact bytes.
index=p("serving-index.json").read_bytes()
if git(index)!="2f2bf90c5f3979f9f5fb9e8c14f115ef105239ad":index=index[:-1]
assert git(index)=="2f2bf90c5f3979f9f5fb9e8c14f115ef105239ad"
assert sha(index)=="174d77d9dced5bb678b6e21375e8babae67131710c6e844994ca959d907a1827"
raw_gz=base64.b64decode(p("source-original-member.gz.b64").read_bytes())
assert len(raw_gz)==12038 and sha(raw_gz)=="df27bcd7dd07e9ace72c95b3aa5bf4c9969414893c01127983f99ad643fafbf4"
raw=gzip.decompress(raw_gz);assert len(raw)==174047
rawsha=sha(raw);assert rawsha=="b44bf754cb1027b45716942bbd381aab19a8845334e79ff81f4f4e4a861ab237"
files={}
for n in ("slice.sqlite","reader.sqlite"):
 parts=[p("reader.part"+x["path"][-3:]).read_bytes() if n=="reader.sqlite" else p(x["path"]).read_bytes() for x in m[n]["parts"]]
 for b,x in zip(parts,m[n]["parts"]):assert len(b)==x["bytes"] and sha(b)==x["sha256"]
 compressed=b"".join(parts);assert len(compressed)==m[n]["gzip_bytes"] and sha(compressed)==m[n]["gzip_sha256"]
 db=gzip.decompress(compressed);assert len(db)==m[n]["raw_bytes"] and sha(db)==m[n]["raw_sha256"] and p(n).read_bytes()==db
 files[n]={"bytes":len(db),"sha256":sha(db),"gzip_bytes":len(compressed),"gzip_sha256":sha(compressed),"parts":len(parts)}
def db(n):return sqlite3.connect(p(n).resolve().as_uri()+"?mode=ro&immutable=1",uri=True)
docs=re.findall(br"<XML>\s*(.*?)\s*</XML>",raw,re.S)
assert len(docs)==2
tag=lambda e:e.tag.rsplit("}",1)[-1]
def child(e,k):
 for x in e:
  if tag(x)==k:return ((x.text or "").strip() or None)
 return None
def find(e,k):return next(x for x in e.iter() if tag(x)==k)
cover=E.fromstring(docs[0]);proxy=E.fromstring(docs[1])
assert tag(proxy)=="proxyVoteTable"
assert all(tag(x)=="proxyTable" for x in proxy)
ballots=list(proxy);assert len(ballots)==205
counts=Counter();correct=Counter();sumv=Decimal(0);sumloan=Decimal(0)
url="https://www.sec.gov/Archives/edgar/data/1903883/0001903883-26-000002.txt"
acc="0001903883-26-000002"
with closing(db("slice.sqlite")) as src,closing(db("reader.sqlite")) as rd:
 for n,d in (("slice.sqlite",src),("reader.sqlite",rd)):
  assert d.execute("pragma integrity_check").fetchone()==("ok",) and not d.execute("pragma foreign_key_check").fetchall()
  files[n].update(integrity="ok",fk_errors=0);d.row_factory=sqlite3.Row
 f=dict(src.execute("select * from filings").fetchone());a=dict(src.execute("select * from archive_inventory").fetchone())
 assert f["accession"]==a["accession"]==acc and f["raw_sha256"]==a["raw_sha256"]==rawsha and a["source_url"]==url
 assert a["form"]==find(cover,"submissionType").text=="N-PX" and a["filer_cik"]==find(cover,"cik").text=="0001903883"
 assert f["report_period"]==datetime.strptime(find(cover,"periodOfReport").text,"%m/%d/%Y").date().isoformat()=="2026-06-30"
 assert f["amendment_type"] is None and f["proposal_count"]==205 and f["parse_state"]=="parsed"
 assert a["filing_date"]=="2026-08-18" and b"FILED AS OF DATE:\t\t20260818" in raw
 for table,n in {"archive_inventory":1,"filings":1,"proposals":205,"vote_splits":205,"proposal_categories":205,"proposal_series":0,"proposal_managers":0,"proposal_vote_metrics":205,"vote_split_classifications":205,"vote_eligibility":0,"ingestion_errors":0}.items():
  assert src.execute("select count(*) from "+table).fetchone()[0]==n
  counts[table]=n
 assert rd.execute("select count(*) from proposal").fetchone()[0]==205
 for i,b in enumerate(ballots,1):
  q=dict(src.execute("select * from proposals where accession=? and ordinal=?",(acc,i)).fetchone())
  v=dict(src.execute("select * from vote_splits where accession=? and ordinal=?",(acc,i)).fetchone())
  r=dict(rd.execute("select * from proposal where accession=? and ordinal=?",(acc,i)).fetchone())
  cats=[(x.text or "").strip() for x in b.iter() if tag(x)=="categoryType"]
  records=[x for x in b.iter() if tag(x)=="voteRecord"];assert len(records)==1
  vs=records[0];date=datetime.strptime(child(b,"meetingDate"),"%m/%d/%Y").date().isoformat()
  expect={"issuer_name":child(b,"issuerName"),"cusip":child(b,"cusip"),"isin":child(b,"isin"),"figi":child(b,"figi"),"meeting_date":date,"description":child(b,"voteDescription"),"shares_voted":child(b,"sharesVoted"),"shares_loaned":child(b,"sharesOnLoan")}
  for k,x in expect.items():assert q[k]==x,(i,k,q[k],x);correct["source_fields"]+=1
  for k,x in {"how_voted":child(vs,"howVoted"),"shares_voted":child(vs,"sharesVoted"),"management_alignment":child(vs,"managementRecommendation")}.items():assert v[k]==x,(i,k);correct["source_fields"]+=1
  assert cats==[x[0] for x in src.execute("select category from proposal_categories where accession=? and ordinal=? order by category",(acc,i))];correct["source_fields"]+=1
  assert q["security_id"]=="cusip:"+q["cusip"];correct["source_fields"]+=1
  for k,x in {"accession":acc,"ordinal":i,"issuer_name":q["issuer_name"],"security_id":q["security_id"],"meeting_date":date,"description":q["description"],"shares_voted":q["shares_voted"],"shares_loaned":q["shares_loaned"],"source_url":url,"report_period":"2026-06-30","source_raw_sha256":rawsha}.items():
   assert r[k]==x,(i,k,r[k],x);correct["reader_fields"]+=1
  assert r["eligible_shares"] is None and r["eligible_not_voted"] is None and r["participation_rate"] is None
  assert Decimal(expect["shares_voted"])==Decimal(v["shares_voted"])
  sumv+=Decimal(v["shares_voted"]);sumloan+=Decimal(expect["shares_loaned"])
  correct["eligibility_unknown"]+=1
  correct["direction_"+v["how_voted"]+" / "+v["management_alignment"]]+=1
 assert sumv==Decimal("754496.926000") and sumloan==0
 assert rd.execute("select ordinal from proposal where security_id='cusip:49271V100'").fetchall()[0][0]==175
 assert rd.execute("select ordinal from proposal where security_id='cusip:67066G104'").fetchall()[0][0]==183
print(json.dumps({"scope":acc,"source_raw_bytes":len(raw),"source_raw_sha256":rawsha,"source_gzip_bytes":len(raw_gz),"source_gzip_sha256":sha(raw_gz),"index_bytes":len(index),"index_sha256":sha(index),"db":files,"counts":counts,"comparisons":correct,"reported_vote_sum":str(sumv),"loaned_sum":str(sumloan),"canonical_admission":False,"hosted_acceptance":False},indent=2))
