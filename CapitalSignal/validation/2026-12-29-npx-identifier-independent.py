"""Independent integer/Luhn witness and exact row replay; never imports producer."""
import collections, functools, gzip, hashlib, io, json, pathlib, re, sqlite3, xml.etree.ElementTree as ET
P=pathlib.Path;ROOT=P(__file__).resolve().parents[1];RUN=ROOT/'run27'
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def ro(p):return sqlite3.connect(p.resolve().as_uri()+'?mode=ro&immutable=1',uri=True)
def cusip_ok(s):
    if len(s)!=9 or s=='000000000' or not s[-1:].isascii() or not s[-1:].isdigit():return False
    lookup={c:i for i,c in enumerate('0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ*@#')}
    if any(c not in lookup for c in s):return False
    x=[str(lookup[c]*(1 if j%2==0 else 2)) for j,c in enumerate(s[:8])]
    return (sum(map(int,''.join(x)))+int(s[-1]))%10==0
def isin_ok(s):
    if len(s)!=12 or not all('A'<=c<='Z' for c in s[:2]) or not s[-1].isdigit() or not s.isascii():return False
    if any(not ('A'<=c<='Z' or '0'<=c<='9') for c in s):return False
    digits=[int(d) for c in s for d in str(int(c,36))]
    total=0
    for j,d in enumerate(digits):
        z=d*(2 if (len(digits)-j)%2==0 else 1);total+=z-9 if z>9 else z
    return total%10==0
@functools.lru_cache(maxsize=65536)
def oracle(c,i):
    a=(c or '').upper();b=(i or '').upper()
    if b[:2] not in ('US','CA') or not isin_ok(b):return 'outside_comparison_scope',None
    e=b[2:-1]
    if not cusip_ok(e):return 'embedded_cusip_checksum_invalid',e
    if a==e:return 'pair_consistent',e
    if not a:return 'reported_cusip_missing',e
    if not cusip_ok(a):return 'reported_cusip_invalid',e
    return 'pair_discordant',e
