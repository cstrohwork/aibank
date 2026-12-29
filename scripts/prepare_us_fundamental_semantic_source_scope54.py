#!/usr/bin/env python3
"""#227 scope54: original-statement semantic corrections, not canonical admission.
Conflicting generic revenue/FCF slots remain held. Cache-only source role preparation.
"""
import argparse,collections,gzip,json,tarfile
from decimal import Decimal,localcontext
from pathlib import Path
import prepare_us_fundamental_retained_original_context_scope52 as original

VERSION="cs227-us-statement-semantic-scope54-1.0.0"
PREFIX="2026-12-29-us-semantic-source-scope54-"
MAIN="672d60cf653ad2419c5bc50b629730705d2e4d82"
REGISTRY="91c802a4215e35ad7ae70f23bd135992a75288af"
PARENT="0b8306c582d5026d24f25ad87b051360e1f2c734"
PARENT_TREE="130ef79c53298b696bd4b0a99137e80724a65e0a"
LEASE=[8189017451,8189017814,8189018351]
LEAD_DECISION=8187582743
HELPER="099429af29f2bbb13f450227e1e48b9b59db8336"
LEDGER=("f650817a462b2d11e586777cf65c69926b2678dc","05383c48150459083e3512b64ad9348b3453319907f8de2e25337a74520fc82f")
ROSTER="4d0d56ca9755f7954bc23e80faa9c98fb8184354c7a6b6aaee2d66e7ca91aae7"
PRIOR_RECEIPT=("085a7851840f257cc4c6b200ef478d96a88332c6","2a34610dd5b19e623dc151b09f9158d7746bdcb6a592fc6f2282f4a758093da2")
SOURCES={
 "0000720858":dict(accession="0000720858-26-000036",prior=("4ac27391b562c1c63b12b576dc3c1893799db7d2","39820f13cf7e0ed92184d33891095543a478382e1473128fc9edc9737fbd7b07"),slots=5),
 "0001496443":dict(accession="0001683168-26-008453",prior=("0638d9b175d5d340bb64822ffe3a14b0b99c7fbd","c31737fbfe9b8b45e842b996676b411fc0d7f4816f2e4b7cfe873fbc0016db20"),slots=7)}
PERIODS=[("quarterly","2026-07-01","2026-09-30"),("quarterly","2025-07-01","2025-09-30"),("nine_month_ytd","2026-01-01","2026-09-30"),("nine_month_ytd","2025-01-01","2025-09-30")]
TABLES={
 "itic_operations":dict(sha="1b89a607d579a04a02aa6b91edb73f16e6bcb3d22bc6251d44eb95719beced1e",caption="Consolidated Statements of Operations"),
 "itic_contract_note":dict(sha="0e718fc7c9d4527a928309a74f1df35c91bb055b664b9e38b44d9534ef1e735c",caption=None),
 "pays_cashflow":dict(sha="ef656c4e7fb2bce353c4c9f2311ae2fc857476c4e5769ce805925a4fd5049123",caption="CONDENSED CONSOLIDATED STATEMENTS OF CASH FLOWS")}
# Semantic roles are pinned to exact displayed statement rows and same-filing durations.
ITIC={
 "reported_consolidated_total_revenues":("itic_operations","Total Revenues","Revenues",[f"f-{i}" for i in range(133,137)],False),
 "reported_consolidated_net_income":("itic_operations","Net Income","NetIncomeLoss",[f"f-{i}" for i in range(170,174)],False),
 "contract_with_customer_revenue_note_subset":("itic_contract_note","Total revenue from contracts with customers","RevenueFromContractWithCustomerExcludingAssessedTax",[f"f-{i}" for i in range(1191,1195)],True)}
PAYS={
 "reported_operating_cash_flow":("pays_cashflow","Net cash provided by operating activities","NetCashProvidedByUsedInOperatingActivities",[f"Fact{i:06d}" for i in (610,611)],True),
 "reported_customer_card_funding_change":("pays_cashflow","Customer card funding","IncreaseDecreaseInContractWithCustomerLiability",[f"Fact{i:06d}" for i in (607,608)],False),
 "reported_ppe_purchase_payments":("pays_cashflow","Purchase of fixed assets","PaymentsToAcquirePropertyPlantAndEquipment",[f"Fact{i:06d}" for i in (616,617)],True),
 "reported_software_development_payments":("pays_cashflow","Capitalization of internally developed software","PaymentsToDevelopSoftware",[f"Fact{i:06d}" for i in (619,620)],False),
 "reported_intangible_asset_purchase_payments":("pays_cashflow","Purchase of intangible assets","PaymentsToAcquireIntangibleAssets",[f"Fact{i:06d}" for i in (622,623)],False)}
