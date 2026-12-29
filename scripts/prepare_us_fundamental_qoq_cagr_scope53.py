#!/usr/bin/env python3
"""#227 scope53: remaining ranked US cohort, comparable QoQ/margins and 3/5y FY CAGR.
Source-only candidate calculations; never modifies cursor #570 or admits canonical data."""
import argparse
import collections
import importlib
import json
import gzip
import re
import tarfile
from decimal import Decimal,localcontext
from pathlib import Path
import prepare_us_fundamental_qoq_margins_scope45 as qoq
import prepare_us_fundamental_cagr_scope46 as cagr
import prepare_us_fundamental_qoq_cagr_scope49 as prior49
import prepare_us_fundamental_retained_original_context_scope52 as original52
cursor=qoq.cursor
core=cursor.yoy
PARENT="eca8e55c6bfe83b4ae327bacd05f9349fc4e2249"
MAIN="85bda084d7f6686c6408259079bf992c9b44638f"
REGISTRY="189773925e00d60dda7dcfa18a625daaefb8aec0"
LEASE=[8187280775,8187281145,8187281540]
ASOF=qoq.ASOF
PREFIX="2026-12-29-us-qoq-cagr-scope53-"
RANKS=(145,207)
SCOPE=('0001991792', '0001673985', '0001849635', '0000700565', '0000726601', '0000792966', '0000879635', '0000920427', '0001071236', '0001098151', '0001275168', '0001436425', '0001472012', '0001521951', '0001737287', '0001754226', '0001795815', '0001979330', '0000765207', '0000835324', '0000854560', '0001516912', '0001710482', '0001847398', '0001294133', '0000906709', '0001801170', '0001819133', '0001691421', '0001826457', '0000810958', '0000714562', '0000944809', '0001410098', '0001441236', '0001466026', '0001356090', '0001835856', '0001227500', '0001818794', '0001830214', '0000706129', '0000744218', '0001133869', '0001404644', '0001718405', '0001863127', '0000850429', '0001528115', '0001562463', '0001563880', '0001649094', '0001681087', '0001253689', '0001468748', '0001501796', '0001689548', '0001710072', '0001750284', '0001776111', '0001873835', '0001907108', '0001626971')
HELPERS={**qoq.HELPERS,**cagr.HELPERS,
         "prepare_us_fundamental_qoq_margins_scope45.py":"6a72a7d5c00a5d671adcbab20af208f277daefac",
         "prepare_us_fundamental_cagr_scope46.py":"51b6466d0eb6c94f74d4828f5c9ffe7e979d40aa"}
HELPERS["prepare_us_fundamental_retained_original_context_scope52.py"]="099429af29f2bbb13f450227e1e48b9b59db8336"
HELPERS["prepare_us_fundamental_qoq_cagr_scope49.py"]="14158527d6f52b5f0b981a763e9f73f2948962c8"
LEDGER_PIN={"bytes":17724262,"git_blob":"f650817a462b2d11e586777cf65c69926b2678dc","sha256":"05383c48150459083e3512b64ad9348b3453319907f8de2e25337a74520fc82f"}
EXTENSION_LEASE=[8187354393,8187354745,8187355045]
ORIGINAL_ROSTER_PIN={"bytes":3408,"sha256":"740132023726e94da5bd9673dc3f088a0cc19caa4ef84c8114b3f0e9cbaed678","git_blob":"9945c47bcc226d4bdcdfb800d14396a3195dded1"}
PRIOR52_PIN={"bytes":32035,"sha256":"6b50d63502166af5061b1da1ef8f1532a0577ec77a61e4dc98c0a8bc57c5c942","git_blob":"c649085ba34abb62019ad9f03de93e4490e22feb"}
ORIGINAL_SCOPE={("0001410098","0001410098-26-000067"):4,("0001253689","0001628280-26-073389"):3,("0000906709","0001193125-26-458868"):3}
MATCH="retained_original_exact_fact_tuple_match"
CATALOG={"package_version":"cs227-us-qoq-cagr-scope53-1.0.0",
         "versions":[qoq.CATALOG,cagr.CATALOG],
         "metric_formula_version":"Retain the exact pinned implementation version on each row; package version identifies this cohort, not a changed formula.",
         "acceptance":"Original source-document authentication and independent QA are pending; no canonical eligibility, admission, or production claim. Native USD only. No valuation or forward/guidance without separately authorized inputs."}
