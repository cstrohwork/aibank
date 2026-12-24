#!/usr/bin/env python3
"""Spain CNMV quarterly CIS cash portfolios and distinct derivative commitments.
Source-stage only. Preserve portfolio level (not distribution share class), raw
source and original labels. Do not calculate share counts, trade dates, equity
ownership, parent rollups or nominal-as-market values. #53/#75 reconcile.
"""
from __future__ import annotations
import argparse, calendar, collections, hashlib, json, re, zipfile
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path
from xml.etree import ElementTree as ET
from international_ownership_stage import (
    StageError, finalized_bundle, iso_timestamp, sha256_bytes, stable_id, valid_isin
)

SOURCE="es_cnmv_cis_quarterly"
INDEX="https://www.cnmv.es/Portal/Publicaciones/Descarga-Informacion-Individual?lang=en"
LEGAL="https://www.cnmv.es/portal/utilidades/notalegal?lang=en"
DOC="https://www.cnmv.es/DocPortal/Estadisticas/Descarga-Informacion-Individual/Periodicidad-Descripcion_en.pdf"
NOTICE="Source: Comisión Nacional del Mercado de Valores (CNMV), Spain. This information is obtainable free of charge from CNMV's website. Inform users before subscription/payment and each time CNMV information is provided; reproduce faithfully and open linked CNMV pages separately."
MAX_ZIP=50*1024*1024
MAX_EXPANDED=150*1024*1024
MAX_MEMBERS=40
MAX_ROWS=200000
ROOT_NAMES={"FONDREGISTRO":"FondRegistro","SOCREGISTRO":"SocRegistro","FONDCART":"FondCart","SOCCART":"SocCart",
            "FONDDERI":"FondDeri","SOCDERI":"SocDeri","FONDPATRIMDISVAR":"FondPatrimDisVar","SOCPATRIMDISVAR":"SocPatrimDisVar"}
LISTED="Renta Variable Cotizada"
CASH_CATEGORIES={"Adquisicion Temporal Activos","Depositos","Deuda Publica Cotizada Mas 1 Anio","Deuda Publica Cotizada Memos 1 Anio",
                 "Entidades de Capital Riesgo","IIC","Renta Fija Cotizada Mas 1 Anio","Renta Fija Cotizada Menos 1 Anio",
                 "Renta Fija No Cotizada",LISTED,"Renta Variable No Cotizada","InversionesDudosas"}

def rawfield(node,name):
    return node.findtext(name) if node is not None else None

def field(node,name,required=False):
    v=rawfield(node,name)
    result=v.strip() if v is not None and v.strip() else None
    if required and result is None:raise StageError("missing CNMV field: "+name)
    return result

def number(node,name,required=False):
    v=field(node,name,required)
    if v is None:return None
    try:
        d=Decimal(v)
        if not d.is_finite():raise InvalidOperation
    except InvalidOperation as e:raise StageError("invalid numerical CNMV field: "+name) from e
    return format(d,"f")

def key(e,c,expected_type):
    k=(field(e,"Tipo",True),field(e,"NumeroRegistro",True),field(c,"NumeroCompartimento",True))
    if k[0]!=expected_type or not all(v.isdecimal() for v in k[1:]):raise StageError("unrecognized CNMV portfolio key")
    return k

def currency(value):
    if value is not None and not re.fullmatch(r"[A-Z]{3}",value):raise StageError("unexpected source currency")
    return value

def read_xml(z,stem,month):
    name=stem+"_"+month+".xml"; info=z.getinfo(name)
    if info.file_size>55*1024*1024:raise StageError("member expanded budget")
    raw=z.read(info)
    if b"<!DOCTYPE" in raw.upper() or b"<!ENTITY" in raw.upper():raise StageError("unsafe XML declaration")
    root=ET.fromstring(raw)
    if root.tag!=ROOT_NAMES[stem] or field(root,"FechaDatos",True)!=month:raise StageError("CNMV XML schema or reporting month mismatch")
    t="FI" if stem.startswith("FOND") else "SICAV"
    members={}
    for e in root.findall("Entidad"):
        comps=e.findall("Compartimento")
        if not comps:raise StageError("missing compartment data")
        for c in comps:
            k=key(e,c,t)
            if k in members:raise StageError("repeated source fund/compartment key")
            members[k]=(e,c)
    return members,{"name":name,"sha256":sha256_bytes(raw),"bytes":len(raw),"zip_member_timestamp_text":"%04d-%02d-%02d %02d:%02d:%02d"%info.date_time}

