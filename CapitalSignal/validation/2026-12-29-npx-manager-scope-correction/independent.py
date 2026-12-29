"""Independent source/SQLite readback via DOM, not the producer or scope helper."""
import collections,gzip,hashlib,json,pathlib,re,sqlite3,sys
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
def verify(run):
    manifest=json.load((run/'source_manifest.json').open());receipt=json.load((run/'review.json').open());dbpath=run/'manager-scope-review.sqlite'
    assert sha(dbpath)==receipt['sqlite_sha256'] and sha(run/'source_manifest.json')==receipt['source_manifest_sha256']
    db=sqlite3.connect(dbpath.resolve().as_uri()+'?mode=ro&immutable=1',uri=True)
    assert db.execute('pragma integrity_check').fetchall()==[('ok',)] and not db.execute('pragma foreign_key_check').fetchall()
    assert not db.execute('select 1 from scope where canonical_admissions!=0 or annual_admissions!=0').fetchone()
    assert not db.execute('select 1 from pair_review where admission!=0').fetchone()
    totals=collections.Counter(); data={}; scopes={}; legacy_count=0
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
                assert seq==literal.strip() and len(indices)==1 and stat=='unique_accession_declaration_only'
                assert json.loads(rs)['matching_definition_ordinals']==indices
            totals[prefix+'splits']+=len(json.loads(splitjs));totals[prefix+'refs']+=len(mr);totals[prefix+'conflicts']+=cf
            if actual is not None:
                assert json.loads(actual)==json.loads(legacy)
                totals['legacy_sql_manager_mismatches']+=int(set(expected)!=set(json.loads(actual)))
        witnesses=db.execute('select table_name,rows,row_digest,records_json from legacy_table_witness where accession=?',(a,)).fetchall()
        assert len(witnesses)==(0 if m['new_scope'] else 7)
        for _,n,hh,js in witnesses:assert h(js.encode())==hh and len(json.loads(js))==n;legacy_count+=1
    assert set(data)=={r[0] for r in db.execute('select accession from scope')}
    for p in receipt['pairs']:
        a,b=p['first'],p['second'];x,y=data[a],data[b]
        for column,key,exact in [(5,'full_payload_overlap','exact_full_ordinal'),(6,'non_series_payload_overlap','exact_non_series_ordinal')]:
            assert sum((collections.Counter(z[column] for z in x)&collections.Counter(z[column] for z in y)).values())==p[key]
            assert (len(x)==len(y) and all(u[column]==v[column] for u,v in zip(x,y)))==p[exact]
    # Actual explicit Midas lineage: three complete source filings, not inferred from identical voting.
    a,b,c=('0000770200-26-000006','0000770200-26-000008','0000770200-26-000010')
    ix=[scopes[z] for z in (a,b,c)]
    assert [(z['date'],z['form']) for z in ix]==[('2026-07-23','N-PX'),('2026-09-02','N-PX'),('2026-09-04','N-PX/A')]
    note=ix[2]['explanation'][0]
    for s in ('July 23, 2026','September 2, 2026','stand-alone Form N-PX','restates the Original Filing'):assert s in note
    assert len(data[a])==len(data[b])==len(data[c])==378
    assert all(x[6]==y[6]==z[6] and y[5]==z[5] and json.loads(x[4])==[] and len(json.loads(y[4]))==1 for x,y,z in zip(data[a],data[b],data[c]))
    assert collections.Counter(json.loads(x[4])[0] for x in data[c])=={'S000011692':201,'S000038959':177}
    # Exact single changed St Nicholas ballot shares, no extra security attribution.
    a,b=('0002054680-26-000006','0002054680-26-000007');diffs=[(x,y) for x,y in zip(data[a],data[b]) if x[5]!=y[5]]
    assert len(diffs)==1
    x,y=diffs[0];assert x[0]==y[0]==30
    assert json.loads(x[1])['sharesVoted']=='91212' and json.loads(y[1])['sharesVoted']=='2640'
    assert json.loads(x[2])[0]['sharesVoted']=='91212' and json.loads(y[2])[0]['sharesVoted']=='2640'
    assert totals=={'new_accessions':10,'new_rows':3081,'new_splits':3081,'new_refs':0,'new_conflicts':0,'prior_accessions':4,'prior_rows':132,'prior_splits':132,'prior_refs':72,'prior_conflicts':2,'legacy_sql_manager_mismatches':39}
    assert legacy_count==28
    return {'method':'independent minidom reparse from complete original bytes and read-only SQLite; pair payload, exact manager sequence/path and copied legacy digest checks; not a new p24 physical SQL readback','totals':dict(totals),'reverified_pair_tables':len(receipt['pairs']),'legacy_table_witnesses':legacy_count,'midas_series_additions':378,'midas_amendment_exact_prior_rows':378,'st_nicholas_quantity_revision_ordinal':30,'admissions':0,'sqlite_sha256':sha(dbpath)}
if __name__=='__main__':
    r=verify(P(sys.argv[1]) if len(sys.argv)>1 else P('npx-run/run32'));print(json.dumps(r,indent=2))