def key(r):
    return (r["cik"],r["period_type"],r["period_end"],r["calculation"],r["metric"])
def merge_evidence(dst,src):
    for k,item in src.items():
        core.need(core.sha(item)==k,"evidence identity")
        core.need(k not in dst or dst[k]==item,"different payload under identical evidence ID")
        dst[k]=item
def check_slots(rows,aliases,original,cik,ev):
    core.need(len(rows)==34 and len({key(r) for r in rows})==34,"new slot conservation")
    core.need(len(aliases)==10 and len({(a["cik"],a["metric"],a["calculation"]) for a in aliases})==10,"one-year alias conservation")
    old=[r for r in original["rows"] if r["cik"]==cik]; keys={key(r) for r in old}
    core.need(not ({key(r) for r in rows}&keys),"existing metric collision")
    for r in rows:
        core.need(r["cik"]==cik and r["currency"]=="USD" and r["as_of"]==ASOF and not r["canonical_admitted"] and not r["canonical_eligible"] and r["original_filing_authentication"]=="pending","immutable review boundary")
        core.need(r["formula_version"] in (qoq.VERSION,cagr.VERSION),"formula version")
        core.need(set(r["input_ids"])<=set(ev),"witness references")
        core.need((r["status"]=="available" and core.finite(r["value"]) and r["unit"]=="ratio") or (r["status"] and r["status"]!="available" and r["value"] is None),"explicit held status / finite available")
    for a in aliases:
        core.need(a["cik"]==cik and a["calculation"]=="cagr_1y" and a["value"] is None and not a["canonical_admitted"],"alias not new numeric row")
        prior=[r for r in old if r["period_type"]=="annual" and r["calculation"]=="yoy" and r["metric"]==a["metric"]]
        core.need(len(prior)<=1 and a["source_row_sha256"]==(core.sha(prior[0]) if prior else None),"alias source fingerprint")
def flatten_roles(roles):
    """Stable named role/ordinal references, including shared revenue anchors."""
    core.need(isinstance(roles,dict) and bool(roles),"unavailable_role_map")
    out=[]
    for role,ids in sorted(roles.items()):
        core.need(isinstance(role,str) and bool(role),"invalid_role")
        if isinstance(ids,str):out.append((role,0,ids))
        else:
            core.need(isinstance(ids,list) and bool(ids) and all(isinstance(x,str) for x in ids),"invalid_role_chain")
            out.extend((role,i,x) for i,x in enumerate(ids))
    return out
def archive_status(fact,ledger):
    a=fact["accession"];r=ledger.get(a)
    if r is None:return {"status":"accession_not_listed_in_exact_retained_ledger"}
    expected=(fact["cik"],fact["form"],fact["filed"],a)
    if (r.get("cik"),r.get("form"),r.get("filing_date"),r.get("accession"))!=expected:return {"status":"ledger_identity_mismatch_held"}
    if r.get("status")!="archived":return {"status":"ledger_entry_not_archived","ledger_status":r.get("status")}
    keys=("raw_file","sha256","raw_bytes","archive_bytes","release_asset_sha256","release_asset_url","source")
    if not all(r.get(k) for k in keys):return {"status":"archive_pointer_incomplete_held"}
    if not all(re.fullmatch(r"[0-9a-f]{64}",r[k]) for k in ("sha256","release_asset_sha256")):return {"status":"archive_pointer_invalid_digest_held"}
    return {"status":"retained_archive_pointer_present_not_authenticated",**{k:r[k] for k in keys}}
