import gzip,hashlib,json,pathlib,re,sqlite3,xml.etree.ElementTree as ET
B=pathlib.Path('npx-run');R=B/'run26'
def sha(b):return hashlib.sha256(b).hexdigest()
def local(t):return t.rsplit('}',1)[-1]
def fields(node):return {local(x.tag):(x.text or '').strip() for x in node if not len(x)}
def main():
    archive=json.load(gzip.open(R/'archive_state.json.gz'))
    cases=[('0001580642-26-007805',304,'run22/originals','run22/c01','DO NOT VOTE'),
           ('0001398344-26-000746',277,'run22/originals','run22/c05','NO SHARES VOTED'),
           ('0001580642-26-007805',3611,'run22/originals','run22/c01','NON VOTING')]
    result=[]
    for ac,o,orig,sql,label in cases:
        p=B/orig/(ac+'.txt.gz'); raw=gzip.decompress(p.read_bytes()); src=archive[ac]
        assert sha(raw)==src['sha256'] and len(raw)==src['raw_bytes']
        docs=[ET.fromstring(x.strip()) for x in re.findall(rb'<XML>(.*?)</XML>',raw,re.S)]
        rows=[n for doc in docs if local(doc.tag)=='proxyVoteTable' for n in doc if local(n.tag)=='proxyTable']
        node=rows[o-1];f=fields(node);splits=[fields(n) for n in node.iter() if local(n.tag)=='voteRecord']
        assert f['sharesVoted']=='0' and len(splits)==1 and splits[0]['sharesVoted']=='0' and splits[0]['howVoted'].upper()==label
        with sqlite3.connect((B/sql/'review.sqlite').resolve().as_uri()+'?mode=ro&immutable=1',uri=True) as db:
            r=db.execute('SELECT raw_fields,source_subtree_sha256,metric_diagnostic,admission FROM review_rows WHERE accession=? AND source_ordinal=?',(ac,o)).fetchone()
            assert json.loads(r[0])==f and r[2:] == ('zero_voted',0)
            assert [json.loads(x[0]) for x in db.execute('SELECT raw_fields FROM review_splits WHERE accession=? AND source_ordinal=? ORDER BY split_ordinal',(ac,o))]==splits
        result.append({'accession':ac,'ordinal':o,'source_url':src['source'],'raw_sha256':src['sha256'],'archive_asset_sha256':src['release_asset_sha256'],'raw_bytes':src['raw_bytes'],'source_subtree_sha256':r[1],'fields':f,'split_raw_fields':splits,'literal':label,'original_held':True,'expected_candidate_classification':'NOT_VOTED' if label!='NON VOTING' else 'UNRESOLVED'})
    (R/'zero-witness.json').write_text(json.dumps({'purpose':'Verified actual zero-parent, zero-split source literals. Existing full accessions remain held. No non-voted/eligible denominator or admission.','witnesses':result},indent=2)+'\n')
    print(json.dumps(result,indent=2))
if __name__=='__main__':main()