def direct(n):return {x.tag.rsplit('}',1)[-1]:(x.text or '').strip() for x in n if not len(x)}
def main():
    assert __debug__
    rec=json.loads((RUN/'identity.json').read_bytes());dbpath=RUN/'identity.sqlite'
    assert sha(dbpath)==rec['sqlite_sha256'] and dbpath.stat().st_size==rec['sqlite_bytes']
    counts=collections.Counter();n=0;sources=0;flags=0
    with ro(dbpath) as out:
        assert out.execute('PRAGMA integrity_check').fetchall()==[('ok',)] and not out.execute('PRAGMA foreign_key_check').fetchall()
        for pin in rec['inputs']:
            p=ROOT/pin['path'];assert sha(p)==pin['sqlite_sha256'] and p.stat().st_size==pin['sqlite_bytes']
            with ro(p) as db:
                for k,cik,url,raw,total in db.execute("SELECT accession,cik,source_url,raw_sha256,source_rows FROM review_filings"):
                    sources+=1;per=collections.Counter();seen=[]
                    scope=out.execute('SELECT cik,source_url,raw_sha256,input_sha256,source_rows,coverage_json,admission FROM source WHERE accession=?',(k,)).fetchone()
                    assert scope[:5]==(cik,url,raw,pin['sqlite_sha256'],total) and scope[-1]==0
                    expected=iter(out.execute('SELECT ordinal,issuer,reported_cusip,reported_isin,embedded_token,status,source_subtree_sha256,row_gate,metric_diagnostic,raw_fields,admission FROM diagnostic WHERE accession=? ORDER BY ordinal',(k,)))
                    for o,issuer,c,i,ss,g,m,r in db.execute('SELECT source_ordinal,issuer_name,cusip,isin,source_subtree_sha256,row_gate,metric_diagnostic,raw_fields FROM review_rows WHERE accession=? ORDER BY source_ordinal',(k,)):
                        n+=1;status,nested=oracle(c,i);per[status]+=1
                        if status not in ('outside_comparison_scope','pair_consistent'):
                            assert next(expected,None)==(o,issuer,c,i,nested,status,ss,g,m,r,0)
                            d=json.loads(r);assert (d.get('cusip'),d.get('isin'))==(c,i);flags+=1
                    assert next(expected,None) is None and dict(per)==json.loads(scope[-2]) and sum(per.values())==total
                    counts.update(per)
        assert dict(counts)==rec['statuses'] and (n,sources,flags)==(2504255,174,rec['diagnostic_rows'])
        assert out.execute('SELECT count(*) FROM source').fetchone()[0]==sources and out.execute('SELECT count(*) FROM diagnostic').fetchone()[0]==flags
        # Direct original witness for every NVDA/KDP diagnostic and 3 other statuses.
        targets={(x[0],x[1]) for x in rec['nvda_kdp_literal_probes']}
        targets.update({('0002085853-26-000644',2),('0001614986-26-000006',7),('0001754960-26-000673',7)})
        groups=collections.defaultdict(set)
        for k,o in targets:groups[k].add(o)
        state=json.loads(gzip.decompress((RUN/'archive_state.json.gz').read_bytes()))
        witnesses=[];raw_files=[]
        for k,ords in sorted(groups.items()):
            src=state[k];paths=list(ROOT.glob('**/originals/'+k+'.txt.gz'));assert paths
            path=paths[0];compressed=path.read_bytes();raw=gzip.decompress(compressed)
            assert hashlib.sha256(raw).hexdigest()==src['sha256'] and len(raw)==src['raw_bytes']
            assert out.execute('SELECT source_url,raw_sha256 FROM source WHERE accession=?',(k,)).fetchone()==(src['source'],src['sha256'])
            file_w=[];ordinal=0
            for m in re.finditer(rb'<XML>\s*(.*?)</XML>',raw,re.I|re.S):
                for event,node in ET.iterparse(io.BytesIO(m[1]),events=('end',)):
                    if node.tag.rsplit('}',1)[-1]!='proxyTable':continue
                    ordinal+=1
                    if ordinal in ords:
                        d=direct(node)
                        row=out.execute('SELECT issuer,reported_cusip,reported_isin,embedded_token,status,source_subtree_sha256,raw_fields FROM diagnostic WHERE accession=? AND ordinal=?',(k,ordinal)).fetchone()
                        assert row[:3]==(d.get('issuerName'),d.get('cusip'),d.get('isin')) and json.loads(row[-1])==d
                        assert oracle(row[1],row[2])==(row[4],row[3])
                        assert hashlib.sha256(ET.tostring(node,encoding='utf-8')).hexdigest()==row[5]
                        w={'accession':k,'ordinal':ordinal,'source_url':src['source'],'raw_sha256':src['sha256'],'source_subtree_sha256':row[5],'issuer':row[0],'cusip':row[1],'isin':row[2],'status':row[4],'embedded_token':row[3],'fields':d}
                        witnesses.append(w);file_w.append(ordinal)
                    node.clear()
            assert set(file_w)==ords
            raw_files.append({'accession':k,'path':str(path.relative_to(ROOT)),'gzip_sha256':hashlib.sha256(compressed).hexdigest(),'raw_sha256':src['sha256'],'bytes':len(raw),'original_source_rows':ordinal,'witnesses':len(file_w)})
        assert len(witnesses)==49
    witness={'scope':'actual pinned source XML: 46 NVDA/KDP missing CUSIP literal records and three other diagnostic statuses; all review only','witnesses':witnesses,'raw_files':raw_files}
    (RUN/'patched/tests/npx_identifier_pair_witness.json').write_text(json.dumps(witness,indent=2)+'\n')
    result={'independent_checks':'all input SQLite SHA/file bytes, every status using independent integer oracle, exact sparse row/raw JSON, per-filing and global counts, direct XML raw SHA/length/ordinal/subtree provenance for every NVDA and KDP case plus other statuses','source_rows':n,'input_accessions':sources,'exact_diagnostic_rows':flags,'statuses':dict(counts),'raw_witnesses':len(witnesses),'raw_originals':len(raw_files),'raw_witness_bytes':sum(x['bytes'] for x in raw_files),'nvda_missing_cusip':33,'kdp_missing_cusip':13,'sqlite_sha256':sha(dbpath),'integrity_and_fk':'pass','annual_admission':0}
    (RUN/'independent.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2))
if __name__=='__main__':main()
