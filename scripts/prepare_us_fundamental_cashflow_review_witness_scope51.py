#!/usr/bin/env python3
"""Scope51: remaining ranked US #570 cashflow review holds and original-document review work packets.
Pinned retained sources only. Preserve old #570 rows and all available slots.
No canonical promotion, serving, acquisition, or market input fabrication.
"""
import argparse,collections,importlib,json,gzip
from pathlib import Path
import prepare_us_fundamental_cashflow_review_witness_scope50 as old50
old48=old50.old48
cursor=old48.cursor
witness44=old48.witness44
core=old48.core
PARENT=old48.PARENT
MAIN="155d4b1022a2fc4b4b39d82c0a8ebaed4d237a99"
REGISTRY="caee79eaf09cbef761c8527d114f8ba9ad3b7eec"
LEASE=[8184167325,8184167618,8184167913]
VERSION="cs227-us-cashflow-review-witness-scope51-1.0.0"
PREFIX="2026-12-29-us-cashflow-review-witness-scope51-"
ASOF=old48.ASOF
SCOPE=tuple("0000039020,0000046129,0000924822,0001057379,0001349436,0001421517,0001530979,0001579733,0001598665,0001625278,0000318300,0000715579,0000706698,0000928658,0001315257,0001826470,0001015383,0001163370,0000071829,0001000623,0001327688,0001614178,0001743725,0001853145,0001538379,0001682745,0001701758,0000895447,0000069488,0001490281,0000076267,0001325618,0000021175,0000070487,0000709337,0000737468,0000903651,0001005229,0001441683,0001519401,0001529274,0001617553,0001617640,0001683606,0001820144,0001835830,0001886428,0001708035,0000049754,0000807863,0001318008,0002083785,0001009829,0001421461,0000356171,0000714395,0000891166,0001476034,0000039311,0000750686,0000937098,0001422930,0001462056,0001573221,0000944809,0001410098,0001441236,0001466026,0001356090,0001835856,0001227500,0001818794,0001830214,0000706129,0000744218,0001133869,0001404644,0001718405,0001863127,0000850429,0001528115,0001562463,0001563880,0001649094,0001681087,0001253689,0001468748,0001501796,0001689548,0001710072,0001750284,0001776111,0001873835,0001907108,0001626971".split(","))
HELPERS={**old50.HELPERS,"prepare_us_fundamental_cashflow_review_witness_scope50.py":"f4a21b6d76ac00ce85729b1372997366a2f834f6"}
CATALOG={**old50.CATALOG,"package_version":VERSION,"preceding_source_role_validator":old48.VERSION,"review_packet":"Exact cached original-vintage expected facts grouped by filing accession; archived original pointer only where witnessed in exact retained ledger. Not original authentication."}
RANK_RANGES=((17,80),(177,207))
LEDGER_SHA="86f8e6b64331eeeb01750b7cb9211797fb611ab23af56bd1dc2b4e952a503f61"
LEDGER_BLOB="041483502f27589d177fced2dcc0d177727a933e"
TARGETS=witness44.TARGETS

def verify_rank(rec):
    order=rec["review_prioritization"]["candidate_order"]
    selected=tuple(x["cik"] for a,b in RANK_RANGES for x in order[a-1:b])
    core.need(selected==SCOPE and len(set(SCOPE))==95 and not set(SCOPE)&(set(witness44.SCOPE)|set(old48.SCOPE)|set(old50.SCOPE)),"rank nonoverlap")

def verify_slots(cik,rows,skip,prior,es,raw,pp):
    refs,num,pins=old50.verify_slots(cik,rows,skip,prior,es,raw,pp)
    for r in rows:
        r["review_candidate"]["package_version"]=VERSION
    return refs,num,pins

def archive_witness(ledger,acc,ci,form,filed):
    r=ledger.get(acc)
    if not r:return {"status":"accession_not_listed_in_exact_retained_ledger"}
    if (r.get("accession"),r.get("cik"),r.get("form"),r.get("filing_date"))!=(acc,ci,form,filed):
        return {"status":"ledger_identity_form_date_conflict","literal":{k:r.get(k) for k in ("accession","cik","form","filing_date","status")}}
    if r.get("status")!="archived":return {"status":"ledger_entry_not_archived","ledger_status":r.get("status")}
    if not (r.get("raw_file") and r.get("sha256") and r.get("archive_bytes")):return {"status":"retained_archive_pointer_incomplete"}
    return {"status":"retained_archive_pointer_present_not_authenticated",**{k:r.get(k) for k in ("source","raw_file","sha256","raw_bytes","archive_bytes","release_asset_url","release_asset_sha256")}}