CATALOG={
 "version":VERSION,"source_type":"actual_reported_source_not_estimate",
 "scope":"same original statement context only; no promotion of earlier mixed-vintage metrics",
 "itic_revenue":"us-gaap:Revenues from displayed consolidated operations total, not contract-customer revenue subset; includes premiums, fees, services and investment results; insurer-specific comparability",
 "itic_growth":"current consolidated total revenues / prior same-duration consolidated total revenues - 1; current filing comparatives, no lookahead; denominator >0 and current >=0",
 "itic_margin":"reported consolidated net income / reported consolidated total revenues; not parent EPS, cross-industry or operating margin claim",
 "pays_definition":"reported CFO retained unmodified; signed customer-card funding line separate. Specified cash outflow sums use positive payment concepts; CFO less listed payments or funding line are arithmetic sensitivities, NOT comprehensive FCF, unrestricted/distributable cash or valuation inputs",
 "formulas":{
  "reported_consolidated_revenue_yoy":"total_current / total_prior - 1",
  "reported_consolidated_net_income_margin":"net_income / total_revenues",
  "specified_capital_cash_payments":"ppe + software + intangible",
  "reported_cfo_less_ppe_payments":"reported_cfo - ppe",
  "reported_cfo_less_specified_capital_cash_payments":"reported_cfo - (ppe + software + intangible)",
  "reported_cfo_less_customer_card_funding_line_sensitivity":"reported_cfo - signed_customer_card_funding_change"},
 "prohibitions":"no generic contract revenue substitution, no FCF multiples, no TTM annualization, no estimates, no forecast, no admission"}
need=original.need
MATCH="retained_original_exact_fact_tuple_match"
XHTML="{http://www.w3.org/1999/xhtml}"

def pin_match(b,expected):
    p=original.pin(b);need((p["git_blob"],p["sha256"])==expected,"exact_input_pin");return p
def text(el):return " ".join(" ".join(el.itertext()).split())
def facts_key(f):return (f["cik"],f["accession"],f["tag"],f["start_date"],f["end_date"],f["unit"],Decimal(str(f["value"])))
def preceding(table):
    vals=[]
    for an in (table,table.getparent()):
        vals.extend(text(z) for z in [z for z in an.itersiblings(preceding=True) if isinstance(z.tag,str)][:8])
    return vals
def exact_placement(root,node,spec,label):
    table=next((a for a in node.iterancestors() if a.tag==XHTML+"table"),None)
    tr=next((a for a in node.iterancestors() if a.tag==XHTML+"tr"),None)
    need(table is not None and tr is not None and len(tr)>0 and tr[0].tag==XHTML+"td","displayed_statement_table_row")
    need(text(tr[0])==label,"displayed_statement_label")
    digest=original.digest(original.etree.tostring(table,encoding="utf-8",with_tail=False))
    need(digest==spec["sha"],"displayed_statement_table_pin")
    headings=preceding(table)
    need(spec["caption"] is None or spec["caption"] in headings,"statement_caption")
    need(not any(a.tag==f"{{{original.IX}}}hidden" for a in node.iterancestors()),"displayed_fact_hidden")
    return dict(row_label=label,table_serialized_sha256=digest,statement_caption=spec["caption"],row_serialized_sha256=original.digest(original.etree.tostring(tr,encoding="utf-8",with_tail=False)),table_locator=root.getroottree().getpath(table),displayed_fact_id=node.get("id"))

