"""Offline exact pinned source-census vs live status reconciliation.

No SEC requests, provider calls, shared writes, inferred accession or admission.
The status count and the retained accession union have different provenance.
"""
import argparse, hashlib, json, re
from pathlib import Path

FORMS = ("N-PX", "N-PX/A")

def require(ok, reason):
    if not ok:
        raise ValueError(reason)

def sha(b):
    return hashlib.sha256(b).hexdigest()

def blob(b):
    return hashlib.sha1(b"blob " + str(len(b)).encode() + b"\0" + b).hexdigest()

def read(path, bound):
    with Path(path).open("rb") as f:
        b = f.read(bound+1)
    require(len(b)<=bound, "input exceeds bound")
    return b

def count(n):
    require(type(n) is int and n>=0, "invalid nonnegative integer")
    return n

def reconcile(ledger, status):
    require(ledger.get("schema")=="npx-calendar-cutoff-ledger-v1", "ledger schema")
    summary=ledger["current_summary"]
    require(ledger["current_manifest"]["other_metadata_pins"]["status.json"]==blob(status), "status Git blob mismatch")
    st=json.loads(status)
    q4=st["investor_filings"]["current_quarter"]
    require(st["investor_filings"]["current_quarter_start"]=="2026-10-01", "status outside target quarter")
    ledger_rows=ledger["current_full_ledger"]
    require(len(ledger_rows)==summary["known"], "ledger count mismatch")
    gaps=[]
    for key, row in sorted(ledger_rows.items()):
        if not row["source_pin_in_archive_metadata"]:
            rec=(row["catalogue"] or row["archive"])[0]
            gaps.append({"accession":key,"cik":rec["cik"],"form":rec["form"],"filing_date":rec["filing_date"],
                         "state":row["status"],"source_ref":rec["source_ref"]})
    require(len(gaps)==summary["not_source_pinned"], "gap count mismatch")
    comparisons={}
    for form in FORMS:
        live=q4["by_form"][form]
        discovered, archived, pending, failed, deferred=map(count,(live["discovered"],live["archived"],live["pending"],live["failed"],live["deferred"]))
        require(discovered==archived+pending+failed+deferred, "status discovery arithmetic mismatch")
        known=count(summary["identity_clean_known_by_quarter_form"]["Q4"][form])
        pinned=count(summary["identity_clean_pinned_by_quarter_form"]["Q4"][form])
        comparisons[form]={"status_discovered":discovered,"status_archived":archived,"status_pending":pending,"status_failed":failed,"status_deferred":deferred,
                           "durable_known":known,"durable_source_pinned":pinned,
                           "unresolved_discovery_delta":discovered-known,"unresolved_archive_delta":archived-pinned,
                           "exact_accessions_from_aggregate_delta":None,
                           "source_status": "roster_comparison_equal_not_proof_of_identity" if discovered==known and archived==pinned else
                           "status_roster_disagreement_hold"}
    return {"schema":"npx-checkpoint-catalogue-reconciliation-v1","scope":"pre-close calendar filing-year source metadata; no raw parse/admission",
            "main":ledger["current_manifest"]["main_commit"],"archive_inputs":ledger["current_inputs"],
            "physical_prior_inputs":ledger["prior_inputs"],"prior_manifest_crosschecked":ledger["prior_physical_receipt_crosscheck"],
            "changed_accessions":ledger["changed_accession_count"],"changes_sha256":ledger["changes_sha256"],
            "physical_current_summary":summary,"status_git_blob":blob(status),"status_sha256":sha(status),
            "status_checked_at":st["checked_at"],"status_as_of_date":st["investor_filings"]["as_of_date"],
            "q4_status_vs_retained_identity":comparisons,"exact_retained_source_gaps":gaps,
            "status_only_q4_accession_identity":("unavailable from committed catalogue/archive; recover only through existing SEC intake writer" if any(x["unresolved_discovery_delta"] or x["unresolved_archive_delta"] for x in comparisons.values()) else "no net count delta; not accession-level equality"),
            "status_only_rows_admitted":0,"actual_sec_requests":0,"shared_writes":0,
            "canonical_admission":False,"hosted_acceptance":False,"calendar_close_accepted":False}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ("ledger","status","output"):
        p.add_argument("--"+name,type=Path,required=True)
    a=p.parse_args()
    ledger=json.loads(read(a.ledger,40_000_000))
    status=read(a.status,200_000)
    result=reconcile(ledger,status)
    result["full_input_ledger_sha256"]=sha(read(a.ledger,40_000_000))
    with a.output.open("x") as out:json.dump(result,out,indent=2,sort_keys=True);out.write("\n")

if __name__=="__main__":main()
