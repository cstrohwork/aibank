#!/usr/bin/env python3
"""Review-only exact Pine Valley two-original roster; independent raw/current SQL witness.
Does not modify annual_votes, the immutable shard, shared archive, or held accession.
"""
import argparse,collections,decimal,gzip,hashlib,json,pathlib,re,sqlite3,tarfile,xml.etree.ElementTree as ET
from contextlib import closing
import npx_voting as v
from npx_series_sqlite_parity import compare_rows
from npx_held_row_review_readback import independently_check_identity,direct,values,tag,quantity
from npx_isolated_gap_hold_review import A as OLD,ASSET as OLD_ASSET,RECEIPT as GAP_RECEIPT,RAW as OLD_RAW,GZIP as OLD_GZIP
CIK='0001975417'
CURRENT='0001975417-26-000010'
CURRENT_RAW='d36e0115f3991cb4a665fae529f3a7b79ef1215aa2c39cb19b1831010e70e1d7'
CURRENT_ASSET='9f5d5900a123fda04740fc49f640f7902f0fe40c6b536f495ca91b5b473fe640'
CHECKPOINT='9eeccbcad43a7b0d51b15c129dd972b50921f9955ae30bf183ecc011ad864662'
CHECKPOINT_GZ='47056febaf512e01ddc47741f3fa6ca5ad0b3299951b8231be2652c75141154a'
CHECKPOINT_MANIFEST='39230cde84a2e4260a61b53725c8f7b65fec62705b26c700e4794c71d4e745b4'
ARCHIVE='d716176cb9d46ecea6960fb49827cf1d5267860f'
LEDGER='a757e05fda37863f9e53919f848c05004d0fdfd22d6426eab4957f075882bb60'
BASE='42728648cfe5532c9a1eb8d1e6bd02b4e450bd18ade684378487b3ca66929d46'
OLD_REVIEW='ceaa709086a08fb60392bfd91a9737e8e954473e061cb660c5c501121d2bd41f'
OLD_SQL='3d0d36a4b39a4e0556fc7f66dd3283f7e4a586739e18bebb63ff0de6e26ef833'
def sha(b):return hashlib.sha256(b).hexdigest()
def fsha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def readonly(p):return sqlite3.connect(p.resolve().as_uri()+'?mode=ro&immutable=1',uri=True)
def unique(root,key,required=True):
    nodes=[x for x in root.iter() if tag(x)==key]
    if len(nodes)!=1:
        if not nodes and not required:return None
        raise ValueError('missing/ambiguous '+key)
    t=(nodes[0].text or '').strip()
    if not t:raise ValueError('empty '+key)
    return t
def cover_proof(raw,src,period):
    docs=re.findall(rb'<XML>\s*(.*?)\s*</XML>',raw,re.S|re.I)
    if not docs or len(docs)!=len(re.findall(rb'<XML>',raw,re.I)) or any(re.search(rb'<!DOCTYPE|<!ENTITY',x,re.I) for x in docs):
        raise ValueError('invalid document wrappers')
    roots=[ET.fromstring(x) for x in docs]
    c,=[r for r in roots if tag(r)=='edgarSubmission']
    ident={'accession':src['accession'],'cik':CIK,'form':'N-PX','filing_date':src['filing_date'],'source_report_period':period,'source_report_type':'INSTITUTIONAL MANAGER VOTING REPORT','amendment_type':None,'source_identity_witness':{'sec_header_cik':CIK,'cover_cik_as_filed':CIK,'archive_cik':CIK,'leading_zero_normalized':False}}
    independently_check_identity(raw,roots,src,ident)
    keys=('registrantType','yearOrQuarter','reportCalendarYear','name','fileNumber','reportingCrdNumber','reportingSecFileNumber','confidentialTreatment','explanatoryChoice','otherIncludedManagersCount','isAmendment','amendmentNo','amendmentType')
    scope={k:unique(c,k,required=k not in ('isAmendment','amendmentNo','amendmentType')) for k in keys}
    rows=[n for root in roots if tag(root)=='proxyVoteTable' for n in root if tag(n)=='proxyTable']
    scope['series_tokens']=values(c,'seriesId')+values(c,'idOfSeries')+sorted({i for node in rows for i in values(node,'voteSeries')})
    scope['manager_tokens']=sorted({i for node in rows for k in ('voteManager','otherManager') for i in values(node,k)})
    scope['notice_other_reporting_tokens']=values(c,'otherReportingPerson')+values(c,'otherManager')
    return {**ident,'scope':scope,'source_rows':len(rows)},rows
