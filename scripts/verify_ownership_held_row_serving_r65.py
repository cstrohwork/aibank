"""Independent read-only source/serving probe. Private fixture only, no canonical db."""
from pathlib import Path
from zipfile import ZipFile
from collections import Counter,defaultdict
from decimal import Decimal,localcontext
from datetime import date
from hashlib import sha256,sha1,file_digest
from xml.etree import ElementTree as ET
import ast,gzip,json,re,tarfile,math
import duckdb
import argparse
args=argparse.ArgumentParser(description="Audit an authorized retained source package against exact ownership source and serving code; no canonical database or persistent writer.")
args.add_argument("--serving-source-dir",type=Path,required=True)
args.add_argument("--archive-source-dir",type=Path,required=True)
args.add_argument("--witness-zip",type=Path,required=True)
args.add_argument("--raw-tar",type=Path,required=True)
opt=args.parse_args()
SRC=opt.serving_source_dir
ARCH=opt.archive_source_dir
ZP=opt.witness_zip
TP=opt.raw_tar
PIN='83924650cebe900ba4470d84e85a4536f32dea65236358ef3902f5bf6b88da9e'
RAW='d3aa3092ce4ff7015939bd002665d94684843f8f045d12872db2c15b46dd8cd1'
def h(b):return sha256(b).hexdigest()
def g(b):return sha1(('blob %d\0'%len(b)).encode()+b).hexdigest()
def exact(f,names,env):
    ns=[n for n in ast.parse(f.read_text()).body if isinstance(n,(ast.FunctionDef,ast.ClassDef)) and n.name in names]
    assert set(names)=={n.name for n in ns}
    exec(compile(ast.Module(body=ns,type_ignores=[]),str(f),'exec'),env)
pins={
 SRC/'materialize_ownership_d1.py':'bdef4af8affffff82e697fcce06a3b1fe78437a3',
 SRC/'ownership_revision.sql':'9bc9a732f7dec8fbe6b10516afc3afde6bbcaf9b',
 SRC/'ownership_store.py':'a3d3e772442c4109f0c009730fde9391499753dd',
 SRC/'ownership_store.sql':'7c32af6a0edbe22042cdf20523d8970828f14004',
 SRC/'build_reported_ownership_view.py':'4363d4b7ff8b1bcaf992353d451ad25fe41fae6a',
 ARCH/'ownership_store.py':'7f475e712ccd339d616fe2d5922c6ed3dad65da4',
 ARCH/'materialize_ownership_archive_delta.py':'d477366034efcf6a2c26a84567631c766574486d',
 ARCH/'build_identity_master.py':'1cb151cb65de30a57bea9657927128173220bba2',
 ARCH/'sec_history.py':'cd94356a558a87c516d8acbcaa6bfbf116259bd6',
 ARCH/'refresh_funds.py':'9fb4524acb6fe3a5bde44f25de61c04fd60fa3a1'}
