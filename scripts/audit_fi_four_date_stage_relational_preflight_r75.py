#!/usr/bin/env python3
"""Existing FI stage relational acceptance preflight (source-only, never canonical)."""
import argparse,collections,hashlib,json,re
from pathlib import Path
from zipfile import ZipFile
PINS={"2025-12-31":"ec2da38ed6fedb76c3fdcb75690c2e852fffb248d3df82d6599ab364ab2b02c2","2026-03-31":"e66502e7b2782dfe38c6fa80e405cd26ff554c2e5c44c6c4b9a9ca5a95895cf2","2026-06-30":"3210d0f15efbbf99ea114dc5410515469d265a2075218f42e12e81924bd9d1e5","2026-09-30":"6d5dbbf91c18fbbf17290783d08d10ea8515f4ffd3c81f9fb7317809ae23f98d"}
R74="5dba5296ded01648b32b5f711eebf8ad35a9e75faea91e60689606667623e63d"
def sha(b):return hashlib.sha256(b).hexdigest()
def filepin(p,s):
    with p.open("rb") as f:assert hashlib.file_digest(f,"sha256").hexdigest()==s
def isin(v):
    if not isinstance(v,str) or not re.fullmatch(r"[A-Z]{2}[A-Z0-9]{9}[0-9]",v):return False
    d="".join(str(ord(c)-55) if c.isalpha() else c for c in v)
    return sum(sum(map(int,str(int(c)*(1+i%2)))) for i,c in enumerate(d[::-1]))%10==0
def lei(v):
    return bool(isinstance(v,str) and re.fullmatch(r"[A-Z0-9]{18}[0-9]{2}",v) and int("".join(str(ord(c)-55) if c.isalpha() else c for c in v))%97==1)
def strict(r):
    return all(r[x] for x in ("four_date_no_other_reported_fund","four_date_economic_diagnostic","four_date_stable_native_currency"))
