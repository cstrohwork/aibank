#!/usr/bin/env python3
"""Independent private capsule member and source→SQLite witness; no canonical writes."""
import argparse,collections,decimal,gzip,hashlib,json,pathlib,re,sqlite3,tempfile,xml.etree.ElementTree as ET,zipfile
from contextlib import closing
def sha(b):return hashlib.sha256(b).hexdigest()
def tag(n):return n.tag.rsplit('}',1)[-1]
def direct(n):return {tag(c):(c.text or '').strip() for c in n if not len(c)}
def values(n,k):return sorted({c.text.strip() for c in n.iter() if tag(c)==k and c.text and c.text.strip()})
def q(s):return None if not s or s.upper() in ('NONE','N/A','NA') else decimal.Decimal(s)
def run(path):
    with zipfile.ZipFile(path) as z,tempfile.TemporaryDirectory() as temp:
        names=z.namelist();assert len(names)==len(set(names)) and z.testzip() is None
        manifest=json.load(z.open('private-manifest.json'));pins={x['file']:x for x in manifest['files']};assert set(names)==set(pins)|{'private-manifest.json'} and len(pins)==len(manifest['files'])
        for name,p in pins.items():
            i=z.getinfo(name);assert i.file_size==p['bytes']
            with z.open(name) as f:assert hashlib.file_digest(f,'sha256').hexdigest()==p['sha256']
        om=json.load(z.open('originals-manifest.json'));orig={r['accession']:r for r in om['records']};assert len(orig)==om['count']==37
        def nodes(a):
            o=orig[a];b=z.read(o['file']);assert len(b)==o['original_gzip_bytes'] and sha(b)==o['original_gzip_sha256']
            raw=gzip.decompress(b);assert len(raw)==o['raw_bytes'] and sha(raw)==o['raw_sha256']
            docs=re.findall(rb'<XML>\s*(.*?)\s*</XML>',raw,re.S|re.I);assert docs and len(docs)==len(re.findall(rb'<XML>',raw,re.I)) and not any(re.search(rb'<!DOCTYPE|<!ENTITY',d,re.I) for d in docs)
            return [n for r in map(ET.fromstring,docs) if tag(r)=='proxyVoteTable' for n in r if tag(n)=='proxyTable']
        db_paths=['first/review.sqlite','second/review.sqlite','third/review.sqlite','pine/prior-review.sqlite','pine/checkpoint-scope.sqlite']
        totals=collections.Counter();seen=set()
        for idx,name in enumerate(db_paths):
            local=pathlib.Path(temp)/('scope-'+str(idx)+'.sqlite')
            with z.open(name) as src,local.open('wb') as dst:
                while b:=src.read(1<<20):dst.write(b)
            with closing(sqlite3.connect(local.resolve().as_uri()+'?mode=ro&immutable=1',uri=True)) as db:
                assert db.execute('PRAGMA integrity_check').fetchone()==('ok',) and not db.execute('PRAGMA foreign_key_check').fetchall()
                current=idx==4
                if current:
                    acc=[r[0] for r in db.execute('SELECT accession FROM filings')];assert db.execute('SELECT count(*) FROM annual_votes').fetchone()==(0,)
                else:
                    acc=[r[0] for r in db.execute('SELECT accession FROM review_filings WHERE admission=0')];assert len(acc)==db.execute('SELECT count(*) FROM review_filings').fetchone()[0]
                for a in acc:
                    assert a not in seen;seen.add(a);ns=nodes(a);local_counts=collections.Counter()
                    table='proposals' if current else 'review_rows';ordcol='ordinal' if current else 'source_ordinal';spltable='vote_splits' if current else 'review_splits'
                    assert db.execute('SELECT count(*) FROM '+table+' WHERE accession=?',(a,)).fetchone()==(len(ns),)
                    for i,n in enumerate(ns,1):
                        fields=direct(n);spl=[direct(x) for x in n.iter() if tag(x)=='voteRecord']
                        actual=db.execute(f'SELECT raw_fields FROM {table} WHERE accession=? AND {ordcol}=?',(a,i)).fetchone()
                        assert actual and json.loads(actual[0])==fields
                        assert [(j,json.loads(s)) for j,s in db.execute(f'SELECT split_ordinal,raw_fields FROM {spltable} WHERE accession=? AND {ordcol}=? ORDER BY split_ordinal',(a,i))]==list(enumerate(spl,1))
                        for t,c,k in ([('proposal_categories','category','categoryType'),('proposal_series','series_id','voteSeries'),('proposal_managers','manager_reference','voteManager')] if current else [('review_topics','topic','categoryType'),('review_series','series','voteSeries')]):
                            assert [r[0] for r in db.execute(f'SELECT {c} FROM {t} WHERE accession=? AND {ordcol}=? ORDER BY {c}',(a,i))]==values(n,k)
                        total=q(fields.get('sharesVoted'));ss=[q(x.get('sharesVoted')) for x in spl];bad=bool(total is not None and ss and all(x is not None for x in ss) and total!=sum(ss,decimal.Decimal(0)))
                        if current:assert not bad
                        else:
                            assert db.execute('SELECT row_gate,admission FROM review_rows WHERE accession=? AND source_ordinal=?',(a,i)).fetchone()==('strict_row_rejected' if bad else 'strict_row_pass',0)
                            # Scoped source tokens (different from the canonical flat manager-reference field).
                            mgr=set()
                            for x in n:
                                if tag(x)!='voteManager':continue
                                if x.text and x.text.strip():mgr.add(x.text.strip())
                                for g in x:
                                    if tag(g)=='otherManagers':
                                        mgr.update(m.text.strip() for m in g if tag(m)=='otherManager' and m.text and m.text.strip())
                            assert [r[0] for r in db.execute('SELECT token FROM review_manager_tokens WHERE accession=? AND source_ordinal=? ORDER BY token',(a,i))]==sorted(mgr)
                        local_counts.update({'rows':1,'splits':len(spl),'conflicts':int(bad)})
                    totals.update(local_counts)
                local.unlink()
        assert seen==set(orig) and totals=={'rows':133035,'splits':132565,'conflicts':8964}
        return {'scope':'ZIP CRC, each entry SHA, exact 37 original gzip/raw SHA, independently compared every source ordinal and split/field/Decimal conflict to private SQL; all current annual held.','entries':len(names),'source_originals':len(seen),'rows':totals['rows'],'splits':totals['splits'],'conflicts':totals['conflicts'],'annual_rows_added':0}
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('zip',type=pathlib.Path);a=p.parse_args();print(json.dumps(run(a.zip),indent=2))
