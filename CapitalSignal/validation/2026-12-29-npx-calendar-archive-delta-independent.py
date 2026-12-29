"""Independent replay for current archive delta, with no import of producer."""
import gzip,hashlib,json,sqlite3,pathlib,collections
P=pathlib.Path; sha=lambda b:hashlib.sha256(b).hexdigest()
git=lambda b:hashlib.sha1(f'blob {len(b)}\0'.encode()+b).hexdigest()
rj=P('root.json').read_bytes(); idx=P('directory.bin').read_bytes(); pack=P('pack.bin').read_bytes()
root=json.loads(rj); assert sha(rj)=='9c144dc9f56ca90c8d3e90124cea0d4ead66acf6a41899f73f877f4d85b993ed'
assert sha(idx)==root['index_sha256']=='d41a95cdd8477e4b4338828d5d9afe6485ae641de6dea6141eeda6244062f6d9'
assert sha(pack)==root['pack_sha256']=='e49731ccdc0eef2470f7555eccfa558dba5fce489dc093247e2d5b5a3177aa13'
dr=[]; pr=[]; groups=set(); rows={}
def frame(buf,pin,ranges):
    pos=pin['offset']; n=pin['length']; b=buf[pos:pos+n]; ranges.append((pos,pos+n)); assert len(b)==n and sha(b)==pin['sha256']
    raw=gzip.decompress(b);assert sha(raw)==pin['raw_sha256'];return json.loads(raw)
for k,desc in sorted(root['buckets'].items()):
    gs=frame(idx,desc,dr);assert len(gs)==desc['groups']
    for g in gs:
        key=g['period'],g['id'];assert key not in groups;groups.add(key);n=0
        for page in g['pages']:
            rs=frame(pack,page,pr);assert len(rs)==page['rows']
            for r in rs:
                assert (r['report_period'],r['reporting_investor_id'])==key and r['accession'] not in rows
                rows[r['accession']]=r;n+=1
        assert n==g['count']
for rr,n in ((dr,len(idx)),(pr,len(pack))):
    pos=0
    for a,b in sorted(rr):assert a==pos and a<b;pos=b
    assert pos==n
lf=sorted(rows.values(),key=lambda r:r['accession'])
assert len(lf)==12306 and len(groups)==11250 and len(dr)==256 and len(pr)==11250
assert sha(json.dumps(lf,sort_keys=True,separators=(',',':')).encode())=='a757e05fda37863f9e53919f848c05004d0fdfd22d6426eab4957f075882bb60'
assert json.loads(P('ledger.json').read_bytes())==lf
a=P('run23/archive_state.json.gz').read_bytes(); b=P('run24/archive_state.json.gz').read_bytes()
assert git(a)=='52efb77eac8a0b29ef667b27a44aa8173ce9d4fd' and git(b)=='01cd24962a8a2e2d9a2c5275b5a310e8e02b1c43'
oldall=json.loads(gzip.decompress(a));newall=json.loads(gzip.decompress(b))
assert len(oldall)==196748 and len(newall)==196981
def selected(x):
    return {k:v for k,v in x.items() if v['form'] in ('N-PX','N-PX/A') and v['filing_date'][:4]=='2026'}
old=selected(oldall); new=selected(newall)
assert len(old)==12276 and len(new)==12280 and old.keys()<=new.keys() and all(new[k]==v for k,v in old.items())
for k,v in old.items():
    r=rows[k]
    assert (r['accession'],r['reporting_investor_id'],r['form'],r['filing_date'],r['source_url'],r['source_raw_sha256'])==(k,'cik:'+v['cik'],v['form'],v['filing_date'],v['source'],v['sha256'])
