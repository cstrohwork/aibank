#!/usr/bin/env python3
"""#75 source-only current ledger reconciliation and 28 role-risk originals.
No canonical eligibility, role attribution, acquisition or production write.
"""
import argparse, collections, gzip, json, tarfile
from pathlib import Path
from unittest.mock import patch
from xml.etree import ElementTree as ET
import prepare_ownership_current_september_role_witness_scope31 as prev
b,s,role,p14,need=prev.b,prev.s,prev.role,prev.p14,prev.need
MAIN="b3ac9d8bd3bf505404f4ba30bb06ce08469222c9"
REGISTRY="90e56f0503d94d6fe83d9f8f3cccba1aaff568e4"
PARENT="1770f8dc8eeb729d3b711727eed7decf89cd5e41"
LEASE=[8169103505,8169103770]
LEDGER=("d716176cb9d46ecea6960fb49827cf1d5267860f","7fb398f28581e917e70041f543d1000741c217eda2fefa81b64620b0acbd4f16")
SHARD=prev.SHARD
SCREEN=prev.PRIOR_SCREEN
RECEIPT="620d06da86cae4b076e659a2da75f682390ed5364f98d0cd2ef404ebbd497527"
HELPERS={**prev.HELPERS,"prepare_ownership_current_september_role_witness_scope31.py":"afefd5b95a4e73c96f0369492786117513e5d6ad"}
HOLD="canonical_identity_and_overlap_not_verified"

def rebase(screen,ledger):
    idx=collections.defaultdict(list)
    for a,r in ledger.items():
        if r.get("form","").startswith("13F") and r.get("filing_date","")>=s.PERIOD:
            idx[r["cik"]].append(a)
    out=[]
    for x in sorted(screen,key=lambda y:y["accession"]):
        a,c=x["accession"],x["cik"];r=ledger.get(a)
        exact=bool(r and r["cik"]==c and r["accession"]==a and r["form"]=="13F-HR"
                   and r["status"]=="archived" and r["sha256"]==x["source_sha256"]
                   and r["release_asset_sha256"]==SHARD
                   and r["normalized_files"]==["history/normalized/13f/"+a+".json.gz"])
        group=sorted(idx[c]);status="exact_unique_retained_current_ledger" if exact and group==[a] else "hold_current_ledger_or_competing_accession"
        out.append(dict(accession=a,cik=c,screen=x["screen"],reported_rows=x["reported_rows"],
                    current_ledger_status=status,current_ledger_exact=exact,retained_accessions_since_portfolio=group,
                    source_sha256=x["source_sha256"],normalized_path=r["normalized_files"] if r else None,
                    official_filing_date=r["filing_date"] if r else None,canonical_eligible=False,
                    first_public_disclosure=None,latest_position_specific_update=None,effective_date=None,trade_date=None,
                    limitation="retained_ledger_not_external_full_filing_completeness"))
    return out

def exact_screen(inp):
    need(b.file_sha(inp/"screen.jsonl.gz")==SCREEN,"screen_pin")
    need(b.file_sha(inp/"scope31-receipt.json")==RECEIPT,"predecessor_receipt")
    sr=[b.parse(x) for x in gzip.decompress((inp/"screen.jsonl.gz").read_bytes()).splitlines()]
    need(len(sr)==len({x["accession"] for x in sr})==210,"scope_roster")
    c=collections.Counter(x["screen"] for x in sr)
    need(c=={"clear_screen_only":182,"role_risk":28},"screen_categories")
    risk=[x for x in sr if x["screen"]=="role_risk"]
    need(sum(x["reported_rows"] for x in risk)==29561,"risk_denominator")
    need(not {x["accession"] for x in risk}&(prev.prior_scope()|set(prev.SCOPE)),"scope_overlap")
    return sr,risk

def raw_member(t,names,r,x):
    name=r["raw_file"]
    need(names[name]==1,"raw_member_cardinality")
    comp=t.extractfile(name).read();raw=gzip.decompress(comp)
    need(len(comp)==r["archive_bytes"] and len(raw)==r["raw_bytes"] and b.sha(raw)==r["sha256"]==x["source_sha256"]
         and b.sha(comp)==x["compressed_member_sha256"],"raw_member_pin")
    actual=prev.q.prev.screen_raw(raw)
    need(all(x[k]==v for k,v in actual.items()),"screen_raw_readback")
    return raw,comp

def pin(data):
    return dict(git_blob=b.git(data),sha256=b.sha(data),bytes=len(data))

def diagnose(raw):
    """Unadjudicated raw reference literals only; never a verified role join."""
    tab=role.xml_document(raw,{b"INFORMATION TABLE",b"INFORMATION TABLE/A"})
    return [{"source_row":i,"raw_xml_sha256":b.sha(ET.tostring(n,encoding="utf-8")),
             "refs":[z.text for z in n.iter() if z.tag.rsplit("}",1)[-1].lower()=="othermanager"]}
            for i,n in enumerate(tab,1)]

