"""Audit the frozen effective 41-batch DILA source universe; no data admission.

Read the existing inventory and archived GitHub artifacts only. Raw PDF
numeric/date text presence is an independent witness, not a reparse or proof of
economic scope/identity. Output aggregate counts, no holder-level or raw data.
"""
import argparse
from collections import Counter, defaultdict
from datetime import date, datetime
from decimal import Decimal
import hashlib
import json
from pathlib import Path
import re
import subprocess
import tempfile
import unicodedata
import zipfile

INVENTORY = "be46e23aeba530d75c2881a093c6fd086aa15d1a"
FIRST_PIN = "cba3976eb15c1972d73df38c8974af751cb9011e918356814ce869702029c826"
NULLS = ("portfolio_as_of_date","original_public_filing_date","latest_position_specific_amendment_date",
         "shares","voting_rights","trade_date","market_value","native_currency","reported_share_class","ultimate_parent_id")
AMOUNTS = ("reported_threshold_share_equivalent_count","reported_threshold_voting_rights_total",
           "reported_capital_denominator","voting_rights_denominator")
PCTS = ("reported_capital_interest_pct","reported_voting_rights_pct")
DATES = ("reported_threshold_position_date","declaration_received_date","amf_notice_document_date")
MONTHS = "janvier fevrier mars avril mai juin juillet aout septembre octobre novembre decembre".split()
SCOPE = ("scope","excluded","nonadditive","qualifier")
def sha(b): return hashlib.sha256(b).hexdigest()
def canonical(x): return json.dumps(x,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()
def require(ok,msg):
    if not ok: raise ValueError(msg)
def textnorm(s):
    return ''.join(c for c in unicodedata.normalize("NFKD",s.lower()) if not unicodedata.combining(c))
def tokens(text):
    # Literal witness only, no relationship/scope or OCR inference.
    t=textnorm(text)
    amounts={re.sub(r"[^0-9]","",x) for x in re.findall(r"(?<!\d)(?:\d{1,3}(?:[ .\u00a0\u202f]\d{3})+|\d+)(?!\d)",t)}
    percentages={Decimal(x.replace(",",".")) for x in re.findall(r"(?<!\d)(\d+(?:[,.]\d+)?)\s*%",t)}
    dates=set()
    pattern=r"(?<!\d)(\d{1,2})(?:er)?\s+("+"|".join(MONTHS)+r")\s+(\d{4})(?!\d)"
    for d,m,y in re.findall(pattern,t):
        try:dates.add(date(int(y),MONTHS.index(m)+1,int(d)).isoformat())
        except ValueError:pass
    return amounts,percentages,dates

def ratio(amount,denominator,pct):
    a,d,p=map(Decimal,(amount,denominator,pct))
    return d>0 and abs(100*a/d-p)<=Decimal("0.5")*Decimal(10)**p.as_tuple().exponent

def audit(inventory, zroot):
    data=inventory.read_bytes()
    require(hashlib.sha1(b"blob "+str(len(data)).encode()+b"\0"+data).hexdigest()==INVENTORY,"inventory pin")
    source=next(x for x in json.loads(data)["sources"] if x["source_id"]=="fr_dila_oam")
    stats=Counter(); missing=Counter(); sentinel=Counter(); scope_fields=Counter()
    all_docs=set(); all_raw=set(); all_pos=set(); rows=[]; archive_pins=[]; docs_by_id={}
    with tempfile.TemporaryDirectory() as tmp:
        pdf_path=Path(tmp)/"notice.pdf"
        for b in source["batch_receipts"]:
            aid=b["artifact_id"]; p=b.get("artifact_sha256") or FIRST_PIN
            zpath=zroot/f"{aid}.zip"
            require(sha(zpath.read_bytes())==p,"archive pin "+str(aid))
            archive_pins.append([aid,p,b["selected_documents"],b["nonadditive_threshold_rows"]])
            with zipfile.ZipFile(zpath) as z:
                require(z.testzip() is None,"archive CRC")
                names=z.namelist()
                require(len(names)==len(set(names)),"duplicate archive paths")
                rc=json.loads(z.read("receipt.json"))
                require(not rc["canonical_merge_performed"],"receipt canonical merge")
                ri={x["source_record_id"]:x for x in rc.get("results",[])}
                index_bytes=z.read("index.json"); index=json.loads(index_bytes)
                require(index["total_count"]==1117,"catalogue denominator")
                index_lookup={x["uin_idt_uin"]:x for x in index["results"]}
                mpaths=[n for n in names if n.startswith("staged/") and n.endswith("/manifest.json")]
                require(len(mpaths)==b["selected_documents"],"document count")
                observed=set(); batch_rows=0
                for mf in mpaths:
                    pref=mf.rsplit("/",1)[0]+"/"
                    mb=z.read(mf); m=json.loads(mb)
                    require(m["source"]=="amf_dila_threshold_notice" and not m["canonical_merge_performed"]
                        and m["counts"]["source_documents"]==1,"manifest scope")
                    require(set(m["files"])=={"source.pdf","source_documents.jsonl","positions.jsonl",
                                              "entities.jsonl","securities.jsonl","quarantine.jsonl"},"payload set")
                    payload={}
                    for name,meta in m["files"].items():
                        raw=z.read(pref+name)
                        require(len(raw)==meta["bytes"] and sha(raw)==meta["sha256"],"payload pin")
                        if name.endswith(".jsonl"):
                            v=[json.loads(x) for x in raw.splitlines()]
                            require(len(v)==meta["rows"],"row count")
                            payload[name]=v
                        else:payload[name]=raw
                        stats["manifest_payload_checks"]+=1
                    d=payload["source_documents.jsonl"][0]; rid=d["source_record_id"]; sid=d["source_document_id"]
                    require(rid not in all_docs and sid not in docs_by_id,"duplicate document")
                    observed.add(rid); all_docs.add(rid); docs_by_id[sid]=rid
                    raw=payload["source.pdf"]; rawsha=sha(raw)
                    require(rawsha==d["source_sha256"]==m["source_sha256"]==pref.split("/")[-2],"raw SHA")
                    if f"{rid}-{rawsha}.pdf" in names:
                        require(raw==z.read(f"{rid}-{rawsha}.pdf"),"raw archive copy")
                        require(json.loads(z.read(rid+".json"))["sha256"]==rawsha,"raw checkpoint")
                        stats["raw_pdf_copy_checks"]+=1
                    else:
                        require(aid==17707019586,"unexpected missing raw copy")
                        stats["recovered_staged_pdf_only"]+=1
                    all_raw.add(rawsha)
                    if rid in ri:
                        require(ri[rid]["manifest_sha256"]==sha(mb) and ri[rid]["sha256"]==rawsha and
                                ri[rid]["counts"]==m["counts"],"receipt manifest pin")
                        stats["receipt_manifest_pins"]+=1
                    else: stats["manifest_without_per_document_result_pin"]+=1
                    require(d["source_index_sha256"]==sha(index_bytes),"index pin")
                    idx=index_lookup[rid]
                    for dk,ik in (("amf_technical_send_at","uin_dat_amf"),
                                  ("content_transmitted_at","informationdeposee_inf_dat_emt"),
                                  ("raw_market_dissemination_at","uin_dat_mar"),
                                  ("reported_index_isin","identificationsociete_iso_cd_isi"),
                                  ("metadata_status","informationdeposee_inf_upg_inf_inf_upg_sts"),
                                  ("metadata_linked_information_unit_id","informationdeposee_inf_upg_inf_inf_upg_rel")):
                        require(d[dk]==idx[ik],"index literal "+dk);stats["index_literal_checks"]+=1
                    require(d["market_dissemination_at"] is None and all(d[x] is None for x in NULLS[:3]),"document date promotion")
                    require(d["raw_market_dissemination_at"].startswith("8887-12-31T"),"dissemination sentinel changed")
                    sentinel[d["raw_market_dissemination_at"]]+=1
                    require(d["amf_technical_send_at"]==d["content_transmitted_at"],"technical clocks differ")
                    stats["notice_before_technical_send"]+=date.fromisoformat(d["amf_notice_document_date"])<datetime.fromisoformat(d["amf_technical_send_at"]).date()
                    pp=payload["positions.jsonl"];qq=payload["quarantine.jsonl"]
                    es=payload["entities.jsonl"];ks=payload["securities.jsonl"]
                    require(all(len(payload[k+".jsonl"])==m["counts"][c] for k,c in
                                (("positions","positions"),("entities","entities"),("securities","securities"),("quarantine","quarantined"))),"manifest counts")
                    require(all(x["source_document_id"]==sid for x in pp+qq+es+ks),"document relationship")
                    stats["raw_documents"]+=1; stats["position_rows"]+=len(pp);batch_rows+=len(pp)
                    stats["quarantine_rows"]+=len(qq)
                    stats["contributing_documents"]+=bool(pp)
                    stats["whole_held_documents"]+=bool(qq) and not pp
                    stats["partial_held_documents"]+=bool(pp) and bool(qq)
                    stats["multirow_documents"]+=len(pp)>1
                    if pp:
                        pdf_path.write_bytes(raw)
                        t=subprocess.run(["pdftotext","-layout",str(pdf_path),"-"],capture_output=True,check=True,timeout=15).stdout.decode("utf-8")
                        at,pt,dt=tokens(t);stats["pdf_text_extracted"]+=1
                        ee={x["entity_id"]:x for x in es};kk={x["security_id"]:x for x in ks}
                        for pos in pp:
                            pid=pos["position_id"]
                            require(pid not in all_pos,"duplicate position")
                            all_pos.add(pid);e=ee[pos["holder_observation_id"]];k=kk[pos["security_id"]]
                            require(e["reported_name"]==pos["reported_holder_name"] and
                                    k["reported_isin"]==pos["reported_isin"]==d["reported_index_isin"]==d["reported_pdf_isin"],
                                    "identity literal")
                            require(e["canonical_entity_id"] is None and k["canonical_security_id"] is None
                                    and all(x in pos and pos[x] is None for x in NULLS),"unknown promoted")
                            require(pos["aggregation_eligibility"]=="withheld_nonadditive_reported_total_includes_potential_instruments",
                                    "hold promoted")
                            require(pos["amf_notice_document_date"]==d["amf_notice_document_date"],"notice date")
                            scope=[x for x in pos if x.startswith("reported_") and
                                   any(s in x for s in SCOPE)]
                            scope_fields.update(scope)
                            checks={x:str(pos[x]) in at for x in AMOUNTS}
                            checks.update({x:Decimal(pos[x]) in pt for x in PCTS})
                            checks.update({x:pos[x] in dt for x in DATES})
                            for field,ok in checks.items():
                                stats["independent_pdf_literal_checks"]+=1
                                if not ok:missing[field]+=1
                            ratios=[ratio(pos[a],pos[den],pos[pct]) for a,den,pct in
                                    ((AMOUNTS[0],AMOUNTS[2],PCTS[0]),(AMOUNTS[1],AMOUNTS[3],PCTS[1]))]
                            stats["capital_ratio_within_printed_rounding"]+=ratios[0]
                            stats["rights_ratio_within_printed_rounding"]+=ratios[1]
                            chronology=pos[DATES[0]]<=pos[DATES[1]]<=pos[DATES[2]]
                            stats["chronology_nonreverse"]+=chronology
                            rows.append(dict(pid=pid,sid=sid,holder=pos["reported_holder_name"],
                                isin=pos["reported_isin"],crossing=pos[DATES[0]],notice=pos[DATES[2]],
                                vector=tuple(pos[x] for x in (*AMOUNTS,*PCTS)),qualified=bool(scope),
                                all_text=all(checks.values()),both_ratios=all(ratios),chronology=chronology,
                                multi_doc=len(pp)>1,partial=bool(qq),manifest=sha(mb),raw=rawsha))
                require(batch_rows==b["nonadditive_threshold_rows"],"effective batch count")
                require(observed==set(b["record_ids"]),"exact frozen record selection")
                if ri:require(set(ri)==observed,"receipt coverage")
    require(len(all_docs)==445 and stats["position_rows"]==367 and stats["contributing_documents"]==340
            and stats["whole_held_documents"]==105 and stats["partial_held_documents"]==20,"effective cohort totals")
    pairs=defaultdict(list);events=defaultdict(list);notices=defaultdict(list)
    for x in rows:
        key=(x["holder"],x["isin"]);pairs[key].append(x)
        events[key+(x["crossing"],)].append(x);notices[key+(x["notice"],)].append(x)
    strict=[x for x in rows if len(pairs[(x["holder"],x["isin"])])==1 and
            not any(x[k] for k in ("qualified","multi_doc","partial")) and
            all(x[k] for k in ("all_text","both_ratios","chronology"))]
    refs=sorted((x["pid"],x["sid"],x["manifest"],x["raw"]) for x in strict)
    return {"schema":"dila_effective_chain_literal_scope_r79_v1","inventory_git_blob":INVENTORY,
            "archives":archive_pins,"catalogue_denominator":1117,"market_denominator":None,
            "distinct_document_ids":len(all_docs),"distinct_raw_pdf_hashes":len(all_raw),
            "distinct_position_ids":len(all_pos),"stats":dict(stats),"literal_missing_by_field":dict(missing),
            "raw_dissemination_sentinels":dict(sentinel),"reported_scope_qualifier_field_counts":dict(scope_fields),
            "rows_with_explicit_scope_qualifier":sum(x["qualified"] for x in rows),
            "distinct_literal_holder_isin_pairs":len(pairs),
            "repeated_literal_holder_isin_pairs":sum(len(v)>1 for v in pairs.values()),
            "rows_in_repeated_literal_holder_isin_pairs":sum(len(v) for v in pairs.values() if len(v)>1),
            "same_crossing_repeat_groups":sum(len(v)>1 for v in events.values()),
            "same_crossing_competing_vector_groups":sum(len({x["vector"] for x in v})>1 for v in events.values()),
            "same_notice_date_distinct_crossing_groups":sum(len({x["crossing"] for x in v})>1 for v in notices.values()),
            "strict_source_literal_review_priority_rows":len(strict),"strict_pointer_tuple_sha256":sha(canonical(refs)),
            "source_requests":0,"new_economic_rows":0,"canonical_admitted":0,
            "scope":"Source-only review priority; PDF text presence is not a raw structured reparse or proof of identity, ordinary shares, beneficial ownership, commercial release or absence of external overlap. All source holds remain; only retained factual data scope."}

if __name__=="__main__":
    a=argparse.ArgumentParser()
    a.add_argument("inventory",type=Path);a.add_argument("artifact_directory",type=Path);a.add_argument("output",type=Path)
    v=a.parse_args();r=audit(v.inventory,v.artifact_directory)
    v.output.write_text(json.dumps(r,sort_keys=True,indent=2)+"\n")
    print(json.dumps({k:v for k,v in r.items() if k!="archives"},sort_keys=True))
