#!/usr/bin/env python3
"""#227 cache-only normalized actual metric handoff, not a database migration.

Run from an exact source checkout (or byte-identical bounded cache directory).
Outputs a deterministic, review-only JSON batch; never calls external sources
or writes the canonical DB. All amounts are native USD for this US-GAAP lane.
Current-cache filing dates are not a complete historical cache-vintage ledger.
"""
import argparse
from collections import Counter
import datetime as dt
import hashlib
import json
import math
from pathlib import Path
import re
import sqlite3

import security_fundamentals_db as sf

VERSION = "cs227-actual-metric-batch-1.0.0"
FISCAL_VERSION = "cs227-actual-metric-batch-1.1.0"
PILOT = ("0001045810", "0000320193", "0001418135", "0000064040")
RAW = ("revenue", "gross_profit", "operating_income", "net_income",
       "eps_diluted", "operating_cash_flow", "capital_expenditure",
       "depreciation_amortization")
MARGINS = {"gross_margin": "gross_profit", "operating_margin": "operating_income",
           "net_margin": "net_income", "fcf_margin": "free_cash_flow"}
AMOUNTS = RAW + ("free_cash_flow", "operating_income_plus_da_proxy", "ebitda")
METRICS = AMOUNTS + tuple(MARGINS)
VALUATION = ("pe", "ev_ebitda", "ev_ebit", "ev_sales", "price_sales",
             "price_book", "price_fcf", "fcf_yield", "earnings_yield",
             "dividend_yield", "peg", "market_cap", "enterprise_value")
CATALOG = {
    "version": VERSION,
    "reported": "normalized US-GAAP duration, parent attributable net income; no continuing-only substitution",
    "free_cash_flow": "operating_cash_flow - capex (positive reported PPE-payment convention)",
    "operating_income_plus_da_proxy": "operating_income + reported depreciation_depletion_amortization; NOT EBITDA",
    "ebitda": "held pending reconciled EBITDA scope",
    "gross_margin": "gross_profit / positive revenue",
    "operating_margin": "operating_income / positive revenue",
    "net_margin": "parent attributable net_income / positive revenue",
    "fcf_margin": "free_cash_flow / positive revenue",
    "yoy": "current/prior - 1; positive base; nonnegative current",
    "qoq": "current/immediately_contiguous_prior - 1; positive base; nonnegative current",
    "cagr_1y": "current/prior - 1; positive base; nonnegative current",
    "cagr_3y": "(current/prior)^(1/3) - 1; strictly positive endpoints",
    "cagr_5y": "(current/prior)^(1/5) - 1; strictly positive endpoints",
    "margin_change": "100 * (current - prior), percentage points",
    "ttm": "four contiguous comparable quarters; else exact full FY or FY + current YTD - prior comparative YTD, using same concept and fiscal grain; no EPS sum; margins recomputed",
    "historical_fiscal_pe": "issuer-reported unadjusted close/original fiscal-year diluted EPS, retrospective only",
    "market": "point-in-time multiples held without licensed dated price, actual shares/split basis and EV components",
}

def date(v):
    d = dt.date.fromisoformat(v)
    if d.isoformat() != v:
        raise ValueError("ISO date required")
    return d

def span(o):
    return (date(o["end_date"]) - date(o["start_date"])).days + 1

def sha(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True, separators=(",",":"),
                                     allow_nan=False).encode()).hexdigest()

def bytes_pin(path):
    data = path.read_bytes()
    return {"path": str(path.name), "bytes": len(data),
            "sha256": hashlib.sha256(data).hexdigest(),
            "git_blob": hashlib.sha1(b"blob "+str(len(data)).encode()+b"\0"+data).hexdigest()}

def valid_number(v):
    return type(v) in (int,float) and math.isfinite(v)

def missing(status, refs=()):
    return {"value": None, "status": status, "input_ids": list(refs), "basis": None,
            "start_date": None, "end_date": None, "unit": None, "method": None}

