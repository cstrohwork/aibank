#!/usr/bin/env python3
"""Read-only retained Taiwan ranking QA. No networking or canonical writes.
Run with dec/June NPIF/PSPF ZIPs named twdec.zip, npifjune.zip, twpspf.zip
and five pinned source envelopes named retirement/insurance/npif-dec/npif-june/pspf.json.
Output is a typed *hold* pointer receipt, not a new holding or DB."""
import argparse, collections, hashlib, json, pathlib, re, subprocess, tempfile, unicodedata, zipfile
from decimal import Decimal

ARCHIVES={
'twdec':(17773517850,51601227033,'0e14107603b8925853d9e72faaa86b2d00ea9011b065de97e9d924cef87578ed',4939798,'2027-03-24T14:07:34Z'),
'npifjune':(17768423799,51589730907,'4f6006250b92d0c28084e8400dba96eeea43e6fef3bb30559c6ab03345b7d4c7',428013,'2027-03-24T12:57:29Z'),
'twpspf':(17754515354,51551958179,'b7ed2caa9d9e8f622a156572f974877733819d90b95d9c86939fd392d967ff6b',671436,'2027-03-24T09:06:37Z')}
# Pin existing Git envelope and payload manifest, independent of ZIP metadata.
CAPS={
'retirement':('twdec','retirement','37f5c7824099602d39c1eef1dc035c45abeb42d8','c01f2d42141cb7374fa09f240001887708575e2e','5369efadb4d194cf4c1173052c9fdf4614c7696e635e841b393f66b92733ee49','1235290c63f8aedfdffce0c29221cc68de443541527ba3f6c53e047fa7fabb10','2025H2_r33'),
'insurance':('twdec','insurance','679ac4c16149017503ee376a6236547c51214d0c','54fa8e7c81e09f3d16cb5684ed0e907d61911c85','97d313dd5dec88e158990a15c6977592bbe1ed5fa9426b7bbee26da689c8ff42','1870e9719be73be13460429b9a74e5cd9f1d8ed3f3c77d1c9feeac603a7f8cb0','2025H2_r33'),
'npif-dec':('twdec','npif','6604781c11e3bcef9251afe4a07171c68b239d77','90ca3cb8cb17ebe8b81bc30c501b0b7c7f4628dc','eb9d806968aee3e4a326385842a3bbae4885c5a727c7e96c2dc68dfc87a9e256','7b17a9b018e35561a85b68868cb82e49b005c080868c37435c90f45fa8490615','2025H2_r33'),
'npif-june':('npifjune','npif','652141117e5690bd2eb3240f6108f8201045a204','85be3d101aa004e87baa89ee889234e0fcf1ac02','46e9eb22a59fb724388039d1971bc2d96c37b05fb6a5711a672e7a20a1d13da8','ba78a4419bed8f5cd900b6853c3c5304ec838f574b053c2d191512cba50c58b0','2026H1_r32'),
'pspf':('twpspf','source','88fbf665d06ac01c32a656652c018db10edc990b','a1d2193d7db71eccdd26ca52db57c109e442f560','7f9094361b4bc4ba65fcca84a1e26b29d6602e86839bc309b63eb6af225ba95d','b91bc26e72a54b4b59203b2e431783c9f6a66de0ed73eea2cdf8a8772f86bc42','2026H1_r28')}
BLF_LICENSE='6ec8eb01d0eb20b775641c87e949c598a412814124ff5fd3f3e71863c8d93dd2'
UNKNOWN=('effective_or_transaction_date','latest_position_specific_amendment_date','market_value','market_value_currency','native_currency','original_public_filing_date','ownership_denominator_shares','pct_portfolio','reported_holding_pct','reported_isin','reported_manager_observation_id','reported_share_class','reported_ticker','shares','trade_date','ultimate_parent_id')
PAGES={'retirement':{1:('新制勞工退休基金','all_reported_equity'),3:('舊制勞工退休基金','all_reported_equity'),5:('新制勞工退休基金','direct_managed_equity'),7:('舊制勞工退休基金','direct_managed_equity'),9:('新制勞工退休基金','outsourced_domestic_equity'),10:('舊制勞工退休基金','outsourced_domestic_equity')},
'insurance':{1:('勞工保險基金','all_reported_equity'),3:('勞工保險基金','direct_managed_equity'),5:('勞工保險基金','outsourced_domestic_equity')},
'npif-dec':{1:('國民年金保險基金','all_reported_equity'),2:('國民年金保險基金','direct_managed_equity'),3:('國民年金保險基金','outsourced_domestic_equity')},
'npif-june':{1:('國民年金保險基金','all_reported_equity'),3:('國民年金保險基金','direct_managed_equity'),5:('國民年金保險基金','outsourced_domestic_equity')},
'pspf':{1:('公務人員退休撫卹基金 (Public Service Pension Fund, Taiwan)','all_reported_domestic_equities'),3:('公務人員退休撫卹基金 (Public Service Pension Fund, Taiwan)','direct_managed_domestic_equity'),18:('公務人員退休撫卹基金 (Public Service Pension Fund, Taiwan)','externally_managed_domestic_equity')}}
def sha(b):return hashlib.sha256(b).hexdigest()
def gitblob(b):return hashlib.sha1(('blob '+str(len(b))+'\0').encode()+b).hexdigest()
def check(c,m):
    if not c: raise ValueError(m)
