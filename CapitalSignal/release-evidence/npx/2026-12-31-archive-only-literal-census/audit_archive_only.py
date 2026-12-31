"""Exact pre-close archive-only roster provenance and bounded parser audit.

Reads shared metadata/TARs, never changes archives or canonical voting DB.
No vote admission, no inference of annual effective votes or eligibility.
Caller must anchor manifest blobs to the exact reviewed Git tree.
"""
import argparse,collections,gzip,hashlib,io,json,pathlib,sqlite3,sys,tarfile
from verify_retained_atom_roster import read_archive,read_asset,sha,packed,need,decode
LIMIT=2_000_000

def select(ledger,archive):
    need(ledger['calendar_close_accepted'] is False,'pre-close evidence only')
    need(sha(packed(ledger['current_full_ledger']))==ledger['current_summary']['full_ledger_sha256'],'ledger hash')
    keys=[k for k,v in ledger['current_full_ledger'].items() if v['status']=='archive_only_pinned']
    need(len(keys)==ledger['current_summary']['archive_only'],'roster count')
    result={}
    for key in keys:
        r=archive[key];e=ledger['current_full_ledger'][key]
        need(not e['catalogue'] and len(e['archive'])==1 and not e['conflicts'] and e['source_pin_in_archive_metadata'],'archive-only scope')
        m=e['archive'][0]
        need(r['accession']==key and r['sha256']==m['source_sha256'] and r['raw_bytes']==m['raw_bytes'] and r['form']==m['form'] and r['cik']==m['cik'] and r['filing_date']==m['filing_date'],'archive/ledger binding')
        result[key]=r
    return result

def family(key,row,ledger,proofs):
    matched=[]
    for a,v in ledger['current_full_ledger'].items():
        hits=[x for x in v['archive']+v['catalogue'] if x['cik']==row['cik']]
        if hits:
            p=proofs.get(a,{})
            matched.append(dict(accession=a,forms=sorted(set(x['form'] for x in hits)),filed_dates=sorted(set(x['filing_date'] for x in hits)),ledger_status=v['status'],cover_reporting_period=p.get('reporting_cycle_literal'),cover_verified=p.get('cover',{}).get('state')=='metadata_exact'))
    return {'accession':key,'cik':row['cik'],'known_family_2026_filed':matched,'other_accessions':len(matched)-1,'amendment_candidates_not_adjudicated':sum('N-PX/A' in e['forms'] for e in matched),'annual_admission':False}