def point(value, unit, start, end, basis, refs, method=None):
    if not valid_number(value):
        return missing("invalid_nonfinite_input", refs)
    return {"value": value, "status":"available", "input_ids": list(refs), "basis":basis,
            "start_date":start, "end_date":end, "unit":unit, "method":method}

class Batch:
    def __init__(self, asof, *, fiscal_anchor=False):
        self.fiscal_anchor = fiscal_anchor
        self.version = FISCAL_VERSION if fiscal_anchor else VERSION
        self.annual_anchors = {}
        self.asof = date(asof).isoformat()
        self.evidence = {}
        self.rows = []

    def evidence_id(self, kind, payload):
        data = {"kind":kind,"payload":payload}
        ident = sha(data)
        self.evidence[ident] = data
        return ident

    def raw(self, metric, o, frequency, end):
        if not o:
            return missing("normalized_observation_unavailable")
        ref = self.evidence_id("normalized_observation", {"metric":metric, **o})
        # Only explicitly mapped US-GAAP source concepts in this batch. More
        # complex reviewed scope bridges/filed-table fallbacks remain visible
        # as holds and cannot silently enter comparable growth or TTM.
        if o.get("method") not in ("reported","reported_discrete","cumulative_difference"):
            return missing("scope_or_filed_table_bridge_requires_review", [ref])
        unit = "USD/shares" if metric == "eps_diluted" else "USD"
        inputs = o.get("inputs", [])
        if (o.get("unit") != unit or not valid_number(o.get("value")) or
            not inputs or o.get("end_date") != end or not o.get("start_date")):
            return missing("invalid_normalized_basis", [ref])
        low,high = (350,380) if frequency == "annual" else (65,110)
        if not low <= span(o) <= high:
            return missing("noncomparable_fiscal_duration", [ref])
        from ingest_sp1500_fundamentals import TAGS
        tags = ("NetIncomeLoss",) if metric=="net_income" else TAGS[metric]
        for p in inputs:
            if (p.get("metric") != metric or p.get("taxonomy") != "us-gaap" or
                p.get("tag") not in tags or p.get("unit") != unit or
                p.get("form") not in ("10-K","10-K/A","10-Q","10-Q/A") or
                not re.fullmatch(r"\d{10}-\d{2}-\d{6}",p.get("accession","")) or
                not p.get("source_url","").startswith("https://data.sec.gov/api/xbrl/companyfacts/CIK") or
                not p.get("filed") or not p.get("end_date") or
                not p.get("start_date") or not date(p["start_date"]) <= date(p["end_date"]) <= date(p["filed"]) <= date(self.asof) or
                not valid_number(p.get("value"))):
                return missing("unverified_source_or_scope", [ref])
        if len({p["tag"] for p in inputs}) != 1:
            return missing("mixed_source_concept", [ref])
        if o["method"] == "cumulative_difference":
            if (len(inputs)!=2 or inputs[0]["start_date"] != inputs[1]["start_date"] or
                inputs[0]["end_date"] != end or
                date(inputs[1]["end_date"])+dt.timedelta(days=1) != date(o["start_date"]) or
                inputs[1]["filed"] > inputs[0]["filed"] or
                (inputs[1]["filed"] == inputs[0]["filed"] and inputs[1]["accession"] != inputs[0]["accession"]) or
                o["value"] != inputs[0]["value"]-inputs[1]["value"]):
                return missing("unreconciled_cumulative_difference",[ref])
        elif (len(inputs)!=1 or o["value"]!=inputs[0]["value"] or
              (o["start_date"],end)!=(inputs[0]["start_date"],inputs[0]["end_date"])):
            return missing("unreconciled_reported_observation",[ref])
        if metric in ("capital_expenditure","depreciation_amortization") and o["value"]<0:
            return missing("negative_expense_payment_basis",[ref])
        return point(o["value"],unit,o["start_date"],end,
                     [metric, inputs[0]["tag"],unit],[ref],o["method"])

    def combine(self, a,b, name, op):
        refs = a["input_ids"]+b["input_ids"]
        if a["value"] is None or b["value"] is None:
            return missing("missing_component",refs)
        if (a["start_date"],a["end_date"],a["unit"]) != (b["start_date"],b["end_date"],b["unit"]):
            return missing("component_period_or_currency_mismatch",refs)
        if op=="divide" and b["value"]<=0:
            return missing("nonpositive_revenue_denominator",refs)
        value = a["value"]/b["value"] if op=="divide" else a["value"]-b["value"] if op=="subtract" else a["value"]+b["value"]
        return point(value,"ratio" if op=="divide" else a["unit"],a["start_date"],
                     a["end_date"],[name,a["basis"],b["basis"]],refs,op)

    def derive(self, amounts, *, ttm=False):
        a=dict(amounts)
        if not ttm:
            a["free_cash_flow"]=self.combine(a["operating_cash_flow"],a["capital_expenditure"],"free_cash_flow","subtract")
            a["operating_income_plus_da_proxy"]=self.combine(a["operating_income"],a["depreciation_amortization"],"operating_income_plus_da_proxy","add")
        a["ebitda"]=missing("ebitda_definition_and_scope_unreconciled")
        for name,numerator in MARGINS.items():
            a[name]=self.combine(a[numerator],a["revenue"],name,"divide")
        return a

    def observations(self, db,cik,frequency,end):
        v=sf.normalized_statements(db,cik,frequency,self.asof,end)
        source={r["metric"]:r["observation"] for t in v["statements"].values() for r in t}
        amounts={m:self.raw(m,source.get(m),frequency,end) for m in RAW}
        if self.fiscal_anchor and frequency=="annual":
            for m,p in amounts.items():
                if p["value"] is not None and p["start_date"]!=self.annual_anchors[cik].get(end):
                    amounts[m]=missing("not_exact_anchored_fiscal_year",p["input_ids"])
        return self.derive(amounts)

    def comparison(self, current, prior, metric, years, *, qoq=False):
        refs=current["input_ids"]+prior["input_ids"]
        if current["value"] is None or prior["value"] is None:
            return missing("missing_comparable_normalized_input",refs)
        if current["basis"] != prior["basis"] or current["unit"] != prior["unit"]:
            return missing("incompatible_concept_currency_or_scope",refs)
        if abs(span(current)-span(prior))>8:
            return missing("noncomparable_fiscal_duration",refs)
        if qoq:
            aligned=date(prior["end_date"])+dt.timedelta(days=1)==date(current["start_date"])
        else:
            aligned=(abs((date(current["end_date"])-date(prior["end_date"])).days-365.2425*years)<=14 and
                     abs((date(current["start_date"])-date(prior["start_date"])).days-365.2425*years)<=14)
        if not aligned:
            return missing("noncomparable_fiscal_period",refs)
        if metric=="eps_diluted":
            accns={p["accession"] for ref in refs for p in self.evidence[ref]["payload"]["inputs"]}
            if len(accns)!=1:
                return missing("eps_share_split_basis_unverified",refs)
        a,b=current["value"],prior["value"]
        if metric in MARGINS:
            value,unit=100*(a-b),"percentage_points"
        else:
            if (a<0<b) or (b<0<a):
                return missing("sign_change",refs)
            if b==0:
                return missing("zero_growth_base",refs)
            if b<0 or a<0:
                return missing("negative_growth_basis",refs)
            if years>1 and a==0:
                return missing("zero_cagr_endpoint",refs)
            value=(a/b)**(1/years)-1 if years>1 else a/b-1
            unit="ratio"
        return point(value,unit,current["start_date"],current["end_date"],
                     ["comparable_periods",current["basis"]],refs,"reported_growth_not_organic")

    def trailing(self, records, metric, end):
        if metric=="eps_diluted":
            return missing("ttm_eps_share_basis_and_weighting_unverified")
        if metric=="ebitda":
            return missing("ebitda_definition_and_scope_unreconciled")
        selected=[]
        target=end
        for _ in range(4):
            p=records.get(target,{}).get(metric, missing("quarter_missing"))
            if p["value"] is None:
                return missing("missing_contiguous_discrete_quarter",
                               [ref for x in selected+[p] for ref in x["input_ids"]])
            selected.append(p)
            target=(date(p["start_date"])-dt.timedelta(days=1)).isoformat()
        refs=[ref for p in selected for ref in p["input_ids"]]
        if any(p["basis"]!=selected[0]["basis"] or p["unit"]!=selected[0]["unit"] for p in selected):
            return missing("incompatible_quarter_concept_currency_or_scope",refs)
        start=selected[-1]["start_date"]
        if not 350 <= (date(end)-date(start)).days+1 <= 380:
            return missing("noncomparable_ttm_duration",refs)
        return point(sum(p["value"] for p in selected),selected[0]["unit"],start,end,
                     selected[0]["basis"],refs,"four_contiguous_quarters")

    def annual_ytd_bridge(self, db, cik, metric, end, annual):
        """Exact full FY or FY + current/prior YTD from one comparative 10-Q.

        Same tag, unit and consolidated source scope; fiscal starts must match
        exactly, and later conflicting comparative filings are withheld.
        This is not a point-in-time price calculation.
        """
        if metric == "eps_diluted":
            return missing("ttm_eps_share_basis_and_weighting_unverified")
        if end in annual:
            full = annual[end][metric]
            if full["value"] is not None:
                return dict(full, method="reported_full_fy_ending_ttm_date")
            return missing("full_fy_normalized_input_unavailable", full["input_ids"])
        fy_ends = [e for e in annual if e < end and 65 <= (date(end)-date(e)).days <= 310]
        if not fy_ends:
            return missing("missing_prior_fiscal_year_for_ttm_bridge")
        fy_end = max(fy_ends)
        fy = annual[fy_end][metric]
        if fy["value"] is None:
            return missing("missing_prior_fy_component",fy["input_ids"])
        unit,tag = fy["unit"], fy["basis"][1]
        # Latest exact current YTD context, including competing same-day
        # accessions and tags; never use an older convenient comparator.
        ytd_start=(date(fy_end)+dt.timedelta(days=1)).isoformat()
        rows=[dict(r) for r in db.execute(
            "SELECT * FROM fact WHERE cik=? AND metric=? AND taxonomy='us-gaap' "
            "AND unit=? AND start_date=? AND end_date=? AND filed<=? "
            "AND form IN ('10-Q','10-Q/A')",
            (cik,metric,unit,ytd_start,end,self.asof))]
        if not rows:
            return missing("missing_current_ytd_context",fy["input_ids"])
        latest=max(r["filed"] for r in rows)
        rows=[r for r in rows if r["filed"]==latest]
        if len({r["accession"] for r in rows})!=1:
            return missing("ambiguous_current_ytd_vintage",fy["input_ids"])
        rows=[r for r in rows if r["tag"]==tag]
        if not rows or len({r["value"] for r in rows})!=1:
            return missing("incompatible_current_ytd_concept",fy["input_ids"])
        cur=min(rows,key=lambda r:r["frame"])
        fy_inputs=[p for ref in fy["input_ids"] for p in self.evidence[ref]["payload"]["inputs"]]
        if any(p["filed"]>cur["filed"] for p in fy_inputs):
            return missing("prior_fy_vintage_later_than_ytd_filing",fy["input_ids"])
        days=(date(end)-date(ytd_start)).days+1
        if not 65<=days<=310 or date(cur["filed"])<date(end):
            return missing("noncomparable_ytd_duration",fy["input_ids"])
        prior=[dict(r) for r in db.execute(
            "SELECT * FROM fact WHERE cik=? AND metric=? AND taxonomy='us-gaap' AND unit=? "
            "AND start_date=? AND accession=? AND filed=? AND end_date<? "
            "AND form IN ('10-Q','10-Q/A')",
            (cik,metric,unit,fy["start_date"],cur["accession"],cur["filed"],fy_end))]
        prior=[r for r in prior if abs((date(end)-date(r["end_date"])).days-365.2425)<=14 and
               abs((date(r["end_date"])-date(r["start_date"])).days+1-days)<=8 and r["tag"]==tag]
        if not prior or len({(r["end_date"],r["value"]) for r in prior})!=1:
            return missing("missing_or_ambiguous_same_filing_prior_ytd",fy["input_ids"])
        prev=min(prior,key=lambda r:r["frame"])
        # Do not silently ignore a more recent restatement of the exact prior
        # YTD context. Different values or accessions on latest day fail closed.
        later=list(db.execute("SELECT DISTINCT accession,value FROM fact WHERE cik=? AND metric=? AND unit=? "
            "AND taxonomy='us-gaap' AND tag=? AND start_date=? AND end_date=? AND filed>? AND filed<=?",
            (cik,metric,unit,tag,prev["start_date"],prev["end_date"],prev["filed"],self.asof)))
        if any(r["value"]!=prev["value"] for r in later):
            return missing("later_prior_ytd_restated",fy["input_ids"])
        if any(not valid_number(r["value"]) or not re.fullmatch(r"\d{10}-\d{2}-\d{6}",r["accession"]) or
               not r["source_url"].startswith("https://data.sec.gov/api/xbrl/companyfacts/CIK") for r in (cur,prev)):
            return missing("invalid_ytd_source",fy["input_ids"])
        if metric in ("capital_expenditure","depreciation_amortization") and min(cur["value"],prev["value"])<0:
            return missing("negative_expense_payment_basis",fy["input_ids"])
        start=(date(prev["end_date"])+dt.timedelta(days=1)).isoformat()
        if not 350 <= (date(end)-date(start)).days+1 <= 380:
            return missing("noncomparable_ttm_duration",fy["input_ids"])
        ref=self.evidence_id("same_filing_comparative_ytd",{"metric":metric,"current":cur,"prior":prev})
        value=fy["value"]+cur["value"]-prev["value"]
        if metric in ("capital_expenditure","depreciation_amortization") and value<0:
            return missing("negative_ttm_expense_payment_basis",fy["input_ids"]+[ref])
        return point(value,unit,start,end,fy["basis"],fy["input_ids"]+[ref],
                     "fy_plus_current_ytd_minus_comparative_ytd")

    def add(self,cik,frequency,end,metric,calculation,x):
        self.rows.append({"cik":cik,"period_type":frequency,"period_end":end,
                          "metric":metric,"calculation":calculation,"as_of":self.asof,
                          "currency":"USD","formula_version":self.version,**x})

    def fiscal_year_anchors(self,db,cik):
        """An annual duration fact in a 10-Q may be TTM, never a FY anchor.
        Require an exact unambiguous fiscal-year revenue period in a 10-K
        vintage, including comparative years; do not infer from day count.
        """
        candidates={}
        for start,end,filed in db.execute(
            "SELECT DISTINCT start_date,end_date,filed FROM fact WHERE cik=? "
            "AND metric='revenue' AND taxonomy='us-gaap' AND unit='USD' "
            "AND form IN ('10-K','10-K/A') AND fiscal_period='FY' "
            "AND start_date<>'' AND filed<=? AND end_date<=?",(cik,self.asof,self.asof)):
            if not date(start)<=date(end)<=date(filed): continue
            if 350<=(date(end)-date(start)).days+1<=380:
                candidates.setdefault(end,set()).add(start)
        return {end:next(iter(starts)) for end,starts in sorted(candidates.items()) if len(starts)==1}

    def issuer(self,db,cik):
        ends={"annual":set(),"quarterly":set()}
        for start,end in db.execute("SELECT DISTINCT start_date,end_date FROM fact WHERE cik=? AND metric IN ('revenue','net_income','operating_income','operating_cash_flow') AND unit='USD' AND start_date<>'' AND filed<=? AND end_date<=?",(cik,self.asof,self.asof)):
            days=(date(end)-date(start)).days+1
            if 330<=days<=400: ends["annual"].add(end)
            if 65<=days<=110: ends["quarterly"].add(end)
        for f,end in db.execute("SELECT DISTINCT period_type,period_end FROM filed_statement WHERE cik=? AND filed<=? AND period_end<=?",(cik,self.asof,self.asof)):
            if f in ends: ends[f].add(end)
        if self.fiscal_anchor:
            self.annual_anchors[cik]=self.fiscal_year_anchors(db,cik)
            ends["annual"]=set(self.annual_anchors[cik])
        ends["quarterly"].update(ends["annual"])
        latest={}
        records={}
        for f, dates in ends.items():
            chosen=sorted(dates,reverse=True)[:(7 if f=="annual" else 12)]
            records[f]={end:self.observations(db,cik,f,end) for end in chosen}
            latest[f]=chosen[0] if chosen else None
            end=latest[f]
            current=records[f].get(end,{})
            for m in METRICS:
                a=current.get(m,missing("no_observed_fiscal_period"))
                self.add(cik,f,end,m,"actual",a)
                horizons=(("yoy",1),("cagr_1y",1),("cagr_3y",3),("cagr_5y",5)) if f=="annual" else (("yoy",1),("qoq",0))
                for label,years in horizons:
                    if m in MARGINS and label.startswith("cagr"): continue
                    eligible=[]
                    if end and a["start_date"]:
                        for e,metrics in records[f].items():
                            if e>=end: continue
                            if (years and abs((date(end)-date(e)).days-365.2425*years)<=14) or (not years and date(e)+dt.timedelta(days=1)==date(a["start_date"])):
                                eligible.append(metrics[m])
                    b=eligible[0] if len(eligible)==1 else missing("ambiguous_comparable_period" if eligible else "missing_comparable_period")
                    result=(self.comparison(a,b,m,years,qoq=not years) if len(eligible)==1
                            else missing("ambiguous_comparable_period" if len(eligible)>1 else
                                         "missing_current_normalized_input" if a["value"] is None else b["status"],a["input_ids"]))
                    if (cik=="0000064040" and f=="quarterly" and end and end>="2026-07-01"
                        and len(eligible)==1 and eligible[0]["end_date"] and eligible[0]["end_date"]<"2026-07-01"
                        and result["value"] is not None):
                        accns={p["accession"] for ref in result["input_ids"] for p in self.evidence[ref]["payload"]["inputs"]}
                        if len(accns)!=1:
                            result=missing("known_spgi_separation_scope_unreconciled",result["input_ids"])
                    self.add(cik,f,end,m,label,result)
        qend=latest["quarterly"]
        qrecords=records["quarterly"]
        def ttm(end):
            if not end: return {m:missing("no_observed_fiscal_period") for m in METRICS}
            amounts={}
            for m in RAW:
                first=self.trailing(qrecords,m,end)
                if first["value"] is None and m!="eps_diluted":
                    bridge=self.annual_ytd_bridge(db,cik,m,end,records["annual"])
                    first=bridge if bridge["value"] is not None else missing(bridge["status"],first["input_ids"]+bridge["input_ids"])
                # Existing normalized DB documents SPGI July 2026 separation:
                # an annual bridge or four-quarter total spanning it needs
                # a reviewed recast/scope bridge, not merely the same XBRL tag.
                if cik=="0000064040" and end>="2026-07-01" and first["value"] is not None and first["start_date"]<"2026-07-01":
                    first=missing("known_spgi_separation_scope_unreconciled",first["input_ids"])
                amounts[m]=first
            return self.derive(amounts)
        now=ttm(qend)
        prior_ends=[e for e in qrecords if qend and abs((date(qend)-date(e)).days-365.2425)<=14]
        prior=ttm(prior_ends[0]) if len(prior_ends)==1 else ttm(None)
        for m in METRICS:
            self.add(cik,"ttm",qend,m,"actual",now[m])
            self.add(cik,"ttm",qend,m,"yoy",self.comparison(now[m],prior[m],m,1))
        # Exact existing retrospective close/EPS cache only; do not use the
        # weighted-average shares in this catalog as actual shares.
        markets=list(db.execute("SELECT price_date FROM market_input WHERE cik=? AND disclosed_date<=? ORDER BY price_date",(cik,self.asof)))
        if markets:
            for price_date, in markets:
                p=sf.historical_fiscal_multiples(db,cik,price_date,self.asof)
                v=p["multiples"]["pe"]
                ref=self.evidence_id("reviewed_retrospective_market_input",p["inputs"]) if p["inputs"] else None
                end=p["inputs"]["market"]["fiscal_period_end"] if p["inputs"] else None
                x=point(v,"ratio",p["inputs"]["eps_fact"]["start_date"],end,
                        ["retrospective_fiscal_close_original_eps_not_point_in_time"],[ref]) if v is not None else missing(p["multiples_status"],[ref] if ref else [])
                self.add(cik,"annual",end,"pe","historical_fiscal_pe",x)
        else:
            self.add(cik,"annual",latest["annual"],"pe","historical_fiscal_pe",missing("no_reviewed_historical_close"))
        # Exact-date actual common shares only, from the existing cache.
        # A fiscal-date share count on a different date is NOT a closing-date count.
        # Split/share-class coverage is not guaranteed even if a date matches.
        share_refs=[]
        for price_date, in markets:
            shares=[dict(r) for r in db.execute(
                "SELECT * FROM fact WHERE cik=? AND metric='shares_outstanding' "
                "AND start_date='' AND end_date=? AND unit='shares' AND filed<=? "
                "AND tag IN ('EntityCommonStockSharesOutstanding','CommonStockSharesOutstanding') "
                "ORDER BY filed,accession,tag,frame",(cik,price_date,self.asof))]
            share_refs.append(self.evidence_id("actual_share_date_census",{
                "price_date":price_date,"observations":shares,
                "point_in_time_eligible_count":sum(r["filed"]<price_date for r in shares),
                "basis_status":"not_reconciled_to_price_share_class_or_split_history; no valuation inferred"}))
        for m in VALUATION:
            self.add(cik,"ttm",qend,m,"point_in_time_valuation",
                     missing("no_authorized_point_in_time_price_actual_shares_and_ev_basis",share_refs))
        result={f:{"latest":latest[f],"observed_periods":len(ends[f]),"evaluated_periods":len(records[f])} for f in ends}
        if self.fiscal_anchor:
            result["annual_anchor_start_by_end"]=self.annual_anchors[cik]
        return result

