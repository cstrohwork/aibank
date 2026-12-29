"""Review-only literal source identifier evidence. Never a canonical or ownership join."""
import collections as C
import datetime as D
import gzip, hashlib, json, pathlib, re, sqlite3, sys
import xml.etree.ElementTree as ET

ROOT = pathlib.Path(sys.argv[1] if len(sys.argv)>1 else '.')
def data(n): return (ROOT/n).read_bytes()
def load(n): return json.loads(data(n))
def sha(b): return hashlib.sha256(b).hexdigest()
def git(b): return hashlib.sha1(b'blob '+str(len(b)).encode()+b'\0'+b).hexdigest()
def ro(n):
    c=sqlite3.connect((ROOT/n).resolve().as_uri()+'?mode=ro&immutable=1',uri=True)
    c.row_factory=sqlite3.Row
    assert c.execute('pragma integrity_check').fetchone()[0]=='ok'
    assert not list(c.execute('pragma foreign_key_check'))
    return c
def cusip_ok(v):
    if not re.fullmatch('[0-9A-Z*@#]{8}[0-9]', v or ''): return False
    alphabet='0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ*@#'
    s=sum(sum(map(int,str(alphabet.index(x)*(1+i%2)))) for i,x in enumerate(v[:8]))
    return (s+int(v[8]))%10==0
def isin_ok(v):
    if not re.fullmatch('[A-Z]{2}[A-Z0-9]{9}[0-9]',v or ''): return False
    t=''.join(str(ord(x)-55) if x.isalpha() else x for x in v)
    return sum(sum(map(int,str(int(x)*(1+i%2)))) for i,x in enumerate(reversed(t)))%10==0
def norm(v): return re.sub('[^A-Z0-9]','',v.upper())
def alias(v):
    words=re.findall('[A-Z0-9]+',v.upper())
    swaps={'CORP':'CORPORATION','INC':'INCORPORATED','CO':'COMPANY','LTD':'LIMITED'}
    return ''.join(swaps.get(w,w) for w in words)
def name_match(a,b): return 'literal_name_normalized' if norm(a)==norm(b) else 'controlled_suffix_alias' if alias(a)==alias(b) else 'name_differs'
def publicly_known(report, filed, meeting): return report<=meeting and filed<=meeting
def tag(el): return el.tag.rsplit('}',1)[-1]
def fields(el): return {tag(x):(x.text or '').strip() for x in el if not len(x)}
def find(el,k): return [x for x in el.iter() if tag(x)==k]
def iso(v): return D.datetime.strptime(v,'%m/%d/%Y').date().isoformat()