added=sorted(new.keys()-old.keys())
assert added==['0001135428-26-000240','0001135428-26-000242','0001135428-26-000244','0001135428-26-000246']
assert not set(added)&rows.keys() and len(rows.keys()-new.keys())==30
rec=json.load(open('run24/archive-delta.json'))
assert rec['previous_archive']['git_blob']==git(a) and rec['current_archive']['git_blob']==git(b)
assert rec['current_archive']['sha256']==sha(b)
assert rec['current_known_inventory']==len(set(rows)|set(new))==12310
assert rec['current_shared']==len(new) and rec['new_shared_accessions']==added and not rec['new_shared_previously_isolated_overlap']
assert [r['accession'] for r in rec['new_archive_only']]==added
assert [r['source'] for r in rec['new_archive_only']]==[new[k] for k in added]
cik='cik:0001593547'; prior=[r for r in lf if r['reporting_investor_id']==cik]
assert len(prior)==21 and sum(r['parse_state'] is not None for r in prior)==17 and sum(r['source_error'] is not None for r in prior)==4
assert sum(r['as_filed_proposals'] or 0 for r in prior)==65824 and sum(r['annual_proposals'] or 0 for r in prior)==0
assert rec['affected_filers'][cik]['candidate_accessions']==[r['accession'] for r in prior]
assert rec['affected_filers'][cik]['requires_recompute_filer_wide_gate_before_promotion']
loaded=sum(r['parse_state'] is not None for r in lf); held=sum(r['source_error'] is not None for r in lf)
assert (loaded,held,sum(r['as_filed_proposals'] or 0 for r in lf),sum(r['annual_proposals'] or 0 for r in lf))==(11887,419,20762267,8056120)
assert rec['current_unloaded_inventory']==held+len(added)==423
assert rec['new_canonical_admissions']==rec['new_annual_admissions']==0
sql=P('run24/archive-delta.sqlite')
assert sha(sql.read_bytes())==rec['sqlite_readback']['sha256'] and sql.stat().st_size==rec['sqlite_readback']['bytes']
with sqlite3.connect(sql.resolve().as_uri()+'?mode=ro',uri=True) as db:
    assert db.execute('PRAGMA integrity_check').fetchall()==[('ok',)] and not db.execute('PRAGMA foreign_key_check').fetchall()
    records=db.execute('SELECT accession, filer, filing_date, form, source_url, raw_sha256, raw_bytes, asset_url, asset_sha256, record_sha256, source_record, report_period, parse_state, as_filed_proposals, annual_proposals, annual_admission FROM pending_archive_only ORDER BY accession').fetchall()
    assert len(records)==4
    for k,r in zip(added,records):
        v=new[k]; raw_json=json.dumps(v,sort_keys=True,separators=(',',':'))
        assert r==(k,'cik:'+v['cik'],v['filing_date'],v['form'],v['source'],v['sha256'],v['raw_bytes'],v['release_asset_url'],v['release_asset_sha256'],sha(raw_json.encode()),raw_json,None,None,None,None,0)
    assert db.execute('SELECT details_json FROM affected_filer WHERE filer=?',(cik,)).fetchone() is not None
    assert db.execute('SELECT count(*) FROM affected_filer').fetchone()==(1,)
    assert db.execute('SELECT count(*) FROM pending_archive_only WHERE annual_admission=1').fetchone()==(0,)
    qplan=db.execute('EXPLAIN QUERY PLAN SELECT accession FROM pending_archive_only WHERE filer=? AND filing_date>=?',(cik,'2026-12-28')).fetchall()
    assert any('pending_by_filer_date' in v[3] for v in qplan)
quarter=collections.Counter((int(v['filing_date'][5:7])//3+(int(v['filing_date'][5:7])%3!=0),v['form']) for v in new.values())
assert sum(quarter.values())==12280
assert quarter[(4,'N-PX')]==144 and quarter[(4,'N-PX/A')]==31
result={'readback':'independent actual archive bytes, root/directory/pack and private archive-only SQL sidecar','root_sha256':sha(rj),'dir_sha256':sha(idx),'pack_sha256':sha(pack),'directory_frames':len(dr),'data_frames':len(pr),'ledger_rows':len(rows),'ledger_sha256':'a757e05fda37863f9e53919f848c05004d0fdfd22d6426eab4957f075882bb60','current_archive_git':git(b),'current_archive_sha256':sha(b),'current_archive_bytes':len(b),'current_archive_index_objects':len(newall),'prior_archive_git':git(a),'prior_archive_sha256':sha(a),'all_previous_shared_objects_exact':12276,'new_shared':4,'new_shared_accessions':added,'current_shared':12280,'current_known':12310,'isolated_only':30,'prior_loaded':loaded,'prior_held':held,'new_archive_only':4,'current_unloaded':423,'prior_as_filed':20762267,'prior_annual_gated':8056120,'affected_cik':cik,'affected_prior_accessions':21,'affected_prior_as_filed':65824,'affected_prior_annual_gated':0,'sql_sha256':sha(sql.read_bytes()),'sql_bytes':sql.stat().st_size,'sql_exact_rows':4,'integrity_check':'ok','foreign_key_check':[],'query_plan':qplan,'new_raw_originals_replayed':0,'new_annual_admissions':0,'release_candidate_modified':False}
P('run24/independent-readback.json').write_text(json.dumps(result,indent=2)+'\n')
print(json.dumps(result,indent=2))