def verify(r,x,raw,comp,norm,sel,gen):
    a,c,n=x["accession"],x["cik"],x["reported_rows"]
    np,sp=pin(norm),pin(sel)
    base=dict(accession=a,cik=c,reported_rows=n,normalized_pin=np,selected_pin=sp,generation_normalized_pin=pin(gen),
              source_sha256=b.sha(raw),compressed_member_sha256=b.sha(comp),report_type=x["report_type"],canonical_eligible=False)
    raw_diag=diagnose(raw)
    need(len(raw_diag)==n,"raw_diagnostic_denominator")
    if norm!=gen:
        return dict(base,whole_reject="incumbent_source_normalized_drift",rejected_rows=n,raw_diagnostics=raw_diag)
    scope={a:(c,n,np["git_blob"],sp["git_blob"],x["report_type"])}
    try:
        no=b.parse(gzip.decompress(norm))
        s.verify_snapshot(no,b.parse(sel))
        need(len(no["holdings"])==n,"normalized_count")
        with patch.object(p14,"SCOPE",scope),patch.multiple(b,SHARD=SHARD,originals=p14.strict_current_witness,apply_holds=s.p82.scoped_holds):
            meta,rows,groups=b.make_filing(r,raw,comp,norm,np["git_blob"])
        report,decl,nodes=role.parse_original(raw,meta)
        need(len(rows)==len(nodes)==n and report==x["report_type"],"raw_scope_and_count")
    except (ValueError,KeyError,TypeError,IndexError,AssertionError) as exc:
        return dict(base,whole_reject=str(exc),rejected_rows=n,raw_diagnostics=raw_diag)
    evidence=[];errors=[]
    for i,(row,node,cache) in enumerate(zip(rows,nodes,no["holdings"]),1):
        try:
            need(row["ordinal"]==i,"ordinal_scope")
            need(not any(k.startswith(("cache_","unresolved_row:")) for k in row["holds"]),"source_tuple_reject")
            row["source_raw_tuple_validated"]=True
            literal=role.verify_tuple(node,row,cache)
            status=role.classify_role(source_verified=True,report_type=report,declarations=decl,raw_literals=literal)
            need(status!="clear_role_only","unexpected_role_risk_clear")
            row.update(role_disposition=status,canonical_eligible=False,admission_holds=sorted(set(row["holds"]+[HOLD,status])),
                       current_ledger_status="exact_unique_retained_current_ledger")
            evidence.append(dict(accession=a,source_row=i,reporter_id=meta["reporter_id"],report_type=report,
                  declarations=decl,external_reporting_managers=meta["external_reporting_managers"],
                  raw_manager_literals=literal,role_gate_status=status,source_verified=True,
                  normalized_sha256=row["normalized_sha256"],normalized_git_blob=np["git_blob"],
                  normalized_ordinal_sha256=row["normalized_ordinal_sha256"],raw_ordinal_xml_sha256=row["raw_source_ordinal_xml_sha256"],
                  source_sha256=row["source_sha256"],official_filing_date=meta["public_filing_date"],portfolio_date=meta["portfolio_date"],
                  accepted_at=meta["accepted_at"],canonical_eligible=False))
        except (ValueError,KeyError,TypeError,IndexError,AssertionError) as exc:
            errors.append(dict(ordinal=i,reason=str(exc),raw_cusip=role.literal(node,"cusip",role.TNS),normalized_cusip=row.get("cusip_reported"),
                raw_class=role.literal(node,"titleOfClass",role.TNS),normalized_class=row.get("class"),
                raw_ordinal_xml_sha256=raw_diag[i-1]["raw_xml_sha256"],normalized_ordinal_sha256=row.get("normalized_ordinal_sha256")))
    if errors:
        return dict(base,whole_reject="source_tuple_mismatch",rejected_rows=n,ordinal_errors=errors,raw_diagnostics=raw_diag)
    need(len(evidence)==n and all(all(r[k] is None for k in ("first_public_disclosure","latest_position_specific_update","effective_date","trade_date","position_event")) for r in rows),"held_null_contract")
    return dict(base,meta=meta,rows=rows,evidence=evidence,groups=groups,whole_reject=None,rejected_rows=0)

