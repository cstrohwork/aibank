#!/usr/bin/env python3
"""Read-only census of the complete immutable calendar-2026 filing ledger.
Verify every directory and compressed/raw row frame against the accepted index,
join exact source tuples to the latest shared archive and isolated gap ledger,
and quantify (not admit) amendment review cohorts. No production or network writes.
"""
import argparse,collections,gzip,hashlib,json,pathlib,re
import npx_range_index as ix
import npx_range_pack as p
if not __debug__:raise RuntimeError("integrity assertions must be enabled")
sha=lambda b:hashlib.sha256(b).hexdigest()
git=lambda b:hashlib.sha1(f'blob {len(b)}\0'.encode()+b).hexdigest()
INDEX='6d8afd854434b2449f12bb85ce6d950cf1d61718c37eab00448903a484646efc'
GAP='4f56a33f5023b89ac862ac7e34635e215030694760485019dab75e3284edb59e'
STEM='npx-range-filings-investor'
def relevant(x):return {k:v for k,v in x.items() if v.get('form') in ('N-PX','N-PX/A') and v.get('filing_date','').startswith('2026')}
def state(path,pin):
    raw=path.read_bytes();assert git(raw)==pin;all_rows=json.loads(gzip.decompress(raw));npx=relevant(all_rows)
    return npx,{'git_blob':pin,'sha256':sha(raw),'bytes':len(raw),'records':len(all_rows),'calendar_npx':len(npx)}
def amount(row,k):return row[k] if row[k] is not None else 0
def counts(rows):
    return {'accessions':len(rows),'loaded_filings_notices':sum(r['parse_state'] is not None for r in rows),
            'as_filed_proposals':sum(amount(r,'as_filed_proposals') for r in rows),'annual_gated_proposals':sum(amount(r,'annual_proposals') for r in rows),
            'excluded_loaded_proposals':sum(amount(r,'as_filed_proposals')-amount(r,'annual_proposals') for r in rows)}
def partition(rows,key):
    out=collections.defaultdict(list)
    for r in rows:out[str(key(r) or 'UNKNOWN')].append(r)
    return {k:counts(v) for k,v in sorted(out.items())}
