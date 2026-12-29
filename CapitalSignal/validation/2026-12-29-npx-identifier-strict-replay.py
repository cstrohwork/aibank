"""Strict source replay of two cached real 2026 manager families with unrelated
prior-cycle amendments. Evidence only; conservative annual gate unchanged."""
import collections,gzip,hashlib,importlib.util,json,pathlib,sqlite3,tarfile,re,xml.etree.ElementTree as ET
P=pathlib.Path;ROOT=P(__file__).resolve().parents[1];RUN=ROOT/'run27'
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def module(name,path):
    spec=importlib.util.spec_from_file_location(name,path);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m
old=module('old_voting',ROOT/'run26/patched/scripts/npx_voting.py')
new=module('new_voting',RUN/'patched/scripts/npx_voting.py')
def canon(x):return json.dumps(x,sort_keys=True,separators=(',',':'))
def main():
    rows=json.loads((ROOT/'ledger.json').read_bytes());byid={x['accession']:x for x in rows}
    state=json.loads(gzip.decompress((RUN/'archive_state.json.gz').read_bytes()))
    targets={'0000902584','0001606477'}
    family=[x for x in rows if x['reporting_investor_id'][4:] in targets]
    assert len(family)==5
    shared={k for k,v in state.items() if v['form'] in ('N-PX','N-PX/A') and v['filing_date'].startswith('2026-') and v['cik'] in targets}
    assert shared=={x['accession'] for x in family}
    paths={p.name:p for p in ROOT.glob('**/*.tar')};pins={};witnesses=[]
    dbs=[m.open_db(RUN/('strict-'+side+'.sqlite')) for m,side in ((old,'old'),(new,'new'))]
    for m,db in zip([old,new],dbs):m.inventory(db,[(k,state[k]) for k in sorted(shared)])
    for k in sorted(shared):
        x=state[k];r=byid[k];p=paths[x['release_asset_url'].rsplit('/',1)[-1]]
        if p not in pins:
            dg=sha(p);assert dg==x['release_asset_sha256'];pins[p]=dg
        with tarfile.open(p) as tf:b=tf.extractfile(x['raw_file']).read()
        raw=gzip.decompress(b);assert hashlib.sha256(raw).hexdigest()==x['sha256']==r['source_raw_sha256'] and len(raw)==x['raw_bytes']
        header=raw.split(b'<SEC-HEADER>',1)[1].split(b'</SEC-HEADER>',1)[0]
        primary=ET.fromstring(re.search(rb'<XML>\s*(.*?)</XML>',raw,re.I|re.S)[1])
        val=lambda key:{(node.text or '').strip() for node in primary.iter() if node.tag.rsplit('}',1)[-1]==key}
        h=lambda key:re.findall(rb'(?im)^\s*'+key+rb':\s*([^\r\n]+)',header)
        assert h(b'ACCESSION NUMBER')==[k.encode()] and h(b'CONFORMED SUBMISSION TYPE')==[x['form'].encode()]
        assert h(b'CENTRAL INDEX KEY')==[x['cik'].encode()] and val('cik')=={x['cik']}
        assert h(b'CONFORMED PERIOD OF REPORT')==[r['report_period'].replace('-','').encode()]
        assert val('submissionType')=={x['form']} and val('yearOrQuarter')=={'YEAR'} and val('reportCalendarYear')=={r['report_period'][:4]}
        assert val('reportType')=={r['report_type']} and val('amendmentType')==({r['amendment_type']} if r['amendment_type'] else set())
        for m,db in zip([old,new],dbs):assert m.ingest(db,k,raw)
        witnesses.append({'accession':k,'filer_cik':x['cik'],'source_url':x['source'],'source_raw_sha256':x['sha256'],'asset_sha256':x['release_asset_sha256'],'raw_bytes':len(raw),'period':r['report_period'],'form':x['form'],'amendment_type':r['amendment_type'],'actual_proposals':r['as_filed_proposals']})
    a,b=dbs; tables=[x[0] for x in a.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")]
    views=[x[0] for x in a.execute("SELECT name FROM sqlite_master WHERE type='view' ORDER BY name")]; counts={};viewcounts={}
    def rows(db,t):
        vals=db.execute('SELECT * FROM '+t).fetchall()
        if t=='filings': vals=[x[:-1] for x in vals] # wallclock timestamps are not source fields
        return sorted(map(canon,vals))
    for t in tables:
        assert rows(a,t)==rows(b,t);counts[t]=len(rows(a,t))
    for t in views:
        assert rows(a,t)==rows(b,t);viewcounts[t]=len(rows(a,t))
    for d in dbs:
        assert d.execute('PRAGMA integrity_check').fetchall()==[('ok',)] and not d.execute('PRAGMA foreign_key_check').fetchall()
    assert viewcounts['annual_votes']==0 and counts['proposals']==514
    assert sum(x['actual_proposals'] for x in witnesses if x['period']=='2026-06-30')==148
    result={'scope':'strict parser old/new parity on exact retained source families; NOT canonical readback or admission','source_witnesses':witnesses,'assets':[{'path':str(p.relative_to(ROOT)),'sha256':d,'bytes':p.stat().st_size} for p,d in pins.items()],'exact_legacy_tables':counts,'exact_legacy_views':viewcounts,'current_original_proposals':148,'prior_restatement_proposals':366,'identifier_coverage':b.execute('SELECT * FROM filing_identifier_checks ORDER BY accession').fetchall(),'new_identifier_exception_count':b.execute('SELECT count(*) FROM proposal_identifier_exceptions').fetchone()[0],'annual_admissions':0,'old_parser_sha256':sha(ROOT/'run26/patched/scripts/npx_voting.py'),'new_parser_sha256':sha(RUN/'patched/scripts/npx_voting.py')}
    for db in dbs:db.close()
    for side in ('old','new'):result['strict_'+side+'_sqlite']={'sha256':sha(RUN/('strict-'+side+'.sqlite')),'bytes':(RUN/('strict-'+side+'.sqlite')).stat().st_size}
    (RUN/'strict-parity.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2))
if __name__=='__main__':main()