def norm(s):return re.sub(r'\s+','',unicodedata.normalize('NFKC',s))
def read_page(raw,name,page):
    with tempfile.TemporaryDirectory() as td:
        p=pathlib.Path(td)/'source.pdf';p.write_bytes(raw)
        return subprocess.run(['pdftotext','-layout','-f',str(page),'-l',str(page),str(p),'-'],check=True,capture_output=True).stdout
def parse_page(data,name,page,as_of):
    text=data.decode('utf-8'); lines=text.splitlines(); nn=norm(text)
    expected_date='114年12月31日' if as_of=='2025-12-31' else '115年6月30日'
    check(expected_date in nn,name+' date')
    holder,scope=PAGES[name][page]
    if name=='pspf':
        check('退撫基金' in nn,'PSPF holder')
        tokens={1:'持有前10大國內個股及債券比例',3:'自營國內股票持有前10大個股',18:'國內委託投資之前10大持股'}
        denom={1:'占整體股票投資比例(%)',3:'占自行經營股票投資比例(%)',18:'占委託經營股票投資比例(%)'}[page]
        check(tokens[page] in nn,'PSPF scope')
        # First page has equity & bond columns; denominator text interleaved.
        check(denom.removesuffix('投資比例(%)') in nn and '投資比例(%)' in nn,'PSPF weight denom')
    else:
        check(norm(holder) in nn,name+' holder')
        if scope.startswith('direct'):check('自營前十大' in nn,name+' direct scope')
        elif scope.startswith('outsourced'):check('委外投資' in nn,name+' outsourced scope')
        else:check('前十大持' in nn and '自營前十大' not in nn and '委外投資' not in nn,name+' overall scope')
        check('占全部股票' in nn and '投資比率(%)' in nn,name+' denominator')
        denom='占全部股票投資比率(%)'
        check('不含ETF' in nn and '受益憑證' in nn,name+' exclusions')
        check(('特別股' in nn)==(name=='retirement' and page in (3,7)),name+' preferred scope')
    tuples=[]
    for line in lines:
        if name=='npif-dec' and page in (1,2):
            line=line[:35]  # independently observed equity column ends before right bond column
        # Read the first equity value in each row, ignoring any adjacent bond table.
        if name=='pspf' and page==18:
            m=re.match(r'^\s*(\d{1,2})\s+(\S+)\s+(\d+\.\d\d)\s*$',line)
            if m:tuples.append((int(m[1]),norm(m[2]),m[3]))
        else:
            m=re.match(r'^\s*(\S.*?)\s+(\d+\.\d\d)(?:\s+.*)?$',line)
            if m and re.search('[\u3400-\u9fff]',m[1]):
                tuples.append((len(tuples)+1,norm(m[1]),m[2]))
    check(len(tuples)==10 and [x[0] for x in tuples]==list(range(1,11)),f'{name} p{page} rank table: {tuples}')
    w=[Decimal(x[2]) for x in tuples]
    check(all(0<=x<=100 for x in w) and w==sorted(w,reverse=True) and sum(w)<=100,'weight bounds/order')
    return holder,scope,denom,tuples

