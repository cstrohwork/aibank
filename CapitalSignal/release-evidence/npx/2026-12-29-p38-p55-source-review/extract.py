"""Reuse retained source tars; no SEC network acquisition."""
import collections,gzip,hashlib,json,pathlib,tarfile
P=pathlib.Path; root=P('npx-run'); run=root/'run36'; 
NEW={'0000864230','0000877670','0001492070','0000905591','0001365559','0001760567','0001966007'}
PRIOR=set()
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def h(b):return hashlib.sha256(b).hexdigest()
arcfile=root/'run36/archive_state.json.gz'
assert sha(arcfile)=='bbc1c358cb5a8eff1134f94fbdde7ec7e623db6f369dc60879d93d2b5202a40b'
ledger=json.load((root/'ledger.json').open()); archive=json.load(gzip.open(arcfile))
f=lambda x:x['filing_date'].startswith('2026') and x['form'] in ('N-PX','N-PX/A')
selected=[r for r in ledger if r['reporting_investor_id'][4:] in NEW|PRIOR]
assert len(selected)==14 and len({r['accession'] for r in selected})==14
assert set(r['accession'] for r in selected)=={a for a,s in archive.items() if f(s) and s['cik'] in NEW|PRIOR}
assert len(archive)==198300 and sum(map(f,archive.values()))==12280
paths={p.name[4:-4]:p for p in root.glob('**/sec-*.tar')}
assets=collections.defaultdict(list)
for r in selected:
    s=archive[r['accession']]
    assert (r['source_url'],r['source_raw_sha256'],r['form'],r['filing_date'])==(s['source'],s['sha256'],s['form'],s['filing_date'])
    assert s['status']=='archived' and s['raw_bytes']<25_000_000
    assets[s['release_asset_sha256']].append(r)
records=[]; receipts=[]; (run/'originals').mkdir(exist_ok=True)
for digest,rows in sorted(assets.items()):
    p=paths[digest[:24]];assert sha(p)==digest
    with tarfile.open(p) as t:
        m=t.extractfile('MANIFEST.json').read(); manifest=json.loads(m)
        receipts.append({'asset':rows[0]['accession'],'url':archive[rows[0]['accession']]['release_asset_url'],'sha256':digest,'bytes':p.stat().st_size,'manifest_sha256':h(m)})
        for r in rows:
            a=r['accession'];s=archive[a];matches=[x for x in manifest if x['accession']==a]
            assert len(matches)==1 and (matches[0]['member'],matches[0]['source'],matches[0]['sha256'])==(s['raw_file'],s['source'],s['sha256'])
            members=[x for x in t.getmembers() if x.name==s['raw_file']]
            assert len(members)==1 and members[0].isfile() and members[0].size==s['archive_bytes']
            z=t.extractfile(members[0]).read();raw=gzip.decompress(z)
            assert len(raw)==s['raw_bytes'] and h(raw)==s['sha256']
            target=run/'originals'/f'{a}.txt.gz'
            assert not target.exists();target.write_bytes(z)
            records.append({'source':s,'ledger':r,'tar_manifest_entry':matches[0],'gzip_sha256':h(z),'gzip_bytes':len(z),'new_scope':s['cik'] in NEW})
result={'archive':{'sha256':sha(arcfile),'git_blob':'3dc298676a24f5e2baf1205b7af1f0b4687d1db4','broad':198300,'calendar':12280},'ledger_sha256':sha(root/'ledger.json'),'assets':receipts,'records':sorted(records,key=lambda x:x['source']['accession'])}
(run/'source_manifest.json').write_text(json.dumps(result,indent=2)+'\n')
print('verified',len(records),'records',len(assets),'retained archives',sum(r['source']['raw_bytes'] for r in records),'raw bytes')
