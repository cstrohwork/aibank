#!/usr/bin/env python3
"""Read-only retained CNMV local identity/portfolio-level value pointer QA. No network or canonical write."""
import argparse, collections as C, hashlib, io, json, re, zipfile
from decimal import Decimal as D
from pathlib import Path
from xml.etree import ElementTree as ET

ART="58cb10aef36c8762b915209e07ce3641c4b6fb96e67976bd479204e1037657e6"
RAW="18ebb0f5e9d05f4adc5ee1064f6c242ba2b7e8d3079c67a1626c31ffd5d94070"
MAN="7b513f19b536fb7bfca2762b26591608366ffe04b47d1ab675563f9fe2e6c335"
DATE="2026-06-30"
NULL=("shares","reported_quantity","reported_nominal_amount","reported_share_class","ownership_denominator_shares","pct_portfolio","reported_holding_pct","effective_or_transaction_date","trade_date","original_public_filing_date","latest_position_specific_amendment_date","ultimate_parent_id")
SCOPES={"US0378331005":"AAPL","US67066G1040":"NVDA","US49271V1008":"KDP","US78409V1044":"SPGI"}
def need(ok, message):
    if not ok: raise ValueError(message)
def sha(b): return hashlib.sha256(b).hexdigest()
def v(e,k): return (e.findtext(k) or "").strip()
def key(e,c): return v(e,"Tipo"),v(e,"NumeroRegistro"),v(c,"NumeroCompartimento")
def isin(s):
    if not re.fullmatch(r"[A-Z]{2}[A-Z0-9]{9}[0-9]",s or ""):return False
    digits="".join(str(ord(x)-55) if x.isalpha() else x for x in s)
    return sum(sum(divmod(int(x)*(2 if i%2 else 1),10)) for i,x in enumerate(digits[::-1]))%10==0
def rowfile(z,path):
    with z.open(path) as f:
        for b in f: yield json.loads(b)
def groups(z,name):
    x=ET.fromstring(z.read(name));need(v(x,"FechaDatos")=="202606","raw report month")
    for e in x.findall("Entidad"):
        for c in e.findall("Compartimento"):yield e,c
def count(xs): return dict(sorted(C.Counter(xs).items()))
def reason(row,reg,nav,classes,manager_variants,fund_portfolios,mgr_holding,fund_holding,dups):
    k=tuple(row["source_portfolio_key"]); i=row["reported_isin"]; cs,manager=reg[k]["classes"],reg[k]["manager"]; reasons=[]
    if len(cs)!=1: reasons.append("multiclass_or_missing_class")
    if any(not isin(x[2]) or len(classes[x[2]])!=1 for x in cs):reasons.append("invalid_or_nonunique_holder_class")
    if not manager[0] or not manager[1] or len(manager_variants[manager])!=1: reasons.append("missing_or_variant_manager")
    if len(fund_portfolios[k[:2]])!=1: reasons.append("fund_has_multiple_compartments")
    if abs(nav.get(k,D("Infinity")))>1: reasons.append("nav_residual_or_no_comparable_NAV")
    if dups[(k,i)]!=1: reasons.append("duplicate_security_in_portfolio")
    if len(fund_holding[(k[:2],i)])>1: reasons.append("fund_security_multiple_compartments")
    # Explicit manager overlap is not a duplicate among portfolios but is a separate no-rollup hold.
    if len(mgr_holding[(manager,i)])>1: reasons.append("manager_security_multiple_portfolios")
    return reasons
