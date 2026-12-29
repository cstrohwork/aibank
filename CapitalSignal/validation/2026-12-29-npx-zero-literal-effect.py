"""Replay old/new vote metrics on pinned review-only rows, no database updates."""
import collections,hashlib,importlib.util,json,pathlib,sqlite3
B=pathlib.Path('npx-run');R=B/'run26'
def load(name,p):
    spec=importlib.util.spec_from_file_location(name,p);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m
old=load('old_npx',B/'run25/scripts/npx_voting.py');new=load('new_npx',R/'patched/scripts/npx_voting.py')
def pin(p):return hashlib.sha1(f'blob {p.stat().st_size}\0'.encode()+p.read_bytes()).hexdigest()
assert pin(B/'run25/scripts/npx_voting.py')=='94d886ab59adf45e7b6ef71b3a54b35ffe3d6898'
r=json.loads((R/'triage.json').read_text()); counts=collections.Counter();labels=collections.Counter();changed_filers=set();changed_accessions=set();witness=[]
for inp in r['inputs']:
    p=B/inp['path']
    with p.open('rb') as f:assert hashlib.file_digest(f,'sha256').hexdigest()==inp['sqlite_sha256']
    with sqlite3.connect(p.resolve().as_uri()+'?mode=ro&immutable=1',uri=True) as db:
        for a,o,parent,loan,kind,cik in db.execute("SELECT r.accession,r.source_ordinal,r.shares_voted_as_filed,r.shares_on_loan_as_filed,r.metric_diagnostic,f.cik FROM review_rows r JOIN review_filings f USING(accession) WHERE metric_diagnostic IN ('zero_voted','numeric_mismatch','unresolved_direction') ORDER BY r.accession,r.source_ordinal"):
            s=[json.loads(x[0]) for x in db.execute('SELECT raw_fields FROM review_splits WHERE accession=? AND source_ordinal=? ORDER BY split_ordinal',(a,o))]
            pre=old.vote_metrics(parent,loan,s);post=new.vote_metrics(parent,loan,s)
            assert pre['status']==post['status']==kind
            counts['replayed_'+kind]+=1
            if pre==post:continue
            assert kind=='zero_voted' and pre['trusted_voted']==post['trusted_voted']
            assert {k:v for k,v in pre.items() if k not in ('explicit_no_vote','split_classifications')}=={k:v for k,v in post.items() if k not in ('explicit_no_vote','split_classifications')}
            assert len(pre['split_classifications'])==len(post['split_classifications'])
            for raw,b,c in zip(s,pre['split_classifications'],post['split_classifications']):
                if b!=c:
                    l=' '.join(raw['howVoted'].upper().split());assert l in ('DO NOT VOTE','NO SHARES VOTED') and b==('UNRESOLVED',c[1]) and c[0]=='NOT_VOTED'
                    labels[l]+=1;counts['changed_splits']+=1
            counts['changed_proposals']+=1;counts['explicit_flag_newly_set']+=post['explicit_no_vote']-pre['explicit_no_vote']
            changed_filers.add(cik);changed_accessions.add(a)
            witness.append([a,o])
assert counts['replayed_numeric_mismatch']==28117 and counts['replayed_unresolved_direction']==51352
assert counts['changed_proposals']==796 and dict(labels)=={'DO NOT VOTE':742,'NO SHARES VOTED':54}
result={'scope':'candidate parser correction replay, all sources still held; no mutation to prior source/candidate SQL','old_parser_blob':pin(B/'run25/scripts/npx_voting.py'),'new_parser_blob':pin(R/'patched/scripts/npx_voting.py'),'counts':counts,'literal_changes':labels,'changed_distinct_accessions':len(changed_accessions),'changed_distinct_ciks':len(changed_filers),'changed_source_ordinals_sha256':hashlib.sha256(json.dumps(witness,separators=(',',':')).encode()).hexdigest(),'annual_admission':0,'canonical_admission':0,'production_serving':False}
(R/'zero-effect.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2))
