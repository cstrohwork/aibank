"""Independent source/SQLite readback via DOM, not the producer or scope helper."""
import collections,decimal,gzip,hashlib,json,pathlib,re,sqlite3,sys
from xml.dom import minidom,Node
P=pathlib.Path
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def h(b):return hashlib.sha256(b).hexdigest()
def j(v):return json.dumps(v,sort_keys=True,separators=(',',':'),ensure_ascii=True)
def kids(n):return [x for x in n.childNodes if x.nodeType==Node.ELEMENT_NODE]
def text(n):return ''.join(x.data for x in n.childNodes if x.nodeType in (Node.TEXT_NODE,Node.CDATA_SECTION_NODE))
def walk(n,name):return [e for e in n.getElementsByTagNameNS('*',name)]
def ident(n):return f'{{{n.namespaceURI}}}{n.localName}' if n.namespaceURI else n.localName
def canon(n,strip_series=False):
    attrs=[]
    for i in range(n.attributes.length):
        a=n.attributes.item(i)
        if a.namespaceURI=='http://www.w3.org/2000/xmlns/':continue
        attrs.append((ident(a),a.value))
    return [ident(n),sorted(attrs),text(n).strip(),[canon(x,strip_series) for x in kids(n) if not(strip_series and x.localName=='voteSeries')]]
def simple(n):return {x.localName:text(x).strip() for x in kids(n) if not kids(x)}
def values(n,k):return [text(x).strip() for x in walk(n,k) if text(x).strip()]
def direct_path(n,names):
    ret=[n]
    for name in names:ret=[c for x in ret for c in kids(x) if c.localName==name]
    return ret