def observe(root,meta,role,definition,period,i,priorfacts):
    table,label,tag,ids,reuse=definition;fid=ids[i]
    nodes=root.xpath("//*[@id=$id]",id=fid);need(len(nodes)==1 and nodes[0].tag==f"{{{original.IX}}}nonFraction","display_fact_unique")
    n=nodes[0];ns,local=original.qname(n,n.get("name"));need(local==tag and ns.startswith("http://fasb.org/us-gaap/"),"expected_statement_concept")
    contexts=original.id_map(root.iter(f"{{{original.XBRLI}}}context"));units=original.id_map(root.iter(f"{{{original.XBRLI}}}unit"))
    gr,start,end=period
    need(original.context(contexts[n.get("contextRef")])==(meta["cik"],start,end),"expected_statement_context")
    need(original.unit(units[n.get("unitRef")])==(original.ISO,"USD"),"expected_statement_currency")
    placement=exact_placement(root,n,TABLES[table],label)
    value=original.decimal_ix(n)[0]
    fact=dict(taxonomy="us-gaap",tag=tag,unit="USD",cik=meta["cik"],start_date=start,end_date=end,value=str(value),accession=meta["accession"],form=meta["form"],filed=meta["official_filing_date"])
    witnesses=original.fact_matches(root,fact)
    exact=witnesses["status"]==MATCH and fid in {x["fact_id"] for x in witnesses["occurrences"]}
    prior_match=[x for x in priorfacts if facts_key(x["expected_cached_input"])==facts_key(fact)]
    if reuse:
        need(len(prior_match)==1 and prior_match[0]["status"]==MATCH,"prior_exact_fact_reuse")
        need(prior_match[0]["occurrences"]==witnesses["occurrences"],"prior_occurrence_identity")
    else:need(not prior_match,"new_fact_scope_overlap")
    out=dict(role=role,period_type=gr,source_fact=fact,placement=placement,original_fact_witness=witnesses,prior_fact_evidence_id=prior_match[0]["evidence_id"] if reuse else None,prior_source_fact_reused=reuse,status="source_exact_for_review" if exact else "held_original_context_ambiguity",value=str(value) if exact else None,canonical_eligible=False,canonical_admitted=False)
    return dict(observation_id=original.sha(out),**out)

ROLE_KEYS={
 "reported_consolidated_revenue_yoy":{"current":"reported_consolidated_total_revenues","prior":"reported_consolidated_total_revenues"},
 "reported_consolidated_net_income_margin":{"net_income":"reported_consolidated_net_income","total_revenue":"reported_consolidated_total_revenues"},
 "specified_capital_cash_payments":{"ppe":"reported_ppe_purchase_payments","software":"reported_software_development_payments","intangible":"reported_intangible_asset_purchase_payments"},
 "reported_cfo_less_ppe_payments":{"cfo":"reported_operating_cash_flow","ppe":"reported_ppe_purchase_payments"},
 "reported_cfo_less_specified_capital_cash_payments":{"cfo":"reported_operating_cash_flow","ppe":"reported_ppe_purchase_payments","software":"reported_software_development_payments","intangible":"reported_intangible_asset_purchase_payments"},
 "reported_cfo_less_customer_card_funding_line_sensitivity":{"cfo":"reported_operating_cash_flow","funding":"reported_customer_card_funding_change"}}

def derive(name,inputs,period):
    need(name in ROLE_KEYS and {k:v["role"] for k,v in inputs.items()}==ROLE_KEYS[name],"metric_operand_roles")
    need(all(v["period_type"]==period[0] for v in inputs.values()),"metric_period_type")
    need(all(not v["canonical_eligible"] and not v["canonical_admitted"] and ((v["status"]=="source_exact_for_review")== (v["value"] is not None)) for v in inputs.values()),"metric_operand_status")
    values={k:Decimal(v["value"]) if v["value"] is not None else None for k,v in inputs.items()}
    gr,start,end=period
    need(all(v["source_fact"]["unit"]=="USD" for v in inputs.values()),"metric_currency")
    need(all(v["source_fact"]["start_date"]==start and v["source_fact"]["end_date"]==end for k,v in inputs.items() if k!="prior"),"metric_period")
    if "prior" in inputs:
        p=inputs["prior"]["source_fact"]
        need((p["start_date"],p["end_date"])==(str(int(start[:4])-1)+start[4:],str(int(end[:4])-1)+end[4:]),"same_fiscal_duration_prior")
    status="source_exact_for_review";val=None
    with localcontext() as ctx:
        ctx.prec=50
        if any(v is None for v in values.values()):status="held_source_operand"
        elif any(not v.is_finite() for v in values.values()):status="held_nonfinite"
        elif name=="reported_consolidated_revenue_yoy":
            c,p=values["current"],values["prior"]
            if p<=0 or c<0:status="held_nonpositive_or_sign_change_growth_basis"
            else:val=c/p-1
        elif name=="reported_consolidated_net_income_margin":
            if values["total_revenue"]<=0:status="held_nonpositive_revenue"
            else:val=values["net_income"]/values["total_revenue"]
        else:
            if any(values[k]<0 for k in ("ppe","software","intangible") if k in values):status="held_payment_sign"
            elif name=="specified_capital_cash_payments":val=values["ppe"]+values["software"]+values["intangible"]
            elif name=="reported_cfo_less_ppe_payments":val=values["cfo"]-values["ppe"]
            elif name=="reported_cfo_less_specified_capital_cash_payments":val=values["cfo"]-values["ppe"]-values["software"]-values["intangible"]
            elif name=="reported_cfo_less_customer_card_funding_line_sensitivity":val=values["cfo"]-values["funding"]
            else:raise ValueError("unknown_formula")
    first=next(iter(inputs.values()))["source_fact"]
    need(all((x["source_fact"]["accession"],x["source_fact"]["cik"],x["source_fact"]["filed"])==(first["accession"],first["cik"],first["filed"]) for x in inputs.values()),"same_filing_vintage")
    return dict(cik=first["cik"],metric=name,period_type=gr,period_start=start,period_end=end,currency="USD",unit="ratio" if name.endswith(("yoy","margin")) else "USD",value=str(val) if val is not None else None,status=status,formula_version=VERSION,formula=CATALOG["formulas"][name],source_accession=first["accession"],source_filing_date=first["filed"],source_type="actual_source_derived_nonproduction",operand_ids={k:v["observation_id"] for k,v in inputs.items()},independent_review="pending",canonical_eligible=False,canonical_admitted=False,valuation_eligible=False)

