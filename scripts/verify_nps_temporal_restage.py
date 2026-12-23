"""Verify an immutable predecessor and compare every position against corrected stage."""
import datetime, hashlib, json, pathlib, sys
sha=lambda b:hashlib.sha256(b).hexdigest()
OLD_MANIFESTS={
"c1eb25c55c9b8c4e494541bfd3a9ac71f6c4e5cd2596a75bfb379ccbbdc7c723":"976ea05f86afcaece7a316913e6a3aa3580693a1fb167f839b1ef5f84a04e1c1",
"f2ebc7e71478c4be9dce21ae3dbded7ddb6373472fffbd9086fcf5147d17eaf2":"c7c0d9a31a3832b985c2b61916133e538de5f54dae3cc229d49f7c5a2194e469",
}
CHANGED={"source_vintage_available_from","related_scope_disclosure_date","source","original_public_filing_date",
"public_observed_at","source_stage_interpretation_revision","original_public_filing_basis","native_currency_basis",
"source_vintage_availability_basis","related_scope_disclosure_url","frequency","native_currency"}
def verified(root, digest):
    m=json.loads((root/"manifest.json").read_text())
    assert m["source_sha256"]==digest and m["canonical_merge_performed"] is False
    for name,meta in m["files"].items():
        assert pathlib.Path(name).name==name
        b=(root/name).read_bytes()
        assert len(b)==meta["bytes"] and sha(b)==meta["sha256"]
        if name.endswith(".jsonl"):assert len(b.splitlines())==meta["rows"]
    assert sha((root/"source.csv").read_bytes())==digest
    return m
def main(prior, corrected, input_dir, descriptors):
    results=[]
    for d in json.loads(descriptors.read_text()):
        digest=d["source_sha256"]
        base=pathlib.Path("kr_nps_annual_equities")/digest
        old=prior/"staged"/base
        om=verified(old,digest)
        assert sha((old/"manifest.json").read_bytes())==OLD_MANIFESTS[digest]
        assert om["counts"]["positions"]==om["counts"]["quarantined"]==d["expected_rows"]
        raw=(old/"source.csv").read_bytes()
        if corrected is None:
            input_dir.mkdir(parents=True,exist_ok=True)
            (input_dir/(d["dataset_id"]+".csv")).write_bytes(raw)
            continue
        new=corrected/base;nm=verified(new,digest)
        assert om["counts"]==nm["counts"] and (new/"source.csv").read_bytes()==raw
        oldrows=[json.loads(x) for x in (old/"positions.jsonl").read_bytes().splitlines()]
        newrows=[json.loads(x) for x in (new/"positions.jsonl").read_bytes().splitlines()]
        assert len(oldrows)==len(newrows)==d["expected_rows"]
        timestamp=datetime.datetime.fromisoformat(d["retrieved_at"]).isoformat()
        for a,b in zip(oldrows,newrows,strict=True):
            assert {k:v for k,v in a.items() if k not in CHANGED}=={k:v for k,v in b.items() if k not in CHANGED}
            assert a["original_public_filing_date"]=="2026-08-11"
            assert b["original_public_filing_date"] is None and b["native_currency"] is None
            assert b["source_vintage_available_from"]==b["public_observed_at"]==timestamp
            assert b["related_scope_disclosure_date"]=="2026-08-11"
        for f in ("entities.jsonl","securities.jsonl","quarantine.jsonl"):
            assert (old/f).read_bytes()==(new/f).read_bytes()
        results.append({"dataset":d["dataset_id"],"unchanged_economic_positions":len(newrows),
                        "source_sha256":digest,"prior_manifest_sha256":OLD_MANIFESTS[digest],
                        "corrected_manifest_sha256":sha((new/"manifest.json").read_bytes()),
                        "source_vintage_available_from":timestamp})
    return results
if __name__=="__main__":
    a=sys.argv[1:]
    assert len(a)==4 and a[0] in ("extract","verify")
    mode,prior,other,desc=a
    print(json.dumps(main(pathlib.Path(prior),pathlib.Path(other) if mode=="verify" else None,
                          pathlib.Path(other) if mode=="extract" else None,pathlib.Path(desc)),indent=2,sort_keys=True))