def portfolio_id(k):
    return "cnmv-portfolio:"+":".join(k)

def read_registry(reg,source_id,source_meta):
    holders={};managers={}
    for k,(e,c) in reg.items():
        name=field(e,"Denominacion",True)
        comp=field(c,"DenominacionCompartimento");g=e.find("Gestora");d=e.find("Depositario")
        gt=field(g,"TipoGestora",True); gn=field(g,"NumeroRegistroGestora",True)
        gm=field(g,"DenominacionGestora");gg=field(g,"GrupoGestora/NumeroGrupoGestora");ggn=field(g,"GrupoGestora/DenominacionGrupoGestora")
        mid=None
        if gm and gn!="0":
            mid=stable_id("cnmv-manager-observation",gt,gn,gm,gg,ggn)
            managers[mid]={"entity_observation_id":mid,"entity_type":"reported_management_company","reported_name":gm,
                "reported_cnmv_manager_type":gt,"reported_cnmv_manager_number":gn,
                "reported_financial_group_number":gg,"reported_financial_group_name":ggn,
                "canonical_entity_id":None,"ultimate_parent_id":None,
                "resolution_status":"reported_financial_group_relationship_not_ultimate_parent","source_document_id":source_id}
        cltag="Clase" if k[0]=="FI" else "Serie"
        classes=[];seen=set()
        for cl in c.findall(cltag):
            cid=field(cl,"Numero"+cltag,True);isin=field(cl,"ISIN")
            if cid in seen:raise StageError("conflicting class or series key")
            seen.add(cid)
            classes.append({"reported_class_or_series_number":cid,"reported_class_or_series_name":rawfield(cl,"Denominacion"+cltag),
                            "reported_class_or_series_isin":isin,"isin_valid":valid_isin(isin or "")})
        if not classes:raise StageError("missing share-class/series register")
        holders[k]={"entity_observation_id":portfolio_id(k),"entity_type":"reported_cis_portfolio_or_compartment",
            "reported_name":name,"reported_fund_name":name,"reported_compartment_name":comp,
            "reported_cnmv_cis_type":k[0],"reported_cnmv_register_number":k[1],"reported_compartment_number":k[2],
            "reported_fund_local_id":"cnmv-cis:"+k[0]+":"+k[1],
            "reported_etf_flag":field(e,"ETF"),"reported_share_classes_or_series":classes,
            "allocation_basis":"holdings are portfolio/compartment-level; never replicate by share class or series",
            "reported_manager_observation_id":mid,"reported_manager_name":gm,"reported_cnmv_manager_type":gt,"reported_cnmv_manager_number":gn,
            "reported_financial_group_number":gg,"reported_financial_group_name":ggn,
            "reported_depositary_number":field(d,"NumeroRegistroDepositario"),"reported_depositary_name":field(d,"DenominacionDepositario"),
            "reported_depositary_group_number":field(d,"GrupoDepositario/NumeroGrupoDepositario"),
            "reported_depositary_group_name":field(d,"GrupoDepositario/DenominacionGrupoDepositario"),
            "canonical_entity_id":None,"ultimate_parent_id":None,"source_document_id":source_id,
            "source_member":source_meta["name"],"source_member_sha256":source_meta["sha256"],
            "resolution_status":"source_portfolio_identity_manager_group_relationship_reported_no_rollup"}
    return holders,managers

