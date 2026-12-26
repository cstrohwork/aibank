#!/usr/bin/env python3
"""Replay R61 against downloaded R56 artifact ZIPs only. No network or writes to canonical."""
import argparse
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
import re
import zipfile


def sha(data):
    return hashlib.sha256(data).hexdigest()


def valid_lei(value):
    return isinstance(value, str) and bool(re.fullmatch(r"[A-Z0-9]{18}[0-9]{2}", value)) and int(''.join(c if c.isdigit() else str(ord(c)-55) for c in value)) % 97 == 1


def exact_tse(raw, stage, security):
    code = raw.get("reported_exchange_identifier")
    if not isinstance(code, str) or not re.fullmatch(r"TSE: [0-9]{4}", code):
        return None
    return code if (stage.get("reported_exchange_identifier") == code
                    and stage.get("reported_ticker") == security.get("reported_ticker") == code[5:]
                    and security.get("reported_exchange") == "TSE") else None


def classify(lei, code, share_class):
    if not valid_lei(lei):
        return "held_holder_name_only"
    if not code:
        return "held_holder_lei_security_code_absent"
    if not share_class:
        return "held_two_reported_ids_class_unresolved"
    # A source class label is not independent exchange/share-class or identity acceptance.
    return "held_two_reported_ids_class_label_review"


