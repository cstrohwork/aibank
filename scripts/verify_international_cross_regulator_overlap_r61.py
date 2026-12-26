#!/usr/bin/env python3
"""Source-native June 2026 cross-regulator overlap QA; no canonical or network writes."""
import argparse, collections as C, hashlib, io, json, re, zipfile
from pathlib import Path
from xml.etree import ElementTree as ET
from decimal import Decimal as D
DATE="2026-06-30"
PINS={
"fi":("3210d0f15efbbf99ea114dc5410515469d265a2075218f42e12e81924bd9d1e5","0737772b0a319cc3396b4665c805398e93a97c22ec93fc7f5e8d16ae477ea4d5","9cae0a74489f846f29bb7069fd951c758234b179f70436f029d096dd2901f4d9",17685804446,51388883251),
"es":("58cb10aef36c8762b915209e07ce3641c4b6fb96e67976bd479204e1037657e6","7b513f19b536fb7bfca2762b26591608366ffe04b47d1ab675563f9fe2e6c335","18ebb0f5e9d05f4adc5ee1064f6c242ba2b7e8d3079c67a1626c31ffd5d94070",17665750462,51339081200)}
CNMV_POINTER="13c06525038471da376cd1bd045cafbaa19ebca371392475c9ad7903e0471876"
SCOPES={"US0378331005":"AAPL","US67066G1040":"NVDA","US49271V1008":"KDP","US78409V1044":"SPGI"}
def need(ok, why):
    if not ok:raise ValueError(why)
def sha(b):return hashlib.sha256(b).hexdigest()
def isin(s):
    if not re.fullmatch(r"[A-Z]{2}[A-Z0-9]{9}[0-9]",s or ""):return False
    d="".join(str(ord(x)-55) if x.isalpha() else x for x in s)
    return sum(sum(divmod(int(x)*(2 if i%2 else 1),10)) for i,x in enumerate(d[::-1]))%10==0
def lei(s):
    return bool(re.fullmatch("[A-Z0-9]{18}[0-9]{2}",s or "")) and int("".join(str(ord(x)-55) if x.isalpha() else x for x in s))%97==1
def v(e,k): return (e.findtext(k) or "").strip()
def rows(z,p):
    with z.open(p) as f:
        for l in f:yield json.loads(l)
def archive(path,which):
    art,man,raw,aid,rid=PINS[which]
    need(sha(path.read_bytes())==art,which+" archive digest")
    z=zipfile.ZipFile(path);need(z.testzip() is None,which+" CRC")
    prefixes=[n[:-len("manifest.json")] for n in z.namelist() if n.endswith("/manifest.json")]
    need(len(prefixes)==1 and len(set(z.namelist()))==len(z.namelist()),"unique manifest and members")
    p=prefixes[0];mb=z.read(p+"manifest.json");need(sha(mb)==man,"manifest digest");m=json.loads(mb)
    need(m["schema_version"]=="international-ownership-stage-v1" and m["canonical_merge_performed"] is False,"non-canonical schema")
    for n,a in m["files"].items():
        h=hashlib.sha256();length=lines=0
        with z.open(p+n) as f:
            while b:=f.read(1024*1024):h.update(b);length+=len(b);lines+=b.count(b"\n")
        need(h.hexdigest()==a["sha256"] and length==a["bytes"] and (a["rows"] is None or a["rows"]==lines),"payload "+n)
    doc=next(rows(z,p+"source_documents.jsonl"))
    need(doc["portfolio_as_of_date"]==DATE and doc["source_sha256"]==raw and doc["original_public_filing_date"] is None and doc["latest_position_specific_amendment_date"] is None,"document scope/date")
    rb=z.read(p+"source.zip");need(sha(rb)==raw,"raw source pin"); rz=zipfile.ZipFile(io.BytesIO(rb));need(rz.testzip() is None,"raw CRC")
    return z,p,rz,doc,{"artifact_id":aid,"run_id":rid,"artifact_sha256":art,"manifest_sha256":man,"raw_sha256":raw,"payload_checks":len(m["files"]),"stage_counts":m["counts"],"observed_at":doc["public_observed_at"]}