def verify(path,expected_sha,rows):
    m=json.loads((path/"manifest.json").read_text())
    if m["source_sha256"]!=expected_sha or m["canonical_merge_performed"] is not False:raise StageError("invalid manifest")
    expected={"source.zip":None,**{n:len(v) for n,v in rows.items()}}
    if m["counts"]!={"source_documents":len(rows["source_documents.jsonl"]),"positions":len(rows["positions.jsonl"]),
                    "entities":len(rows["entities.jsonl"]),"securities":len(rows["securities.jsonl"]),"quarantined":len(rows["quarantine.jsonl"])}:
        raise StageError("stage count mismatch")
    if set(m["files"])!=set(expected):raise StageError("manifest member mismatch")
    for name,n in expected.items():
        e=m["files"][name]; h=hashlib.sha256();count=0
        p=path/name
        with p.open("rb") as f:
            for line in (f if n is not None else iter(lambda:f.read(1024*1024),b"")):
                h.update(line)
                if n is not None:count+=1
        if h.hexdigest()!=e["sha256"] or p.stat().st_size!=e["bytes"] or (n is not None and (count!=n or count!=e["rows"])):
            raise StageError("immutable file checksum/count mismatch: "+name)
        if n is not None:
            rebuilt=hashlib.sha256()
            for row in rows[name]:rebuilt.update((json.dumps(row,sort_keys=True,ensure_ascii=False)+"\n").encode())
            if rebuilt.hexdigest()!=e["sha256"]:raise StageError("immutable replay differs: "+name)
    return m