def source_review_packet(cik,rows,ev,ledger):
    docs={};bindings=0;used=set()
    for r in rows:
        c=r["review_candidate"]
        if c["status"]!="cache_corroborated_pending_original_review":continue
        roles=[("revenue",role,e) for role,e in sorted(c["revenue_anchor_roles"].items())]
        roles += [(m,role,e) for m,rs in sorted(c["raw_operand_roles"].items()) for role,e in sorted(rs.items())]
        key=f'{r["period_type"]}:{r["metric"]}'
        for metric,role,e in roles:
            item=ev[e];p=item["payload"];core.need(core.sha(item)==e and len(p["inputs"])==1,"packet role evidence")
            fact=p["inputs"][0]
            core.need(fact["cik"]==cik and fact["metric"]==metric and fact["unit"]=="USD" and p["value"]==fact["value"] and p["start_date"]==fact["start_date"] and p["end_date"]==fact["end_date"],"packet literal identity and period")
            acc=fact["accession"];form=fact["form"];filed=fact["filed"]
            core.need(isinstance(acc,str) and len(acc)==20 and form in ("10-K","10-Q") and core.day(filed)<=core.day(ASOF),"packet original accession/as-of")
            d=docs.setdefault(acc,{"accession":acc,"cik":cik,"form":form,"filed":filed,"archive_witness":archive_witness(ledger,acc,cik,form,filed),"original_filing_authenticated":False,"facts":{}})
            core.need((d["form"],d["filed"])==(form,filed),"packet inconsistent original metadata")
            q=d["facts"].setdefault(e,{"evidence_id":e,"expected_cached_input":fact,"candidate_role_bindings":[]})
            core.need(q["expected_cached_input"]==fact,"packet exact fact")
            b={"candidate_slot":key,"metric":metric,"source_role":role}
            if b not in q["candidate_role_bindings"]:q["candidate_role_bindings"].append(b);bindings+=1
            used.add(e)
    docs_out=[]
    for acc,d in sorted(docs.items()):
        facts=d.pop("facts");d["facts"]=[v for k,v in sorted(facts.items())];d["expected_fact_count"]=len(facts);docs_out.append(d)
    return docs_out,len(used),bindings