def prepare(folder,ciks,asof,source_revision, *, fiscal_anchor=False):
    if not re.fullmatch(r"[0-9a-f]{40}",source_revision):
        raise ValueError("exact source revision required")
    if not 1<=len(ciks)<=32 or len(set(ciks))!=len(ciks) or any(not re.fullmatch(r"\d{10}",c) for c in ciks):
        raise ValueError("bounded unique CIK cohort required")
    batch=Batch(asof,fiscal_anchor=fiscal_anchor)
    pins, issuers={},{}
    db=sqlite3.connect(":memory:")
    db.row_factory=sqlite3.Row
    db.executescript(sf.SCHEMA)
    try:
        for cik in sorted(ciks):
            cache=folder/"companyfacts"/(cik+".json.gz")
            filed=folder/"filed_statements"/(cik+".json")
            pins[cik]={"companyfacts":bytes_pin(cache),"filed_statements":bytes_pin(filed) if filed.exists() else None}
            sf.ingest(db,cache,filed if filed.exists() else None)
        market=folder/"market_inputs.json"
        market_pin=bytes_pin(market) if market.exists() else None
        if market_pin: sf.refresh_market_inputs(db,market)
        for cik in sorted(ciks):
            issues=batch.issuer(db,cik)
            issuers[cik]={"name":db.execute("SELECT name FROM issuer WHERE cik=?",(cik,)).fetchone()[0],
                          "stored_facts":db.execute("SELECT count(*) FROM fact WHERE cik=?",(cik,)).fetchone()[0],
                          "stored_filed_statements":db.execute("SELECT count(*) FROM filed_statement WHERE cik=?",(cik,)).fetchone()[0],
                          "coverage":issues}
        counts=Counter(r["status"] for r in batch.rows)
        keys=[(r["cik"],r["period_type"],r["period_end"],r["metric"],r["calculation"],r["as_of"]) for r in batch.rows]
        if len(set(keys))!=len(keys):
            raise ValueError("duplicate metric row keys")
        if any((r["value"] is None)!=(r["status"]!="available") or not all(k in batch.evidence for k in r["input_ids"]) for r in batch.rows):
            raise ValueError("metric status/evidence integrity")
        # Drop unused normalized observations, retain only evidence referenced
        # by an actual or held row. All retained evidence is content-addressed.
        used={k for r in batch.rows for k in r["input_ids"]}
        return {"schema_version":1,"status":"candidate_for_independent_review_not_production",
                "source_revision":source_revision,"as_of":asof,
                "catalog":({**CATALOG,"version":FISCAL_VERSION,
                    "fiscal_anchor":"Exact unambiguous 350–380 day US-GAAP USD revenue period in retained 10-K/10-K/A FY; 10-Q rolling durations cannot anchor FY. All annual inputs must match exact anchored start/end; TTM full FY/bridge uses those periods."} if fiscal_anchor else CATALOG),
                "normalization_version":sf.NORMALIZATION_VERSION,
                "normalizer_pins": {name:bytes_pin(Path(__file__).resolve().parent/name) for name in ("security_fundamentals_db.py","ingest_sp1500_fundamentals.py")},
                "source_pins":pins,"market_input_pin":market_pin,"issuers":issuers,
                "coverage":{"cohort_issuers":len(ciks),"issuer_denominator":len(ciks),
                    "metric_slots":len(batch.rows),"available":counts["available"],
                    "withheld":len(batch.rows)-counts["available"],"status_counts":dict(sorted(counts.items())),
                    "universe_denominator":None,"estimate_rows":0,
                    "estimate_status":"no reviewed guidance/authorized consensus/model vintage input; #228 separate estimate contract"},
                "limitations":["Current retained source cache only; filed-date filter, not original SEC submission authentication or complete retrieval-vintage archive.",
                 "US-GAAP USD only; reported growth not organic, fiscal duration and source-concept guards do not independently prove every business-scope change.",
                 "Known SPGI July 2026 separation holds unreconciled spanning TTM and cross-scope comparisons.",
                 "TTM bridge uses full FY and same-10-Q comparative YTD with explicit lineage; independent filing reconciliation still required.",
                 "No actual price-date share-class/split basis, EV totals, approved point-in-time closes, guidance/consensus/model estimates or full-market denominator established."],
                "rows":batch.rows,"evidence":{k:batch.evidence[k] for k in sorted(used)}}
    finally:
        db.close()

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--cache",type=Path,required=True)
    p.add_argument("--ciks",nargs="+",default=PILOT)
    p.add_argument("--source-revision",required=True)
    p.add_argument("--as-of",required=True)
    p.add_argument("--output",type=Path,required=True)
    modes=p.add_mutually_exclusive_group()
    modes.add_argument("--fiscal-anchor",dest="fiscal_anchor",action="store_true",default=True,
                       help="Default v1.1 fiscal-year anchor for new candidates.")
    modes.add_argument("--legacy-replay",dest="fiscal_anchor",action="store_false",
                       help="Reproduce immutable v1.0 artifacts only; not a new admission candidate.")
    a=p.parse_args()
    batch=prepare(a.cache,a.ciks,a.as_of,a.source_revision,fiscal_anchor=a.fiscal_anchor)
    # Exclusive path: cannot overwrite an existing immutable handoff.
    with a.output.open("x") as out:
        out.write(json.dumps(batch,sort_keys=True,separators=(",",":"),allow_nan=False)+"\n")
    print(json.dumps(batch["coverage"],sort_keys=True))

if __name__=="__main__":
    main()