def packetize(rows,evidence,ledger):
    """One document packet per exact CIK/accession, dedup raw facts but preserve role links.
    All source hashes are cache facts, not original byte claims; no candidate promoted.
    """
    docs={};per_slot=[];seen_slots=set()
    for r in rows:
        if r["status"]!="available":continue
        slot=key(r);core.need(slot not in seen_slots,"packet_duplicate_slot");seen_slots.add(slot)
        role_refs=flatten_roles(r["operand_roles"]);role_ids={x[2] for x in role_refs};all_ids=set(r["input_ids"])
        core.need(role_ids<=all_ids and all_ids and all_ids<=set(evidence),"packet_evidence_conservation")
        role_refs.extend(("observed_support",i,eid) for i,eid in enumerate(sorted(all_ids-role_ids)))
        needed=set();fact_hashes=set();bindings=0
        for role,idx,eid in role_refs:
            item=evidence[eid];core.need(core.sha(item)==eid and item["kind"]=="normalized_observation","packet_evidence_identity")
            p=item["payload"];core.need(p["unit"]=="USD" and p["inputs"],"packet_unit_inputs")
            for j,fact in enumerate(p["inputs"]):
                core.need(fact["cik"]==r["cik"] and fact["unit"]=="USD" and fact["filed"]<=ASOF and fact["form"] in ("10-K","10-Q") and re.fullmatch(r"[0-9]{10}-[0-9]{2}-[0-9]{6}",fact["accession"]) is not None,"packet_fact_source")
                core.need(core.finite(fact["value"]) and fact["start_date"] and fact["end_date"] and fact["start_date"]<=fact["end_date"],"packet_fact_duration")
                k=(fact["cik"],fact["accession"]);needed.add(k);fid=core.sha(fact);fact_hashes.add(fid)
                archived=archive_status(fact,ledger)
                d=docs.setdefault(k,dict(cik=k[0],accession=k[1],form=fact["form"],filed=fact["filed"],archive_review=archived,facts={}))
                core.need((d["form"],d["filed"],d["archive_review"])==(fact["form"],fact["filed"],archived),"packet_accession_conflict")
                f=d["facts"].setdefault(fid,{"fact_sha256":fid,"source_fact":fact,"role_bindings":[]})
                core.need(f["source_fact"]==fact,"packet_fact_hash_conflict")
                b=dict(metric_slot=list(slot),calculation_row_sha256=core.sha(r),role=role,role_ordinal=idx,evidence_id=eid,evidence_input_ordinal=j)
                core.need(b not in f["role_bindings"],"packet_duplicate_binding")
                f["role_bindings"].append(b);bindings+=1
        statuses=collections.Counter(docs[k]["archive_review"]["status"] for k in needed)
        per_slot.append(dict(metric_slot=list(slot),calculation_row_sha256=core.sha(r),unique_source_documents=len(needed),unique_raw_facts=len(fact_hashes),role_bindings=bindings,source_accessions=[list(k) for k in sorted(needed)],archive_status_counts=dict(statuses),all_retained_pointers_present=bool(needed) and statuses["retained_archive_pointer_present_not_authenticated"]==len(needed),original_filing_authentication="pending",canonical_eligible=False))
    out=[]
    for k,d in sorted(docs.items()):
        d=dict(d);d["facts"]=[d["facts"][fid] for fid in sorted(d["facts"])]
        d["unique_raw_facts"]=len(d["facts"]);d["role_binding_count"]=sum(len(f["role_bindings"]) for f in d["facts"])
        d["original_filing_authentication"]="pending";d["canonical_eligible"]=False
        out.append(d)
    core.need(sum(x["role_bindings"] for x in per_slot)==sum(x["role_binding_count"] for x in out),"packet_role_conservation")
    core.need(len(per_slot)==sum(r["status"]=="available" for r in rows),"packet_slot_conservation")
    return out,per_slot
def matched_value(witness):
    """Require all retained exact context occurrences to agree; never select one."""
    if witness["status"]!=MATCH:return None
    values={Decimal(x["numeric_value"]) for x in witness["occurrences"]}
    if len(values)!=1:return None
    value=next(iter(values));return value if value.is_finite() else None
def original_margin(n,d,reported):
    if n is None or d is None:return None,"held_original_operand_not_exact"
    if not n.is_finite() or not d.is_finite() or d<=0:return None,"held_original_nonpositive_or_invalid_denominator"
    with localcontext() as ctx:
        ctx.prec=50
        value=n/d
    if float(value)!=reported:return None,"held_original_margin_arithmetic_conflict"
    return str(value),"retained_original_exact_context_margin_arithmetic_match"
