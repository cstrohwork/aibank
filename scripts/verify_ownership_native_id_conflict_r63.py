from pathlib import Path
from zipfile import ZipFile
from decimal import Decimal,localcontext
from collections import Counter
from xml.etree import ElementTree as ET
from hashlib import sha256,sha1,file_digest
import argparse,ast,gzip,json,re,tarfile,math
parser=argparse.ArgumentParser(description="Reproduce the exact #147 retained native ISIN/CUSIP conflict gate without database writes. Supply authorized pinned inputs only.")
parser.add_argument("--source-dir",type=Path,required=True,help="Directory of exact #147 files named by basename")
parser.add_argument("--witness-zip",type=Path,required=True,help="Existing authorized retained #75 ZIP")
parser.add_argument("--raw-shard",type=Path,required=True,help="Existing authorized retained raw tar")
args=parser.parse_args()
root=args.source_dir
source_pins={
 "build_identity_master.py":"1cb151cb65de30a57bea9657927128173220bba2",
 "ownership_store.py":"7f475e712ccd339d616fe2d5922c6ed3dad65da4",
 "refresh_funds.py":"9fb4524acb6fe3a5bde44f25de61c04fd60fa3a1",
 "materialize_ownership_archive_delta.py":"0600009343774ff34f880f8bac3cc63921aa3882",
 "sec_history.py":"cd94356a558a87c516d8acbcaa6bfbf116259bd6"}
for name,pin in source_pins.items():
    b=(root/name).read_bytes()
    assert sha1(("blob %d\0"%len(b)).encode()+b).hexdigest()==pin, name
def exact(file,names,env):
    tree=ast.parse((root/file).read_text())
    nodes=[n for n in tree.body if isinstance(n,(ast.FunctionDef,ast.ClassDef)) and n.name in names]
    assert {n.name for n in nodes}==set(names)
    exec(compile(ast.Module(body=nodes,type_ignores=[]),str(root/file),'exec'),env)
iden={'re':re}
exact('build_identity_master.py',['cik_id','cusip_valid'],iden)
store={'re':re,'Decimal':Decimal,**iden}
exact('ownership_store.py',['position_rows','decimal_value'],store)
parse={'re':re,'ET':ET,'math':math}
exact('refresh_funds.py',['local','val','fund_identity','position_field','parse_position','parse'],parse)
hist={'re':re}
exact('sec_history.py',['field','documents'],hist)
loader={'re':re,'Decimal':Decimal,'ElementTree':ET,**hist,
 'POSITION_FIELDS':{'firm':('value','value_usd','sshPrnamt','shares','sshPrnamtType','share_type'),'fund':('valUSD','reported_value_usd','balance','balance','units','balance_units')}}