def main():
    p=argparse.ArgumentParser()
    for a in ("dec","mar","jun","sep","r74","private","receipt"):p.add_argument(a,type=Path)
    a=p.parse_args();filepin(a.r74,R74)
    with ZipFile(a.r74) as z:
        assert z.testzip() is None
        for n,q in json.loads(z.read("PACKAGE-SHA256.json")).items():
            b=z.read(n);assert len(b)==q["bytes"] and sha(b)==q["sha256"]
        data=z.read("private-ledger.jsonl");assert sha(data)=="719c8bd11db5e596bb0d2ad8421d34af0979a3181f7d16ad24aabdb1bd6d9840"
        prior=[json.loads(x) for x in data.splitlines()]
    assert len(prior)==1139 and sum(map(strict,prior))==951
    targets={x["source_position_id"]:(r,x) for r in prior for x in r["positions"]}
    assert len(targets)==4556
    out=[];vintages=[];series=collections.defaultdict(list)
    for date,path in zip(PINS,(a.dec,a.mar,a.jun,a.sep)):
        filepin(path,PINS[date]);m=collections.Counter();reason=collections.Counter()
        with ZipFile(path) as z:
            base=next(n.rsplit("/",1)[0] for n in z.namelist() if n.endswith("/entities.jsonl"))
            man=json.loads(z.read(base+"/manifest.json"));assert man["canonical_merge_performed"] is False and man["schema_version"]=="international-ownership-stage-v1"
            def rows(n):
                h=hashlib.sha256();size=0;count=0
                with z.open(base+"/"+n) as f:
                    for line in f:
                        h.update(line);size+=len(line);count+=1;yield json.loads(line)
                pin=man["files"][n];assert (h.hexdigest(),size,count)==(pin["sha256"],pin["bytes"],pin["rows"]),n
                m["manifest_stage_payloads_verified"]+=1
            docs=list(rows("source_documents.jsonl"));assert len(docs)==1;doc=docs[0];did=doc["source_document_id"]
            assert doc["portfolio_as_of_date"]==date and doc["frequency"]=="quarterly" and doc["original_public_filing_date"] is None and doc["latest_position_specific_amendment_date"] is None
            assert doc["license_status"]=="FI expressly permits free processing/reuse with FI and date attribution" and doc["attribution"] and doc["license_url"]
            # Verify the actual retained licensing HTML digest, without implying independent legal approval.
            license_bytes=z.read("capture/license.html") if "capture/license.html" in z.namelist() else None
            license_sha=sha(license_bytes) if license_bytes is not None else None
            entities={}
            for e in rows("entities.jsonl"):
                assert e["entity_observation_id"] not in entities and e["source_document_id"]==did
                entities[e["entity_observation_id"]]=e
            securities={}
            wanted={k for k,(r,x) in targets.items() if x["portfolio_as_of_date"]==date}
            wanted_security={"reported-security:"+k.split(":",1)[1] for k in wanted}
            for s in rows("securities.jsonl"):
                if s["security_id"] in wanted_security:
                    assert s["security_id"] not in securities;securities[s["security_id"]]=s
            quarantines=collections.defaultdict(list);all_qids=set()
            for q in rows("quarantine.jsonl"):
                all_qids.add(q["position_id"])
                if q["position_id"] in wanted:quarantines[q["position_id"]].append(q)
            assert len(all_qids)==man["counts"]["quarantined"]
            seen=set()
            for p0 in rows("positions.jsonl"):
                pid=p0["position_id"]
                if pid not in wanted:continue
                assert pid not in seen;seen.add(pid)
                pr,px=targets[pid];assert p0["portfolio_as_of_date"]==date and p0["source_document_id"]==did==px["source_document_id"]
                assert p0["source_row"]==px["source_row"] and p0["source_member_sha256"]==px["source_member_sha256"] and doc["source_sha256"]==px["source_archive_sha256"]
                s=securities[p0["security_id"]];f=entities[p0["holder_observation_id"]];g=entities[p0["reported_manager_observation_id"]]
                assert s["source_document_id"]==f["source_document_id"]==g["source_document_id"]==did
                assert f["reported_manager_observation_id"]==g["entity_observation_id"] and f["source_member"]==p0["source_member"] and f["source_member_sha256"]==p0["source_member_sha256"] and f["portfolio_as_of_date"]==date
                assert f["reported_fi_institute_number"]==pr["reported_fund_fi_institute"] and f["reported_fund_isin"]==pr["reported_fund_isin"] and g["reported_fi_institute_number"]==pr["reported_manager_fi_institute"] and g["reported_lei"]==pr["reported_manager_lei"]
                assert s["reported_isin"]==p0["reported_isin"]==pr["reported_security_isin"] and s["reported_isin_valid"] and isin(s["reported_isin"]) and f["reported_fund_isin_valid"] and isin(f["reported_fund_isin"]) and lei(g["reported_lei"])
                assert s["canonical_security_id"] is None and f["canonical_entity_id"] is None and g["canonical_entity_id"] is None and f["ultimate_parent_id"] is None and g["ultimate_parent_id"] is None
                for n in ("shares","trade_date","effective_or_transaction_date","original_public_filing_date","latest_position_specific_amendment_date","ultimate_parent_id","ownership_denominator_shares","reported_share_class"):assert p0[n] is None
                assert p0["reported_manager_name"]==g["reported_name"] and p0["reported_holder_name"]==f["reported_name"]
                assert p0["source"]==doc["source"]=="se_fi_ucits_quarterly" and p0["frequency"]==doc["frequency"]
                assert p0["market_value_currency"]=="SEK" and p0["native_currency"]==px["native_currency"]
                assert p0["aggregation_eligibility"].startswith("withheld_")
                qs=quarantines[pid]
                for q in qs:
                    assert q["source_document_id"]==did and q["source_member"]==p0["source_member"] and q["source_row"]==p0["source_row"] and q["security_id"]==s["security_id"]
                reasons=sorted({r for q in qs for r in q["reasons"]})
                manager_hold="hold" in g["resolution_status"].lower()
                nav=f["nav_reconciliation_status"]
                m["selected_exact_join"]+=1;m["selected_with_original_quarantine"]+=bool(qs);m["selected_manager_hold"]+=manager_hold
                if strict(pr):
                    m["r74_priority_rows"]+=1;m["r74_priority_original_quarantine"]+=bool(qs);m["r74_priority_manager_hold"]+=manager_hold
                reason.update(reasons)
                v={"march_pointer":pr["march_pointer"],"portfolio_as_of_date":date,"source_position_id":pid,"source_document_id":did,"source_document_sha256":doc["source_sha256"],"source_member":p0["source_member"],"source_member_sha256":p0["source_member_sha256"],"source_row":p0["source_row"],"security_observation_id":s["security_id"],"fund_observation_id":f["entity_observation_id"],"manager_observation_id":g["entity_observation_id"],"reported_fund_isin":f["reported_fund_isin"],"reported_manager_lei":g["reported_lei"],"reported_security_isin":s["reported_isin"],"reported_security_resolution":s["resolution_status"],"reported_fund_resolution":f["resolution_status"],"reported_manager_resolution":g["resolution_status"],"original_quarantine_reasons":reasons,"original_manager_hold":manager_hold,"nav_reconciliation_status":nav,"r74_priority":strict(pr),"native_currency":p0["native_currency"],"market_value_currency":"SEK","source_public_observed_at":doc["public_observed_at"],"source_member_report_timestamp_text":p0["source_member_report_timestamp_text"],"reported_fund_label":f["reported_name"],"reported_manager_label":g["reported_name"],"reported_security_label":s["reported_instrument_name"],"source_frequency":"quarterly","source_scope":doc["coverage_type"],"source_attribution":doc["attribution"],"license_url":doc["license_url"],"canonical_eligible":False,"parent_aggregation_eligible":False,"canonical_security_id":None,"canonical_entity_id":None,"reported_share_class":None,"shares":None,"initial_public_filing_date":None,"latest_position_specific_amendment_date":None,"trade_date":None}
                out.append(v);series[pr["march_pointer"]].append(v)
            assert seen==wanted and len(securities)==1139
            vintages.append({"date":date,"artifact_sha256":PINS[date],"manifest_sha256":sha(z.read(base+"/manifest.json")),"license_html_sha256":license_sha,"source_denominators":{"fund_files":doc["fund_file_denominator"],"instrument_rows":doc["source_instrument_row_denominator"],"quarantine_rows":man["counts"]["quarantined"]},"counts":dict(m),"original_quarantine_reasons":dict(reason)})
    assert len(out)==len({x["source_position_id"] for x in out})==4556
    metrics=collections.defaultdict(collections.Counter)
    for rr in series.values():
        assert len(rr)==4
        for group in ("all","priority" if rr[0]["r74_priority"] else "nonpriority"):
            c=metrics[group];c["series"]+=1
            c["original_quarantine_any_date"]+=any(r["original_quarantine_reasons"] for r in rr)
            c["original_manager_hold_any_date"]+=any(r["original_manager_hold"] for r in rr)
            c["original_quarantine_or_manager_hold_any_date"]+=any(r["original_quarantine_reasons"] or r["original_manager_hold"] for r in rr)
            for name in ("reported_security_label","reported_manager_label","reported_fund_label","nav_reconciliation_status"):
                c[name+"_varies"]+=len({r[name] for r in rr})>1
            c["all_dates_no_intrinsic_quarantine_or_manager_hold"]+=all(not r["original_quarantine_reasons"] and not r["original_manager_hold"] for r in rr)
    payload="".join(json.dumps(r,sort_keys=True,separators=(",",":"),ensure_ascii=False)+"\n" for r in sorted(out,key=lambda r:r["source_position_id"])).encode();a.private.write_bytes(payload)
    rec={"schema":"fi_four_date_stage_relational_preflight_r75","prior_r74_sha256":R74,"source_rows":4556,"vintages":vintages,"series_counts":{k:dict(v) for k,v in metrics.items()},"private_ledger_sha256":sha(payload),"source_schema":"international-ownership-stage-v1","canonical_eligible":0,"canonical_writes":0,"new_source_gets":0,"scope":"Pointer-only verification of retained source-stage foreign keys and original quarantine/manager holds; all canonical IDs, common shares, class, parent and unknown dates null. No replacement stage, synthetic SEC accession, duplicate economics, canonical approval or commercial release. Source label variation is not legal identity evidence."}
    a.receipt.write_text(json.dumps(rec,indent=2,sort_keys=True)+"\n");print(json.dumps(rec,sort_keys=True))
if __name__=="__main__":main()
