"""Additional accession-bound source-only review. No admissions, no eligibility inference."""
import collections,gzip,json,pathlib,re,sqlite3,sys
from xml.dom import minidom
from independent import kids,text,values
P=pathlib.Path
DODGE=('0001193125-26-362804','0001193125-26-364636')
HOMESTEAD=('0001193125-26-359304','0001193125-26-370651','0001193125-26-370652')
TETON=('0002000324-26-003538','0002000324-26-003545','0002000324-26-004344')
E6=('0002110817-26-000004','0002110817-26-000005')
def cover(run,a):
    raw=gzip.decompress((run/'originals'/f'{a}.txt.gz').read_bytes())
    return minidom.parseString(re.findall(rb'<XML>\s*(.*?)</XML>',raw,re.S|re.I)[0]).documentElement
def leaves(n):
    out=collections.defaultdict(list)
    def rec(node,path):
        key=path+'/'+node.localName
        if not kids(node):out[key].append(text(node).strip())
        for c in kids(node):rec(c,key)
    rec(n,'');return dict(out)
def run(root):
    with sqlite3.connect((root/'manager-scope-review.sqlite').resolve().as_uri()+'?mode=ro&immutable=1',uri=True) as db:
        def s(a):return json.loads(db.execute('select evidence_json from scope where accession=?',(a,)).fetchone()[0])
        def ballots(a):
            return db.execute('select ordinal,full_payload,splits_json,topics_json from ballot where accession=? order by ordinal',(a,)).fetchall()
        a,b=DODGE;x,y=s(a),s(b)
        assert x['cik']==y['cik']=='0000029440' and x['report_period']==y['report_period']=='2026-06-30'
        assert x['report_type']==y['report_type']=='FUND VOTING REPORT'
        assert y['amendment_fields']==['Y','1','RESTATEMENT'] and not x['amendment_fields']
        assert x['declared_series']==y['declared_series'] and x['sgml_series']==y['sgml_series']
        assert x['series_counts']==y['series_counts'] and len(ballots(a))==8957 and ballots(a)==ballots(b)
        u,v=leaves(cover(root,a)),leaves(cover(root,b))
        changed={k.rsplit('/',1)[-1] for k in u.keys()|v.keys() if u.get(k)!=v.get(k)}
        assert changed=={'amendmentNo','amendmentType','isAmendment','explanatoryChoice','explanatoryNotes','txPrintedSignature','txSignature','submissionType'}
        assert y['explanation']==['The filing was amended to correct the name of the Dodge & Cox signatory; no other changes were made.']
        dodge={'accessions':[a,b],'exact_ballots':8957,'exact_splits':y['splits'],'cover_changed_leaf_names':sorted(changed),'source_only_review':'signatory_only_restatement_source_replay','declared_but_no_ballot_series':sorted(set(x['declared_series'])-x['series_counts'].keys())}
        a,b,c=HOMESTEAD;x,y,z=map(s,(a,b,c))
        assert x['cik']==y['cik']==z['cik']=='0000865733' and x['report_period']=='2025-06-30' and y['report_period']==z['report_period']=='2026-06-30'
        assert not ballots(a) and not ballots(c) and len(ballots(b))==2842
        assert x['report_type']==z['report_type']=='FUND NOTICE REPORT' and y['report_type']=='FUND VOTING REPORT'
        assert not set(y['declared_series'])&set(z['declared_series'])
        assert 'CIK Number 0000915092' in z['explanation'][0] and 'S000004285' in z['explanation'][0]
        homestead={'prior_cycle_notice':a,'current_cycle_vote':b,'current_cycle_notice':c,'voting_series':y['declared_series'],'notice_series':z['declared_series'],'feeder_master_reference_only':{'cik':'0000915092','series':'S000004285'},'positive_no_split_held':532}
        a,b,c=TETON;x,y,z=map(s,(a,b,c))
        assert x['cik']==y['cik']==z['cik']=='0000796229' and x['report_period']==y['report_period']==z['report_period']=='2026-06-30'
        assert y['report_type']=='FUND NOTICE REPORT' and not ballots(b)
        assert not set(y['declared_series'])&set(x['declared_series']) and not set(y['declared_series'])&set(z['declared_series'])
        teton={'notice':b,'notice_series':y['declared_series'],'separate_from_voting_restatement':c}
        a,b=E6;x,y=map(s,(a,b))
        assert x['cik']==y['cik']=='0002110817' and x['report_period']==y['report_period']=='2026-06-30'
        assert x['report_type']==y['report_type']=='INSTITUTIONAL MANAGER NOTICE REPORT' and not ballots(a) and not ballots(b)
        reasons=[values(cover(root,k),'noticeExplanation') for k in (a,b)]
        assert reasons==[['REPORTING PERSON DID NOT EXERCISE VOTING'],['REPORTING PERSON HAS POLICY TO NOT VOTE']]
        all_scopes=[json.loads(v[0]) for v in db.execute('select evidence_json from scope')]
        assert all(v['ledger_annual_rows']==0 and not v['physical_sql_reopened'] for v in all_scopes)
        return {'dodge_cox':dodge,'homestead':homestead,'teton':teton,'e6':{'accessions':[a,b],'notice_reasons':reasons,'rows':0,'status':'source_reason_changed_not_vote_or_eligibility'},'annual_admissions':0,'canonical_admissions':0}
if __name__=='__main__':print(json.dumps(run(P(sys.argv[1])),indent=2))