def original_packet_layer(out,panel_pins,originals,prior52,ledger,shards=None):
    """Only seven direct current-quarter margin rows with all original pointers."""
    core.need(core.pin(originals/"roster.json")==ORIGINAL_ROSTER_PIN,"original_roster_pin")
    roster=json.loads((originals/"roster.json").read_bytes());roster_by={(q["archive_ledger_entry"]["cik"],q["accession"]):q for q in roster}
    core.need(len(roster)==len(roster_by)==3 and set(roster_by)==set(ORIGINAL_SCOPE),"original_roster_scope")
    core.need(core.pin(prior52)==PRIOR52_PIN,"prior52_witness_pin")
    prior=json.loads(prior52.read_bytes());priorfacts={core.sha(x["expected_cached_input"]):x for x in prior["facts"]}
    core.need(len(priorfacts)==8 and prior["canonical_admitted"]==0,"prior52_witness_scope")
    target_docs={};target_slots=[]
    for p in panel_pins:
        path=out/p["path"];core.need(core.pin(path)=={k:p[k] for k in ("bytes","sha256","git_blob")},"generated_panel_pin")
        panel=json.loads(path.read_bytes());rows={key(x):x for x in panel["rows"]}
        for d in panel["original_document_review_packets"]:
            k=(d["cik"],d["accession"])
            if k in ORIGINAL_SCOPE:
                core.need(k not in target_docs and len(d["facts"])==ORIGINAL_SCOPE[k],"original_fact_denominator")
                target_docs[k]=(d,p)
        for slot in panel["available_slot_document_index"]:
            if not slot["all_retained_pointers_present"]:continue
            r=rows[tuple(slot["metric_slot"])]
            core.need(r["calculation"]=="margin" and r["period_type"]=="quarterly" and r["period_end"]=="2026-09-30" and len(slot["source_accessions"])==1 and tuple(slot["source_accessions"][0]) in ORIGINAL_SCOPE,"original_slot_scope")
            core.need(core.sha(r)==slot["calculation_row_sha256"] and r["status"]=="available" and not r["canonical_eligible"],"original_slot_pin")
            target_slots.append((r,slot,p,panel["evidence"]))
    core.need(set(target_docs)==set(ORIGINAL_SCOPE) and len(target_slots)==7,"original_target_denominator")
    witnesses={};docpins=[];stats=collections.Counter()
    for k,(d,p) in sorted(target_docs.items()):
        q=roster_by[k];a=k[1];r=ledger[a]
        core.need(r==q["archive_ledger_entry"] and r["status"]=="archived" and d["archive_review"]["status"]=="retained_archive_pointer_present_not_authenticated","source_document_archive_binding")
        b=(originals/(a+".txt.gz")).read_bytes()
        core.need(original52.pin(b)==q["member_pin"] and len(b)==r["archive_bytes"],"original_member_pin")
        if shards is not None:
            t=shards/(r["release_asset_sha256"]+".tar");core.need(original52.digest(t.read_bytes())==r["release_asset_sha256"],"original_tar_pin")
            with tarfile.open(t,"r") as tf:
                m=[x for x in tf.getmembers() if x.name==r["raw_file"]]
                core.need(len(m)==1 and tf.extractfile(m[0]).read()==b,"original_tar_exact_member")
        raw=gzip.decompress(b);core.need(original52.digest(raw)==r["sha256"] and len(raw)==r["raw_bytes"],"original_uncompressed_pin")
        try:root,meta=original52.parse_archive(raw,r);parse_error=None
        except (ValueError,original52.etree.XMLSyntaxError) as e:root=None;meta=None;parse_error=str(e)
        if k[0]=="0000906709" and meta is not None:
            core.need(prior["source"]["primary_document_sha256"]==meta["primary_document_sha256"] and prior["source"]["raw_sha256"]==meta["raw_sha256"] and prior["source_pin"]["raw_member_pin"]==q["member_pin"],"prior52_source_reuse_identity")
        dd=[]
        for fp in d["facts"]:
            fact=fp["source_fact"];fid=fp["fact_sha256"]
            core.need(core.sha(fact)==fid and (fact["cik"],fact["accession"],fact["form"],fact["filed"])==(k[0],a,d["form"],d["filed"]),"original_expected_tuple_binding")
            reuse=False
            if parse_error:z=dict(status="held_original_parse",occurrences=[],reason=parse_error,canonical_eligible=False)
            elif k[0]=="0000906709" and fid in priorfacts:
                old=priorfacts[fid];core.need(old["expected_cached_input"]==fact and old["status"]==MATCH,"prior52_fact_reuse_pin")
                z={x:old[x] for x in ("status","expected_value","occurrences","unsupported_same_key_occurrences","excluded_context_counts","canonical_eligible")}
                reuse=True
            else:
                try:z=original52.fact_matches(root,fact)
                except (ValueError,ArithmeticError) as e:z=dict(status="held_original_context_validation",occurrences=[],reason=str(e),canonical_eligible=False)
            core.need(fid not in witnesses,"original_duplicate_fact")
            witnesses[fid]=z;stats[z["status"]]+=1;stats["source_occurrences"]+=len(z["occurrences"]);stats["prior52_reused_facts"]+=int(reuse);stats["newly_checked_original_facts"]+=int(not reuse)
            dd.append(dict(fact_sha256=fid,expected_cached_input=fact,role_bindings=fp["role_bindings"],prior52_reused=reuse,**z))
        docpins.append(core.write(out/(PREFIX+"original-context-"+k[0]+".json"),dict(schema_version=1,catalog_version=CATALOG["package_version"],source=meta,parse_error=parse_error,accession=a,cik=k[0],archive_ledger_entry=r,raw_member_pin=q["member_pin"],prior52_source_pin=PRIOR52_PIN if k[0]=="0000906709" else None,panel_pin={x:p[x] for x in ("path","bytes","sha256","git_blob")},facts=dd,statement_placement_independent_review="pending",canonical_admitted=0)))
    core.need(len(witnesses)==10,"original_witness_denominator")
    slot_out=[]
    for r,slot,p,ev in target_slots:
        roles=r["operand_roles"];core.need(set(roles)=={"numerator","revenue_denominator"},"original_direct_margin_roles")
        def operand(eid):
            e=ev[eid];core.need(core.sha(e)==eid and e["kind"]=="normalized_observation" and len(e["payload"]["inputs"])==1,"original_margin_operand_direct")
            f=e["payload"]["inputs"][0];core.need((f["start_date"],f["end_date"])==(r["start_date"],r["end_date"]) and f["unit"]=="USD","original_margin_same_duration_unit")
            fid=core.sha(f);core.need(fid in witnesses,"original_margin_witness_present")
            return fid,matched_value(witnesses[fid])
        ni,n=operand(roles["numerator"]);di,d=operand(roles["revenue_denominator"])
        supported={core.sha(f) for eid in r["input_ids"] for f in ev[eid]["payload"]["inputs"]}
        core.need(supported<=(set(witnesses)),"original_support_witness_presence")
        if any(matched_value(witnesses[fid]) is None for fid in supported):value,state=None,"held_original_operand_not_exact"
        else:value,state=original_margin(n,d,r["value"])
        stats[state]+=1
        slot_out.append(dict(metric_slot=list(key(r)),calculation_row_sha256=core.sha(r),panel_pin={x:p[x] for x in ("path","bytes","sha256","git_blob")},original_fact_hashes=sorted(supported),numerator_fact_sha256=ni,revenue_denominator_fact_sha256=di,numerator_original_value=str(n) if n is not None else None,revenue_original_value=str(d) if d is not None else None,original_recomputed_decimal_ratio=value,cache_review_candidate_ratio=r["value"],status=state,prior_outer_status=r["status"],independent_review="pending",canonical_eligible=False,canonical_admitted=False))
    core.need(len(slot_out)==7,"original_slot_conservation")
    roster_output=out/(PREFIX+"original-roster.json");roster_output.write_bytes((originals/"roster.json").read_bytes());core.need(core.pin(roster_output)==ORIGINAL_ROSTER_PIN,"original_roster_output_pin")
    receipt=core.write(out/(PREFIX+"original-margin-witness-receipt.json"),dict(schema_version=1,extension_lease=EXTENSION_LEASE,original_roster_pin=ORIGINAL_ROSTER_PIN,prior52_pin=PRIOR52_PIN,document_count=len(docpins),fact_denominator=10,margin_slot_denominator=7,counts=dict(stats),documents=docpins,slots=slot_out,independent_original_statement_scope_review="pending",canonical_admitted=0,limitations=["source XML tuple match and arithmetic only; not independent verification of displayed statement placement, consolidated/parent scope or production eligibility","one previously verified NKTR revenue tuple reused; distinct new margin metric roles and new income operands","exact raw member and primary-document byte SHA; individual element hashes are deterministic serialized elements, not raw XML slices","outer metric candidates unchanged"]))
    return dict(receipt=receipt,roster=dict(path=roster_output.name,**ORIGINAL_ROSTER_PIN),documents=docpins,counts=dict(stats),original_source_review_slots=7)