def verify(run,physical_root=None):
    manifest=json.load((run/'source_manifest.json').open());receipt=json.load((run/'review.json').open());dbpath=run/'manager-scope-review.sqlite'
    assert sha(dbpath)==receipt['sqlite_sha256'] and sha(run/'source_manifest.json')==receipt['source_manifest_sha256']
    db=sqlite3.connect(dbpath.resolve().as_uri()+'?mode=ro&immutable=1',uri=True)
    assert db.execute('pragma integrity_check').fetchall()==[('ok',)] and not db.execute('pragma foreign_key_check').fetchall()
    assert not db.execute('select 1 from scope where canonical_admissions!=0 or annual_admissions!=0').fetchone()
    assert not db.execute('select 1 from pair_review where admission!=0').fetchone()
    totals=collections.Counter(); vote_literals=collections.Counter(); class_counts=collections.Counter(); missing_direction=collections.Counter(); data={}; scopes={}; legacy_count=0
    for m in manifest['records']:
        s=m['source'];a=s['accession'];b=(run/'originals'/f'{a}.txt.gz').read_bytes();raw=gzip.decompress(b)
        assert h(b)==m['gzip_sha256'] and h(raw)==s['sha256'] and len(raw)==s['raw_bytes']
        docs=re.findall(rb'<XML>\s*(.*?)</XML>',raw,re.S|re.I);assert all(not re.search(rb'<!DOCTYPE|<!ENTITY',v,re.I) for v in docs)
        roots=[minidom.parseString(x).documentElement for x in docs]
        cover=roots[0];assert cover.localName=='edgarSubmission'
        ballots=walk(roots[1],'proxyTable') if len(roots)>1 else []
        sc=db.execute('select cik,report_period,source_sha256,source_url,evidence_json from scope where accession=?',(a,)).fetchone();scope=json.loads(sc[4]);scopes[a]=scope
        period=values(cover,'periodOfReport')[0];mm,dd,yyyy=period.split('/')
        assert sc[:4]==(s['cik'],f'{yyyy}-{mm}-{dd}',s['sha256'],s['source'])
        assert scope['report_type']==values(cover,'reportType')[0] and scope['form']==values(cover,'submissionType')[0]
        assert scope['amendment_fields']==values(cover,'isAmendment')+values(cover,'amendmentNo')+values(cover,'amendmentType') and scope['explanation']==values(cover,'explanatoryNotes')
        groups=direct_path(cover,['formData','summaryPage','otherManagers2','investmentManagers'])
        defs=[(values(n,'serialNo'),values(n,'name')) for n in groups]
        stored=db.execute('select definition_ordinal,sequence,source_json from manager_definition where accession=? order by definition_ordinal',(a,)).fetchall()
        assert len(stored)==len(groups)
        for (i,seq,js),(seqs,names) in zip(stored,defs):
            e=json.loads(js);assert [seq]==seqs and e['name_literals']==names and e['ordinal']==i
        expected_count=values(cover,'otherIncludedManagersCount')
        assert scope['manager_scope']['count_literals']==expected_count
        old=db.execute('select ordinal,raw_json,splits_json,topics_json,series_json,full_payload,non_series_payload,legacy_parser_refs,legacy_sql_refs,quantity_conflict from ballot where accession=? order by ordinal',(a,)).fetchall()
        assert len(old)==len(ballots)==scope['rows']
        data[a]=old;prefix='new_' if m['new_scope'] else 'prior_'
        totals[prefix+'accessions']+=1;totals[prefix+'rows']+=len(old)
        for x,n in zip(old,ballots):
            i,rawjs,splitjs,topjs,serjs,full,without,legacy,actual,cf=x
            assert j(simple(n))==rawjs and j([simple(z) for z in walk(n,'voteRecord')])==splitjs
            assert j(values(n,'categoryType'))==topjs and j(values(n,'voteSeries'))==serjs
            assert j(canon(n))==full and j(canon(n,True))==without
            expected=[]
            for mgr in direct_path(n,['voteManager']):
                if text(mgr).strip():expected.append(text(mgr))
                expected += [text(v) for v in direct_path(mgr,['otherManagers','otherManager'])]
            mr=db.execute('select literal,sequence,status,source_json from manager_reference where accession=? and ballot_ordinal=? order by reference_ordinal',(a,i)).fetchall()
            assert expected==[v[0] for v in mr]
            for literal,seq,stat,rs in mr:
                indices=[k for k,(ss,_) in enumerate(defs,1) if ss==[literal.strip()]]
                assert seq==literal.strip();assert (stat=='unique_accession_declaration_only')==(len(indices)==1)
                assert json.loads(rs)['matching_definition_ordinals']==indices
            ss=json.loads(splitjs);raw_fields=json.loads(rawjs)
            vote_literals.update((v.get('howVoted'),v.get('managementRecommendation')) for v in ss)
            if not ss:
                q=raw_fields.get('sharesVoted')
                if not q or q.upper() in ('NA','N/A','NONE'):
                    totals[prefix+'unknown_voted_no_split']+=1;continue
                q=decimal.Decimal(q);assert q>=0
                if q==0:totals[prefix+'zero_voted_no_split']+=1
                else:
                    # Source supplies a voted quantity without a direction; retain as a hold, not a synthetic split.
                    missing_direction[a]+=1;totals[prefix+'positive_voted_no_split_held']+=1
            else:
                # Independent Decimal equality, never infer eligibility.
                vals=[x.get('sharesVoted') for x in ss];q=raw_fields.get('sharesVoted')
                if q and all(vals) and q.upper() not in ('NA','N/A','NONE') and not any(v.upper() in ('NA','N/A','NONE') for v in vals):
                    assert int(decimal.Decimal(q)!=sum(map(decimal.Decimal,vals)))==cf
            totals[prefix+'splits']+=len(ss);totals[prefix+'refs']+=len(mr);totals[prefix+'conflicts']+=cf
            if actual is not None:
                assert json.loads(actual)==json.loads(legacy)
                totals['legacy_sql_manager_mismatches']+=int(set(expected)!=set(json.loads(actual)))
        witnesses=db.execute('select table_name,rows,row_digest,records_json from legacy_table_witness where accession=?',(a,)).fetchall()
        assert len(witnesses)==(0 if m['new_scope'] else 7)
        wmap={}
        cols={'proposals':'ordinal,raw_fields','vote_splits':'ordinal,split_ordinal,raw_fields','proposal_categories':'ordinal,category','proposal_series':'ordinal,series_id','proposal_managers':'ordinal,manager_reference','filings':'report_period,report_type,amendment_type,parse_state,raw_sha256,proposal_count','ingestion_errors':'error,attempts'}
        for t,n,hh,js in witnesses:
            assert h(js.encode())==hh and len(json.loads(js))==n;legacy_count+=1;wmap[t]=json.loads(js)
        assert {i:json.loads(v) for i,v in wmap['proposals']}=={i:simple(n) for i,n in enumerate(ballots,1)}
        assert [(i,k,json.loads(v)) for i,k,v in wmap['vote_splits']]==[(i,k,simple(z)) for i,n in enumerate(ballots,1) for k,z in enumerate(walk(n,'voteRecord'),1)]
        for t,k in [('proposal_categories','categoryType'),('proposal_series','voteSeries'),('proposal_managers','voteManager')]:
            assert {tuple(v) for v in wmap[t]}=={(i,v) for i,n in enumerate(ballots,1) for v in values(n,k)}
        assert not wmap['ingestion_errors']
        assert wmap['filings']==[[sc[1],scope['report_type'],scope['amendment_type'],scope['parse_state'],s['sha256'],len(ballots)]]
        if physical_root:
            part=int(s['cik'])%64;dp=physical_root/('run33' if part in (9,25) else 'run34')/f'p{part:02}.sqlite'
            with sqlite3.connect(dp.resolve().as_uri()+'?mode=ro&immutable=1',uri=True) as qdb:
                for t,c in cols.items():
                    actual=qdb.execute(f'select {c} from {t} where accession=? order by {c}',(a,)).fetchall()
                    assert j(actual)==j(wmap[t]),(a,t)
                assert qdb.execute('select count(*) from annual_votes where accession=?',(a,)).fetchone()==(0,)
                assert qdb.execute('select count(*) from vote_eligibility where accession=?',(a,)).fetchone()==(0,)
                stat=qdb.execute('select status,count(*) from proposal_vote_metrics where accession=? group by status',(a,)).fetchall()
                assert sum(n for _,n in stat)==len(ballots)
                for st,n in stat:totals['metrics_'+st]+=n
                class_rows=qdb.execute('select ordinal,split_ordinal,classification from vote_split_classifications where accession=? order by ordinal,split_ordinal',(a,)).fetchall()
                aliases={'FOR':'FOR','AGAINST':'AGAINST','ABSTAIN':'ABSTAIN','WITHHOLD':'WITHHOLD','ONE YEAR':'ONE_YEAR','1 YEAR':'ONE_YEAR','TWO YEARS':'TWO_YEARS','2 YEARS':'TWO_YEARS','THREE YEARS':'THREE_YEARS','3 YEARS':'THREE_YEARS','NO VOTE':'NOT_VOTED','NOT VOTED':'NOT_VOTED','DID NOT VOTE':'NOT_VOTED'}
                expected_classes=[]
                def qty(v):
                    return decimal.Decimal(v) if v and v.upper() not in ('NA','N/A','NONE') else None
                for i,node in enumerate(ballots,1):
                    sp=[simple(z) for z in walk(node,'voteRecord')];q=qty(simple(node).get('sharesVoted'))
                    zero=bool(sp) and q==0 and all(qty(v.get('sharesVoted'))==0 for v in sp)
                    for k,v in enumerate(sp,1):
                        lit=' '.join((v.get('howVoted') or '').upper().split());label=aliases.get(lit,'UNRESOLVED')
                        if zero and lit in ('DO NOT VOTE','NO SHARES VOTED'):label='NOT_VOTED'
                        if label=='NOT_VOTED' and qty(v.get('sharesVoted'))!=0:label='UNRESOLVED'
                        expected_classes.append((i,k,label))
                assert class_rows==expected_classes
                class_counts.update(v[2] for v in class_rows)
                totals['physical_accessions']+=1
    assert set(data)=={r[0] for r in db.execute('select accession from scope')}
    for p in receipt['pairs']:
        a,b=p['first'],p['second'];x,y=data[a],data[b]
        for column,key,exact in [(5,'full_payload_overlap','exact_full_ordinal'),(6,'non_series_payload_overlap','exact_non_series_ordinal')]:
            assert sum((collections.Counter(z[column] for z in x)&collections.Counter(z[column] for z in y)).values())==p[key]
            assert (len(x)==len(y) and all(u[column]==v[column] for u,v in zip(x,y)))==p[exact]
    assert legacy_count==26*7 and totals['prior_accessions']==26
    assert sum(len(v) for v in data.values())==totals['prior_rows']
    assert all(not m['new_scope'] for m in manifest['records'])
    assert len(receipt['pairs'])==16
    for p in receipt['pairs']:
        a,b=p['first'],p['second'];x,y=scopes[a],scopes[b]
        assert x['cik']==y['cik'] and p['same_period']==(x['report_period']==y['report_period'])
        assert p['same_report_type']==(x['report_type']==y['report_type'])
        assert p['same_split_ordinal']==(len(data[a])==len(data[b]) and all(u[2]==v[2] for u,v in zip(data[a],data[b])))
    return {'method':'independent minidom reparse from complete original bytes and review SQLite, plus actual immutable checkpoint SQL' if physical_root else 'independent minidom reparse and retained SQL witness replay; physical raw shards not included','totals':dict(totals),'raw_vote_and_management_field_split_counts':[{ 'howVoted':k[0],'managementRecommendation':k[1],'splits':v} for k,v in sorted(vote_literals.items(),key=lambda x:str(x[0]))],'physical_split_classifications':dict(class_counts),'reverified_pair_tables':len(receipt['pairs']),'positive_voted_no_split_by_accession':dict(missing_direction),'admissions':0,'sqlite_sha256':sha(dbpath)}
if __name__=='__main__':
    r=verify(P(sys.argv[1]) if len(sys.argv)>1 else P('npx-run/run38'),None if '--witness-only' in sys.argv else P('npx-run'));print(json.dumps(r,indent=2))