def verify(path):
    need(sha(path.read_bytes())==ART,"archive pin")
    with zipfile.ZipFile(path) as z:
        need(len(z.namelist())==len(set(z.namelist())) and z.testzip() is None,"archive CRC")
        pre=next(n[:-len("manifest.json")] for n in z.namelist() if n.endswith("/manifest.json"))
        mb=z.read(pre+"manifest.json"); need(sha(mb)==MAN,"manifest pin"); m=json.loads(mb)
        need(m["schema_version"]=="international-ownership-stage-v1" and m["canonical_merge_performed"] is False,"source stage only")
        for n,a in m["files"].items():
            h=hashlib.sha256(); length=lines=0
            with z.open(pre+n) as f:
                while b:=f.read(1024*1024):
                    h.update(b);length+=len(b);lines+=b.count(b"\n")
            need(h.hexdigest()==a["sha256"] and length==a["bytes"] and (a["rows"] is None or a["rows"]==lines),"payload "+n)
        doc=next(rowfile(z,pre+"source_documents.jsonl"))
        need(doc["portfolio_as_of_date"]==DATE and doc["source_sha256"]==RAW and doc["original_public_filing_date"] is None and doc["latest_position_specific_amendment_date"] is None,"document scope")
        rb=z.read(pre+"source.zip");need(sha(rb)==RAW,"raw source pin")
        raw=zipfile.ZipFile(io.BytesIO(rb));need(raw.testzip() is None,"raw CRC")
        for n,a in doc["source_members"].items():
            b=raw.read(n);need(len(b)==a["bytes"] and sha(b)==a["sha256"],"raw member "+n)
        reg={}; nav={}; classes=C.defaultdict(set); manager_variants=C.defaultdict(set); fund_portfolios=C.defaultdict(set)
        mgr_holding=C.defaultdict(set);fund_holding=C.defaultdict(set); dups=C.Counter(); cash=C.defaultdict(D); navraw={}; raw_eq={}; cashcounts=C.Counter()
        for kind,child in (("FOND","Clase"),("SOC","Serie")):
            for e,c in groups(raw,kind+"REGISTRO_202606.xml"):
                k=key(e,c);need(k not in reg,"duplicate registry key")
                cs=sorted((v(x,"Numero"+child),v(x,"Denominacion"+child),v(x,"ISIN")) for x in c.findall(child))
                mk=(v(e,"Gestora/TipoGestora"),v(e,"Gestora/NumeroRegistroGestora"))
                mn=v(e,"Gestora/DenominacionGestora");gn=v(e,"Gestora/GrupoGestora/NumeroGrupoGestora");gname=v(e,"Gestora/GrupoGestora/DenominacionGrupoGestora")
                reg[k]={"classes":cs,"manager":mk,"manager_name":mn,"group":(gn,gname),"holder":v(e,"Denominacion"),"compartment":v(c,"DenominacionCompartimento"),"member":kind+"REGISTRO_202606.xml"}
                for _,_,i in cs:classes[i].add(k)
                if all(mk):manager_variants[mk].add((mn,gn,gname))
                fund_portfolios[k[:2]].add(k)
            for e,c in groups(raw,kind+"PATRIMDISVAR_202606.xml"):
                k=key(e,c);need(k not in navraw,"duplicate NAV key")
                navraw[k]=(v(e,"CodigoDivisaIIC"),v(c,"TotalPatrimonio"),v(c,"CarteraInterior"),v(c,"CarteraExterior"),v(c,"InversionesDudosas"))
            member=kind+"CART_202606.xml"
            for e,c in groups(raw,member):
                k=key(e,c); need(k in reg,"portfolio registry")
                for ord,r in enumerate(c.findall("InversionesFinancieras"),1):
                    i,asset,mv,ccy,name,cl=map(lambda t:v(r,t),("CodigoISIN","DescripcionIF","ValorMercado","Divisa","DescripcionValor","ClaseIF"))
                    cashcounts[k]+=1
                    if mv: cash[k]+=D(mv)
                    if i:
                        dups[(k,i)]+=1
                        mgr_holding[(reg[k]["manager"],i)].add(k)
                        fund_holding[(k[:2],i)].add(k)
                    if asset=="Renta Variable Cotizada":
                        ptr=(member,k,ord);need(ptr not in raw_eq,"raw duplicate pointer")
                        raw_eq[ptr]=(i,asset,mv,ccy,name,cl)
        for k,n in navraw.items():
            if n[0]=="EUR" and all(x!="" for x in n[2:]):nav[k]=cash[k]-sum(D(x) for x in n[2:])
        E={x["entity_observation_id"]:x for x in rowfile(z,pre+"entities.jsonl")}
        Q={x["position_id"] for x in rowfile(z,pre+"quarantine.jsonl")}
        stats=C.Counter();flags=C.Counter(); pointer_rows=[]; clean=[]; priority=C.Counter(); strict_priority=C.Counter(); eligible_holders=set(); eligible_security=set(); eligible_managers=set(); selected_ids=set()
        for r in rowfile(z,pre+"positions.jsonl"):
            if r["reported_asset_category"]!="Renta Variable Cotizada":continue
            stats["listed_equity_stage"]+=1
            k=tuple(r["source_portfolio_key"]);ptr=(r["source_member"],k,r["source_row"])
            rawfields=raw_eq.pop(ptr,None)
            need(rawfields==(r["reported_isin"] or "",r["reported_asset_category"],r["market_value"] or "",r["native_currency"] or "",(r["reported_instrument_name"] or "").strip(),r["reported_investment_class"] or ""),"raw equity parity "+str(ptr))
            if r["position_id"] in Q or not isin(r["reported_isin"]) or not r["market_value"] or D(r["market_value"])<=0:stats["quarantined_or_not_positive_valid_isin"]+=1;continue
            stats["nonquarantined_positive_valid_security_isin"]+=1
            h=E[r["holder_observation_id"]];rg=reg[k]; mkey=rg["manager"]
            need(h["canonical_entity_id"] is None and h["ultimate_parent_id"] is None and all(r.get(f) is None for f in NULL),"unsafe typed field")
            need((h["reported_fund_name"],h["reported_compartment_name"])==(rg["holder"],rg["compartment"]),"raw holder")
            need((h["reported_cnmv_manager_type"] or "",h["reported_cnmv_manager_number"] or "")==mkey,"raw manager key")
            need((h["reported_manager_name"] or "",h["reported_financial_group_number"] or "",h["reported_financial_group_name"] or "")==(rg["manager_name"],*rg["group"]),"raw manager/group")
            need(sorted((str(x["reported_class_or_series_number"]),x["reported_class_or_series_name"],x["reported_class_or_series_isin"]) for x in h["reported_share_classes_or_series"])==rg["classes"],"raw share classes")
            need(r["portfolio_as_of_date"]==DATE and r["market_value_currency"]=="EUR" and r["public_observed_at"]==doc["public_observed_at"],"date/value")
            need(r["reported_manager_observation_id"]==h["reported_manager_observation_id"],"manager reference")
            if h["reported_manager_observation_id"]:
                M=E[h["reported_manager_observation_id"]]
                need(M["canonical_entity_id"] is None and (M["reported_cnmv_manager_type"],M["reported_cnmv_manager_number"],M["reported_name"])==(*mkey,rg["manager_name"]),"manager stage entity")
            if k in nav:
                need(navraw[k]==tuple(str(h.get(x) or "") for x in ("reported_nav_currency","reported_nav","reported_nav_interior","reported_nav_exterior","reported_nav_doubtful")) and D(h["cash_vs_nav_subcomponents_difference_eur"])==nav[k] and h["cash_rows"]==cashcounts[k],"NAV raw parity")
            rs=reason(r,reg,nav,classes,manager_variants,fund_portfolios,mgr_holding,fund_holding,dups)
            flags.update(rs)
            hard=[f for f in rs if f!="manager_security_multiple_portfolios"]
            if not hard:
                stats["source_native_single_class_portfolio_candidates"]+=1
                selected_ids.add(r["position_id"]);eligible_holders.add(k);eligible_security.add(r["reported_isin"]);eligible_managers.add(mkey)
                out={"position_id":r["position_id"],"source_member":ptr[0],"source_row":ptr[2],"portfolio_key":k,"manager_key":mkey,"sole_reported_holder_class_isin":rg["classes"][0][2],"reported_security_isin":r["reported_isin"],"native_instrument_currency":r["native_currency"],"market_value_currency":"EUR","portfolio_as_of_date":DATE,"flags":rs,"canonical_eligible":False}
                pointer_rows.append(out);scope=SCOPES.get(r["reported_isin"],"other");priority[scope]+=1
                if not rs:clean.append(out);strict_priority[scope]+=1
        need(not raw_eq,"raw equity rows missing from stage")
        need(len(selected_ids)==len(pointer_rows),"duplicate position id")
        found=set(); selected_isins={p["position_id"]:p["reported_security_isin"] for p in pointer_rows}
        for r in rowfile(z,pre+"securities.jsonl"):
            pid=r["security_id"].replace("reported-security:","position:",1)
            if pid in selected_ids:
                need(r["canonical_security_id"] is None and r["reported_isin_valid"] is True and r["reported_isin"]==selected_isins[pid] and r["reported_share_class"] is None,"security promotion")
                found.add(pid)
        need(found==selected_ids,"security stage pointer coverage")
        def lines(rs):return "".join(json.dumps(x,sort_keys=True,separators=(",",":"))+"\n" for x in sorted(rs,key=lambda p:p["position_id"])).encode()
        data=lines(pointer_rows);strict=lines(clean)
        samples=[]
        for sec,scope in SCOPES.items():samples.extend(sorted((p for p in pointer_rows if p["reported_security_isin"]==sec),key=lambda x:x["position_id"])[:2])
        result={"source":"CNMV; free-of-charge from CNMV website, truthful reproduction and separate source link required; conditional notice each use & before payment","licence_url":doc["license_url"],"source_link":doc["source_index_url"],"artifact_id":17665750462,"run_id":51339081200,"artifact_sha256":ART,"manifest_sha256":MAN,"raw_source_sha256":RAW,"payload_checks":len(m["files"]),"raw_member_checks":len(doc["source_members"]),"raw_registry_portfolios":len(reg),"raw_all_cash_rows":sum(cashcounts.values()),"stage_manifest_counts":m["counts"],"scope_counts":dict(stats),"nonexclusive_source_hold_reasons":dict(sorted(flags.items())),"candidate_portfolios":len(eligible_holders),"candidate_managers":len(eligible_managers),"candidate_security_isins":len(eligible_security),"candidate_pointer_sha256":sha(data),"strict_no_same_manager_security_overlap_rows":len(clean),"strict_pointer_sha256":sha(strict),"four_issuer_pointer_counts":{k:priority[k] for k in SCOPES.values()},"four_issuer_strict_counts":{k:strict_priority[k] for k in SCOPES.values()},"bounded_pointer_samples":samples,"dates":{"portfolio_as_of":DATE,"public_observed_at":doc["public_observed_at"],"initial_public_filing":None,"latest_position_amendment":None,"trade":None},"canonical_eligible":0,"new_source_requests":0,"canonical_writes":0,"new_economic_rows":0,"limits":"Literal local portfolio, sole registered class ISIN, manager register key and investment ISIN are source observations; not dated canonical identities, beneficial owners, or manager totals. Class ISIN is registry metadata, never replicate/share allocate. Strict subset excludes same-manager/security across all retained source portfolios; no proof of no overlap elsewhere. Value EUR is distinct from source instrument currency; shares/quantity unavailable. First public/amendment/trade dates unknown; Dec observed, not filing. Full source report scope excludes populations per CNMV; not national holdings. Licence index/hash retained as ledger only, no raw licence bytes. #53/#75 canonical mapping, attribution/rights and typed value-only intake remain pending."}
        return result,data
def main():
    p=argparse.ArgumentParser();p.add_argument("artifact",type=Path);p.add_argument("receipt",type=Path);p.add_argument("--pointers",type=Path);a=p.parse_args()
    result,rows=verify(a.artifact);a.receipt.write_text(json.dumps(result,sort_keys=True,indent=2)+"\n")
    if a.pointers:a.pointers.write_bytes(rows)
if __name__=="__main__":main()