exact('materialize_ownership_archive_delta.py',['PositionIdentityError','position_values','native_isin','verify_position_identity','source_amount_field','raw_positions','exact_positions'],loader)
def isin_valid(s):
    if not re.fullmatch(r'[A-Z]{2}[A-Z0-9]{9}[0-9]',s):return False
    n=''.join(str(ord(c)-55) if c.isalpha() else c for c in s)
    return sum((v//10+v%10) for i,c in enumerate(reversed(n)) for v in [int(c)*(1+i%2)])%10==0
def h(b):return sha256(b).hexdigest()
def g(b):return sha1(('blob %d\0'%len(b)).encode()+b).hexdigest()
p=args.witness_zip
shard=args.raw_shard
pin='5d0b1c17634e229cb90e638c1858f3ebb25e16afcf5f80cd549e958693a43318'
assert file_digest(shard.open('rb'),'sha256').hexdigest()==pin
assert file_digest(p.open('rb'),'sha256').hexdigest()=='4aeac1825d29c813e753d44f0172ed62e6937c16112fd88891ee6d569f351e9e'
counts=Counter(); categories=Counter(); full=Counter(); raw_rows=[]; pointers=[]
with ZipFile(p) as z,tarfile.open(shard,'r:') as t,localcontext() as ctx:
    ctx.prec=70
    assert z.testzip() is None
    m=json.loads(z.read('PACKAGE_SHA256.json'))
    assert len(m)==244 and set(m)==set(z.namelist())-{'PACKAGE_SHA256.json'}
    assert all(h(z.read(n))==v for n,v in m.items())
    ids={}
    for n in z.namelist():
        if n.startswith('output/batch-') and n.endswith('/rows.jsonl.gz'):
            for ln in gzip.decompress(z.read(n)).splitlines():
                v=json.loads(ln);counts['witness_rows']+=1
                if 'cusip_isin_conflict' in v['holds']:raw_rows.append(v)
        elif n.startswith('output/batch-') and n.endswith('/filings.json'):
            ids.update(json.loads(z.read(n)))
    assert len(raw_rows)==4 and len({x['accession'] for x in raw_rows})==4
    for r in raw_rows:
        f=ids[r['accession']]; assert f['portfolio_date']==r['portfolio_date']=='2026-03-31' and f['shard_sha256']==pin
        c=t.extractfile(f['raw_member']).read(); assert h(c)==f['compressed_member_sha256']
        raw=gzip.decompress(c);assert h(raw)==f['source_sha256']
        nfile='input/fund/'+r['accession']+'.json.gz'; norm=z.read(nfile); assert g(norm)==f['normalized_git_blob']
        cached=json.loads(gzip.decompress(norm)); assert cached['report_date']==r['portfolio_date'] and len(cached['holdings'])==f['source_position_count']
        pos=loader['raw_positions'](raw,f['form'],'fund');assert len(pos)==f['source_position_count']
        node=pos[r['ordinal']-1]
        parsed=parse['parse_position'](node); cached_row=cached['holdings'][r['ordinal']-1]
        assert parsed==cached_row,(set(parsed)^set(cached_row),type(parsed))
        c=r['cusip_reported']; i=r['isin_reported']
        assert iden['cusip_valid'](c) and isin_valid(i) and i[:2] in ('US','CA') and i[2:11]!=c and c==parsed['cusip']
        assert loader['native_isin'](node)=={i}
        try:
            recovered=loader['verify_position_identity'](node,parsed,'fund',r['ordinal'])
        except loader['PositionIdentityError']:
            counts['row_identity_rejected']+=1
        else:
            counts['row_identity_passed']+=1
            assert parsed['isin']==i
            o=list(store['position_rows']({'accession':r['accession'],'holdings':[parsed]},'fund'))[0]
            if o[2]=='cusip:'+c and o[5]==i:counts['conflicting_cusip_selected_as_security_id']+=1
            if recovered:counts['attribute_restored']+=1
            categories[r['asset_category']]+=1
        # Whole-document check using exact raw parser's result, no actual DB or live admission.
        xml,= [xml for kind,xml in hist['documents'](raw) if kind==f['form']]
        rebuilt=parse['parse'](xml.encode(),cached['source'])
        rebuilt['form']=f['form']; rebuilt['accession']=r['accession']
        try:
            out=loader['exact_positions'](raw,rebuilt,'fund')
        except loader['PositionIdentityError'] as exc:
            # Error categories only. Never publish raw identifiers or accessions.
            full['identity_reject']+=1
        except Exception as exc:
            full['other_reject']+=1
        else:
            full['exact_positions_passed']+=1
            seq=list(store['position_rows'](rebuilt,'fund'))
            assert len(seq)==out[0]
            o=seq[r['ordinal']-1]
            if o[2]=='cusip:'+c and o[5]==i:full['conflicting_security_id_projected']+=1
        pointers.append(h((r['accession']+':'+str(r['ordinal'])).encode()))
print(json.dumps({'scope':'Actual retained four known conflicting valid US/CA native ISIN+literal CUSIP rows, exact #147 verification and existing store projection; no DB/canonical/production writes; full original parser replay, no new acquisition.',
 'package_manifest_checks':len(m),'actual_raw_gzip_and_original_checks':2*len(raw_rows),'normalized_git_blob_checks':len(raw_rows),'conflict_subset_count':len(raw_rows),'counts':dict(counts),'conflict_categories':dict(categories),'whole_document_results':dict(full),'opaque_conflict_pointer_digest':h(('\n'.join(sorted(pointers))+'\n').encode()),'exact_head':'40c10184c0e3d418a7f1e7e7266f195c1c1b0bd9'},sort_keys=True,indent=2))