def run():
    pins=load('input-pins.json'); archive=load('archive-extract.json'); manifest=load('artifact-manifest.json')
    for name in ('slice.sqlite','reader.sqlite'):
        m=manifest[name]; b=data(name); assert sha(b)==m['raw_sha256'] and len(b)==m['raw_bytes']
        chunks=[data(i['path']) for i in m['parts']]
        assert all(len(b)==i['bytes'] and sha(b)==i['sha256'] for b,i in zip(chunks,m['parts']))
        assert sha(b''.join(chunks))==m['gzip_sha256'] and gzip.decompress(b''.join(chunks))==b
    assert git(data('issuers.json'))==pins['issuers_git_sha']
    assert git(data('identity_master.json'))==pins['identity_master_git_sha']
    raw=gzip.decompress(data('source-original-member.gz')); acc='0001903883-26-000002'; inventory=archive[acc]
    assert sha(raw)==inventory['sha256'] and len(raw)==inventory['raw_bytes']
    assert len(data('source-original-member.gz'))==inventory['archive_bytes']
    assert archive['complete_shelton_npx_roster']==[inventory]
    assert b'CONFORMED SUBMISSION TYPE:\tN-PX' in raw and b'CONFORMED PERIOD OF REPORT:\t20260630' in raw
    docs=[ET.fromstring(x.strip()) for x in re.findall(rb'<XML>\s*(.*?)\s*</XML>',raw,re.S)]
    assert len(docs)==2 and [tag(x) for x in docs]==['edgarSubmission','proxyVoteTable']
    assert len(find(docs[0],'cik'))==1 and find(docs[0],'cik')[0].text==inventory['cik']
    assert find(docs[0],'reportType')[0].text=='INSTITUTIONAL MANAGER VOTING REPORT'
    assert find(docs[0],'otherIncludedManagersCount')[0].text=='0'
    orig=ro('slice.sqlite'); rdr=ro('reader.sqlite')
    proposals=list(orig.execute('select * from proposals order by ordinal'))
    reader={r['ordinal']:r for r in rdr.execute('select * from proposal')}
    tables=find(docs[1],'proxyTable')
    assert len(tables)==len(proposals)==len(reader)==205
    d=ROOT/'identity-review.sqlite'
    if d.exists(): d.unlink()
    out=sqlite3.connect(d); out.executescript("""
    PRAGMA foreign_keys=ON;
    CREATE TABLE source_security(cusip TEXT NOT NULL, isin TEXT NOT NULL, issuer_name TEXT NOT NULL,
      cusip_checksum INTEGER NOT NULL, isin_checksum INTEGER NOT NULL, nsin_consistent INTEGER,
      canonical_security_id TEXT CHECK(canonical_security_id IS NULL), PRIMARY KEY(cusip,isin,issuer_name));
    CREATE TABLE proposal_identity(accession TEXT NOT NULL, ordinal INTEGER NOT NULL, cusip TEXT NOT NULL,
      isin TEXT NOT NULL, issuer_name TEXT NOT NULL, meeting_date TEXT NOT NULL, source_url TEXT NOT NULL,
      source_sha256 TEXT NOT NULL, PRIMARY KEY(accession,ordinal),
      FOREIGN KEY(cusip,isin,issuer_name) REFERENCES source_security(cusip,isin,issuer_name));
    CREATE TABLE observation(accession TEXT NOT NULL, source_row INTEGER NOT NULL, cik TEXT NOT NULL,
      cusip TEXT NOT NULL, issuer_name TEXT NOT NULL, reported_class TEXT NOT NULL, share_type TEXT NOT NULL,
      put_call TEXT NOT NULL, report_date TEXT NOT NULL, filing_date TEXT NOT NULL, source_url TEXT NOT NULL,
      normalized_git_blob TEXT NOT NULL, archived_raw_sha256_unverified TEXT NOT NULL,
      same_filer INTEGER NOT NULL, non_option_share INTEGER NOT NULL, PRIMARY KEY(accession,source_row));
    CREATE INDEX observation_cusip ON observation(cusip,report_date,filing_date);
    CREATE TABLE proposal_observation(proposal_accession TEXT NOT NULL, proposal_ordinal INTEGER NOT NULL,
      source_accession TEXT NOT NULL, source_row INTEGER NOT NULL, name_relation TEXT NOT NULL,
      public_by_meeting INTEGER NOT NULL, same_reporting_cycle_end INTEGER NOT NULL,
      PRIMARY KEY(proposal_accession,proposal_ordinal,source_accession,source_row),
      FOREIGN KEY(proposal_accession,proposal_ordinal) REFERENCES proposal_identity(accession,ordinal),
      FOREIGN KEY(source_accession,source_row) REFERENCES observation(accession,source_row));
    CREATE TABLE current_name_lead(cusip TEXT NOT NULL,isin TEXT NOT NULL,issuer_name TEXT NOT NULL,
      current_cik TEXT NOT NULL,current_ticker TEXT NOT NULL,current_name TEXT NOT NULL, relation TEXT NOT NULL,
      catalogue_git_blob TEXT NOT NULL, PRIMARY KEY(cusip,isin,issuer_name,current_cik,current_ticker,current_name),
      FOREIGN KEY(cusip,isin,issuer_name) REFERENCES source_security(cusip,isin,issuer_name));
    CREATE TABLE metadata(key TEXT PRIMARY KEY,value TEXT NOT NULL);
    """)
    split_count=category_count=0
    for i,(t,p) in enumerate(zip(tables,proposals),1):
        f=fields(t); r=reader[i]
        assert p['ordinal']==i and p['accession']==acc
        assert json.loads(p['raw_fields'])==f
        assert (f['cusip'],f['isin'],f['issuerName'],iso(f['meetingDate']))==(p['cusip'],p['isin'],p['issuer_name'],p['meeting_date'])
        assert p['security_id']==r['security_id']=='cusip:'+f['cusip']
        for key in ('accession','ordinal','issuer_name','meeting_date','description','shares_voted','shares_loaned'):
            assert p[key]==r[key],(i,key)
        assert r['source_url']==inventory['source'] and r['source_raw_sha256']==inventory['sha256']
        assert all(r[k] is None for k in ('eligible_shares','eligible_not_voted','participation_rate','eligible_non_vote_rate'))
        assert r['reporting_investor_id']=='cik:'+inventory['cik']
        votes=list(orig.execute('select * from vote_splits where ordinal=? order by split_ordinal',(i,)))
        assert [json.loads(v['raw_fields']) for v in votes]==[fields(x) for x in find(t,'voteRecord')]
        cat=[x.text.strip() for x in find(t,'categoryType')]
        assert sorted(cat)==[r[0] for r in orig.execute('select category from proposal_categories where ordinal=? order by category',(i,))]
        split_count+=len(votes); category_count+=len(cat)
        c,s,n=f['cusip'],f['isin'],f['issuerName']
        nsin=int(s[2:11]==c) if s[:2] in ('US','CA') else None
        out.execute('insert or ignore into source_security values(?,?,?,?,?,?,null)',(c,s,n,cusip_ok(c),isin_ok(s),nsin))
        out.execute('insert into proposal_identity values(?,?,?,?,?,?,?,?)',(acc,i,c,s,n,p['meeting_date'],inventory['source'],inventory['sha256']))
    sources={r[0] for r in out.execute('select distinct cusip from source_security')}
    summaries={}
    for a,gsha in pins['normalized_git_shas'].items():
        b=data(a+'.json.gz'); assert git(b)==gsha
        j=json.loads(gzip.decompress(b)); ar=archive[a]
        assert all(j[k]==ar[k] for k in ('accession','cik','form','filing_date','source'))
        assert a==j['accession'] and j['manager_cik']==ar['cik'] and ar['status']=='archived' and j['form']=='13F-HR'
        assert ar['normalized_files']==['history/normalized/13f/'+a+'.json.gz']
        assert j['report_date']<=j['filing_date']
        rows=[]
        for i,h in enumerate(j['holdings'],1):
            if h['cusip'] not in sources: continue
            pc=h['put_call'] or ''; st=h['share_type'] or ''
            row=(a,i,ar['cik'],h['cusip'],h['issuer'],h['class'] or '',st,pc,j['report_date'],j['filing_date'],j['source'],gsha,ar['sha256'],int(ar['cik']==inventory['cik']),int(not pc and st=='SH'))
            out.execute('insert into observation values('+','.join('?'*15)+')',row);rows.append(row)
        summaries[a]={'source_rows':len(j['holdings']),'matching_observations':len(rows),'matching_cusips':len({r[3] for r in rows}),'non_option_share_observations':sum(r[-1] for r in rows),'report_date':j['report_date'],'filing_date':j['filing_date']}
    for p in out.execute('select * from proposal_identity').fetchall():
        for o in out.execute('select * from observation where cusip=?',(p[2],)).fetchall():
            out.execute('insert into proposal_observation values(?,?,?,?,?,?,?)',(p[0],p[1],o[0],o[1],name_match(p[4],o[4]),publicly_known(o[8],o[9],p[5]),o[8]=='2026-06-30'))
    catalogue=load('issuers.json')
    for c,s,n,*_ in out.execute('select * from source_security').fetchall():
        for lead in catalogue:
            rel=name_match(n,lead['name'])
            if rel=='name_differs': continue
            out.execute('insert or ignore into current_name_lead values(?,?,?,?,?,?,?,?)',(c,s,n,lead['cik'],lead['ticker'],lead['name'],rel,pins['issuers_git_sha']))
    out.executemany('insert into metadata values(?,?)',[('scope','source_identifier_review_only'),('canonical_admissions','0'),('ownership_or_eligibility_admissions','0'),('normalized_13f_raw_verification','unverified; normalized Git blob and archived source metadata only'),('current_name_catalogue','review leads only; not point-in-time issuer or security class mapping'),('archive_cutoff','last physically read-back run36 archive; current pin metadata only')])
    out.commit()
    q=lambda s: out.execute(s).fetchone()[0]
    rows=lambda s:out.execute(s).fetchall()
    result={'scope':'review_only_no_admission','raw_replay':{'proposals':len(proposals),'splits':split_count,'categories':category_count,'source_sha256':inventory['sha256'],'source_url':inventory['source']},'counts':{
       'literal_cusips':len(sources),'source_security_tuples':q('select count(*) from source_security'),'valid_cusips':q('select count(*) from source_security where cusip_checksum=1'),'valid_isins':q('select count(*) from source_security where isin_checksum=1'),'us_ca_nsin_agree':q('select count(*) from source_security where nsin_consistent=1'),'us_ca_nsin_conflict':q('select count(*) from source_security where nsin_consistent=0'),'non_us_ca_nsin_not_assessed':q('select count(*) from source_security where nsin_consistent is null'),
       'matching_observations':q('select count(*) from observation'),'matching_cusips':q('select count(distinct cusip) from observation'),'same_filer_nonoption_cusips':q('select count(distinct cusip) from observation where same_filer=1 and non_option_share=1'),'same_filer_same_cycle_nonoption_cusips':q("select count(distinct cusip) from observation where same_filer=1 and non_option_share=1 and report_date='2026-06-30'"),'proposal_observations':q('select count(*) from proposal_observation'),'public_by_meeting_pairs':q('select count(*) from proposal_observation where public_by_meeting=1'),'same_filer_nonoption_prior_public_proposals':q('select count(distinct proposal_ordinal) from proposal_observation p join observation o on o.accession=p.source_accession and o.source_row=p.source_row where public_by_meeting=1 and same_filer=1 and non_option_share=1'),'current_name_lead_rows':q('select count(*) from current_name_lead'),'current_name_lead_cusips':q('select count(distinct cusip) from current_name_lead'),'current_name_ambiguous_cik_cusips':q('select count(*) from (select cusip from current_name_lead group by cusip having count(distinct current_cik)>1)'),'canonical_admissions':q('select count(*) from source_security where canonical_security_id is not null')},'documents':summaries,'country_prefixes':rows('select substr(isin,1,2),count(*) from source_security group by 1'),'name_relations':rows('select name_relation,count(*) from proposal_observation group by 1'),'samples':{}}
    for ticker,c in [('NVDA','67066G104'),('KDP','49271V100')]:
        result['samples'][ticker]={'proposals':rows(f"select ordinal,issuer_name,meeting_date,source_url from proposal_identity where cusip='{c}'"),'observations':rows(f"select accession,source_row,cik,issuer_name,reported_class,share_type,put_call,report_date,filing_date,source_url,same_filer from observation where cusip='{c}' order by report_date,accession,source_row"),'current_name_leads':rows(f"select current_cik,current_ticker,current_name,relation from current_name_lead where cusip='{c}'")}
    assert result['counts']['canonical_admissions']==0
    assert q('pragma integrity_check')=='ok' and not rows('pragma foreign_key_check')
    out.close();result['review_sqlite_sha256']=sha(data('identity-review.sqlite'))
    (ROOT/'identity-review-summary.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(result,indent=2))

if __name__=='__main__': run()
