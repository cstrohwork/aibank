"""Exact sparse identity-diagnostic index from preexisting locally materialized,
independently replayed held-source review SQLite sidecars. No annual admission."""
import collections, functools, gzip, hashlib, json, pathlib, sqlite3, sys
P=pathlib.Path
ROOT=P(__file__).resolve().parents[1]
RUN=ROOT/'run27'
sys.path.insert(0,str(RUN/'patched/scripts'))
import npx_voting as n
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def ro(p):return sqlite3.connect(p.resolve().as_uri()+'?mode=ro&immutable=1',uri=True)
def archive(path,pin):
    data=path.read_bytes();assert hashlib.sha1(f'blob {len(data)}\0'.encode()+data).hexdigest()==pin
    a=json.loads(gzip.decompress(data));return {k:v for k,v in a.items() if v['form'] in ('N-PX','N-PX/A') and v['filing_date'].startswith('2026-')},{'git':pin,'sha256':hashlib.sha256(data).hexdigest(),'bytes':len(data),'all_objects':len(a)}
def main():
    assert __debug__
    old,previous=archive(ROOT/'run26/archive_state.json.gz','9750f7219bbe6fa64de280a8888a71cec866ca30')
    new,current=archive(RUN/'archive_state.json.gz','041483502f27589d177fced2dcc0d177727a933e')
    assert old==new and len(new)==12280
    receipt=json.loads((ROOT/'run26/triage.json').read_bytes());pins=receipt['inputs']
    ledger=json.loads((ROOT/'ledger.json').read_bytes())
    assert hashlib.sha256(json.dumps(ledger,sort_keys=True,separators=(',',':')).encode()).hexdigest()=='a757e05fda37863f9e53919f848c05004d0fdfd22d6426eab4957f075882bb60'
    held={r['accession']:r for r in ledger if r['source_error']};assert len(held)==419
    compare=functools.lru_cache(maxsize=65536)(n.identifier_pair_evidence)
    seen=set();global_counts=collections.Counter();ex_counts=collections.Counter();summary=collections.Counter()
    path=RUN/'identity.sqlite';assert not path.exists()
    with sqlite3.connect(path) as out:
        out.executescript("""
        PRAGMA foreign_keys=ON;
        CREATE TABLE source(accession TEXT PRIMARY KEY,cik TEXT NOT NULL,source_url TEXT NOT NULL,raw_sha256 TEXT NOT NULL,input_sha256 TEXT NOT NULL,source_rows INTEGER NOT NULL,coverage_json TEXT NOT NULL,admission INTEGER NOT NULL CHECK(admission=0));
        CREATE TABLE diagnostic(accession TEXT NOT NULL REFERENCES source(accession),ordinal INTEGER NOT NULL,issuer TEXT,reported_cusip TEXT,reported_isin TEXT NOT NULL,embedded_token TEXT NOT NULL,status TEXT NOT NULL,source_subtree_sha256 TEXT NOT NULL,row_gate TEXT NOT NULL,metric_diagnostic TEXT,raw_fields TEXT NOT NULL,admission INTEGER NOT NULL CHECK(admission=0),PRIMARY KEY(accession,ordinal));
        CREATE INDEX diagnostic_status ON diagnostic(status,accession,ordinal);
        CREATE INDEX diagnostic_cusip ON diagnostic(reported_cusip,accession,ordinal);
        CREATE INDEX diagnostic_embedded ON diagnostic(embedded_token,accession,ordinal);
        """)
        for pin in pins:
            f=ROOT/pin['path'];digest=sha(f);assert digest==pin['sqlite_sha256'] and f.stat().st_size==pin['sqlite_bytes']
            with ro(f) as db:
                for k,cik,url,raw,total,admission in db.execute('SELECT accession,cik,source_url,raw_sha256,source_rows,admission FROM review_filings ORDER BY accession'):
                    assert k in held and k not in seen and admission==0 and held[k]['source_raw_sha256']==raw and held[k]['source_url']==url
                    assert k in new and new[k]['sha256']==raw and new[k]['source']==url
                    seen.add(k);counts=collections.Counter();rows=[]
                    for o,issuer,c,i,ss,g,m,r in db.execute('SELECT source_ordinal,issuer_name,cusip,isin,source_subtree_sha256,row_gate,metric_diagnostic,raw_fields FROM review_rows WHERE accession=? ORDER BY source_ordinal',(k,)):
                        status,nested=compare(c,i);counts[status]+=1
                        if status not in ('outside_comparison_scope','pair_consistent'):
                            d=json.loads(r);assert (d.get('cusip'),d.get('isin'))==(c,i)
                            rows.append((k,o,issuer,c,i,nested,status,ss,g,m,r,0));ex_counts[status,g,m]+=1
                    assert sum(counts.values())==total
                    out.execute('INSERT INTO source VALUES (?,?,?,?,?,?,?,0)',(k,cik,url,raw,digest,total,json.dumps(counts,sort_keys=True)))
                    out.executemany('INSERT INTO diagnostic VALUES (?,?,?,?,?,?,?,?,?,?,?,?)',rows)
                    global_counts.update(counts)
        assert len(seen)==174 and sum(global_counts.values())==2504255
    with ro(path) as db:
        assert db.execute('PRAGMA integrity_check').fetchall()==[('ok',)] and not db.execute('PRAGMA foreign_key_check').fetchall()
        diagnostic=db.execute('SELECT count(*) FROM diagnostic').fetchone()[0]
        assert diagnostic==sum(ex_counts.values()) and not db.execute('SELECT 1 FROM diagnostic WHERE admission!=0').fetchone()
        distinct=db.execute("SELECT count(DISTINCT accession) FROM diagnostic WHERE status='pair_discordant'").fetchone()[0]
        pairs=db.execute("SELECT count(*) FROM (SELECT DISTINCT reported_cusip,reported_isin FROM diagnostic WHERE status='pair_discordant')").fetchone()[0]
        probes=db.execute("SELECT accession,ordinal,issuer,reported_cusip,reported_isin,embedded_token,status FROM diagnostic WHERE reported_cusip IN ('67066G104','49271V100') OR embedded_token IN ('67066G104','49271V100') ORDER BY accession,ordinal").fetchall()
        qplan=db.execute("EXPLAIN QUERY PLAN SELECT accession,ordinal FROM diagnostic WHERE reported_cusip=?",('67066G104',)).fetchall()
        assert any('diagnostic_cusip' in x[3] for x in qplan)
    result={'scope':'prior held-source subset, no new filings reviewed or admitted; identifier checksum evidence, not issuer identity resolution','previous_archive':previous,'current_archive':current,'exact_shared_npx_unchanged':len(new),'known_union':len(set(new)|{r["accession"] for r in ledger}),'inputs':pins,'input_accessions':len(seen),'examined_rows':sum(global_counts.values()),'statuses':dict(global_counts),'diagnostic_rows':diagnostic,'discordant_accessions':distinct,'discordant_distinct_token_pairs':pairs,'metric_row_gate_breakdown':[[*k,v] for k,v in sorted(ex_counts.items(),key=str)],'nvda_kdp_literal_probes':probes,'indexed_query_plan':qplan,'sqlite_sha256':sha(path),'sqlite_bytes':path.stat().st_size,'canonical_admission':0,'annual_admission':0,'integrity_and_fk':'pass'}
    (RUN/'identity.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps({k:v for k,v in result.items() if k not in ('inputs','nvda_kdp_literal_probes')},indent=2))
if __name__=='__main__':main()