def bounded_parse(raw,row,parser):
    """Separate ephemeral DB (one accession), not a candidate or admission."""
    if row['raw_bytes']>LIMIT:return {'state':'not_attempted_bounded_large_raw','limit':LIMIT}
    db=parser.open_db(':memory:');parser.inventory(db,[(row['accession'],row)])
    try:
        parser.ingest_stream(db,row['accession'],raw)
        f=db.execute('SELECT report_period,report_type,amendment_type,parse_state,proposal_count,raw_sha256 FROM filings').fetchone()
        need(f and f[-1]==row['sha256'],'parsed hash')
        n=db.execute('SELECT count(*) FROM proposals').fetchone()[0]
        need(n==f[4],'proposal count')
        counts={t:db.execute('SELECT count(*) FROM '+t).fetchone()[0] for t in ('proposals','vote_splits','proposal_categories','proposal_series','proposal_managers','proposal_vote_metrics','vote_eligibility','proposal_identifier_exceptions','ingestion_errors')}
        need(db.execute('PRAGMA integrity_check').fetchone()[0]=='ok' and not db.execute('PRAGMA foreign_key_check').fetchall(),'integrity')
        if f[3]=='notice':need(n==0 and counts['vote_splits']==0,'notice ballot conflict')
        detail={
            'metric_status':dict(db.execute('SELECT status,count(*) FROM proposal_vote_metrics GROUP BY status')),
            'normalized_split_direction':dict(db.execute('SELECT classification,count(*) FROM vote_split_classifications GROUP BY classification')),
            'raw_management_alignment':dict(db.execute("SELECT coalesce(management_alignment,'UNKNOWN'),count(*) FROM vote_splits GROUP BY management_alignment")),
            'proposals_without_split':db.execute('SELECT count(*) FROM proposals p WHERE NOT EXISTS(SELECT 1 FROM vote_splits s WHERE s.accession=p.accession AND s.ordinal=p.ordinal)').fetchone()[0],
            'proposals_with_multiple_splits':db.execute('SELECT count(*) FROM (SELECT accession,ordinal,count(*) n FROM vote_splits GROUP BY accession,ordinal HAVING n>1)').fetchone()[0],
            'eligible_known':db.execute('SELECT count(eligible_shares) FROM as_filed_vote_participation').fetchone()[0],
            'nonvoted_shares_known':db.execute('SELECT count(eligible_not_voted) FROM as_filed_vote_participation').fetchone()[0],
            'participation_known':db.execute('SELECT count(participation_rate) FROM as_filed_vote_participation').fetchone()[0],
            'explicit_no_vote_event_count':db.execute("SELECT count(*) FROM as_filed_vote_participation WHERE explicit_no_vote=1").fetchone()[0],
            'not_voted_rows_with_classified_shares':db.execute("SELECT count(classified_shares) FROM as_filed_vote_classifications WHERE classification='NOT_VOTED'").fetchone()[0],
            'proposal_opposition_rate_available':db.execute('SELECT count(against_proposal_rate) FROM as_filed_proposal_opposition').fetchone()[0],
            'management_opposition_rate_available':db.execute('SELECT count(against_management_rate) FROM as_filed_proposal_opposition').fetchone()[0],
            'proposal_opposition_positive':db.execute('SELECT count(*) FROM as_filed_proposal_opposition WHERE against_proposal_rate>0').fetchone()[0],
            'management_opposition_positive':db.execute('SELECT count(*) FROM as_filed_proposal_opposition WHERE against_management_rate>0').fetchone()[0],
        }
        need(sum(detail['metric_status'].values())==n,'metric rows incomplete')
        need(sum(detail['normalized_split_direction'].values())==counts['vote_splits'],'split classification incomplete')
        need(not any(detail[k] for k in ('eligible_known','nonvoted_shares_known','participation_known','not_voted_rows_with_classified_shares')),'unsupported eligibility inferred')
        return {'detail':detail,'state':'parsed_source_only','reporting_period':f[0],'report_type':f[1],'amendment_type':f[2],'parse_state':f[3],'counts':counts,'direction_counts':dict(db.execute("SELECT coalesce(how_voted,'UNKNOWN'),count(*) FROM vote_splits GROUP BY how_voted")),'issuer_probe_as_filed':{symbol:db.execute('SELECT count(*) FROM proposals WHERE security_id=?',('cusip:'+cusip,)).fetchone()[0] for symbol,cusip in [('NVDA','67066G104'),('KDP','49271V100')]},'integrity':'ok','foreign_key_errors':0,'annual_admission':False}
    except (ValueError,sqlite3.Error) as exc:
        # Existing parser messages only, no XML or header contents.
        return {'state':'held_parse_error','error_type':type(exc).__name__,'message':str(exc)[:180],'retained_filings':db.execute('SELECT count(*) FROM filings').fetchone()[0],'retained_proposals':db.execute('SELECT count(*) FROM proposals').fetchone()[0],'annual_admission':False}
    finally:db.close()

