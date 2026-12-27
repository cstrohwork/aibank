#!/usr/bin/env python3
"""Fail-closed full successor acceptance from actual independent raw/reader receipts.

This never downloads or creates a candidate. It reconciles exact accepted
bytes, prior baseline/roster, reviewed source rows and release metadata.
"""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path

def read(p):return json.loads(Path(p).read_text())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def rollup(previous_receipt,previous_manifests,successor_dir,release_metadata,policy,out):
    prior=read(previous_receipt);previous_manifests=Path(previous_manifests);successor_dir=Path(successor_dir)
    metadata=read(release_metadata);assets={a["name"]:a for a in metadata["assets"]}
    assert len(assets)==len(metadata["assets"])
    prior_parts={r["partition"]:r for r in prior["per_partition_receipts"]}
    assert prior["partitions_verified"]==64 and set(prior_parts)==set(range(64))
    repairs={r["accession"]:r for r in read(policy)["repairs"]};assert len(repairs)==5
    proofs={p["partition"]:p for f in successor_dir.glob("p??-repair-row-proof.json") if (p:=read(f)).get("all_other_partition_error_rows_exact")}
    assert len(proofs)==5 and {p["accession"] for p in proofs.values()}==set(repairs)
    actual=[];raw_counts=Counter();reader_counts=Counter();base_counts=Counter();delta=Counter();remaining_errors=Counter();quarters=Counter();states=Counter();cycles=Counter();metric=Counter();probes=Counter()
    for n in range(64):
        stem=f"npx-p{n:02d}";reader=f"npx-read-p{n:02d}"
        r=read(successor_dir/(reader+".verified.json"));raw=read(successor_dir/(stem+".json"));rm=read(successor_dir/(reader+".json"));old=read(previous_manifests/(stem+".json"))
        assert r["partition"]==raw["partition"]==rm["partition"]==n
        assert r["baseline_sha256"]==prior_parts[n]["baseline_sha256"]
        assert r["source_commit"]==raw["source_commit"]==rm["source_commit"]
        assert r["archive_commit"]==raw["archive_commit"]==rm["archive_commit"]
        assert r["raw_inventory_fingerprint"]==raw["inventory_fingerprint"]==prior["source_inventory_reconciliation"]["source_inventory_fingerprints"][str(n)]
        assert rm["schema_version"]==2
        for suffix,manifest,db in ((stem,r["raw_manifest_sha256"],r["raw_gzip_sha256"]),(reader,r["reader_manifest_sha256"],r["reader_gzip_sha256"])):
            assert sha(successor_dir/(suffix+".json"))==manifest
            assert assets[suffix+".json"]["digest"]=="sha256:"+manifest
            assert assets[suffix+".sqlite.gz"]["digest"]=="sha256:"+db
        olderr={x[0]:x[1:] for x in old["error_detail"]};newerr={x[0]:x[1:] for x in raw["error_detail"]}
        if n not in proofs:
            assert r["raw_database_sha256"]==prior_parts[n]["raw_database_sha256"] and olderr==newerr
        else:
            p=proofs[n];spec=repairs[p["accession"]]
            assert r["raw_database_sha256"]==p["raw_database_sha256"]
            assert spec["source_raw_sha256"]==p["source_raw_sha256"] and spec["date_vector_sha256"]==p["date_vector_sha256"]
            assert set(olderr)-set(newerr)=={p["accession"]} and {k:v for k,v in olderr.items() if k!=p["accession"]}==newerr
            for k,v in p["manifest_delta"].items():assert raw[k]-old[k]==v
        for k,v in r["raw_counts"].items():assert v==raw[k];delta[k]+=v-prior_parts[n]["raw_counts"][k]
        raw_counts.update(r["raw_counts"]);reader_counts.update(r["reader_counts"]);base_counts.update(r["baseline_exact"])
        probes.update(r["annual_2026_issuer_probes"])
        for q,form,status,count in r["actual_quarter_form_coverage"]:quarters[(q,form,status)]+=count
        for state,count in r["actual_filing_states"]:states[state]+=count
        for year,kind,count in r["actual_reporting_year_report_type_counts"]:cycles[(year,kind)]+=count
        metric.update(raw["vote_metric_coverage"])
        for err,detail in newerr.items():remaining_errors[detail[0]]+=1
        assert r["reader_counts"]==rm["rows"]
        actual.append(r)
    assert len({(r["source_commit"],r["archive_commit"],r["baseline_sha256"]) for r in actual})==1
    assert dict(base_counts)==prior["baseline_exact_rows"]
    assert raw_counts["archive_inventory"]==prior["raw_counts"]["archive_inventory"]
    assert delta["filings"]==5 and delta["proposals"]==1133 and delta["vote_splits"]==1083 and delta["ingestion_errors"]==-5 and delta["annual_votes"]==1133
    assert reader_counts["filing_disposition"]==raw_counts["archive_inventory"] and reader_counts["proposal"]==raw_counts["annual_votes"]
    result={"scope":"All 64 released successor raw/reader quartets independently read back and exact prior roster/baseline/repair source reconciliation; not hosted or production.",
            "release_tag":metadata["tag_name"],"source_commit":actual[0]["source_commit"],"archive_commit":actual[0]["archive_commit"],
            "partitions_verified":64,"partition_count":64,"raw_counts":dict(raw_counts),"reader_counts":dict(reader_counts),"baseline_exact_rows":dict(base_counts),
            "deltas":dict(delta),"quarter_form_counts":[[*k,v] for k,v in sorted(quarters.items())],"filing_states":dict(states),
            "reporting_year_report_type_counts":[[*k,v] for k,v in sorted(cycles.items(),key=str)],"vote_metric_coverage":dict(metric),
            "retained_errors_by_message":dict(remaining_errors),"annual_2026_issuer_probes":dict(probes),"source_eligible_proposals":sum(r["source_eligible_proposals"] for r in actual),
            "reviewed_source_row_proofs":list(proofs.values()),"per_partition_receipts":actual}
    with Path(out).open("x") as f:json.dump(result,f,indent=2);f.write("\n")
    return result

def main():
    a=argparse.ArgumentParser(description=__doc__)
    for arg in ("previous-receipt","previous-manifests","successor-dir","release-metadata","policy","out"):a.add_argument("--"+arg,type=Path,required=True)
    x=a.parse_args();r=rollup(x.previous_receipt,x.previous_manifests,x.successor_dir,x.release_metadata,x.policy,x.out)
    print(json.dumps({k:r[k] for k in ("partitions_verified","raw_counts","reader_counts","baseline_exact_rows","deltas")},indent=2))
if __name__=="__main__":main()
