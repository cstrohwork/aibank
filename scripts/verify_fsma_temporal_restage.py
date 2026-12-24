"""Correct known dates on prior pinned public FSMA source observations, without source fetch or new IDs."""
import hashlib,json,pathlib,sys
from datetime import datetime,timedelta
from stage_fsma_shareholding import stage,REVISION

sha=lambda b:hashlib.sha256(b).hexdigest()
INDEX="5e8e3918ed460deafaf524ff59861148fed680b408fc0dbd651f0f64b3b9ac32"
EXPECTED=[(17641236062,3,118),(17693031174,6,15),(17696851800,12,117)]
CHANGED={"portfolio_as_of_date","portfolio_as_of_date_basis","reported_notification_date",
         "reported_notification_date_basis","source","frequency","source_interpretation_revision",
         "public_observed_at","source_vintage_available_from","source_vintage_availability_basis"}
DOC_CHANGED={"limitations","source_interpretation_revision","public_observed_at","source_vintage_available_from",
             "source_vintage_availability_basis"}
def verified(d,manifest_sha=None):
    b=(d/"manifest.json").read_bytes()
    if manifest_sha:assert sha(b)==manifest_sha
    m=json.loads(b)
    assert m["canonical_merge_performed"] is False
    for name,e in m["files"].items():
        assert pathlib.Path(name).name==name
        x=(d/name).read_bytes()
        assert len(x)==e["bytes"] and sha(x)==e["sha256"]
        if e["rows"] is not None:assert len(x.splitlines())==e["rows"]
    return m,sha(b)
def main(roots,out):
    result=[];seen_ids=set();posids=set()
    for root,(artifact,num_docs,num_positions) in zip(roots,EXPECTED,strict=True):
        r=json.loads((root/"receipt.json").read_text())
        assert sha((root/"index.html").read_bytes())==r["index_sha256"]==INDEX
        assert len(r["results"])==num_docs and r["issuer_document_denominator"]==107
        assert sum(x["counts"]["positions"] for x in r["results"])==num_positions
        for x in r["results"]:
            assert x["status"]=="staged"
            issuer=x["issuer_registry_number"]; digest=x["sha256"]
            assert issuer not in seen_ids;seen_ids.add(issuer)
            old=root/"staged/fsma_shareholding_structure"/digest
            om,old_hash=verified(old,x["manifest_sha256"])
            assert om["counts"]==x["counts"]
            raw=old/"source.pdf"
            assert sha(raw.read_bytes())==digest and (root/(issuer+"-"+digest+".pdf")).read_bytes()==raw.read_bytes()
            new=stage(raw,out/"staged",x["source_url"],x["retrieved_at"])
            nm,new_hash=verified(new)
            assert nm["counts"]==om["counts"] and nm["source_sha256"]==om["source_sha256"]
            for f in ("entities.jsonl","securities.jsonl","quarantine.jsonl","source.pdf"):
                assert (old/f).read_bytes()==(new/f).read_bytes()
            a=json.loads((old/"source_documents.jsonl").read_text())
            b=json.loads((new/"source_documents.jsonl").read_text())
            assert {k:v for k,v in a.items() if k not in DOC_CHANGED}=={k:v for k,v in b.items() if k not in DOC_CHANGED}
            time=x["retrieved_at"]
            available=(datetime.fromisoformat(time)+timedelta(seconds=1)).isoformat()
            assert b["source_vintage_available_from"]==available and b["portfolio_as_of_date"] is None
            oldrows=[json.loads(z) for z in (old/"positions.jsonl").read_bytes().splitlines()]
            newrows=[json.loads(z) for z in (new/"positions.jsonl").read_bytes().splitlines()]
            for p,q in zip(oldrows,newrows,strict=True):
                assert p["position_id"] not in posids;posids.add(p["position_id"])
                assert {k:v for k,v in p.items() if k not in CHANGED}=={k:v for k,v in q.items() if k not in CHANGED}
                assert p["portfolio_as_of_date"]==q["reported_notification_date"]
                assert all(q[k] is None for k in ("portfolio_as_of_date","trade_date","original_public_filing_date",
                                                  "latest_position_specific_amendment_date","shares","native_currency","ultimate_parent_id"))
                assert q["public_observed_at"]==b["retrieved_at"] and q["source_vintage_available_from"]==available
                assert q["source_interpretation_revision"]==REVISION
            result.append({"issuer_registry_number":issuer,"source_sha256":digest,"source_url":x["source_url"],
                           "prior_artifact_id":artifact,"prior_manifest_sha256":old_hash,
                           "corrected_manifest_sha256":new_hash,"snapshot_overview_date":b["snapshot_overview_date"],
                           "observed_capture_second":time,"conservative_available_from":available,
                           "counts":nm["counts"]})
    assert len(seen_ids)==21 and len(posids)==250
    return {"source":"FSMA public threshold snapshots","source_interpretation_revision":REVISION,
            "prior_artifacts":[a for a,_,_ in EXPECTED],"same_source_observations":250,"issuer_documents":21,
            "frozen_index_denominator":107,"overview_dates":["2026-12-22","2026-12-23"],
            "source_requests":0,"canonical_merge_performed":False,"canonical_eligible_rows":0,
            "correction":"notification date separate; portfolio/as-of, original public filing, position amendment and trade unknown; conservative end-of-capture-second availability",
            "results":result}
if __name__=="__main__":
    args=[pathlib.Path(x) for x in sys.argv[1:]]
    assert len(args)==4
    print(json.dumps(main(args[:3],args[3]),indent=2,sort_keys=True))