def run(data,ledger,previous,current,gap,accepted,output,previous_pin,current_pin,main_commit):
    d=pathlib.Path(data);ld=pathlib.Path(ledger);output=pathlib.Path(output)
    assert not output.exists()
    idx_raw=(d/'bootstrap/serving-index.json').read_bytes();assert sha(idx_raw)==INDEX;idx=json.loads(idx_raw)
    assert idx['partitions']==64 and len(idx['reader_pins'])==64
    route=next(x for x in idx['routes'] if (x['kind'],x['scope'])==('filings','investor'))
    meta=json.loads((d/'latest-release.json').read_text());assert meta['id']==499930384 and meta['tag_name']=='npx-serving-candidate-52160609707-1'
    pins={x['name']:x for x in route['assets']}
    def asset(n,path):
        b=path.read_bytes();m=next(x for x in meta['assets'] if x['name']==n);pin=pins[n]
        assert (m['size'],m['digest'])==(pin['bytes'],'sha256:'+pin['sha256'])
        assert len(b)==pin['bytes'] and sha(b)==pin['sha256'];return b
    rd=asset(STEM+'.root.json',d/'bootstrap'/f'{STEM}.root.json');root=ix.root_open(rd,pins[STEM+'.root.json']['sha256'])
    assert root['reader_pins']==idx['reader_pins'] and root['source_commit']==idx['source_commit'] and root['archive_commit']==idx['archive_commit']
    index=asset(STEM+'.directory.bin',ld/f'{STEM}.directory.bin');pack=asset(STEM+'.bin',ld/f'{STEM}.bin')
    assert sha(index)==root['index_sha256'] and sha(pack)==root['pack_sha256']
    ranges=[];dir_ranges=[];groups=set();rows=[]
    def read(kind,off,length):
        assert kind=='index' and 0<=off<off+length<=len(index);dir_ranges.append((off,off+length));return index[off:off+length]
    for bid,desc in sorted(root['buckets'].items()):
        gs=ix.directory_frame(root,desc,read);assert len(gs)==desc['groups']
        for g in gs:
            period,key=g['period'],g['id'];assert ix.bucket_id(period,key)==bid and (period,key) not in groups;groups.add((period,key))
            assert re.fullmatch(r'cik:\d{10}',key)
            # The filing ledger has no hot groups; reject unexpected multi-chunk layout.
            assert 'pages' in g;ix.verify_group(g,root['pack_bytes'])
            before=len(rows)
            for page in g['pages']:
                off,end=page['offset'],page['offset']+page['length'];ranges.append((off,end))
                rows.extend(p.decode_frame(pack[off:end],page,period,key,root['key_field']))
            assert len(rows)-before==g['count']
    def contiguous(rs,size):
        last=0
        for off,end in sorted(rs):assert off==last and end>off;last=end
        assert last==size
    contiguous(dir_ranges,len(index));contiguous(ranges,len(pack))
    assert len(groups)==route['group_count']==11250 and len(rows)==route['rows']==12306 and len({r['accession'] for r in rows})==len(rows)
    old,oldp=state(pathlib.Path(previous),previous_pin);new,newp=state(pathlib.Path(current),current_pin)
    assert old==new and len(new)==12271
    graw=pathlib.Path(gap).read_bytes();assert sha(graw)==GAP;g=json.loads(graw)['captured'];assert len(g)==39
    overlap=sorted(new.keys()&g.keys());assert len(overlap)==4 and all((new[k]['source'],new[k]['sha256'])==(g[k]['source'],g[k]['sha256']) for k in overlap)
    known=g|new;assert set(known)=={r['accession'] for r in rows}
    mismatching_names=[]
    for r in rows:
        src=known[r['accession']]
        assert (r['accession'],r['reporting_investor_id'],r['form'],r['filing_date'],r['source_url'],r['source_raw_sha256'])==(src['accession'],'cik:'+src['cik'],src['form'],src['filing_date'],src['source'],src['sha256']),r['accession']
        if r['filer_name']!=src['name']:mismatching_names.append({'accession':r['accession'],'ledger_filer_name':r['filer_name'],'archive_name':src['name']})
        assert r['archive_status']=='archived'
        if r['parse_state'] is None:assert r['report_period'] is None and r['as_filed_proposals'] is None and r['annual_proposals'] is None
        if r['annual_proposals']:
            assert r['disposition']=='annual_admitted' and r['form']=='N-PX' and not r['filer_has_amendment'] and not r['filer_has_unresolved'] and r['same_period_filing_count']==1 and r['annual_proposals']==r['as_filed_proposals']
        if r['parse_state']=='notice':assert not r['as_filed_proposals'] and not r['annual_proposals']
    accepted_path=pathlib.Path(accepted);a=json.loads(accepted_path.read_text());t=counts(rows)
    assert (t['accessions'],t['loaded_filings_notices'],t['as_filed_proposals'],t['annual_gated_proposals'])==tuple(a['raw_counts'][k] for k in ('archive_inventory','filings','proposals','annual_votes'))
    err=collections.Counter(r['source_error'] for r in rows if r['source_error'])
    assert dict(err)==a['retained_errors_by_message'] and sum(err.values())==419
    assert dict(collections.Counter(r['parse_state'] for r in rows if r['parse_state'] is not None))==a['filing_states']
    # Cross-check each actual CIK-partition ledger with accepted raw coverage.
    bypart=collections.defaultdict(list);byfiler=collections.defaultdict(list)
    for row in rows:
        bypart[int(row['reporting_investor_id'][4:])%64].append(row);byfiler[row['reporting_investor_id']].append(row)
    for k,rs in bypart.items():
        t0=counts(rs);c=root['coverage_by_partition'][str(k)]
        assert (t0['accessions'],t0['loaded_filings_notices'],t0['as_filed_proposals'],t0['annual_gated_proposals'],sum(r['source_error'] is not None for r in rs))==(c['archive_inventory'],c['filings'],c['proposals'],c['annual_votes'],c['held_error_accessions'])
    # Independent re-derivation of conservative filer-wide and same-period gate flags.
    for cik,rs in byfiler.items():
        has_amend=any(r['form']=='N-PX/A' for r in rs);has_unresolved=any(r['parse_state'] is None or r['parse_state']=='review' for r in rs)
        cnt=collections.Counter(r['report_period'] for r in rs if r['parse_state'] is not None)
        for r in rs:
            assert r['filer_has_amendment']==int(has_amend) and r['filer_has_unresolved']==int(has_unresolved)
            if r['parse_state'] is not None:assert r['same_period_filing_count']==cnt[r['report_period']]
    # No admission: these cohorts identify exact *review* opportunities.
    # Only known periods, no outstanding filer holds and exact same-period roster.
    cross=[];restatements=[];same_multi=[]
    def slim(r):
        return {k:r[k] for k in ('accession','reporting_investor_id','filer_name','form','filing_date','report_period','report_type','amendment_type','parse_state','as_filed_proposals','annual_proposals','disposition','source_url','source_raw_sha256')}
    for cik,rs in sorted(byfiler.items()):
        if any(r['report_period'] is None or r['parse_state'] not in ('parsed','notice') or r['filer_has_unresolved'] for r in rs):continue
        periods=collections.defaultdict(list)
        for r in rs:periods[r['report_period']].append(r)
        for period,pr in sorted(periods.items()):
            orig=[r for r in pr if r['form']=='N-PX'];amend=[r for r in pr if r['form']=='N-PX/A']
            if len(pr)==1 and len(orig)==1 and orig[0]['parse_state']=='parsed' and orig[0]['as_filed_proposals'] and orig[0]['disposition']=='amendment_review':
                others=[r for r in rs if r['form']=='N-PX/A' and r['report_period']!=period]
                assert others
                cross.append({'candidate_original':slim(orig[0]),'other_cycle_amendments':[slim(r) for r in others]})
            if len(pr)==2 and len(orig)==1 and len(amend)==1 and all(r['parse_state']=='parsed' and r['as_filed_proposals'] and r['disposition']=='amendment_review' for r in pr) and amend[0]['amendment_type']=='RESTATEMENT' and orig[0]['report_type']==amend[0]['report_type'] and orig[0]['filing_date']<amend[0]['filing_date']:
                restatements.append({'original':slim(orig[0]),'restatement':slim(amend[0])})
            if len(pr)>1 and not amend and all(r['form']=='N-PX' for r in pr) and any(r['disposition']=='same_cycle_multiple_reports' and r['as_filed_proposals'] for r in pr):
                same_multi.append({'cik':cik,'period':period,'originals':len(pr),'as_filed_proposals':sum(amount(r,'as_filed_proposals') for r in pr)})
    rows.sort(key=lambda r:r['accession']);seq=sha(json.dumps(rows,sort_keys=True,separators=(',',':')).encode())
    cohorts={'other_cycle_amendment_only':{'accessions':len(cross),'filers':len({x['candidate_original']['reporting_investor_id'] for x in cross}),'as_filed_original_rows':sum(x['candidate_original']['as_filed_proposals'] for x in cross),'examples':cross[:5]},
             'one_original_one_restatement_same_cycle':{'pairs':len(restatements),'filers':len({x['original']['reporting_investor_id'] for x in restatements}),'original_proposals':sum(x['original']['as_filed_proposals'] for x in restatements),'restated_proposals':sum(x['restatement']['as_filed_proposals'] for x in restatements),'examples':restatements[:5]},
             'same_cycle_multiple_originals_no_amendment':{'groups':len(same_multi),'filers':len({x['cik'] for x in same_multi}),'as_filed_proposals':sum(x['as_filed_proposals'] for x in same_multi),'examples':same_multi[:5]}}
    receipt={'scope':'Full immutable N-PX calendar filing ledger, exact byte hashes, all source roster matches and partition coverage. Cohorts for independent source review only; no admission, restatement selection or change to annual-gate policy.',
      'main_commit':main_commit,'previous_archive':oldp,'current_archive':newp,'shared_calendar_records_exact':len(new),'isolated_remaining':len(g.keys()-new.keys()),'shared_isolated_overlap':overlap,'gap_sha256':sha(graw),
      'release_id':meta['id'],'release_tag':meta['tag_name'],'source_index_sha256':INDEX,'source_commit':idx['source_commit'],'archive_commit':idx['archive_commit'],'accepted_receipt_sha256':sha(accepted_path.read_bytes()),'asset_pins':{n:pins[n] for n in (STEM+'.root.json',STEM+'.directory.bin',STEM+'.bin')},
      'groups':len(groups),'directory_frames':len(dir_ranges),'data_frames':len(ranges),'data_and_directory_contiguous_exact':True,'filing_row_sequence_sha256':seq,'source_tuple_matches':len(rows),'filer_name_difference_count':len(mismatching_names),'filer_name_difference_examples':mismatching_names[:5],
      'partitions_exact':len(bypart),'filers':len(byfiler),'totals':t,'by_disposition':partition(rows,lambda r:r['disposition']),'by_report_period':partition(rows,lambda r:r['report_period']),'by_form':partition(rows,lambda r:r['form']),'by_report_type':partition(rows,lambda r:r['report_type']),'by_parse_state':partition(rows,lambda r:r['parse_state']),'by_filing_quarter':partition(rows,lambda r:'Q'+str((int(r['filing_date'][5:7])-1)//3+1)),
      'review_cohorts':cohorts,'held_source_error_accessions':sum(err.values()),'no_admission':True}
    output.write_text(json.dumps(receipt,indent=2)+'\n')
    output.with_name('filing-census-exact-local-rows.json').write_text(json.dumps(rows,sort_keys=True,separators=(',',':'))+'\n')
    output.with_name('filing-review-cohorts-local.json').write_text(json.dumps({'cross_cycle':cross,'restatement_pairs':restatements,'multiple_originals':same_multi},indent=2)+'\n')
    print(json.dumps({k:receipt[k] for k in ('totals','by_disposition','by_report_period','review_cohorts')},indent=2))
if __name__=='__main__':
    a=argparse.ArgumentParser(description=__doc__)
    for n in ('data','ledger','previous','current','gap','accepted','output','previous_pin','current_pin','main_commit'):a.add_argument('--'+n.replace('_','-'),dest=n,required=True)
    run(**vars(a.parse_args()))