def build(inp,shard,out):
    need(not out.exists(),"immutable_output_exists")
    for f,h in HELPERS.items():need(b.git((Path(__file__).parent/f).read_bytes())==h,"helper_pin:"+f)
    sr,risk=exact_screen(inp)
    ledger=b.ledger(inp/"current-ledger.gz",LEDGER)
    lr=rebase(sr,ledger);by={x["accession"]:x for x in lr}
    need(b.file_sha(shard)==SHARD,"raw_shard")
    manifest=b.parse(s.exact(inp/"market-manifest.json",prev.MARKET_MANIFEST))
    need(manifest["source_revision"]==prev.GENERATION_SOURCE and manifest["build_fingerprint"].startswith(prev.GENERATION),"manifest_source")
    rows=[];evidence=[];filings=[];rejects=[];diag=[];pins={}
    with tarfile.open(shard,"r:") as t:
        names=collections.Counter(x.name for x in t.getmembers())
        for x in sorted(risk,key=lambda x:x["accession"]):
            a,c=x["accession"],x["cik"];r=ledger[a]
            need(by[a]["current_ledger_status"]=="exact_unique_retained_current_ledger","current_ledger_scope")
            raw,comp=raw_member(t,names,r,x)
            norm=(inp/"13f"/(a+".json.gz")).read_bytes()
            gen=(inp/"generation"/(a+".json.gz")).read_bytes()
            sel=(inp/"selected"/(c+"-"+s.PERIOD+".json")).read_bytes()
            v=verify(r,x,raw,comp,norm,sel,gen)
            if v["whole_reject"] is not None:
                diag.extend(dict(y,accession=a,source_verified=False,canonical_eligible=False) for y in v.pop("raw_diagnostics"))
                rejects.append(v)
            else:
                rows.extend(v.pop("rows"));evidence.extend(v.pop("evidence"));v.pop("groups");filings.append(v)
    n=sum(x["reported_rows"] for x in risk)
    need(len(rows)==len(evidence)==n-sum(x["rejected_rows"] for x in rejects),"conserve_source_rows")
    need(len(filings)+len(rejects)==len(risk),"conserve_sources")
    need(len({(x["accession"],x["ordinal"]) for x in rows})==len(rows),"unique_ordinal")
    need(len(diag)==sum(x["rejected_rows"] for x in rejects),"reject_diagnostic_conservation")
    out.mkdir()
    writer=prev.q.prev.prev.portable_jsonl
    for k,v in [("current_ledger_reconciliation",lr),("risk_filing_witnesses",filings),("source_rows",rows),("role_evidence",evidence),
                ("whole_filing_rejections",rejects),("rejected_raw_reference_diagnostics",diag)]:
        pins[k]=writer(out/(k+".jsonl.gz"),v)
    result=dict(schema="ownership-role-risk-scope32-v1",main=MAIN,registry=REGISTRY,parent=PARENT,lease=LEASE,
          ledger_git_blob=LEDGER[0],ledger_sha256=LEDGER[1],ledger_entries=len(ledger),ledger_bytes=(inp/"current-ledger.gz").stat().st_size,
          stage_source=prev.STAGE_SOURCE,stage_candidate=prev.STAGE_CANDIDATE,stage_ledger_same_git_blob=LEDGER[0],
          normalized_tree=prev.NORM_TREE,selected_tree=prev.SEL_TREE,incumbent_generation=prev.GENERATION,incumbent_source=prev.GENERATION_SOURCE,
          incumbent_normalized_tree="506d97d87fa9d26cd7e72b6c190b8b3179f37dda",incumbent_market_manifest=prev.MARKET_MANIFEST,
          scope_screen_sha256=SCREEN,prior_receipt_sha256=RECEIPT,shard_sha256=SHARD,
          ledger_reconciliation=dict(collections.Counter(x["current_ledger_status"] for x in lr)),screened_accessions=len(sr),
          risk_filings=len(risk),risk_reported_rows=n,validated_source_filings=len(filings),validated_source_rows=len(rows),
          rejected_filings=len(rejects),rejected_rows=len(diag),rejection_reasons=dict(collections.Counter(x["whole_reject"] for x in rejects)),
          rejected_ordinals=sum(len(x.get("ordinal_errors",[])) for x in rejects),role_holds=dict(collections.Counter(x["role_gate_status"] for x in evidence)),
          canonical_admitted=0,canonical_eligible_denominator=None,first_latest_effective_trade_inferred=0,role_risk_remaining_unexamined=0,
          output_pins=pins,helper_pins=HELPERS,limitations=["retained ledger not external filing completeness","all role-risk and canonical identity/overlap held",
          "no hosted tuple verification or canonical D1 admission","source-only not independent QA"])
    (out/"receipt.json").write_text(json.dumps(result,sort_keys=True,indent=2)+"\n")
    return result

if __name__=="__main__":
    p=argparse.ArgumentParser()
    for k in ("input","shard","output"):p.add_argument("--"+k,required=True,type=Path)
    a=p.parse_args();print(json.dumps(build(a.input,a.shard,a.output),sort_keys=True))