def build(statements,cache,previous,ledger_path,out):
    for n,h in HELPERS.items():
        mod=importlib.import_module(n[:-3]);core.need(core.pin(Path(mod.__file__))["git_blob"]==h,"helper drift:"+n)
    p=previous/(cursor.PREFIX+"receipt.json");pin=core.pin(p)
    core.need(pin["sha256"]==witness44.RECEIPT_SHA and pin["git_blob"]==witness44.RECEIPT_BLOB,"prior receipt drift")
    rec=json.loads(p.read_bytes());verify_rank(rec)
    lp=core.pin(ledger_path);core.need((lp["sha256"],lp["git_blob"])==(LEDGER_SHA,LEDGER_BLOB),"archive ledger drift");ledger=json.loads(gzip.decompress(ledger_path.read_bytes()));core.need(len(ledger)==197381 and sum(v.get("status")=="archived" for v in ledger.values())==197210,"archive ledger denominator")
    units,desc,source_pins,prior_pins,_=cursor.read_scope(statements);core.need(rec["source_receipt_pins"]==source_pins and rec["prior_metric_receipt_pins"]==prior_pins,"source receipt lineage")
    ui={x["cik"]:x for x in units};roster={x["cik"]:x for x in rec["issuer_review_roster"]};panels={x["path"]:x for x in rec["cohorts"]}
    core.need(not out.exists(),"immutable output exists");out.mkdir()
    summary=collections.Counter();old_status=collections.Counter();reasons=collections.Counter();metric=collections.Counter();outpins=[];skipped=[];nrefs=nreview=0;with_candidate=set();packet_fact_total=packet_binding_total=0;packet_docs=set();archive_status=collections.Counter()
    for i in range(0,len(SCOPE),8):
        batch=[];ev={};sources={};packets=[]
        for cik in SCOPE[i:i+8]:
            unit=ui[cik];u,raw,src=cursor.prior.authenticated_unit(statements,cache,unit,desc[unit["cohort"]]);core.need(src==roster[cik]["source"],"prior source record")
            d=panels[roster[cik]["panel"]];p=previous/d["path"];pp=core.pin(p);core.need(pp=={k:d[k] for k in ("bytes","sha256","git_blob")},"prior panel drift")
            prior=json.loads(p.read_bytes());core.need(prior["source_units"][cik]==src,"prior panel source")
            rows,es,skip=witness44.issuer(cik,u,raw,prior["rows"],prior["evidence"]);core.need(len(rows)+len(skip)==7,"slot conservation")
            refs,num,skip_pins=verify_slots(cik,rows,skip,prior,es,raw,pp);nrefs+=refs;nreview+=num
            docs,nf,nb=source_review_packet(cik,rows,es,ledger);packet_fact_total+=nf;packet_binding_total+=nb
            for doc in docs:
                key=(doc["cik"],doc["accession"]);core.need(key not in packet_docs,"duplicate document review packet");packet_docs.add(key);archive_status[doc["archive_witness"]["status"]]+=1
            packets.extend(docs)
            sources[cik]={**src,"prior_panel":d["path"],"prior_panel_pin":pp,"name":raw["entity_name"]}
            skipped.extend(skip_pins)
            for r in rows:
                c=r["review_candidate"];summary[c["status"]]+=1;old_status[r["status"]]+=1;metric[r["period_type"]+":"+r["metric"]+":"+c["status"]]+=1
                if c["reason"]:reasons[c["reason"]]+=1
                else:with_candidate.add(cik)
            batch+=rows;ev.update(es)
        name=PREFIX+f"{i//8+1:02d}.json"
        outpins.append({**core.write(out/name,dict(schema_version=1,status="review_witness_only_not_production",as_of=ASOF,source_revision=cursor.SOURCE,catalog=CATALOG,rows=batch,evidence=ev,source_units=sources,original_document_review_packets=packets,canonical_admitted=0)),"ciks":list(sources),"held_slots":len(batch)})
    core.need(sum(summary.values())+len(skipped)==665 and nreview==summary["cache_corroborated_pending_original_review"],"global denominator")
    return core.write(out/(PREFIX+"receipt.json"),dict(schema_version=1,catalog=CATALOG,as_of=ASOF,preparation_date="2026-12-29",parent=PARENT,source_main=MAIN,registry=REGISTRY,source_revision=cursor.SOURCE,companyfacts_tree=cursor.COMPANYFACTS_TREE,filed_statements_tree=cursor.FILED_STATEMENTS_TREE,lease_comments=LEASE,prior_receipt_pin=pin,helper_git_pins=HELPERS,helper_blob_reproduction="If inherited helper absent from checkout, exact Git blob by SHA, decode base64 and verify; use PYTHONPATH; never substitute latest.",source_receipt_pins=source_pins,scope_ciks=list(SCOPE),scope_ranks=[list(x) for x in RANK_RANGES],approved_us_denominator=None,bounded_issuer_denominator=95,bounded_slot_denominator=665,preexisting_available_skipped=skipped,prior_held_status_counts=dict(old_status),reviewer_status_counts=dict(summary),reviewer_hold_reasons=dict(reasons),metric_review_counts=dict(metric),raw_tuple_refs=nrefs,recomputed_review_candidates=nreview,issuers_with_candidates=len(with_candidate),remaining_ranked_issuer_count=1,remaining_ranked_scope="rank1 separate prior pilot; ranks2–207 covered by disjoint review-witness scopes44/48/50/51; holds and originals not resolved",archive_ledger_pin=lp,original_document_packet_count=len(packet_docs),packet_unique_fact_count=packet_fact_total,packet_role_binding_count=packet_binding_total,archive_review_status_counts=dict(archive_status),canonical_admitted=0,structural_rejects=0,estimate_rows=0,valuation_rows=0,original_filing_authentications=0,cohorts=outpins))
if __name__=="__main__":
    p=argparse.ArgumentParser()
    for k in ("statements","cache","previous","ledger","output"):p.add_argument("--"+k,type=Path,required=True)
    a=p.parse_args();print(build(a.statements,a.cache,a.previous,a.ledger,a.output))