def parse(path,descriptor):
    raw=path.read_bytes(); source_sha=sha256_bytes(raw)
    if not 0<len(raw)<=MAX_ZIP or source_sha!=descriptor["source_sha256"] or len(raw)!=descriptor["source_bytes"]:
        raise StageError("source changed or outside budget; retain distinct source vintage and review")
    source_url=descriptor["source_url"]
    source_index_url=descriptor.get("source_index_url",INDEX)
    if source_index_url not in {INDEX,"https://www.cnmv.es/portal/publicaciones/descarga-informacion-individual?ejercicio=2025&lang=en","https://www.cnmv.es/portal/publicaciones/descarga-informacion-individual?ejercicio=2025"}:raise StageError("unrecognized official catalogue URL")
    if not source_url.startswith("https://www.cnmv.es/webservices/verdocumento/ver?e="):raise StageError("unrecognized official source URL")
    month=descriptor["report_month"]
    if not re.fullmatch(r"\d{4}(03|06|09|12)",month):raise StageError("not quarterly source report month")
    y,mo=int(month[:4]),int(month[4:]);asof=date(y,mo,calendar.monthrange(y,mo)[1]).isoformat()
    if asof!=descriptor["portfolio_as_of_date"]:raise StageError("declared portfolio date not source quarter end")
    retrieved=iso_timestamp(descriptor["retrieved_at"],field="retrieved_at")
    source_id=stable_id("source",SOURCE,source_url,source_sha)
    positions=[]; securities=[]; quarantines=[]; holders={};managers={}; metadata={}
    counts=collections.Counter();category_counts=collections.Counter();currency_counts=collections.Counter();smokes=[]
    cash_total=collections.defaultdict(Decimal); derivative_total=collections.defaultdict(Decimal)
    source_counts={}
    with zipfile.ZipFile(path) as z:
        zi=z.infolist()
        if not 0<len(zi)<=MAX_MEMBERS or sum(x.file_size for x in zi)>MAX_EXPANDED or len({x.filename for x in zi})!=len(zi):
            raise StageError("archive membership budget or duplicates")
        if any("/" in x.filename or "\\" in x.filename or ".." in x.filename or x.flag_bits & 1 for x in zi):
            raise StageError("unsafe archive path or encrypted file")
        for prefix in ("FOND","SOC"):
            reg,rm=read_xml(z,prefix+"REGISTRO",month);metadata[rm["name"]]=rm
            cash,cm=read_xml(z,prefix+"CART",month);metadata[cm["name"]]=cm
            deriv,dm=read_xml(z,prefix+"DERI",month);metadata[dm["name"]]=dm
            nav,nm=read_xml(z,prefix+"PATRIMDISVAR",month);metadata[nm["name"]]=nm
            if set(cash)!=set(deriv) or set(cash)!=set(nav) or set(cash)-set(reg):
                raise StageError("unresolved CNMV portfolio registry/holdings scope")
            hs,ms=read_registry(reg,source_id,rm);holders.update(hs);managers.update(ms)
            counts["registry_portfolios"]+=len(reg);counts["registered_fund_or_sicav_entities"]+=len({k[:2] for k in reg})
            counts["reported_multi_class_portfolios"]+=sum(len(h["reported_share_classes_or_series"])>1 for h in hs.values())
            counts["reported_classes_or_series"]+=sum(len(h["reported_share_classes_or_series"]) for h in hs.values())
            counts["registry_without_portfolio_report"]+=len(set(reg)-set(cash))
            counts["portfolio_report_keys"]+=len(cash)
            for k,h in hs.items():
                h["portfolio_as_of_date"]=asof
                h["reported_portfolio_status"]="no_portfolio_record_in_source_not_zero" if k not in cash else "source_portfolio_record"
            file_cash=file_der=0
            for k,(e,c) in cash.items():
                h=holders[k]; rows=c.findall("InversionesFinancieras");dr=deriv[k][1].findall("OperativaDerivados")
                ne,nc=nav[k];navccy=currency(field(ne,"CodigoDivisaIIC"))
                navval=number(nc,"TotalPatrimonio"); interior=number(nc,"CarteraInterior");exterior=number(nc,"CarteraExterior");doubt=number(nc,"InversionesDudosas")
                sum_value=sum((Decimal(number(r,"ValorMercado",True)) for r in rows),Decimal(0)); residual=None
                if navccy=="EUR" and all(v is not None for v in (interior,exterior,doubt)):
                    residual=sum_value-sum(Decimal(v) for v in (interior,exterior,doubt))
                    counts["cash_same_currency_comparable_portfolios"]+=1
                    counts["cash_residual_abs_le_1_eur" if abs(residual)<=1 else "cash_residual_abs_gt_1_eur"]+=1
                else:counts["cash_nav_compare_unavailable_currency_or_fields"]+=1
                counts["empty_cash_report_keys"]+=not rows
                h.update({"cash_source_member":cm["name"],"cash_source_member_sha256":cm["sha256"],"cash_rows":len(rows),"derivative_rows":len(dr),
                          "reported_nav":navval,"reported_nav_currency":navccy,"nav_source_member":nm["name"],"nav_source_member_sha256":nm["sha256"],
                          "reported_nav_interior":interior,"reported_nav_exterior":exterior,"reported_nav_doubtful":doubt,
                          "sum_disclosed_cash_market_values_eur":str(sum_value),
                          "cash_vs_nav_subcomponents_difference_eur":str(residual) if residual is not None else None,
                          "cash_reconciliation_status":"not_comparable" if residual is None else ("within_one_eur" if abs(residual)<=1 else "source_residual_preserved_no_balancing")})
                isin_counts=collections.Counter(field(r,"CodigoISIN") for r in rows)
                for rownum,r in enumerate(rows,1):
                    if len(positions)>=MAX_ROWS:raise StageError("source row budget exceeded")
                    cls=field(r,"ClaseIF",True);cat=field(r,"DescripcionIF",True)
                    if cls not in {"INTERIOR","EXTERIOR","DUDOSAS"} or cat not in CASH_CATEGORIES:raise StageError("unknown source cash classification")
                    isin=field(r,"CodigoISIN");name=rawfield(r,"DescripcionValor");cur=currency(field(r,"Divisa",True));mv=number(r,"ValorMercado",True)
                    valid=valid_isin(isin or "");repeat=bool(isin and isin_counts[isin]>1)
                    reasons=[]
                    if not valid:reasons.append("missing_or_invalid_isin")
                    if repeat:reasons.append("repeated_isin_same_portfolio_do_not_sum")
                    if cat!=LISTED:reasons.append("non_listed_equity_category")
                    if cls=="DUDOSAS":reasons.append("doubtful_investment")
                    if Decimal(mv)<0:reasons.append("negative_reported_market_value")
                    security_id=stable_id("reported-security",SOURCE,cm["sha256"],*k,rownum)
                    pid=stable_id("position",SOURCE,cm["sha256"],*k,rownum)
                    common={"position_id":pid,"source_document_id":source_id,"source":SOURCE,"frequency":"quarterly",
                        "source_member":cm["name"],"source_member_sha256":cm["sha256"],"source_row":rownum,
                        "source_portfolio_key":list(k),"source_member_zip_timestamp_text":cm["zip_member_timestamp_text"],
                        "holder_observation_id":h["entity_observation_id"],"reported_holder_name":h["reported_name"],
                        "reported_compartment_name":h["reported_compartment_name"],
                        "reported_manager_observation_id":h["reported_manager_observation_id"],"reported_manager_name":h["reported_manager_name"],
                        "reported_financial_group_number":h["reported_financial_group_number"],"reported_financial_group_name":h["reported_financial_group_name"],
                        "ultimate_parent_id":None,"parent_rollup_status":"reported_manager_group_only_no_rollup",
                        "security_id":security_id,"reported_instrument_name":name,"reported_issuer_name":None,
                        "reported_isin":isin,"reported_share_class":None,"reported_asset_category":cat,"reported_investment_class":cls,
                        "portfolio_as_of_date":asof,"original_public_filing_date":None,"latest_position_specific_amendment_date":None,
                        "public_observed_at":retrieved,"trade_date":None,"effective_or_transaction_date":None,
                        "shares":None,"reported_quantity":None,"reported_nominal_amount":None,"reported_holding_pct":None,"ownership_denominator_shares":None,
                        "pct_portfolio":None,"market_value":mv,"market_value_currency":"EUR","native_currency":cur,
                        "native_currency_basis":"source Divisa investment currency; market value reported in EUR",
                        "coverage_type":"reported_cis_cash_portfolio_at_compartment_level",
                        "aggregation_eligibility":"withheld_pending_53_security_share_class_and_75_cross_source_fund_manager_reconciliation",
                        "confidence":"source_reported_cash_position"}
                    positions.append(common)
                    securities.append({"security_id":security_id,"reported_instrument_name":name,"reported_isin":isin,"reported_isin_valid":valid,
                        "reported_asset_category":cat,"reported_share_class":None,"canonical_security_id":None,"source_document_id":source_id,
                        "resolution_status":"candidate_isin_requires_53_class" if valid else "unresolved_identifier"})
                    if reasons:
                        quarantines.append({"source_document_id":source_id,"position_id":pid,"security_id":security_id,"source_member":cm["name"],
                            "source_portfolio_key":list(k),"source_row":rownum,"reasons":reasons,"disposition":"retain_source_fact_hold_from_equity_linkage_aggregation"})
                    counts["valid_cash_isin_rows"]+=valid;counts["missing_invalid_cash_isin_rows"]+=not valid
                    counts["same_portfolio_repeated_isin_rows"]+=repeat
                    counts["listed_equity_candidate_rows"]+=not reasons
                    counts["listed_equity_reported_rows"]+=cat==LISTED
                    counts["negative_cash_market_values"]+=Decimal(mv)<0
                    category_counts[cat]+=1;currency_counts[cur]+=1;cash_total[k[0]]+=Decimal(mv);file_cash+=1
                    if isin in {"US0378331005","US67066G1040","US49271V1008"} and cat==LISTED and not any(s["reported_isin"]==isin and s["source_portfolio_key"][0]==k[0] for s in smokes):
                        smokes.append({"source_portfolio_key":list(k),"fund_name":h["reported_name"],"source_member":cm["name"],
                           "source_row":rownum,"reported_isin":isin,"instrument_name":name,"market_value_eur":mv,"instrument_currency":cur})
                derccy=currency(field(deriv[k][0],"CodigoDivisaIIC"))
                for rownum,r in enumerate(dr,1):
                    if len(positions)>=MAX_ROWS:raise StageError("source row budget exceeded")
                    cat=field(r,"Descripcion",True);under=rawfield(r,"Subyacente");instrument=rawfield(r,"Instrumento")
                    amount=number(r,"Importe",True);purpose=rawfield(r,"Objetivo")
                    sid=stable_id("reported-security",SOURCE,dm["sha256"],*k,rownum)
                    pid=stable_id("position",SOURCE,dm["sha256"],*k,rownum)
                    positions.append({"position_id":pid,"source_document_id":source_id,"source":SOURCE,"frequency":"quarterly",
                        "source_member":dm["name"],"source_member_sha256":dm["sha256"],"source_row":rownum,"source_portfolio_key":list(k),
                        "source_member_zip_timestamp_text":dm["zip_member_timestamp_text"],
                        "holder_observation_id":h["entity_observation_id"],"reported_holder_name":h["reported_name"],
                        "reported_manager_observation_id":h["reported_manager_observation_id"],"reported_manager_name":h["reported_manager_name"],
                        "reported_financial_group_number":h["reported_financial_group_number"],"reported_financial_group_name":h["reported_financial_group_name"],
                        "ultimate_parent_id":None,"parent_rollup_status":"reported_manager_group_only_no_rollup","security_id":sid,
                        "reported_instrument_name":instrument,"reported_underlying_description":under,"reported_asset_category":cat,
                        "reported_derivative_purpose":purpose,"reported_issuer_name":None,"reported_isin":None,"reported_share_class":None,
                        "portfolio_as_of_date":asof,"original_public_filing_date":None,"latest_position_specific_amendment_date":None,
                        "public_observed_at":retrieved,"trade_date":None,"effective_or_transaction_date":None,
                        "shares":None,"reported_quantity":None,"reported_holding_pct":None,"ownership_denominator_shares":None,"pct_portfolio":None,
                        "market_value":None,"market_value_currency":None,"native_currency":None,"reported_cis_currency":derccy,
                        "reported_nominal_amount":amount,"reported_nominal_currency":"EUR","reported_nominal_basis":"source committed derivative nominal, not market value or shares",
                        "coverage_type":"reported_cis_derivative_commitment_not_cash_position_or_equity",
                        "aggregation_eligibility":"withheld_nonadditive_derivative_commitment","confidence":"source_reported_derivative_nominal"})
                    securities.append({"security_id":sid,"reported_instrument_name":instrument,"reported_underlying_description":under,
                        "reported_isin":None,"reported_asset_category":cat,"canonical_security_id":None,"source_document_id":source_id,
                        "resolution_status":"unresolved_derivative_not_equity"})
                    quarantines.append({"source_document_id":source_id,"position_id":pid,"security_id":sid,"source_member":dm["name"],
                        "source_portfolio_key":list(k),"source_row":rownum,"reasons":["derivative_nominal_not_cash_or_equity"],
                        "disposition":"retain_source_fact_hold_from_equity_linkage_aggregation"})
                    derivative_total[k[0]]+=Decimal(amount);file_der+=1
            source_counts[prefix]={"registry_portfolios":len(reg),"portfolio_report_keys":len(cash),"cash_rows":file_cash,"derivative_commitment_rows":file_der}
            counts["cash_rows"]+=file_cash;counts["derivative_commitment_rows"]+=file_der
    # Preserve manager metadata conflicts and hold all relationships. Manager and
    # depositary are distinct source labels; no group is represented as ultimate owner.
    mgr_keys=collections.defaultdict(list)
    for mid,m in managers.items():mgr_keys[(m["reported_cnmv_manager_type"],m["reported_cnmv_manager_number"])].append(mid)
    conflicting={mid for lst in mgr_keys.values() if len(lst)>1 for mid in lst}
    for mid in conflicting:managers[mid]["resolution_status"]="conflicting_source_manager_metadata_hold"
    for h in holders.values():
        if h["reported_manager_observation_id"] in conflicting:h["resolution_status"]="source_portfolio_conflicting_manager_metadata_hold"
    counts["conflicting_manager_identifiers"]=sum(len(lst)>1 for lst in mgr_keys.values());counts["manager_observations"]=len(managers)
    counts["portfolios_missing_manager_observation"]=sum(h["reported_manager_observation_id"] is None for h in holders.values())
    counts["source_position_observations"]=len(positions);counts["quarantined_rows"]=len(quarantines);counts["canonical_equity_eligible_rows"]=0
    if counts["cash_rows"]+counts["derivative_commitment_rows"]!=len(positions) or source_counts!=descriptor["expected_source_counts"]:
        raise StageError("source census differs from pinned denominator")
    doc={"source_document_id":source_id,"source":SOURCE,"jurisdiction":"ES","source_url":source_url,"source_index_url":source_index_url,
        "source_index_sha256":descriptor["source_index_sha256"],"source_record_id":month,"source_sha256":source_sha,"source_bytes":len(raw),
        "license_url":LEGAL,"license_status":"conditional faithful reproduction/calculations permitted; explicit gratis source notice required each use and before payment",
        "attribution":NOTICE,"frequency":"quarterly","portfolio_as_of_date":asof,"source_month":month,"retrieved_at":retrieved,"public_observed_at":retrieved,
        **({"captured_at_exact":descriptor["captured_at_exact"],"source_vintage_available_from":retrieved} if "captured_at_exact" in descriptor else {}),
        "original_public_filing_date":None,"latest_position_specific_amendment_date":None,
        "source_documentation_url":DOC,"source_members":metadata,"denominator_basis":"all source FONDCART/SOCCART and FONDDERI/SOCDERI report rows, registry at fund/compartment level; not whole Spanish market",
        "coverage_type":"quarterly_cis_cash_and_derivative_commitments_separate","source_counts":source_counts,
        "limitations":["Source docs define quarter-end and exclude free-investment and real-estate CIS from FONDREGISTRO scope; no holding-level share counts or first-publication/amendment dates.",
        "ZIP member dates are file metadata, not public filing or amendment. The source docs state later communications generally not incorporated except exceptional editions.",
        "Market values are EUR; instrument currency separate. Derivative nominal commitments not market values, shares or additive cash. Reported NAV uses source CIS currency; no currency inference.",
        "Holdings are fund/compartment-level; share classes/series not separate portfolios; manager/financial group and depositary fields separate; no parent or cross-source aggregation.",
        "Registry absent report not zero. Preserve valuation reconciliation differences; no balancing positions. #53 instrument/class and #75 canonical mapping outstanding."]}
    receipt={"source":SOURCE,"canonical_merge_performed":False,"portfolio_as_of_date":asof,"source_sha256":source_sha,"counts":dict(counts),
             "source_counts":source_counts,"cash_categories":dict(category_counts),"instrument_currencies":dict(currency_counts),
             "cash_market_values_eur_by_type":{k:str(v) for k,v in cash_total.items()},
             "derivative_nominal_commitments_eur_by_type_not_market_values":{k:str(v) for k,v in derivative_total.items()},
             "smoke_tests":smokes}
    return raw,doc,positions,list(holders.values())+list(managers.values()),securities,quarantines,receipt

def run(path,descriptor,output):
    raw,d,p,e,s,q,r=parse(path,descriptor)
    bundle=finalized_bundle(output,SOURCE,raw,".zip",d,p,e,s,q,d["retrieved_at"])
    m=verify(bundle,d["source_sha256"],{"source_documents.jsonl":[d],"positions.jsonl":p,"entities.jsonl":e,"securities.jsonl":s,"quarantine.jsonl":q})
    r.update({"manifest_path":str(bundle.relative_to(output)/"manifest.json"),"manifest_sha256":sha256_bytes((bundle/"manifest.json").read_bytes()),"stage_counts":m["counts"]})
    return r

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("archive",type=Path);p.add_argument("descriptor",type=Path);p.add_argument("output",type=Path);p.add_argument("receipt",type=Path)
    a=p.parse_args();r=run(a.archive,json.loads(a.descriptor.read_text()),a.output);a.receipt.write_text(json.dumps(r,sort_keys=True,ensure_ascii=False,indent=2)+"\n")
if __name__=="__main__":main()