def build(inp,prior_dir,ledger_path,out,shards=None):
    need(not out.exists(),"immutable_output_exists")
    need(original.pin(Path(original.__file__).read_bytes())["git_blob"]==HELPER,"helper_pin")
    lp=pin_match(ledger_path.read_bytes(),LEDGER);l=json.loads(gzip.decompress(ledger_path.read_bytes()))
    need(len(l)==197749 and sum(r["status"]=="archived" for r in l.values())==197579,"ledger_denominator")
    rb=(inp/"roster.json").read_bytes();need(original.digest(rb)==ROSTER,"roster_pin")
    ro={q["cik"]:q for q in json.loads(rb)}
    rec_path=prior_dir/(original.PREFIX+"receipt.json");rec_pin=pin_match(rec_path.read_bytes(),PRIOR_RECEIPT)
    out.mkdir();counts=collections.Counter();pins=[]
    for cik,d in SOURCES.items():
        a=d["accession"];q=ro[cik];r=l[a];need(q["accession"]==a and q["archive_ledger_entry"]==r and r["status"]=="archived","exact_archive_entry")
        b=(inp/(a+".txt.gz")).read_bytes();need(original.pin(b)==q["raw_member_pin"] and len(b)==r["archive_bytes"],"raw_member_pin")
        if shards:
            p=shards/(r["release_asset_sha256"]+".tar");need(original.digest(p.read_bytes())==r["release_asset_sha256"],"raw_shard_pin")
            with tarfile.open(p,"r:") as t:
                m=[m for m in t.getmembers() if m.name==r["raw_file"]];need(len(m)==1 and t.extractfile(m[0]).read()==b,"raw_member_exact")
        root,meta=original.parse_archive(gzip.decompress(b),r)
        pp=prior_dir/(original.PREFIX+cik+".json");pb=pp.read_bytes();prior_pin=pin_match(pb,d["prior"]);prior=json.loads(pb)
        need(prior["source"]==meta and prior["source_pin"]["raw_member_pin"]==q["raw_member_pin"] and prior["canonical_admitted"]==0,"prior_source_identity")
        need(len(prior["candidate_slots"])==d["slots"] and all(not s["canonical_eligible"] and not s["full_original_source_review_complete"] and len(s["remaining_accessions"])==4 for s in prior["candidate_slots"]),"prior_outer_hold_preservation")
        defs,periods=(ITIC,PERIODS) if cik=="0000720858" else (PAYS,PERIODS[2:])
        obs={role:[observe(root,meta,role,spec,p,i,prior["facts"]) for i,p in enumerate(periods)] for role,spec in defs.items()}
        facts=[f for v in obs.values() for f in v];need(len({f["observation_id"] for f in facts})==len(facts),"observation_unique")
        metrics=[];diagnostics=[]
        if cik=="0000720858":
            total=obs["reported_consolidated_total_revenues"];net=obs["reported_consolidated_net_income"];subset=obs["contract_with_customer_revenue_note_subset"]
            for i,p in enumerate(periods):
                v=[total[i]["value"],subset[i]["value"]]
                delta=str(Decimal(v[0])-Decimal(v[1])) if all(x is not None for x in v) else None
                diagnostics.append(dict(period_type=p[0],period_start=p[1],period_end=p[2],consolidated_total_observation_id=total[i]["observation_id"],contract_subset_observation_id=subset[i]["observation_id"],arithmetic_total_less_subset_usd=delta,limitation="difference only, not a separate reported income concept; old subset must not be substituted for total"))
                metrics.append(derive("reported_consolidated_net_income_margin",{"net_income":net[i],"total_revenue":total[i]},p))
            for i in (0,2):metrics.append(derive("reported_consolidated_revenue_yoy",{"current":total[i],"prior":total[i+1]},periods[i]))
        else:
            for i,p in enumerate(periods):
                vals={k:obs[v][i] for k,v in {"cfo":"reported_operating_cash_flow","funding":"reported_customer_card_funding_change","ppe":"reported_ppe_purchase_payments","software":"reported_software_development_payments","intangible":"reported_intangible_asset_purchase_payments"}.items()}
                for name,keys in (("specified_capital_cash_payments",("ppe","software","intangible")),("reported_cfo_less_ppe_payments",("cfo","ppe")),("reported_cfo_less_specified_capital_cash_payments",("cfo","ppe","software","intangible")),("reported_cfo_less_customer_card_funding_line_sensitivity",("cfo","funding"))):
                    metrics.append(derive(name,{k:vals[k] for k in keys},p))
        need(len(metrics)==(6 if cik=="0000720858" else 8) and len({(x["metric"],x["period_type"],x["period_end"]) for x in metrics})==len(metrics),"derived_slot_denominator")
        for f in facts:
            counts["source_fact_denominator"]+=1;counts["source_fact_"+f["status"]]+=1;counts["reused_prior_fact" if f["prior_source_fact_reused"] else "new_source_fact"]+=1
            counts["original_occurrences"]+=len(f["original_fact_witness"]["occurrences"])
        for m in metrics:counts["metric_denominator"]+=1;counts["metric_"+m["status"]]+=1
        counts["preserved_prior_held_slots"]+=len(prior["candidate_slots"])
        pins.append(original.write(out/(PREFIX+cik+".json"),dict(schema_version=1,catalog=CATALOG,source=meta,archive_member_pin=q["raw_member_pin"],prior_source_witness_pin=prior_pin,source_facts=facts,derived_rows=metrics,scope_diagnostics=diagnostics,prior_held_slots=prior["candidate_slots"],prior_outer_status_unchanged=True,independent_review="pending",canonical_admitted=0)))
    need(counts["source_fact_denominator"]==22 and counts["reused_prior_fact"]==8 and counts["new_source_fact"]==14 and counts["metric_denominator"]==14 and counts["preserved_prior_held_slots"]==12,"scope_conservation")
    return original.write(out/(PREFIX+"receipt.json"),dict(schema_version=1,version=VERSION,main=MAIN,registry=REGISTRY,parent=PARENT,lease=LEASE,lead_semantic_decision=LEAD_DECISION,source_ledger_pin=lp,source_roster_pin=original.pin(rb),prior_receipt_pin=rec_pin,helper_git=HELPER,counts=dict(counts),panels=pins,scope_ciks=list(SOURCES),source_documents=2,canonical_admitted=0,production_rows=0,approved_us_denominator=None,remaining_prior_held_slots=12,limitations=["Source-based explicit proposed roles only; prior generic/revenue/FCF and mixed-vintage rows never overwritten or promoted.","Two exact 10-Q sources; original source availability for four other accessions per prior held slot unchanged.", "Insurer consolidated revenue and PAYS funding/defined payments require explicit scope; independent #84 and Core QA adoption pending. No valuation or forward estimates."]))
if __name__=="__main__":
    p=argparse.ArgumentParser()
    for k in ("input","prior","ledger","output"):p.add_argument("--"+k,type=Path,required=True)
    p.add_argument("--shards",type=Path)
    a=p.parse_args();print(build(a.input,a.prior,a.ledger,a.output,a.shards))