def replay(folder, pins):
    docs, keys = [], []
    totals = Counter()
    currencies = Counter()
    by_holder_date_scope, labels_by_holder, same_date_labels = defaultdict(list), defaultdict(dict), defaultdict(set)
    for pin in sorted(pins, key=lambda x:x['artifact_id']):
        artifact = pin["artifact_id"]
        binary = (folder / f"{artifact}.zip").read_bytes()
        assert sha(binary) == pin["zip_sha256"], artifact
        with zipfile.ZipFile(folder / f"{artifact}.zip") as z:
            def read(name):
                paths = [x for x in z.namelist() if x.endswith("/"+name)]
                assert len(paths)==1, (artifact,name)
                return z.read(paths[0])
            def rows(name):
                return [json.loads(x) for x in read(name).splitlines()]
            manifest_bytes = read("manifest.json")
            assert sha(manifest_bytes) == pin["manifest_sha256"]
            manifest = json.loads(manifest_bytes)
            assert not manifest["canonical_merge_performed"]
            assert len(manifest["files"]) == 6
            for name, expected in manifest["files"].items():
                data = read(name)
                assert len(data) == expected["bytes"] and sha(data) == expected["sha256"], (artifact,name)
                if name.endswith(".jsonl"):
                    assert len(data.splitlines()) == expected["rows"]
            source = json.loads(read("source.json"))
            entities, document = rows("entities.jsonl"), rows("source_documents.jsonl")
            positions = rows("positions.jsonl")
            securities = {x["security_id"]:x for x in rows("securities.jsonl")}
            assert len(entities)==len(document)==1
            entity, document=entities[0],document[0]
            assert entity["reported_name"] == pin["holder"]
            assert entity.get("reported_lei") == pin["reported_holder_lei"]
            lei = entity.get("reported_lei")
            assert lei is None or valid_lei(lei), (artifact,lei)
            raw_lei = source.get("reported_fund_lei")
            assert raw_lei is None or raw_lei == lei == document.get("reported_fund_lei")
            assert source["raw_source_sha256"]==document["raw_source_sha256"]==pin["raw_source_sha256"]
            assert source["source_record_id"]==document["source_record_id"]==pin["source_record_id"]
            assert source["portfolio_as_of_date"]==document["portfolio_as_of_date"]==pin["asof"]
            raw_rows = source.get("positions",source.get("rows"))
            assert len(raw_rows)==len(positions)==pin["source_rows"]
            assert len(set(x["position_id"] for x in positions))==len(positions)
            assert len(securities)==len(positions)
            holding_key=lei or ("reported-name:"+entity["reported_name"])
            source_scope=document["coverage_type"]
            by_holder_date_scope[(holding_key,pin["asof"],source_scope)].append(artifact)
            raw_labels=[]
            counts=Counter()
            value,exposure=0,0
            codes=set()
            for index,(r,p) in enumerate(zip(raw_rows,positions),1):
                label=r.get("reported_security_name",r.get("name"))
                assert label == p["reported_security_name"]
                raw_labels.append(label)
                assert p["holder_observation_id"]==entity["entity_observation_id"]
                assert p["portfolio_as_of_date"]==pin["asof"]
                assert p["source_document_id"]==document["source_document_id"]
                for date in ("source_document_publication_date","original_public_filing_date","latest_position_specific_amendment_date"):
                    assert p.get(date)==document.get(date)==source.get(date)
                for field in ("shares","reported_isin","reported_share_class","ultimate_parent_id","trade_date","effective_or_transaction_date"):
                    assert p.get(field) is None, (artifact,index,field)
                assert entity.get("canonical_entity_id") is None
                assert p.get("reported_holder_lei",lei)==lei
                security=securities[p["security_id"]]
                assert security.get("canonical_security_id") is None
                assert security.get("reported_isin") is None
                assert security.get("reported_share_class") is None
                if r.get("source_table") is not None:
                    assert r["source_table"]==p["source_table"] and r["source_row"]==p["source_row"]
                code=exact_tse(r,p,security)
                if r.get("reported_exchange_identifier") is not None:
                    assert code, (artifact,index)
                if code:
                    assert code not in codes
                    codes.add(code)
                    keys.append({"artifact_id":artifact,"position_id":p["position_id"],"source_table":p["source_table"],"source_row":p["source_row"],"reported_holder_lei":lei,"reported_local_exchange_code":code,"reported_share_class":None})
                counts[classify(lei,code,p.get("reported_share_class"))]+=1
                if p.get("native_currency"):
                    assert p["native_currency"]==r.get("native_currency")
                    currencies[p["native_currency"]]+=1
                raw_value=r.get("reported_value_gbp_thousands",r.get("value_gbp_thousands"))
                if raw_value is not None:
                    assert raw_value==p["reported_value_gbp_thousands"]
                    value+=raw_value; counts["valuation_rows"]+=1
                else:
                    assert p.get("market_value") is None
                    assert r["reported_equity_exposure_gbp_thousands"]==p["reported_equity_exposure_gbp_thousands"]
                    exposure+=r["reported_equity_exposure_gbp_thousands"];counts["equity_exposure_rows"]+=1
                same_date_labels[(pin["asof"],label)].add(holding_key)
            counts["exact_within_doc_duplicate_label_rows"]=len(raw_labels)-len(set(raw_labels))
            labels_by_holder[holding_key][pin["asof"]]=set(raw_labels)
            totals.update(counts); totals["rows"]+=len(positions)
            totals["source_json_reported_lei_rows"]+=len(positions) if raw_lei else 0
            totals["stage_only_reported_lei_rows"]+=len(positions) if lei and not raw_lei else 0
            totals["documents"]+=1
            docs.append({**pin,"source_document_id":document["source_document_id"],"source_scope":source_scope,
                "frequency":document["frequency"],"known_publication_date":document.get("source_document_publication_date"),
                "initial_public_filing_date":document.get("original_public_filing_date"),
                "latest_position_specific_amendment_date":document.get("latest_position_specific_amendment_date"),
                "reported_holder_lei_in_source_json":raw_lei,"stage_reported_holder_lei":lei,
                "retained_license_status":document.get("license_status"),
                "source_valuation_gbp_thousands":value if counts["valuation_rows"] else None,
                "source_equity_exposure_gbp_thousands":exposure if counts["equity_exposure_rows"] else None,
                "counts":dict(counts)})
    assert len(docs)==8 and totals["rows"]==400
    assert len(keys)==23
    assert totals["held_two_reported_ids_class_unresolved"]==23 and totals["held_holder_lei_security_code_absent"]==233 and totals["held_holder_name_only"]==144
    assert totals["source_json_reported_lei_rows"]==229 and totals["stage_only_reported_lei_rows"]==27
    assert totals["valuation_rows"]==373 and totals["equity_exposure_rows"]==27
    repeated_docs=[ids for ids in by_holder_date_scope.values() if len(ids)>1]
    assert not repeated_docs
    overlaps=[]
    for holding_key,vintages in labels_by_holder.items():
        if len(vintages)>1:
            dates=sorted(vintages)
            overlaps.append({"reported_holder_key":holding_key,"portfolio_dates":dates,
                             "exact_label_intersection":len(set.intersection(*vintages.values())),
                             "distinct_exact_labels_per_vintage":{d:len(vintages[d]) for d in dates}})
    same_date_overlap_count=sum(1 for holders in same_date_labels.values() if len(holders)>1)
    return {"schema":"gb_trust_native_identity_review_r61_v1","source_only":True,
            "base_main_commit":"4c1ba75d93b60c0b6c6c23823f9cf711938fa951",
            "prior_r56_commit":"918f439cc684b6789b7e8c9956c23e27bc9038e4",
            "prior_r56_receipt_blob":"0c82b2126b1135917588acfdc104146c62c347ff",
            "totals":dict(totals),"exact_reported_native_currency_counts":dict(currencies),
            "strict_identity_class_candidates":0,"canonical_rows":0,"canonical_merge_performed":False,
            "source_gets":0,"source_html_reparsed":False,"manifest_payloads_verified":len(docs)*6,
            "exact_holder_date_scope_duplicate_document_groups":repeated_docs,
            "same_date_exact_label_cross_holder_candidate_groups":same_date_overlap_count,
            "same_reported_holder_distinct_vintage_overlap":overlaps,
            "limitations":["Retained structured source facts, not a raw source HTML reparse; reported LEI checksum is not registry lookup or identity acceptance.",
                           "AJOT LEI is in stage entity/positions only; 23 reported TSE local codes are exact source-to-stage matches but no class or canonical mapping.",
                           "No aggregate across funds/dates, exposure is not valuation, registered/beneficial ownership and trade dates are not inferred.",
                           "Source documents retain conditional terms; internal evidence pointers only; Strategic source license_status field absent, retained R56 policy review applies; no redistribution.",
                           "Exact label intersections are collision/overlap review signals, not matched positions or changes; all rows remain held for #53/#75."],
            "documents":docs,"local_code_artifact_pointers":keys}