def review_scope(proofs,roster):
    """Exact witness scope, not canonical policy. No amendment or missing roster override."""
    if sorted(roster)!=sorted((OLD,CURRENT)) or len(proofs)!=2 or {p['accession'] for p in proofs}!={OLD,CURRENT}:
        raise ValueError('unknown or incomplete calendar roster')
    items={p['accession']:p for p in proofs}
    for key,period in ((OLD,'2025-06-30'),(CURRENT,'2026-06-30')):
        p=items[key];s=p['scope']
        if (p['cik'],p['form'],p['source_report_period'],p['source_report_type'],p['amendment_type'])!=(CIK,'N-PX',period,'INSTITUTIONAL MANAGER VOTING REPORT',None):
            raise ValueError('wrong identity or cycle')
        if (s['registrantType'],s['yearOrQuarter'],s['reportCalendarYear'],s['confidentialTreatment'],s['explanatoryChoice'],s['otherIncludedManagersCount'])!=('IM','YEAR',period[:4],'N','N','0') or s['isAmendment'] not in (None,'N') or s['amendmentNo'] is not None or s['amendmentType'] is not None or s['series_tokens'] or s['manager_tokens'] or s['notice_other_reporting_tokens']:
            raise ValueError('unproven standalone annual scope')
    for k in ('name','fileNumber','reportingCrdNumber','reportingSecFileNumber'):
        if not items[OLD]['scope'][k] or items[OLD]['scope'][k]!=items[CURRENT]['scope'][k]:
            raise ValueError('conflicting manager identity')
    return {'distinct_source_cycles':True,'identical_source_identity':True,'amendment_notice_or_other_manager_present':False,'current_original_source_rows':items[CURRENT]['source_rows'],'historical_held_source_rows':items[OLD]['source_rows'],'annual_rows_added':0,'requires_independent_policy_review':True}
def copy_exact_scope(db,output):
    # A portable review witness of the two known accession identities only.
    # Copy actual checkpoint rows, not a newly generated eligibility/release slice.
    if output.exists():raise FileExistsError(output)
    tmp=output.with_suffix('.partial')
    if tmp.exists():raise FileExistsError(tmp)
    schema=db.execute("SELECT type,name,sql FROM sqlite_master WHERE sql IS NOT NULL ORDER BY rowid").fetchall()
    tables=[(name,sql) for kind,name,sql in schema if kind=='table']
    counts={};pins={}
    with closing(sqlite3.connect(tmp)) as sub:
        sub.execute('PRAGMA foreign_keys=ON')
        for name,sql in tables:
            cols=db.execute("PRAGMA table_info("+name+")").fetchall()
            assert any(c[1]=='accession' for c in cols)
            keys=[c[1] for c in sorted([x for x in cols if x[5]],key=lambda c:c[5])]
            assert keys
            rows=db.execute("SELECT * FROM "+name+" WHERE accession IN (?,?) ORDER BY "+','.join(keys),(OLD,CURRENT)).fetchall()
            sub.execute(sql)
            sub.executemany("INSERT INTO "+name+" VALUES ("+','.join('?' for _ in cols)+")",rows)
            counts[name]=len(rows);pins[name]=sha(json.dumps(rows,sort_keys=True,separators=(',',':'),ensure_ascii=False).encode())
        for kind,name,sql in schema:
            if kind in ('index','view'):sub.execute(sql)
        sub.commit()
    with closing(readonly(tmp)) as sub:
        for name,_ in tables:
            cols=sub.execute("PRAGMA table_info("+name+")").fetchall()
            keys=[c[1] for c in sorted([x for x in cols if x[5]],key=lambda c:c[5])]
            rows=sub.execute("SELECT * FROM "+name+" ORDER BY "+','.join(keys)).fetchall()
            assert rows==db.execute("SELECT * FROM "+name+" WHERE accession IN (?,?) ORDER BY "+','.join(keys),(OLD,CURRENT)).fetchall()
            assert len(rows)==counts[name] and sha(json.dumps(rows,sort_keys=True,separators=(',',':'),ensure_ascii=False).encode())==pins[name]
        assert counts['archive_inventory']==2 and counts['filings']==1 and counts['proposals']==counts['vote_splits']==213 and counts['ingestion_errors']==1
        assert sub.execute('SELECT count(*) FROM annual_votes').fetchone()==(0,)
        assert sub.execute('SELECT count(*) FROM as_filed_votes').fetchone()==(213,)
        assert sub.execute('PRAGMA integrity_check').fetchone()==('ok',) and not sub.execute('PRAGMA foreign_key_check').fetchall()
    tmp.rename(output)
    return {'scope':'Two-accession read-only checkpoint extract for independent audit; not candidate or admission','bytes':output.stat().st_size,'sha256':fsha(output),'table_counts':counts,'ordered_full_table_sha256':pins,'as_filed_rows':213,'annual_rows':0,'integrity_fk':'pass'}