def parse_fi(rz,z,p):
    rawfund=C.defaultdict(set);managers=C.defaultdict(set);classmap={};original={};q=C.Counter();sec=C.Counter();fundhold=C.Counter()
    for n in rz.namelist():
        root=ET.fromstring(rz.read(n))
        for e in root.iter():e.tag=e.tag.split("}")[-1]
        need(v(root,"Rapportinformation/Kvartalsslut")==DATE,"FI as-of mismatch")
        f=root.find("Fondinformation");m=root.find("Bolagsinformation")
        fno,fs,mno,ml=v(f,"Fond_institutnummer"),v(f,"Fond_ISIN-kod"),v(m,"Fondbolag_institutnummer"),v(m,"Fondbolag_LEI-kod")
        if isin(fs):rawfund[fs].add(fno)
        if lei(ml):managers[ml].add(mno)
        classmap[n]=(fs,mno,ml)
        for i,r in enumerate(f.findall("FinansiellaInstrument/FinansielltInstrument"),1):
            s,c,t=v(r,"ISIN-kod_instrument"),v(r,"Valuta"),v(r,"Tillgångsslag_enligt_LVF_5_kap")
            original[(n,i)]=(s,c,t)
            if isin(s):
                sec[s]+=1
                if t=="Fondandel":fundhold[s]+=1
    for r in rows(z,p+"positions.jsonl"):
        n,i=r["source_member"],r["source_row"];vals=original.pop((n,i),None)
        need(vals==(r["reported_isin"] or "",r["native_currency"] or "",r["reported_asset_category"] or ""),"FI raw-stage pointer parity")
        need(r["portfolio_as_of_date"]==DATE and r["shares"] is None and r["ultimate_parent_id"] is None,"FI source-only date/identity")
        q[r["reported_asset_category"]]+=1
    need(not original,"FI raw missing stage")
    return rawfund,managers,sec,fundhold,dict(sorted(q.items()))
def parse_es(rz,z,p):
    classes=C.defaultdict(set); manager_keys=set(); lei_tags=[];positions=C.Counter();fundcat=C.Counter();portfolios=set();registry_members=0;cash_members=0
    reg={}
    for prefix,child in (("FOND","Clase"),("SOC","Serie")):
        root=ET.fromstring(rz.read(prefix+"REGISTRO_202606.xml"));need(v(root,"FechaDatos")=="202606","ES registry date")
        registry_members+=1
        for e in root.findall("Entidad"):
            mk=(v(e,"Gestora/TipoGestora"),v(e,"Gestora/NumeroRegistroGestora"))
            if all(mk):manager_keys.add(mk)
            mgr=e.find("Gestora")
            lei_tags.extend(x.tag for x in mgr.iter() if "LEI" in x.tag.upper()) if mgr is not None else None
            for c in e.findall("Compartimento"):
                key=(v(e,"Tipo"),v(e,"NumeroRegistro"),v(c,"NumeroCompartimento"))
                need(key not in reg,"ES unique registry");reg[key]=mk;portfolios.add(key)
                for x in c.findall(child):
                    s=v(x,"ISIN")
                    if isin(s):classes[s].add(key)
        root=ET.fromstring(rz.read(prefix+"CART_202606.xml"));need(v(root,"FechaDatos")=="202606","ES investment date")
        cash_members+=1
        for e in root.findall("Entidad"):
            for c in e.findall("Compartimento"):
                key=(v(e,"Tipo"),v(e,"NumeroRegistro"),v(c,"NumeroCompartimento"))
                need(key in reg,"ES cash holder belongs to registry")
                for x in c.findall("InversionesFinancieras"):
                    s=v(x,"CodigoISIN");t=v(x,"DescripcionIF")
                    if isin(s):
                        positions[s]+=1
                        if re.search(r"IIC|Fondo|Instituciones de Inversi",t,re.I):fundcat[s]+=1
    return classes,manager_keys,lei_tags,positions,fundcat,len(portfolios),registry_members,cash_members
def overlap(a,b):
    shared=set(a)&set(b)
    return {"shared_exact_identifiers":len(shared),"left_rows":sum(a[s] for s in shared),"right_rows":sum(b[s] for s in shared)}