def build(statements,cache,previous,ledger_path,originals,prior52,out,shards=None):
    core.need(core.pin(ledger_path)==LEDGER_PIN,"archive_ledger_pin")
    with gzip.open(ledger_path,"rt") as f:ledger=json.load(f)
    core.need(len(ledger)==197749 and sum(x.get("status")=="archived" for x in ledger.values())==197579,"archive_ledger_denominator")
    for name,sha in HELPERS.items():
        mod=importlib.import_module(name[:-3])
        core.need(core.pin(Path(mod.__file__))["git_blob"]==sha,"helper drift:"+name)
    path=previous/(cursor.PREFIX+"receipt.json");pp=core.pin(path)
    core.need(pp["sha256"]==qoq.RECEIPT_SHA==cagr.RECEIPT_SHA and pp["git_blob"]==qoq.RECEIPT_BLOB==cagr.RECEIPT_BLOB,"prior receipt drift")
    rec=json.loads(path.read_bytes())
    order=tuple(x["cik"] for x in rec["review_prioritization"]["candidate_order"])
    core.need(len(order)==207 and len(set(order))==207 and order[RANKS[0]-1:RANKS[1]]==SCOPE and len(SCOPE)==len(set(SCOPE))==63,"rank scope drift")
    core.need(not(set(SCOPE)&set(qoq.SCOPE+cagr.SCOPE+prior49.SCOPE+order[:144])),"prior ranked scope overlap")
    units,desc,source_pins,prior_pins,_=cursor.read_scope(statements)
    core.need(rec["source_receipt_pins"]==source_pins and rec["prior_metric_receipt_pins"]==prior_pins,"source receipt lineage")
    ui={x["cik"]:x for x in units};roster={x["cik"]:x for x in rec["issuer_review_roster"]};panels={x["path"]:x for x in rec["cohorts"]}
    core.need(not out.exists(),"immutable output exists");out.mkdir()
    status=collections.Counter();by=collections.Counter();aliases=collections.Counter();bycalc=collections.Counter();holds=collections.Counter();outputs=[];refs=0;recomputed=0;issuers=set();unique_evidence=0;scope_keys=set();packet_docs=set();packet_stats=collections.Counter();archive_statuses=collections.Counter()
    for i in range(0,len(SCOPE),4):
        result=[];alias=[];evidence={};sources={}
        for cik in SCOPE[i:i+4]:
            unit=ui[cik];u,raw,src=cursor.prior.authenticated_unit(statements,cache,unit,desc[unit["cohort"]])
            core.need(src==roster[cik]["source"],"exact prior source record")
            d=panels[roster[cik]["panel"]];p=previous/d["path"];pin=core.pin(p)
            core.need(pin=={k:d[k] for k in ("bytes","sha256","git_blob")},"prior panel drift")
            orig=json.loads(p.read_bytes());core.need(orig["source_units"][cik]==src,"prior panel source")
            qr,qe=qoq.issuer(cik,u,raw);cr,ce=cagr.issuer(cik,u,raw)
            qn,qk=qoq.verify(cik,qr,qe,raw);cn,ck=cagr.verify(cik,cr,ce,raw)
            refs+=qn+cn;recomputed+=qk+ck
            core.need(len(qr)==14 and len(cr)==20,"per family denominator")
            ar=cagr.alias_rows(cik,orig,d["path"],pin)
            es={};merge_evidence(es,qe);merge_evidence(es,ce)
            rr=qr+cr;check_slots(rr,ar,orig,cik,es)
            core.need(not(scope_keys&{key(r) for r in rr}),"cross-cohort duplicate")
            scope_keys.update(key(r) for r in rr)
            aliases.update(a["status"] for a in ar)
            for r in rr:
                state=r["status"];status[state]+=1
                by[r["period_type"]+":"+r["calculation"]+":"+r["metric"]+":"+state]+=1
                bycalc[r["calculation"]+":"+state]+=1
                if state=="available":issuers.add(cik)
                else:holds[state]+=1
            result+=rr;alias+=ar;merge_evidence(evidence,es);sources[cik]={**src,"prior_panel":d["path"],"prior_panel_pin":pin,"name":raw["entity_name"]}
        unique_evidence+=len(evidence)
        docs,slots=packetize(result,evidence,ledger)
        new_keys={(d["cik"],d["accession"]) for d in docs};core.need(not(packet_docs&new_keys),"packet_doc_scope_overlap");packet_docs.update(new_keys)
        archive_statuses.update(d["archive_review"]["status"] for d in docs)
        packet_stats["unique_raw_facts"]+=sum(d["unique_raw_facts"] for d in docs)
        packet_stats["role_bindings"]+=sum(d["role_binding_count"] for d in docs)
        packet_stats["available_slots_with_all_retained_pointers"]+=sum(x["all_retained_pointers_present"] for x in slots)
        packet_stats["available_slots_packetized"]+=len(slots)
        name=PREFIX+f"{i//4+1:02d}.json"
        coverage=dict(slots=len(result),status_counts=dict(collections.Counter(r["status"] for r in result)),one_year_aliases=len(alias),alias_status_counts=dict(collections.Counter(a["status"] for a in alias)),canonical_admitted=0)
        outputs.append({**core.write(out/name,dict(schema_version=1,status="candidate_for_independent_review_not_production",as_of=ASOF,source_revision=cursor.SOURCE,catalog=CATALOG,rows=result,one_year_aliases=alias,evidence=evidence,source_units=sources,original_document_review_packets=docs,available_slot_document_index=slots,coverage=coverage)),"ciks":list(sources),"coverage":coverage})
    core.need(sum(status.values())==len(scope_keys)==2142 and sum(aliases.values())==630 and recomputed==status["available"],"global denominator/arithmetic replay")
    original_support=original_packet_layer(out,outputs,originals,prior52,ledger,shards)
    return core.write(out/(PREFIX+"receipt.json"),dict(schema_version=1,catalog=CATALOG,as_of=ASOF,preparation_date="2026-12-29",parent=PARENT,source_main=MAIN,registry=REGISTRY,source_revision=cursor.SOURCE,companyfacts_tree=cursor.COMPANYFACTS_TREE,filed_statements_tree=cursor.FILED_STATEMENTS_TREE,lease_comments=LEASE,prior_receipt_pin=pp,helper_git_pins=HELPERS,helper_blob_reproduction="If an inherited helper is absent from checkout, fetch exact public Git blob by SHA, decode base64, verify Git blob SHA, import via PYTHONPATH; never substitute latest",source_receipt_pins=source_pins,archive_ledger_pin=LEDGER_PIN,archive_ledger_records=197749,archive_ledger_archived=197579,original_document_packet_count=len(packet_docs),original_document_archive_status_counts=dict(archive_statuses),original_document_packet_stats=dict(packet_stats),scope_ciks=list(SCOPE),scope_ranks=list(RANKS),candidate_issuer_denominator=63,approved_us_denominator=None,metric_slot_denominator=2142,one_year_alias_denominator=630,one_year_alias_status_counts=dict(aliases),status_counts=dict(status),metric_status_counts=dict(by),calculation_status_counts=dict(bycalc),held_reasons=dict(holds),issuers_with_any_candidate=len(issuers),exact_raw_evidence_family_items=refs,unique_evidence_items=unique_evidence,recomputed_available_rows=recomputed,original_filing_authentications=0,retained_original_margin_witness_layer=original_support,structural_rejects=0,canonical_admitted=0,estimate_rows=0,valuation_rows=0,remaining_ranked_nonoverlap_ciks=len(order)-RANKS[1],cohorts=outputs))
if __name__=="__main__":
    p=argparse.ArgumentParser()
    for k in ("statements","cache","previous","ledger","originals","prior52","output"):p.add_argument("--"+k,type=Path,required=True)
    p.add_argument("--shards",type=Path)
    a=p.parse_args();print(build(a.statements,a.cache,a.previous,a.ledger,a.originals,a.prior52,a.output,a.shards))