def run(archive,ledger,baseline,manifest,checkpoint_gz,checkpoint,old_asset,old_review,old_sql,current_asset,scope_db,output):
    if not __debug__:raise RuntimeError('assertions required')
    if output.exists():raise FileExistsError(output)
    b=archive.read_bytes();assert hashlib.sha1(f'blob {len(b)}\0'.encode()+b).hexdigest()==ARCHIVE
    state=json.loads(gzip.decompress(b));assert OLD not in state and sorted(k for k,x in state.items() if x['cik']==CIK and x['form'] in ('N-PX','N-PX/A') and x['filing_date'].startswith('2026'))==[CURRENT]
    rs=json.loads(ledger.read_bytes());assert sha(json.dumps(rs,sort_keys=True,separators=(',',':')).encode())==LEDGER
    roster=[x for x in rs if x['reporting_investor_id']=='cik:'+CIK];led={r['accession']:r for r in roster};assert sorted(led)==sorted((OLD,CURRENT)) and len(roster)==2
    assert led[CURRENT]['as_filed_proposals']==213 and led[CURRENT]['annual_proposals']==0 and led[CURRENT]['disposition']=='filer_unresolved' and led[OLD]['disposition']=='ingestion_held' and all(x['filer_has_unresolved'] and not x['filer_has_amendment'] for x in roster)
    assert fsha(baseline)==BASE and fsha(old_review)==OLD_REVIEW and fsha(old_sql)==OLD_SQL
    with closing(readonly(baseline)) as db:
        assert not db.execute('SELECT accession FROM filings WHERE accession IN (?,?) UNION SELECT accession FROM ingestion_errors WHERE accession IN (?,?)',(OLD,CURRENT,OLD,CURRENT)).fetchall()
    assert manifest.stat().st_size==4121 and fsha(manifest)==CHECKPOINT_MANIFEST
    m=json.loads(manifest.read_bytes());assert (m['partition'],m['partition_count'],m['database_sha256'],m['gzip_sha256'],m['gzip_bytes'],m['baseline_sha256'])==(57,64,CHECKPOINT,CHECKPOINT_GZ,40885456,BASE)
    assert checkpoint_gz.stat().st_size==40885456 and fsha(checkpoint_gz)==CHECKPOINT_GZ and fsha(checkpoint)==CHECKPOINT
    assert fsha(old_asset)==OLD_ASSET and old_asset.stat().st_size==256000 and fsha(current_asset)==CURRENT_ASSET and current_asset.stat().st_size==40632320
    with tarfile.open(old_asset,'r:') as t:
        member=t.getmember('gap-receipt.json');assert member.isfile() and member.size==24326
        gap=t.extractfile(member).read();assert sha(gap)==GAP_RECEIPT
        osrc=json.loads(gap)['captured'][OLD]
        member=t.getmember(OLD+'.txt.gz');assert member.isfile() and member.size==9278
        gz=t.extractfile(member).read();assert sha(gz)==OLD_GZIP;old=gzip.decompress(gz);assert len(old)==133183 and sha(old)==OLD_RAW
    src=state[CURRENT]
    assert (src['release_asset_sha256'],src['raw_bytes'],src['archive_bytes'],src['sha256'])==(CURRENT_ASSET,151631,10786,CURRENT_RAW)
    with tarfile.open(current_asset,'r:') as t:
        mem=[m for m in t.getmembers() if m.name.endswith(src['raw_file'])];assert len(mem)==1 and mem[0].isfile() and mem[0].size==src['archive_bytes']
        with t.extractfile(mem[0]) as z,gzip.GzipFile(fileobj=z) as f:cur=f.read(151632)
    assert len(cur)==151631 and sha(cur)==CURRENT_RAW
    for row,source in ((led[OLD],osrc),(led[CURRENT],src)):
        assert (row['accession'],row['source_raw_sha256'],row['source_url'],row['form'],row['filing_date'],row['reporting_investor_id'])==(source['accession'],source['sha256'],source['source'],source['form'],source['filing_date'],'cik:'+source['cik'])
    older,old_rows=cover_proof(old,osrc,'2025-06-30');newer,new_rows=cover_proof(cur,src,'2026-06-30');decision=review_scope([older,newer],list(led));assert (len(old_rows),len(new_rows))==(189,213)
    proof=json.loads(old_review.read_bytes());assert proof['quantity_conflicts'][0]['source_ordinal']==106 and proof['canonical_rows_added']==proof['annual_rows_added']==0
    with closing(readonly(old_sql)) as db:
        assert db.execute('SELECT count(*) FROM review_rows WHERE admission=0').fetchone()==(189,)
        assert db.execute('SELECT count(*) FROM review_splits').fetchone()==(189,)
        old_diff=[]
        for i,node in enumerate(old_rows,1):
            f=direct(node);spl=[direct(x) for x in node.iter() if tag(x)=='voteRecord']
            r=db.execute('SELECT raw_fields,row_gate FROM review_rows WHERE accession=? AND source_ordinal=?',(OLD,i)).fetchone()
            assert json.loads(r[0])==f
            assert [(j,json.loads(s)) for j,s in db.execute('SELECT split_ordinal,raw_fields FROM review_splits WHERE accession=? AND source_ordinal=? ORDER BY split_ordinal',(OLD,i))]==list(enumerate(spl,1))
            total=quantity(f.get('sharesVoted'));ss=[quantity(s.get('sharesVoted')) for s in spl];mismatch=total is not None and ss and all(x is not None for x in ss) and total!=sum(ss,decimal.Decimal(0))
            assert bool(mismatch)==(r[1]=='strict_row_rejected')
            if mismatch:old_diff.append([i,str(total),str(sum(ss,decimal.Decimal(0)))])
        assert old_diff==[[106,'625.42392','625.4239']]
        assert db.execute('PRAGMA integrity_check').fetchone()==('ok',) and not db.execute('PRAGMA foreign_key_check').fetchall()
    with closing(readonly(checkpoint)) as db,closing(v.open_db(':memory:')) as replay:
        assert db.execute('PRAGMA integrity_check').fetchone()==('ok',) and not db.execute('PRAGMA foreign_key_check').fetchall()
        inventory=db.execute('SELECT accession,form,filing_date,raw_sha256 FROM archive_inventory WHERE filer_cik=? ORDER BY accession',(CIK,)).fetchall()
        assert inventory==[(r['accession'],r['form'],r['filing_date'],r['source_raw_sha256']) for r in sorted(roster,key=lambda r:r['accession'])]
        assert db.execute('SELECT error FROM ingestion_errors WHERE accession=?',(OLD,)).fetchone()==(led[OLD]['source_error'],)
        assert db.execute('SELECT count(*) FROM proposals WHERE accession=?',(OLD,)).fetchone()==(0,)
        assert not db.execute('SELECT accession FROM filings WHERE accession=?',(OLD,)).fetchall()
        v.inventory(replay,[(CURRENT,src)]);assert v.ingest(replay,CURRENT,cur)
        counts,hashes=compare_rows(db,replay,CURRENT);assert counts['proposals']==213 and counts['ingestion_errors']==counts['vote_eligibility']==0
        assert db.execute('SELECT count(*) FROM annual_votes WHERE accession IN (?,?)',(OLD,CURRENT)).fetchone()==(0,)
        exact=collections.Counter();duplicate=collections.Counter();forcusip=collections.Counter();view_checks=collections.Counter()
        for i,node in enumerate(new_rows,1):
            fields=direct(node);spl=[direct(x) for x in node.iter() if tag(x)=='voteRecord']
            actual=db.execute('SELECT raw_fields FROM proposals WHERE accession=? AND ordinal=?',(CURRENT,i)).fetchone()
            assert actual and json.loads(actual[0])==fields
            assert [(j,json.loads(s)) for j,s in db.execute('SELECT split_ordinal,raw_fields FROM vote_splits WHERE accession=? AND ordinal=? ORDER BY split_ordinal',(CURRENT,i))]==list(enumerate(spl,1))
            for table,col,k in (('proposal_categories','category','categoryType'),('proposal_series','series_id','voteSeries'),('proposal_managers','manager_reference','voteManager')):
                got=[x[0] for x in db.execute(f'SELECT {col} FROM {table} WHERE accession=? AND ordinal=? ORDER BY {col}',(CURRENT,i))]
                assert got==values(node,k);exact[table]+=len(got)
            total=quantity(fields.get('sharesVoted'));ss=[quantity(x.get('sharesVoted')) for x in spl]
            assert total is not None and ss and all(x is not None for x in ss) and total==sum(ss,decimal.Decimal(0))
            # Independently recompute the per-proposal three metric families.
            # REAL amounts/rates are only presentation; exact trusted shares remain text.
            assert total>0 and len(spl)==1 and spl[0]['howVoted']=='FOR' and spl[0]['managementRecommendation']=='FOR'
            pv=db.execute('SELECT reconciliation_status,trusted_voted,eligible_shares,eligible_not_voted,participation_rate,eligible_non_vote_rate,eligibility_status,explicit_no_vote FROM as_filed_vote_participation WHERE accession=? AND ordinal=?',(CURRENT,i)).fetchone()
            assert pv and pv[0]=='reconciled' and quantity(pv[1])==total and pv[2:]==(None,None,None,None,'unavailable',0)
            op=db.execute('SELECT exact_trusted_voted,reconciled_cast_shares,proposal_opposition_denominator,against_proposal_shares,against_management_shares,aligned_management_shares,management_alignment_denominator,no_recommendation_shares,unknown_management_shares,against_proposal_rate,against_management_rate,management_alignment_rate,management_alignment_coverage FROM as_filed_proposal_opposition WHERE accession=? AND ordinal=?',(CURRENT,i)).fetchone()
            assert op and quantity(op[0])==total and op[1:]==(float(total),float(total),0,0,float(total),float(total),0,0,0.0,0.0,1.0,1.0)
            assert not db.execute("SELECT classification FROM as_filed_vote_classifications WHERE accession=? AND ordinal=? AND classification IN ('ABSTAIN','NOT_VOTED')",(CURRENT,i)).fetchall()
            view_checks.update({'participation_unknown':1,'proposal_opposition_zero':1,'management_opposition_zero':1,'management_alignment_one':1,'no_abstain_or_not_voted_imputed':1})

            exact['rows']+=1;exact['splits']+=len(spl);exact['fields']+=len(fields);exact['split_fields']+=sum(map(len,spl))
            duplicate[json.dumps([fields,spl,values(node,'categoryType')],sort_keys=True)]+=1;forcusip[fields.get('cusip')]+=1
        metric=dict(db.execute('SELECT status,count(*) FROM proposal_vote_metrics WHERE accession=? GROUP BY status',(CURRENT,)))
        directions=dict(db.execute('SELECT classification,count(*) FROM vote_split_classifications WHERE accession=? GROUP BY classification',(CURRENT,)))
        assert sum(metric.values())==213 and sum(directions.values())==counts['vote_splits']
        scope_copy=copy_exact_scope(db,scope_db)
    out={'scope':'Independent exact readback of one current and one prior-cycle original, same manager. No annual admission or policy change.','archive_git':ARCHIVE,'archive_sha256':sha(b),'ledger_sha256':LEDGER,'baseline_sha256':BASE,'checkpoint':{'release_id':499819268,'manifest_asset_id':953739730,'gzip_asset_id':953739732,'manifest_sha256':CHECKPOINT_MANIFEST,'gzip_sha256':CHECKPOINT_GZ,'sqlite_sha256':CHECKPOINT,'sqlite_bytes':checkpoint.stat().st_size,'integrity_fk':'pass'},'current_source':{**newer,'source_url':src['source'],'source_sha256':CURRENT_RAW,'asset_sha256':CURRENT_ASSET},'prior_source':{**older,'source_url':osrc['source'],'source_sha256':OLD_RAW,'asset_sha256':OLD_ASSET,'old_review_sha256':OLD_REVIEW,'old_sql_sha256':OLD_SQL,'literal_conflicts':old_diff},'decision':decision,'as_filed_current_exact_sql_counts':counts,'table_ordered_sha256':hashes,'independent_direct_xml':dict(exact),'as_filed_metric_view_checks':dict(view_checks),'current_exact_duplicate_rows':sum(n-1 for n in duplicate.values() if n>1),'metrics':metric,'directions':directions,'cusip_counts':{'NVDA':forcusip['67066G104'],'KDP':forcusip['49271V100']},'known_roster':inventory,'checkpoint_scope_copy':scope_copy,'checkpoint_current_annual_rows':0,'historical_source_still_held':True,'canonical_rows_added':0,'annual_rows_added':0}
    tmp=output.with_suffix('.partial');assert not tmp.exists();tmp.write_text(json.dumps(out,indent=2)+'\n');tmp.rename(output)
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('archive','ledger','baseline','manifest','checkpoint-gz','checkpoint','old-asset','old-review','old-sql','current-asset','scope-db','output'):p.add_argument('--'+name,type=pathlib.Path,required=True)
    run(**vars(p.parse_args()))
