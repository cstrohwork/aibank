"""Derive dated identifier-only review dispositions. Never infer existence/eligibility/identity."""
import collections,json,sqlite3,pathlib,hashlib
P=pathlib.Path; base=P('run41')
def main():
 db=sqlite3.connect(base/'dated-lei-review.sqlite');db.row_factory=sqlite3.Row
 db.execute('pragma foreign_keys=on')
 db.executescript('''
 CREATE VIEW strict_observation AS SELECT o.*,s.report_date,s.filing_date,s.registrant_cik,s.form,s.source_url
 FROM security_observation o JOIN source s USING(accession)
 WHERE o.lei_valid=1 AND o.exact_proposal_isin=1 AND o.isin_count=1 AND o.asset_category='EC'
 AND o.units='NS' AND o.payoff_profile='Long' AND o.non_equity_structure=0;
 CREATE TABLE proposal_disposition(accession TEXT,ordinal INTEGER,cusip TEXT,isin TEXT,meeting_date TEXT,
 strict_observations INTEGER,distinct_valid_leis INTEGER,distinct_registrants INTEGER,
 public_before_meeting INTEGER,meeting_day_filed INTEGER,meeting_day_report INTEGER,
 prior_report INTEGER,later_report INTEGER,earliest_report TEXT,latest_report TEXT,
 status TEXT,canonical_issuer_id TEXT CHECK(canonical_issuer_id IS NULL),
 canonical_security_id TEXT CHECK(canonical_security_id IS NULL),
 PRIMARY KEY(accession,ordinal),FOREIGN KEY(accession,ordinal) REFERENCES proposal(accession,ordinal));
 CREATE INDEX disposition_cusip ON proposal_disposition(cusip,isin,status);
 CREATE TABLE exact_registry_witness(issuer_lei TEXT NOT NULL,registrant_cik TEXT NOT NULL,source_accession TEXT REFERENCES source(accession),report_date TEXT NOT NULL,PRIMARY KEY(issuer_lei,source_accession));
 CREATE INDEX registry_lei ON exact_registry_witness(issuer_lei);
 ''')
 for p in db.execute('select * from proposal order by ordinal').fetchall():
  a,n,c,i,date=[p[k] for k in ['accession','ordinal','cusip','isin','meeting_date']]
  obs=db.execute('select * from strict_observation where cusip=? and isin=?',(c,i)).fetchall()
  leis={x['issuer_lei'] for x in obs}; before=sum(x['filing_date']<date for x in obs); samefil=sum(x['filing_date']==date for x in obs); same=sum(x['report_date']==date for x in obs); prior=sum(x['report_date']<date for x in obs); later=sum(x['report_date']>date for x in obs)
  if not obs:status='no_strict_lei_observation'
  elif len(leis)>1:status='conflicting_valid_lei_hold'
  elif same:status='exact_report_date_review_not_continuity'
  elif before:status='prior_public_observation_not_continuity'
  elif prior:status='prior_report_later_or_same_day_disclosure'
  else:status='later_observation_only'
  ds=[x['report_date'] for x in obs]
  db.execute('insert into proposal_disposition values('+','.join('?'*16)+',NULL,NULL)',(a,n,c,i,date,len(obs),len(leis),len({x['registrant_cik'] for x in obs}),before,samefil,same,prior,later,min(ds,default=None),max(ds,default=None),status))
 # Registry witness only when exact valid issuer LEI is itself explicitly reported as registrant LEI; not a name join.
 db.execute('''insert into exact_registry_witness select distinct o.issuer_lei,s.registrant_cik,s.accession,s.report_date from strict_observation o join source s on s.registrant_lei=o.issuer_lei''')
 db.commit()
 # Actual source-observation coverage and conflict evidence (not universe or holding rows).
 q=lambda x,args=():[dict(r) for r in db.execute(x,args)]
 c={}
 for name,sql in {'raw_observations':'select count(*) n,count(distinct cusip) cusips,count(distinct accession) sources from security_observation','strict_observations':'select count(*) n,count(distinct cusip) cusips,count(distinct accession) sources,count(distinct registrant_cik) registrants from strict_observation','status':'select status,count(*) proposals,count(distinct cusip) cusips from proposal_disposition group by status','conflicts':'select cusip,isin,group_concat(distinct issuer_lei) leis,count(distinct issuer_lei) n from strict_observation group by cusip,isin having n>1','registry_witness':'select issuer_lei,registrant_cik,count(*) source_rows from exact_registry_witness group by issuer_lei,registrant_cik','periods':'select report_date,count(distinct accession) sources,count(*) observations from strict_observation group by report_date order by report_date','vintage':'select sum(public_before_meeting>0) prior_public_proposals,sum(meeting_day_report>0) exact_report_day_proposals,sum(meeting_day_filed>0) meeting_day_filed_proposals,sum(strict_observations>0) matched_proposals,count(*) total from proposal_disposition','exclusions':'select lei_valid,exact_proposal_isin,isin_count,asset_category,units,payoff_profile,non_equity_structure,count(*) n from security_observation where not(lei_valid=1 and exact_proposal_isin=1 and isin_count=1 and asset_category=\'EC\' and units=\'NS\' and payoff_profile=\'Long\' and non_equity_structure=0) group by 1,2,3,4,5,6,7','canonical':'select count(*) n from proposal_disposition where canonical_issuer_id is not null or canonical_security_id is not null'}.items():c[name]=q(sql)
 direct=sqlite3.connect('file:run40/subject-identity.sqlite?mode=ro&immutable=1',uri=True)
 direct.row_factory=sqlite3.Row
 consistent=[]
 for x in q('select cusip,isin,count(distinct issuer_lei) leis,group_concat(distinct issuer_lei) lei from strict_observation group by 1,2'):
  ss=[dict(z) for z in direct.execute('select distinct subject_cik,security_class from source_observation where cusip=?',(x['cusip'],))]
  if ss:consistent.append(dict(x,direct_subject_cik_observations=ss))
 c['separate_schedule_overlap']=len(consistent);c['separate_schedule_overlap_disposition']=consistent
 c['samples']={}
 for ticker,cusip in [('NVDA','67066G104'),('KDP','49271V100')]:
  c['samples'][ticker]={'disposition':q('select * from proposal_disposition where cusip=?',(cusip,)),
   'leis':q('select issuer_lei,count(*) n,count(distinct registrant_cik) registrants,min(report_date) earliest,max(report_date) latest from strict_observation where cusip=? group by issuer_lei',(cusip,)),
   'earliest_public':q('select accession,ordinal,issuer_name,security_title,issuer_lei,report_date,filing_date,source_url from strict_observation where cusip=? order by filing_date,report_date,accession,ordinal limit 2',(cusip,)),
   'meeting_brackets':q('select accession,ordinal,issuer_name,security_title,issuer_lei,report_date,filing_date,source_url from strict_observation where cusip=? and report_date<=? order by report_date desc,filing_date,accession,ordinal limit 2',(cusip,'2026-06-24' if ticker=='NVDA' else '2026-06-16'))}
 assert c['canonical']==[{'n':0}]
 assert db.execute('pragma quick_check').fetchone()[0]=='ok' and not db.execute('pragma foreign_key_check').fetchall()
 (base/'review.json').write_text(json.dumps(c,indent=2)+'\n')
 print(json.dumps({k:v for k,v in c.items() if k not in ('separate_schedule_overlap_disposition','periods','exclusions')},indent=2))
if __name__=='__main__':main()
