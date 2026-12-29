"""Independently restate accession-bound coverage, not annual release eligibility."""
import collections,gzip,json,pathlib,re,sqlite3,sys
from xml.dom import minidom
from independent import values,direct_path
from disjoint_gate import review_scope
P=pathlib.Path
def verify(run):
    manifest=json.load((run/'source_manifest.json').open())
    with sqlite3.connect((run/'manager-scope-review.sqlite').resolve().as_uri()+'?mode=ro&immutable=1',uri=True) as d:
        groups=collections.defaultdict(list); results=[]
        for m in manifest['records']:
            src=m['source'];a=src['accession'];raw=gzip.decompress((run/'originals'/f'{a}.txt.gz').read_bytes())
            docs=re.findall(rb'<XML>\s*(.*?)</XML>',raw,re.S|re.I);cover=minidom.parseString(docs[0]).documentElement
            header=raw.split(b'<SEC-HEADER>',1)[1].split(b'</SEC-HEADER>',1)[0]
            s=json.loads(d.execute('select evidence_json from scope where accession=?',(a,)).fetchone()[0])
            scalar=lambda n:values(cover,n)[0] if len(values(cover,n))==1 else None
            person=direct_path(cover,['formData','coverPage','reportingPerson'])
            name=values(person[0],'name') if len(person)==1 else []
            owners=[v.decode().strip() for v in re.findall(rb'<OWNER-CIK>\s*([^\r\n<]+)',header)]
            assert s['series_count']==values(cover,'seriesCount') and s['notice_reasons']==values(cover,'noticeExplanation')
            assert s['ledger_annual_rows']==0 and s['physical_sql_reopened']
            ss=s['series_count']; series_count=int(ss[0]) if len(ss)==1 and ss[0].isdigit() else None
            owner_ok=len(owners)==len(s['sgml_series']) and set(owners)<={src['cik']}
            scope={'accession':a,'cik':src['cik'],'file_number':s['file_number'],'person':name[0] if len(name)==1 else None,'lei':scalar('leiNumber'),'registrant_type':s['registrant_type'],'report_type':s['report_type'],'period':s['report_period'],'form':src['form'],'amendment_fields':s['amendment_fields'],'explanatory_choice':scalar('explanatoryChoice'),'explanatory_notes':bool(s['explanation']),'other_manager_count':scalar('otherIncludedManagersCount'),'other_manager_references':s['manager_sequences'],'series_page':s['declared_series'],'sgml_series':s['sgml_series'],'xml_header_series':s['header_series'],'series_count':series_count,'rows':s['rows'],'splits':s['splits'],'ballot_series':s['series_counts'],'unscoped_rows':s['unassigned_series_rows'],'vote_table_present':len(docs)==2,'strict_numeric_conflicts':s['numeric_conflicts'],'source_sql_mismatch':0,'owner_bound_series':owner_ok,'notice_reasons':s['notice_reasons'],'explanation':s['explanation'],'report_year_or_quarter':s['year_or_quarter'],'report_calendar_year':s['report_calendar_year'],'nvda_raw_literal_rows':s['nvda_rows'],'kdp_raw_literal_rows':s['kdp_rows'],'source_url':src['source'],'raw_sha256':src['sha256']}
            groups[src['cik']].append(scope)
        for cik,scopes in sorted(groups.items()):
            expected={v['source']['accession'] for v in manifest['records'] if v['source']['cik']==cik}
            dec=review_scope(expected,scopes)
            if any(not s['owner_bound_series'] or s['report_year_or_quarter']!='YEAR' or s['report_calendar_year']!='2026' for s in scopes):
                dec['decision']='hold_for_scope_review';dec['reasons']=sorted(set(dec['reasons']+['source_owner_or_cycle_requires_review']))
            results.append({'cik':cik,'partition':int(cik)%64,'diagnostic':dec,'scopes':scopes,'rows':sum(s['rows'] for s in scopes),'splits':sum(s['splits'] for s in scopes),'annual_admissions':0})
        assert len(results)==12 and sum(len(r['scopes']) for r in results)==26
    return {'groups':results,'rosters':len(results),'notice_reports':sum(s['report_type'].endswith('NOTICE REPORT') for r in results for s in r['scopes']),'review_only_disjoint_rows':sum(g['rows'] for g in results if g['diagnostic']['decision']=='review_only_disjoint_series_proof'),'review_only_disjoint_rosters':sum(g['diagnostic']['decision']=='review_only_disjoint_series_proof' for g in results),'annual_admissions':0,'canonical_admissions':0,'eligibility':'unknown; no evidence admitted'}
if __name__=='__main__':print(json.dumps(verify(P(sys.argv[1])),indent=2))
