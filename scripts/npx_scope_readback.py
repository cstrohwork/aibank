#!/usr/bin/env python3
"""Bounded exact retained serving groups; no SEC acquisition or deployment."""
import argparse,concurrent.futures,gzip,hashlib,json,math,pathlib,re,subprocess,tempfile,time
import npx_range_index as ix
import npx_range_pack as p

if not __debug__:raise RuntimeError("Integrity assertions must be enabled")
sha=lambda b:hashlib.sha256(b).hexdigest()
PERIOD="2026-06-30"
QUERIES=[("investor","investor","cik:0000002230",1),
         ("topic","security","cusip:49271V100",1181),
         ("topic","topic","AUDIT-RELATED",278007),
         ("activism","security","cusip:49271V100",749),
         ("classifications","security","cusip:49271V100",8920),
         ("filings","investor","cik:0000029440",2)]

def run(data,out):
    d=pathlib.Path(data);o=pathlib.Path(out);o.mkdir(exist_ok=True)
    ib=(d/'bootstrap/serving-index.json').read_bytes();assert sha(ib)=='6d8afd854434b2449f12bb85ce6d950cf1d61718c37eab00448903a484646efc'
    idx=json.loads(ib);meta=json.loads((d/'latest-release.json').read_text());assert meta['id']==499930384
    archive_path=d/'main-archive-state-2013.json.gz';assert p.sha(archive_path)=='a9f3306d9a69d9e1405227bdfee401c2a209191a6235d04daf0e10ed2e6d9471'
    with gzip.open(archive_path) as f:archive=json.load(f)
    def one(q):
        kind,scope,key,total=q;stem=f'npx-range-{kind}-{scope}';route=next(r for r in idx['routes'] if (r['kind'],r['scope'])==(kind,scope))
        assets={a['name']:a for a in route['assets']}
        for n,a in assets.items():
            m=next(x for x in meta['assets'] if x['name']==n);assert (m['digest'],m['size'])==('sha256:'+a['sha256'],a['bytes'])
        rb=(d/'bootstrap'/f'{stem}.root.json').read_bytes();root=ix.root_open(rb,assets[stem+'.root.json']['sha256']);assert root['reader_pins']==idx['reader_pins'] and root['source_commit']==idx['source_commit'] and root['archive_commit']==idx['archive_commit']
        ev=[]
        def read(typ,off,n):
            name=stem+('.bin' if typ=='data' else '.directory.bin'); pin=assets[name];assert 0<=off<off+n<=pin['bytes'] and n<=8_000_000
            dest=o/f'{name}.{off}.{n}.range'
            if dest.exists():
                raw=dest.read_bytes();assert len(raw)==n
                ev.append({'asset':name,'offset':off,'bytes':n,'sha256':sha(raw),'origin':'retained earlier same-run HTTP 206; frame independently revalidated'})
                return raw
            with tempfile.TemporaryDirectory() as td:
                h=pathlib.Path(td)/'headers';b=pathlib.Path(td)/'body';t=time.monotonic()
                url=f"https://github.com/cstrohwork/aibank/releases/download/{meta['tag_name']}/{name}"
                subprocess.run(['curl','-fsSL','--max-time','45','--retry','1','--max-filesize','8000000','-H','Accept-Encoding: identity','-H',f'Range: bytes={off}-{off+n-1}','-D',str(h),'-o',str(b),url],check=True)
                head=h.read_text().strip().split('\n\n')[-1];assert re.search(r'^HTTP/\S+ 206\b',head,re.I) and re.search(fr'^content-range: bytes {off}-{off+n-1}/{pin["bytes"]}\s*$',head,re.I|re.M)
                raw=b.read_bytes();assert len(raw)==n;dest.write_bytes(raw);ev.append({'asset':name,'offset':off,'bytes':n,'sha256':sha(raw),'elapsed_seconds':round(time.monotonic()-t,3)})
                return raw
        result=ix.query(root,PERIOD,key,read,100,0);assert result['total_observed_rows']==total and len(result['rows'])==min(total,100)
        rows=result['rows'];expected_parts=[int(key[4:])%64] if scope=='investor' else list(range(64))
        expected_holds=sum(root['coverage_by_partition'][str(i)]['held_error_accessions'] for i in expected_parts)
        assert result['coverage']['held_error_accessions']==expected_holds and result['partitions_available']==len(expected_parts)
        for row in rows:
            for rate,num,den in [('against_proposal_rate','against_proposal_shares','proposal_opposition_denominator'),('against_management_rate','against_management_shares','management_alignment_denominator'),('management_alignment_rate','aligned_management_shares','management_alignment_denominator')]:
                if rate in row:
                    if row[den]:assert math.isclose(row[rate],row[num]/row[den],rel_tol=1e-12,abs_tol=1e-12)
                    else:assert row[rate] is None
            if kind=='activism':
                assert row['activism_risk_status']=='not_scored'
                assert row['signal_status']==('historical_dissent_observed' if row['against_management_shares'] is not None and row['against_management_shares']>0 else 'no_dissent_in_covered_votes' if row['management_alignment_denominator'] is not None and row['management_alignment_denominator']>0 else 'management_alignment_unavailable')
        if kind=='filings':
            assert {r['form'] for r in rows}=={'N-PX','N-PX/A'} and all(r['filer_has_amendment']==1 and r['annual_proposals']==0 for r in rows)
        for r in rows:
            assert r['report_period']==PERIOD
            if kind in ('filings','classifications'):
                x=archive.get(r['accession'])
                assert x and (r['source_url'],r['source_raw_sha256'])==(x['source'],x['sha256'])
        print(kind,scope,total,len(ev),flush=True)
        return {'kind':kind,'scope':scope,'key':key,'total':total,'page_rows':len(rows),'partition_count':len(expected_parts),'held_accessions':expected_holds,'rows':rows,'origin_ranges':ev}
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as ex:results=list(ex.map(one,QUERIES))
    receipt={'scope':'Independent Python decode of exact retained release 206 ranges and pinned compressed/raw frames; local acceptance only','serving_index_sha256':sha(ib),'release_id':meta['id'],'period':PERIOD,'queries':results,'origin_ranges':[x for r in results for x in r['origin_ranges']]}
    (o/'scopes-proof.json').write_text(json.dumps(receipt,indent=2)+'\n')
if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('--data',required=True);a.add_argument('--out',required=True);run(**vars(a.parse_args()))