def self_test():
    assert valid_lei("894500IJ5QQD7FPT3J73")
    assert not valid_lei("894500IJ5QQD7FPT3J74")
    assert not valid_lei(None)
    assert exact_tse({"reported_exchange_identifier":"TSE: 3989"},{"reported_exchange_identifier":"TSE: 3989","reported_ticker":"3989"},{"reported_ticker":"3989","reported_exchange":"TSE"})=="TSE: 3989"
    assert exact_tse({"reported_exchange_identifier":"TSE: 3989"},{"reported_exchange_identifier":"TSE: 3989","reported_ticker":"3990"},{"reported_ticker":"3989","reported_exchange":"TSE"}) is None
    assert classify("894500IJ5QQD7FPT3J73","TSE: 3989",None)=="held_two_reported_ids_class_unresolved"
    assert classify("894500IJ5QQD7FPT3J73","TSE: 3989","Ordinary")=="held_two_reported_ids_class_label_review"
    assert classify(None,"TSE: 3989",None)=="held_holder_name_only"


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("artifact_directory",type=Path)
    parser.add_argument("receipt_pins",type=Path,help="prior R61 receipt or list of exact R56 artifact pins")
    args=parser.parse_args()
    self_test()
    pins=json.loads(args.receipt_pins.read_text())
    if isinstance(pins,dict):
        pin_keys=("artifact_id","zip_sha256","manifest_sha256","raw_source_sha256","head_sha","workflow_run_id","reported_holder_lei","holder","asof","source_rows","source_record_id")
        pins=[{k:v[k] for k in pin_keys} for v in pins["documents"]]
    print(json.dumps(replay(args.artifact_directory,pins),sort_keys=True,indent=2))