def cross(fi,es,ep):
    ff,fm,fs,fu,fc=fi;ec,em,leitag,esec,ef,ports,reg,cash=es
    cp=C.Counter(x["reported_security_isin"] for x in ep)
    classes={x["sole_reported_holder_class_isin"] for x in ep}
    c_overlap=set(ff)&set(ec)
    fi_in_es=set(ff)&set(esec);es_in_fi=set(ec)&set(fs)
    return {"same_period_exact_fund_ISIN_vs_class_ISIN":{"all_shared_id_count":len(c_overlap),"FI_fund_numbers":len({n for s in c_overlap for n in ff[s]}),"CNMV_portfolios":len({p for s in c_overlap for p in ec[s]}),"FI_fund_ISINs":len(ff),"CNMV_class_ISINs":len(ec),"CNMV_R60_candidate_holder_classes":len(classes),"candidate_class_exact_intersection":len(classes&set(ff))},
    "manager_identity_comparison":{"FI_valid_LEI_literals":len(fm),"FI_reported_manager_numbers_for_valid_LEIs":len({n for ns in fm.values() for n in ns}),"CNMV_local_manager_keys":len(em),"CNMV_LEI_tags":len(leitag),"comparable_cross_registry_manager_identifiers":0,"same_manager_and_security_count":None,"reason":"CNMV registry contains local manager type/number only; no comparable LEI, don't compare local identifiers or names, no manager or parent mapping."},
    "all_valid_security_ISIN_overlap":overlap(fs,esec),"FI_raw_security_vs_CNMV_R60_candidate":overlap(fs,cp),
    "FI_reported_fund_ISIN_appearing_as_CNMV_investment_ISIN":{"shared_identifiers":len(fi_in_es),"cash_rows":sum(esec[s] for s in fi_in_es),"fund_category_literal_rows":sum(ef[s] for s in fi_in_es)},
    "CNMV_class_ISIN_appearing_as_FI_investment_ISIN":{"shared_identifiers":len(es_in_fi),"FI_rows":sum(fs[s] for s in es_in_fi),"FI_Fondandel_rows":sum(fu[s] for s in es_in_fi)},
    "four_issuer_literal_ISIN_counts":{name:{"FI_raw":fs[s],"CNMV_raw_cash":esec[s],"CNMV_R60_candidate":cp[s]} for s,name in SCOPES.items()},
    "FI_instrument_category_counts":fc,"CNMV_registry_portfolios":ports,"CNMV_registry_members":reg,"CNMV_cash_members":cash,"FI_valid_security_ISINs":len(fs),"CNMV_valid_cash_security_ISINs":len(esec),"CNMV_R60_candidate_rows":len(ep)}
def main():
    a=argparse.ArgumentParser();a.add_argument("fi",type=Path);a.add_argument("es",type=Path);a.add_argument("cnmv_r60_pointers",type=Path);a.add_argument("output",type=Path);a=a.parse_args()
    b=a.cnmv_r60_pointers.read_bytes();need(sha(b)==CNMV_POINTER,"CNMV R60 pointer pin");ep=[json.loads(x) for x in b.splitlines()]
    need(len(ep)==3623 and all(x["portfolio_as_of_date"]==DATE and x["canonical_eligible"] is False for x in ep),"CNMV R60 pointer scope")
    fi=archive(a.fi,"fi");es=archive(a.es,"es")
    result=cross(parse_fi(fi[2],fi[0],fi[1]),parse_es(es[2],es[0],es[1]),ep)
    d={"schema":"cross-regulator-source-native-overlap-r61","as_of":DATE,"FI":fi[4],"CNMV":es[4],"CNMV_R60_pointer_sha256":CNMV_POINTER,"CNMV_R60_verifier_commit":"8a535a41c283e50f1e6be32f5341b53347f9167a","counts":result,"dates":{"initial_public_filing":None,"latest_position_amendment":None,"trade":None},"policy":"Literal bounded checks only. Shared security ISIN is not holder/portfolio overlap; even identical fund class ISIN does not prove portfolio allocations. Fund instrument holdings are possible fund-of-funds edges, not lookthrough or ordinary shares. No names, parent, manager, beneficial mapping, cross-country deduplication or aggregation. FI attributed retained source, CNMV conditional rights, no raw redistribution; all held #53/#75. Not a full population or no-overlap proof.","canonical_eligible":0,"canonical_writes":0,"new_source_requests":0,"new_economic_rows":0}
    a.output.write_text(json.dumps(d,sort_keys=True,indent=2)+"\n")
if __name__=="__main__":main()