def main():
    a=argparse.ArgumentParser();a.add_argument('--work',type=pathlib.Path,required=True);a.add_argument('--archive',type=pathlib.Path,required=True);a.add_argument('--parser-dir',type=pathlib.Path,required=True);args=a.parse_args()
    p=args.work;sys.path.insert(0,str(args.parser_dir));import npx_voting
    manifest=json.loads((p/'current.json').read_text());ledger=json.loads((p/'ledger.json').read_text())
    archive=read_archive(args.archive,manifest);rows=select(ledger,archive)
    prior=json.loads((p/'rows.json').read_text());need(rows==prior,'roster preflight differs')
    assets=json.loads((p/'assets.json').read_text());expected={k for a in assets for k in a['accessions']}
    need(expected==set(rows) and sum(len(a['accessions']) for a in assets)==len(rows),'asset descriptors complete unique')
    proofs={};held={};parses={}
    for asset in assets:
        path=p/'retained'/asset['name'];group=[rows[k] for k in asset['accessions']]
        try: result=read_asset(path,asset,group)
        except (ValueError, OSError,tarfile.TarError) as exc:
            result={}
            for r in group:
                try:result.update(read_asset(path,asset,[r]))
                except (ValueError,OSError,tarfile.TarError) as e:held[r['accession']]={'state':'held_raw','error':str(e)[:180]}
        proofs.update(result)
        if not result:continue
        with tarfile.open(path,'r:') as tar:
            for k,v in result.items():
                r=rows[k]
                if not v['raw_date_identity_and_cycle_match'] or v['cover']['state']!='metadata_exact':
                    parses[k]={'state':'held_literal_identity_or_cover'};continue
                if r['raw_bytes']>LIMIT:parses[k]={'state':'not_attempted_bounded_large_raw','limit':LIMIT};continue
                with gzip.GzipFile(fileobj=tar.extractfile(r['raw_file'])) as raw:
                    parses[k]=bounded_parse(raw,r,npx_voting)
        print(asset['name'],len(result),'verified_raw',len(held),'held',flush=True)
    metadata_exact={k:v for k,v in proofs.items() if v['raw_date_identity_and_cycle_match'] and v['cover']['state']=='metadata_exact'}
    literal_groups=collections.Counter((rows[k]['form'],v['reporting_cycle_literal'],v['cover']['report_type_literal']) for k,v in metadata_exact.items())
    summaries={'schema':'npx-archive-only-physical-audit-v1','scope':'pre-close census of all archive-only metadata-pinned calendar2026 N-PX/A and N-PX; not final closure or canonical admission','main_commit':manifest['main_commit'],'source_pins':manifest['pins'],'roster_size':len(rows),'roster_sha256':sha(packed(rows)),'assets_described':len(assets),'asset_bytes_described':sum(x['size'] for x in assets),'raw_verified':len(proofs),'raw_verified_bytes':sum(x['raw_bytes'] for x in proofs.values()),'metadata_exact':len(metadata_exact),'held_raw':held,'held_literal':{k:{'reasons':v['reasons'],'cover_reasons':v['cover']['reasons']} for k,v in proofs.items() if k not in metadata_exact},'literal_groups':[{'form':f,'period':d,'type':t,'count':n} for (f,d,t),n in sorted(literal_groups.items())],'parse_states':dict(collections.Counter(v['state'] for v in parses.values())),'parser_result_counts':dict(collections.Counter(v.get('parse_state','unavailable') for v in parses.values() if v['state']=='parsed_source_only')),'parser_source_only_totals':dict(sum((collections.Counter(v['counts']) for v in parses.values() if v['state']=='parsed_source_only'),collections.Counter())),'amendment_family_metadata_only':{k:family(k,v,ledger,proofs) for k,v in rows.items() if v['form']=='N-PX/A'},'all_family_metadata':{k:family(k,v,ledger,proofs) for k,v in rows.items()},'held_parse':{k:v for k,v in parses.items() if v['state']!='parsed_source_only'},'calendar_close_accepted':False,'production_writes':False,'annual_admission':False,'baseline_mutated':False}
    verified_parses=[v for v in parses.values() if v['state']=='parsed_source_only']
    dlist=[v['detail'] for v in verified_parses]
    summaries['as_filed_semantic_counts']={k:(dict(sum((collections.Counter(d[k]) for d in dlist),collections.Counter())) if isinstance(dlist[0][k],dict) else sum(d[k] for d in dlist)) for k in dlist[0]} if dlist else {}
    summaries['parser_source_only_totals'].update({k:sum(v['counts'][k] for v in verified_parses) for k in verified_parses[0]['counts']}) if verified_parses else None
    summaries['issuer_probe_as_filed']=dict(sum((collections.Counter(v['issuer_probe_as_filed']) for v in verified_parses),collections.Counter()))
    summaries['parser_git_blobs']={n:hashlib.sha1(b'blob '+str(len(b)).encode()+b'\0'+b).hexdigest() for n in ('npx_voting.py','npx_voting.sql') for b in [(args.parser_dir/n).read_bytes()]}
    need(set(proofs)|set(held)==set(rows) and not(set(proofs)&set(held)),'incomplete receipt')
    data={'summary':summaries,'raw_proofs':proofs,'bounded_parser':parses}
    (p/'evidence'/'archive-only-audit.json').write_text(json.dumps(data,sort_keys=True,indent=2)+'\n')
    # compact summary excludes wide family detail; detailed retained separately.
    s={k:v for k,v in summaries.items() if k!='all_family_metadata'}
    (p/'evidence'/'summary.json').write_text(json.dumps(s,sort_keys=True,indent=2)+'\n')
    print(json.dumps({k:s[k] for k in ('roster_size','raw_verified','raw_verified_bytes','metadata_exact','held_raw','held_literal','literal_groups','parse_states','parser_result_counts','parser_source_only_totals','held_parse')},indent=2))
if __name__=='__main__':main()