def verify(base):
    archives={}; archive_summary={}
    for n,(aid,run,h,size,expires) in ARCHIVES.items():
        b=(base/(n+'.zip')).read_bytes();check(len(b)==size and sha(b)==h,n+' archive pin')
        z=zipfile.ZipFile(base/(n+'.zip'));check(z.testzip() is None and len(z.namelist())==len(set(z.namelist())),n+' CRC or duplicate ZIP member')
        archives[n]=z;archive_summary[n]={'artifact_id':aid,'run_id':run,'sha256':h,'bytes':size,'expires_at':expires,'crc':'PASS'}
    docs=[]; scopes=[]; positions=[]; raw_stage_checked=0; extracts_checked=0; stored_page_checked=0
    for name,(arch,member,commit,blob,caps_sha,manifest_sha,suffix) in CAPS.items():
        z=archives[arch]; b=(base/(name+'.json')).read_bytes()
        check(sha(b)==caps_sha and gitblob(b)==blob,name+' capsule pin')
        c=json.loads(b); st={k:v.encode() for k,v in c['staged_files_utf8_exact'].items()}
        check(sha(st['manifest.json'])==manifest_sha,name+' manifest pin')
        manifest=json.loads(st['manifest.json']);check(manifest['schema_version']=='international-ownership-stage-v1' and manifest['canonical_merge_performed']==False,name+' manifest scope')
        raw=z.read(member+'.pdf');check(sha(raw)==manifest['source_sha256']==c['raw_pdf_sha256'] and len(raw)==c['raw_pdf_bytes'],name+' PDF')
        if name!='pspf':check(sha(z.read('license.html'))==BLF_LICENSE,name+' license')
        fact_name='facts.json' if name=='pspf' else member+'-facts.json'
        f=json.loads(c['facts_utf8_exact']);zf=json.loads(z.read(fact_name))
        # Corrected PSPF facts include explicitly separate index-verification metadata.
        for k in ('portfolio_as_of_date','retrieved_at','source_sha256','source_bytes','source_record_id','source_url'):
            check(f[k]==zf[k],name+' facts '+k)
        check(f['source_sha256']==sha(raw) and f['source_bytes']==len(raw),name+' source facts')
        ledger=json.loads(z.read('requests.json'));check(any(x['sha256']==sha(raw) and x['bytes']==len(raw) and x['url']==f['source_url'] and x.get('status',x.get('http_status'))==200 for x in ledger),name+' source ledger')
        license_hash=f.get('license_sha256',f.get('license_page_sha256'))
        check(any(x['sha256']==license_hash and x.get('status',x.get('http_status'))==200 for x in ledger),name+' license ledger')
        all_payloads={**st,'source.pdf':raw}
        for k,v in manifest['files'].items():
            p=all_payloads[k];check(sha(p)==v['sha256'] and len(p)==v['bytes'],name+' payload '+k)
            check(v['rows']==(len(p.splitlines()) if k.endswith('.jsonl') else None),name+' payload count '+k)
            raw_stage_checked+=1
            if arch=='twdec':check(z.read(f"staged/tw_blf_ranked_domestic_equity/{sha(raw)}/{k}")==p,name+' ZIP/capsule equality '+k)
        if arch=='twdec':check(z.read(f"staged/tw_blf_ranked_domestic_equity/{sha(raw)}/manifest.json")==st['manifest.json'],name+' archive manifest equality')
        v={k.removesuffix('.jsonl'):[json.loads(x) for x in p.splitlines()] for k,p in st.items() if k.endswith('.jsonl')}
        doc,=v['source_documents']; pos=v['positions']; q=v['quarantine']; sec=v['securities']; ent=v['entities']
        n=len(PAGES[name])*10
        check(manifest['counts']=={'source_documents':1,'positions':n,'securities':n,'quarantined':n,'entities':len(set(x[0] for x in PAGES[name].values()))},name+' counts')
        check(len(pos)==len(q)==len(sec)==n,name+' counts rows')
        check(doc['source_sha256']==sha(raw) and doc['retrieval_timestamp']==f['retrieved_at']==manifest['retrieved_at'] and doc['source_row_denominator']==n and doc['frequency']=='semiannual',name+' date and denominator')
        as_of=doc['portfolio_as_of_date']; pub=doc['source_document_publication_date']
        check(as_of==f['portfolio_as_of_date'] and pub==f.get('publication_date',f.get('source_document_publication_date')) and as_of<pub<f['retrieved_at'][:10],name+' chronology')
        check(all(doc[k] is None for k in ('original_public_filing_date','latest_position_specific_amendment_date','native_currency','marketwide_ownership_denominator')),name+' document nulls')
        qmap={x['position_id']:x for x in q};smap={x['security_id']:x for x in sec};emap={x['entity_observation_id']:x for x in ent}
        check(len(qmap)==len(smap)==n,name+' duplicate IDs')
        check(all(x['canonical_entity_id'] is None and x['ultimate_parent_id'] is None for x in ent) and all(x['canonical_security_id'] is None for x in sec),name+' premature link')
        for page in PAGES[name]:
            out=read_page(raw,name,page);extracts_checked+=1
            txtname=('page-1.txt' if name=='pspf' and page==1 else f'{member}-page-{page}.txt') 
            if txtname in z.namelist():check(out==z.read(txtname),name+' stored page '+str(page));stored_page_checked+=1
            holder,scope,denom,tups=parse_page(out,name,page,as_of)
            rows=sorted((x for x in pos if x['source_pdf_page']==page),key=lambda x:x['source_rank'])
            check(len(rows)==10,name+' scope row count')
            for p,(rank,label,weight) in zip(rows,tups):
                check((p['source_rank'],norm(p['reported_security_name']),p['reported_asset_class_weight_pct'])==(rank,label,weight),name+' exact source tuple '+str(page)+'/'+str(rank))
                check(p['reported_holder_name']==holder and p['portfolio_scope']==scope and p['reported_weight_denominator']==denom and p['source']==doc['source'],name+' typed scope')
                check(p['portfolio_as_of_date']==as_of and p['source_document_publication_date']==pub and p['source_vintage_available_from']==f['retrieved_at'] and p['source_document_id']==doc['source_document_id'],name+' row date/source')
                check(all(p[k] is None for k in UNKNOWN) and p['frequency']=='semiannual' and p['aggregation_eligibility'].startswith('withheld_'),name+' semantics/hold')
                qq=qmap[p['position_id']];ss=smap[p['security_id']];ee=emap[p['holder_observation_id']]
                check(qq['security_id']==p['security_id'] and qq['source_document_id']==p['source_document_id'] and qq['disposition']=='hold_from_canonical_linkage_and_aggregation' and qq['portfolio_scope']==scope,name+' hold pointer')
                check(ss['reported_security_name']==p['reported_security_name'] and ss['source_document_id']==p['source_document_id'] and ee['reported_name']==holder,name+' identity pointer')
                positions.append((name,as_of,holder,scope,label,p['position_id']))
            scopes.append({'document_id':doc['source_document_id'],'source_record_id':doc['source_record_id'],'source_pdf_page':page,'source_date_basis':'printed report heading','portfolio_as_of_date':as_of,'reported_holder_name':holder,'source_scope':scope,'portfolio_scope_id':rows[0]['portfolio_scope_id'],'source_rank_basis':'table row order' if not(name=='pspf' and page==18) else 'explicit rank','rank_rows':10,'reported_weight_sum_pct':format(sum(Decimal(x[2]) for x in tups),'.2f'),'reported_weight_denominator':denom,'ordered_position_id_sha256':sha(('\n'.join(x['position_id'] for x in rows)+'\n').encode()),'canonical_eligible':0,'nonadditive':True})
        path='CapitalSignal/source-handoffs/'+('tw_pspf_ranked_domestic_equity_' if name=='pspf' else 'tw_blf_'+member+'_ranked_domestic_equity_')+suffix+'.json'
        docs.append({'name':name,'artifact_id':ARCHIVES[arch][0],'capsule_commit':commit,'capsule_blob':blob,'capsule_sha256':caps_sha,'capsule_path':path,'source_id':doc['source_document_id'],'source_record_id':doc['source_record_id'],'raw_pdf_sha256':sha(raw),'manifest_sha256':manifest_sha,'position_payload_sha256':manifest['files']['positions.jsonl']['sha256'],'as_of_date':as_of,'source_publication_date':pub,'source_publication_date_basis':'retained official catalogue metadata; original catalogue bytes not retained','observed_vintage_at':f['retrieved_at'],'initial_filing_date':None,'latest_position_amendment_date':None,'trade_date':None,'frequency':'semiannual','native_currency':None,'source':doc['source'],'source_url':doc['source_url'],'license_url':doc['source_license_url'],'license_statement':doc['source_license_statement'],'attribution':doc['attribution'],'license_raw_reverified':name!='pspf','ranked_observations':n,'canonical_eligible':0})
    check(len(positions)==len(set(p[-1] for p in positions))==180,'duplicate/missing retained observations')
    counts=collections.Counter((p[1],p[0]=='pspf') for p in positions)
    same=collections.defaultdict(set);cross=collections.defaultdict(set)
    for n,date,holder,scope,label,_ in positions:
        same[date,holder,label].add(scope)
        cross[date,label].add(holder)
    return {'schema':'source-stage-ranked-hold-pointer-qa-v1','owner':'#75 only','independent_qa':'R59, disjoint from R57 June 90 BLF rows; retained only','archives':archive_summary,'documents':docs,'scopes':scopes,'counts':{'source_documents':5,'held_ranked_observations':180,'BLF_2025_12_31':counts['2025-12-31',False],'BLF_2026_06_30_NPIF':counts['2026-06-30',False],'PSPF_2026_06_30':counts['2026-06-30',True],'nonadditive_scopes':len(scopes),'verified_manifest_payloads':raw_stage_checked,'fresh_pdf_page_extractions':extracts_checked,'retained_page_byte_checks':stored_page_checked,'same_date_holder_literal_name_multiscope_groups':sum(len(x)>1 for x in same.values()),'same_date_literal_name_multiholder_groups':sum(len(x)>1 for x in cross.values()),'unique_literal_name_strings':len(set(x[4] for x in positions)),'canonical_eligible':0,'new_rows':0,'source_requests':0},'limitations':['Ranked domestic equity exposure percent, never shares, issuer ownership %, whole-fund pct or additive firm holding.','Names are literal source labels, not resolved classes/legal entities; no transliteration/alias link made.','No marketwide denominator; no evidence of entire holdings or excluded source dates.','PSPF prior official license/index facts preserved but raw license/index bytes absent from retained ZIP; do not claim revalidation of source rights or earlier public availability.','KDP, AAPL, NVDA canonical coverage unavailable; rank table cannot establish absence.','R57 90 June BLF observations remain separately pinned; cumulative priority TW denominator remains 240 BLF+separate30 PSPF held, not increased.'],'canonical_write':False}
if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('directory',type=pathlib.Path);a.add_argument('output',type=pathlib.Path);args=a.parse_args()
    out=verify(args.directory);args.output.write_text(json.dumps(out,ensure_ascii=False,sort_keys=True,indent=2)+'\n')
    print(json.dumps(out['counts'],sort_keys=True))
