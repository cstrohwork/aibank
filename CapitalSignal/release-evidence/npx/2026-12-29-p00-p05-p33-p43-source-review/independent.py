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
def verify(run):
    manifest=json.load((run/'source_manifest.json').open());receipt=json.load((run/'review.json').open());dbpath=run/'manager-scope-review.sqlite'
    assert sha(dbpath)==receipt['sqlite_sha256'] and sha(run/'source_manifest.json')==receipt['source_manifest_sha256']
    db=sqlite3.connect(dbpath.resolve().as_uri()+'?mode=ro&immutable=1',uri=True)
    assert db.execute('pragma integrity_check').fetchall()==[('ok',)] and not db.execute('pragma foreign_key_check').fetchall()
    assert not db.execute('select 1 from scope where canonical_admissions!=0 or annual_admissions!=0').fetchone()
    assert not db.execute('select 1 from pair_review where admission!=0').fetchone()
    totals=collections.Counter(); missing_direction=collections.Counter(); data={}; scopes={}; legacy_count=0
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
            if not ss:
                q=decimal.Decimal(raw_fields['sharesVoted'])
                assert q>=0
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
        for _,n,hh,js in witnesses:assert h(js.encode())==hh and len(json.loads(js))==n;legacy_count+=1
    assert set(data)=={r[0] for r in db.execute('select accession from scope')}
    for p in receipt['pairs']:
        a,b=p['first'],p['second'];x,y=data[a],data[b]
        for column,key,exact in [(5,'full_payload_overlap','exact_full_ordinal'),(6,'non_series_payload_overlap','exact_non_series_ordinal')]:
            assert sum((collections.Counter(z[column] for z in x)&collections.Counter(z[column] for z in y)).values())==p[key]
            assert (len(x)==len(y) and all(u[column]==v[column] for u,v in zip(x,y)))==p[exact]
    assert legacy_count==0 and totals['new_accessions']==18
    assert sum(len(v) for v in data.values())==totals['new_rows']
    assert all(m['new_scope'] for m in manifest['records'])
    assert len(receipt['pairs'])==12
    for p in receipt['pairs']:
        a,b=p['first'],p['second'];x,y=scopes[a],scopes[b]
        assert x['cik']==y['cik'] and p['same_period']==(x['report_period']==y['report_period'])
        assert p['same_report_type']==(x['report_type']==y['report_type'])
        assert p['same_split_ordinal']==(len(data[a])==len(data[b]) and all(u[2]==v[2] for u,v in zip(data[a],data[b])))
    return {'method':'independent minidom reparse from retained complete original bytes and local read-only review SQLite; no new physical checkpoint SQL evidence','totals':dict(totals),'reverified_pair_tables':len(receipt['pairs']),'positive_voted_no_split_by_accession':dict(missing_direction),'admissions':0,'sqlite_sha256':sha(dbpath)}
if __name__=='__main__':
    r=verify(P(sys.argv[1]) if len(sys.argv)>1 else P('npx-run/run37'));print(json.dumps(r,indent=2))