for f,pin in pins.items():assert g(f.read_bytes())==pin,f
assert file_digest(ZP.open('rb'),'sha256').hexdigest()==PIN
assert file_digest(TP.open('rb'),'sha256').hexdigest()==RAW
ids={'re':re};exact(ARCH/'build_identity_master.py',['cusip_valid'],ids)
store={'re':re,'Decimal':Decimal,**ids}
exact(ARCH/'ownership_store.py',['decimal_value','position_rows','insert_rows'],store)
revisions={'Path':Path,'__file__':str(SRC/'ownership_store.py')};exact(SRC/'ownership_store.py',['revision_query','knowledge_date_sql'],revisions)
serv={**revisions,'SEC_FILE':r'https://www\.sec\.gov/Archives/edgar/data/[0-9]+/[A-Za-z0-9._/-]+','OUTCOMES':('published','superseded','missing_baseline','ambiguous_revision','ineligible_instrument','ineligible_quantity_or_value','unverified_provenance','ambiguous_additive_overlap','ambiguous_additive_identity_change')}
exact(SRC/'materialize_ownership_d1.py',['select_positions'],serv)
hist={'re':re};exact(ARCH/'sec_history.py',['field','documents'],hist)
loader={'re':re,'Decimal':Decimal,'ElementTree':ET,**hist,**ids,'POSITION_FIELDS':{'fund':('valUSD','reported_value_usd','balance','balance','units','balance_units')}}
exact(ARCH/'materialize_ownership_archive_delta.py',['PositionIdentityError','ReportedIdentifierConflict','valid_isin','position_values','native_isin','verify_position_identity','source_amount_field','raw_positions','exact_positions'],loader)
parser={'re':re,'ET':ET,'math':math};exact(ARCH/'refresh_funds.py',['local','val','fund_identity','position_field','parse_position','parse'],parser)
receipt={}
with ZipFile(ZP) as z,tarfile.open(TP,'r:') as tar,localcontext() as ctx:
    ctx.prec=70
    # Exact source evidence package.
    assert z.testzip() is None
    manifest=json.loads(z.read('PACKAGE-MANIFEST.json'))
    assert isinstance(manifest,dict)
    # Outer SHA + per-payload checks recorded in accelerator; independently verify manifest shape.
    assert len(manifest)==340
    checked=0
    for n,v in manifest.items():
        if isinstance(v,str) and len(v)==64 and n in z.namelist():
            assert h(z.read(n))==v
            checked+=1
    filings=json.loads(z.read('prepared/filings.json'))
    whole=json.loads(z.read('prepared/whole-filing-holds.json'))
    rows={}
    for n in z.namelist():
        if n.startswith('prepared/batch-') and n.endswith('/rows.jsonl.gz'):
            for line in gzip.decompress(z.read(n)).splitlines():
                r=json.loads(line); k=(r['accession'],r['ordinal']);assert k not in rows;rows[k]=r
    disp={}
    for line in gzip.decompress(z.read('prepared/row-dispositions.jsonl.gz')).splitlines():
        d=json.loads(line);k=(d['accession'],d['ordinal']);assert k not in disp;disp[k]=d
    assert len(rows)==len(disp)==90693 and rows.keys()==disp.keys()
    assert len(filings)==298 and len(whole)==4
    hclean={k:d for k,d in disp.items() if d['disposition']=='held' and k[0] not in whole}
    assert len(hclean)==3380
    assert checked==340
    # Reconstruct source only for held candidate classes, plus all rows from their corresponding originals.
    selected={k[0] for k in hclean if rows[k]['asset_category']=='EC' and rows[k]['quantity_unit']=='NS'}
    print('selected files',len(selected),flush=True)
    sr=[];fr=[];obs=[];all_ids=set();source_checks=0
    raw_proofs=[]
    for accession in sorted(selected):
        f=filings[accession]
        rawgz=tar.extractfile(f['raw_member']).read()
        assert h(rawgz)==f['compressed_member_sha256']
        raw=gzip.decompress(rawgz);assert h(raw)==f['source_sha256'];source_checks+=2
        ngz=z.read('fund/'+accession+'.json.gz')
        assert g(ngz)==f['normalized_git_blob']
        cached=json.loads(gzip.decompress(ngz))
        original_nodes=loader['raw_positions'](raw,f['form'],'fund')
        assert len(original_nodes)==f['source_position_count']==len(cached['holdings'])
        xml,=[xml for form,xml in hist['documents'](raw) if form==f['form']]
        doc=parser['parse'](xml.encode(),cached['source'])
        doc['form']=f['form'];doc['accession']=accession
        proof=loader['exact_positions'](raw,doc,'fund')
        assert proof[0]==len(original_nodes) and not proof[2]
        raw_proofs.append(h((accession+':'+str(proof[0])).encode()))
        report=f['reporter_id'];reg=f['registrant_id']
        fr.append((accession,report,reg,f['form'],'fund',f['portfolio_date'],f['public_filing_date'],f['accepted_at'],'original',f['source_uri'],h(gzip.decompress(ngz)),len(original_nodes)))
        obs.append((report,accession,'fund',f['reporter_name']))
        for po in store['position_rows'](doc,'fund'):
            key=(po[0],po[1]);r=rows[key]
            assert (po[6] or None)==(r['asset_category'] or None) and (po[8] or None)==(r['quantity_unit'] or None) and (po[5] or None)==(r['isin_reported'] or None), ('nonmatching fields', (po[6] or None)!=(r['asset_category'] or None),(po[8] or None)!=(r['quantity_unit'] or None),(po[5] or None)!=(r['isin_reported'] or None))
            sr.append(po)
            if key in hclean and po[2] is not None: all_ids.add(po[2])
    print('replayed source',len(fr),len(sr),'selected securities',len(all_ids),flush=True)
    db=duckdb.connect(':memory:')
    db.execute("SET TimeZone='UTC'")
    db.execute((SRC/'ownership_store.sql').read_text().replace('/* ownership revision query */',revisions['revision_query']()))
    store['insert_rows'](db,'entities',sorted({(r[1],) for r in fr}|{(r[2],) for r in fr}))
    store['insert_rows'](db,'securities',sorted({(r[2],) for r in sr if r[2]}))
    store['insert_rows'](db,'filings',fr)
    store['insert_rows'](db,'entity_observations',obs)
    store['insert_rows'](db,'fund_holdings',sr)
    p,outcomes=serv['select_positions'](db,'fund',date(2026,3,31),sorted(all_ids),len(sr)+1)
    exact_published={(r[6],r[7]):r for r in p}
    assert len(exact_published)==len(p)
    leak={k:d for k,d in hclean.items() if k in exact_published}
    reason=Counter(x for d in leak.values() for x in d['reasons'])
    category=Counter(rows[k]['asset_category'] for k in leak)
    repeated=defaultdict(list)
    for k,d in leak.items():
        r=exact_published[k];repeated[(k[0],r[0])].append(k)
    groups=[v for v in repeated.values() if len(v)>1]
    exact_dups=0;diff_currency=0;diff_identity=0
    for group in groups:
        fields=[(rows[k]['quantity'],rows[k]['value_usd'],rows[k]['currency'],rows[k]['isin_reported'],rows[k]['position_title']) for k in group]
        exact_dups+=len(set(fields))==1
        diff_currency+=len({x[2] for x in fields})>1
        diff_identity+=len({x[3] for x in fields})>1
    receipt={'scope':'Actual new 298 retained originals; isolated exact #147 source parser then unchanged store row projection then exact #121 fund select_positions in memory; no canonical database/writes, no full issuer-release/master resolution or amendment lineage established. Query selected securities and originals with EC/NS held rows only; out-of-cohort revisions not assumed. No external source requests.',
        'source_package_sha256':PIN,'raw_shard_sha256':RAW,'manifest_payload_checks':checked,
        'whole_filing_conflicts_excluded':len(whole),'clean_filing_held_rows_total':len(hclean),
        'clean_filing_held_rows_ec_ns':sum(rows[k]['asset_category']=='EC' and rows[k]['quantity_unit']=='NS' for k in hclean),
        'source_replay_filings':len(fr),'source_replay_rows':len(sr),'raw_hash_checks':source_checks,'normalized_git_checks':len(fr),
        'selected_valid_cusip_securities':len(all_ids),'published_total_in_bounded_query':len(p),
        'actual_held_rows_returned_as_published':len(leak),'leak_reasons':dict(reason),'leak_asset_categories':dict(category),
        'affected_filings':len({k[0] for k in leak}),'repeated_accession_security_groups':len(groups),
        'rows_within_repeated_published_groups':sum(len(g) for g in groups),
        'groups_equal_quantity_value_currency_reported_isin_title':exact_dups,
        'groups_multiple_reported_currencies':diff_currency,'groups_multiple_reported_isins':diff_identity,
        'opaque_held_published_pointer_sha256':h(('\n'.join(sorted(h((k[0]+':'+str(k[1])).encode()) for k in leak))+'\n').encode()),
        'opaque_source_replay_sha256':h(('\n'.join(sorted(raw_proofs))+'\n').encode())}
    print(json.dumps(receipt,sort_keys=True,indent=2))
