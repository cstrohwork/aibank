#!/usr/bin/env python3
"""Bank of Canada own-security par holdings, bounded June 2026 factual extract.

No ownership percentages, market values, fund attribution, trading currencies,
synthetic dates or equity coverage. No external requests during offline replay.
"""
from __future__ import annotations
import argparse
import hashlib
import json
import re
import subprocess
from datetime import datetime, timezone, date
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlsplit
from international_ownership_stage import finalized_bundle, stable_id, valid_isin, StageError

SOURCE = "bank_of_canada_own_fixed_income_par_holdings"
URL = "https://www.bankofcanada.ca/markets/government-securities-auctions/bank-of-canada-holdings/historical-bank-of-canada-holdings/?blob=boc_holdings_2026_06.html"
TERMS = "https://www.bankofcanada.ca/terms/"
METHOD = "https://www.bankofcanada.ca/markets/government-securities-auctions/bank-of-canada-holdings/"
ATTRIBUTION = "Source: Bank of Canada; factual holdings tables normalized, no endorsement. Available free directly from the Bank of Canada."
SCOPE = "central_bank_own_fixed_income_security_par_holdings_not_equity_or_fund"
ASOF = "2026-06-30"
SPECS = {
    "Government of Canada treasury bills": (4, 18, 4006000000, 0, "06:00", "treasury_bill", "Government of Canada"),
    "Government of Canada bonds": (5, 27, 153314910000, 3080000000, "06:00", "government_bond", "Government of Canada"),
    "Canada Mortgage Bonds": (4, 7, 4443500000, None, "06:15", "mortgage_bond", None),
}
# Independent public-index crosscheck, checked against directly retrieved table;
# never used to create rows. All 52 tuples rather than selected spot checks.
REFERENCE = """
2026-07-02 CA1350Z7EQ39 590000000
2026-07-15 CA1350Z7EC43 158000000
2026-07-29 CA1350Z7ES94 560000000
2026-08-12 CA1350Z7EE09 176000000
2026-08-26 CA1350Z7EV24 274000000
2026-09-09 CA1350Z7EH30 158000000
2026-09-23 CA1350Z7EY62 238000000
2026-10-21 CA1350Z7E425 120000000
2026-11-18 CA1350Z7E755 120000000
2026-12-02 CA1350Z7EP55 228000000
2026-12-16 CA1350Z7FA77 48000000
2026-12-30 CA1350Z7ER12 456000000
2027-01-27 CA1350Z7ET77 396000000
2027-02-24 CA1350Z7EW07 92000000
2027-03-24 CA1350Z7EZ38 104000000
2027-04-21 CA1350Z7E599 120000000
2027-05-19 CA1350Z7E839 120000000
2027-06-16 CA1350Z7FB50 48000000
2026-09-01 1.000 CA135087L930 8403101000 9000000
2026-12-01 4.250 CA135087VS05 440000000 -
2027-03-01 1.250 CA135087M847 2194445000 -
2027-06-01 1.000 CA135087F825 8534306000 1382000000
2027-06-01 8.000 CA135087VW17 2454089000 37000000
2028-06-01 2.000 CA135087H235 8435363000 812000000
2029-06-01 2.250 CA135087J397 7890136000 12000000
2029-06-01 5.750 CA135087WL43 4909719000 133000000
2030-06-01 1.250 CA135087K379 17477505000 -
2030-12-01 0.500 CA135087L443 17051478000 -
2031-06-01 1.500 CA135087M276 10856641000 -
2031-12-01 4.000 CA135087WV25 406000000 -
2031-12-01 1.500 CA135087N266 3648167000 -
2032-06-01 2.000 CA135087N597 595000000 -
2033-06-01 5.750 CA135087XG49 5099690000 -
2036-12-01 3.000 CA135087XQ21 440000000 -
2037-06-01 5.000 CA135087XW98 7740024000 695000000
2041-06-01 4.000 CA135087YQ12 6953855000 -
2041-12-01 2.000 CA135087YK42 429000000 -
2044-12-01 1.500 CA135087ZH04 424600000 -
2045-12-01 3.500 CA135087ZS68 8925652000 -
2047-12-01 1.250 CA135087B949 392700000 -
2048-12-01 2.750 CA135087D358 6371150000 -
2050-12-01 0.500 CA135087G997 76000000 -
2051-12-01 2.000 CA135087H722 18006997000 -
2053-12-01 1.750 CA135087M680 2965110000 -
2064-12-01 2.750 CA135087C939 2194182000 -
2026-09-15 1.900 CA13509PFL28 337500000
2027-06-15 2.350 CA13509PFX65 975500000
2028-03-15 2.650 CA13509PGL19 732000000
2028-03-15 2.350 CA13509PGF41 430000000
2028-12-15 2.650 CA13509PGS61 1077000000
2029-09-15 2.100 CA13509PHD83 621500000
2030-06-15 1.750 CA13509PHM82 270000000
"""

def digest(b): return hashlib.sha256(b).hexdigest()
def require(ok, reason):
    if not ok: raise StageError(reason)
def normalized(s): return " ".join(s.split())
def dump(value): return (json.dumps(value, sort_keys=True, ensure_ascii=False, indent=2)+"\n").encode()
def integer(s):
    return int(s.replace(",", "")) if re.fullmatch(r"(?:\d+|\d{1,3}(?:,\d{3})+)", s) else None

class TableReader(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.text=[]; self.tables=[]; self.rows=None; self.row=None; self.cell=None
        self.context=""; self.colspan=1; self.hidden=0
    def handle_starttag(self,tag,attrs):
        if tag in ("style","script"):
            self.hidden+=1
            return
        if self.hidden: return
        if tag=="table":
            require(self.rows is None,"nested table unsupported")
            self.context=normalized(" ".join(self.text[-150:]))
            self.rows=[]
        elif self.rows is not None and tag=="tr":
            self.row=[]
        elif self.row is not None and tag in ("th","td"):
            self.cell=[]
            self.colspan=int(dict(attrs).get("colspan") or 1)
            require(1 <= self.colspan <= 8,"unexpected colspan")
    def handle_endtag(self,tag):
        if tag in ("style","script") and self.hidden:
            self.hidden-=1; return
        if self.hidden: return
        if tag in ("th","td") and self.cell is not None:
            self.row.extend([normalized(" ".join(self.cell))]+[""]*(self.colspan-1))
            self.cell=None
        elif tag=="tr" and self.row is not None:
            if self.row: self.rows.append(self.row)
            self.row=None
        elif tag=="table" and self.rows is not None:
            self.tables.append((self.context,self.rows))
            self.rows=None
    def handle_data(self,data):
        if not self.hidden:
            value=normalized(data)
            if value:
                self.text.append(value)
                if self.cell is not None: self.cell.append(value)

def read_html(raw):
    reader=TableReader(); reader.feed(raw.decode("utf-8","strict")); reader.close()
    return reader

def check_terms(raw):
    txt=normalized(" ".join(read_html(raw).text)).casefold()
    checks=["freely use, copy, distribute and transmit","attribute the bank of canada",
            "indicate if changes were made", "prior to its distribution or sale",
            "available on this website free of charge", "third-party content",
            "circumvent such limit or limits"]
    require(all(x in txt for x in checks),"current source reuse terms not verified")
    return {"license_url":TERMS,"terms_http_sha256":digest(raw),"required_notice_before_paid_distribution":True,
            "attribution":ATTRIBUTION,"third_party_content_excluded":True,"logo_redistribution_excluded":True}

def parse_html(raw):
    reader=read_html(raw)
    out=[]
    for ctx, table in reader.tables:
        if not table: continue
        header=table[0]
        if not (any("ISIN" in h for h in header) and any(h=="Par value" for h in header)): continue
        matches=[(ctx.rfind(k),k) for k in SPECS if k.casefold() in ctx.casefold()]
        require(matches,"unidentified table scope")
        # Scope nearest table, case-insensitive heading position.
        label=max((ctx.casefold().rfind(k.casefold()),k) for _,k in matches)[1]
        width,n,total,repo_total,clock,kind,issuer=SPECS[label]
        require("As of date: June 30, 2026, "+clock+" (ET)" in ctx, "as-of timestamp missing")
        require(len(header)==width,"unexpected source columns")
        require(header[0]=="Maturity","unexpected maturity column")
        require(header[1]=="Coupon rate" or "ISIN" in header[1],"unexpected coupon/ISIN column")
        require((header[-1]=="Of which on repo/loan") == (repo_total is not None),"repo column mismatch")
        rows=[]
        for row in table[1:]:
            if not any(row): continue
            require(len(row)==width,"malformed source row")
            if re.fullmatch(r"\d{4}-\d{2}-\d{2}",row[0]):
                require(date.fromisoformat(row[0]) > date.fromisoformat(ASOF),"maturity on/before as-of")
                i=1 if kind=="treasury_bill" else 2
                isin=row[i]
                par=integer(row[i+1])
                repo=integer(row[i+2]) if repo_total is not None else None
                require(valid_isin(isin) and par is not None and par>0,"bad ISIN/par")
                require(repo is None or (0<=repo<=par),"repo subset exceeds par")
                require(repo_total is None or row[i+2] in ("","-","—") or repo is not None,"bad repo subset cell")
                coupon=None if i==1 else row[1]
                require(coupon is None or re.fullmatch(r"\d+\.\d{3}",coupon) is not None,"bad coupon")
                rows.append({"maturity_date":row[0],"reported_isin":isin,"par_value":par,
                    "coupon_rate_reported":coupon,"repo_loan_par_subset":repo})
            else:
                require(row[0] in ("","Total","TOTAL"),"unrecognized non-position row")
                require(not any(x.get("label")==label for x in out),"duplicate scope")
                pi=2 if kind=="treasury_bill" else 3
                require(integer(row[pi])==total,"published scope par total mismatch")
                require(repo_total is None or integer(row[-1])==repo_total,"published repo total mismatch")
                require(len(rows)==n and sum(x["par_value"] for x in rows)==total,"row count or sum mismatch")
                require(repo_total is None or sum(x["repo_loan_par_subset"] or 0 for x in rows)==repo_total,"row repo subtotal mismatch")
                out.append({"label":label,"as_of_date":ASOF,"as_of_time_et":clock,"as_of_timestamp":ASOF+"T"+clock+":00-04:00",
                    "source_as_of_timezone_label":"ET","reported_row_count":n,"reported_par_total":total,"reported_repo_total":repo_total,
                    "security_kind":kind,"reported_issuer_name":issuer,"rows":rows})
        require(len(rows)==n and any(x["label"]==label for x in out),"source total missing")
    validate_tables(out)
    return out

def validate_tables(tables):
    require([t["label"] for t in tables]==list(SPECS),"exact scope order not verified")
    observed=[]
    for t in tables:
        width,n,total,repo_total,clock,kind,issuer=SPECS[t["label"]]
        require((t["as_of_date"],t["as_of_time_et"],t["as_of_timestamp"],t["reported_row_count"],
                 t["reported_par_total"],t["reported_repo_total"],t["security_kind"],t["reported_issuer_name"])==
                (ASOF,clock,ASOF+"T"+clock+":00-04:00",n,total,repo_total,kind,issuer),"scope metadata mismatch")
        require(len(t["rows"])==n and sum(r["par_value"] for r in t["rows"])==total,"rows mismatch")
        for row in t["rows"]:
            isin=row["reported_isin"]
            require(valid_isin(isin),"invalid ISIN")
            parts=[row["maturity_date"]]
            if kind!="treasury_bill": parts.append(row["coupon_rate_reported"])
            parts.extend([isin,str(row["par_value"])])
            if kind=="government_bond": parts.append(str(row["repo_loan_par_subset"]) if row["repo_loan_par_subset"] is not None else "-")
            if kind!="government_bond": require(row["repo_loan_par_subset"] is None,"unexpected repo subset")
            observed.append(" ".join(parts))
    require(observed==REFERENCE.strip().splitlines(),"independent source row crosscheck failed")
    ids=[r["reported_isin"] for t in tables for r in t["rows"]]
    require(len(ids)==len(set(ids))==52,"duplicate ISIN")

def extract(source_blob,license_blob,retrieved,ledger):
    terms=check_terms(license_blob)
    tables=parse_html(source_blob)
    return {"source":SOURCE,"source_url":URL,"http_response_sha256":digest(source_blob),
            "http_response_size_bytes":len(source_blob),"retrieved_at":retrieved,
            "source_extract_kind":"exact factual table data transformed; full page HTML not redistributed",
            "license":terms,"methodology_url":METHOD,
            "coverage_type":SCOPE,"frequency":"monthly_archive_month_end_settlement_snapshot",
            "source_currency_unit":None,"currency_basis":"source table par value header has no explicit currency unit",
            "tables":tables,"request_ledger":ledger}

def stage(extract_bytes,root):
    e=json.loads(extract_bytes); validate_tables(e["tables"])
    require(e["source"]==SOURCE and e["source_url"]==URL,"incorrect source extract")
    sha=digest(extract_bytes); doc=stable_id("source",SOURCE,e["http_response_sha256"],sha)
    holder=stable_id("holder",SOURCE,"Bank of Canada")
    metadata={"source_document_id":doc,"source":SOURCE,"jurisdiction":"CA","source_url":URL,
              "source_sha256":sha,"http_response_sha256":e["http_response_sha256"],"source_record_id":"boc_holdings_2026_06.html",
              "retrieved_at":e["retrieved_at"],"portfolio_as_of_date":ASOF,
              "original_public_filing_date":None,"latest_position_specific_amendment_date":None,
              "frequency":e["frequency"],"coverage_type":SCOPE,"source_scope_count":3,
              "coverage_denominator":"52 exact rows across three named tables; not Canadian market, fund or equity coverage",
              "native_currency":None,"par_currency":None,"currency_basis":e["currency_basis"],
              "license_status":"bank_own_content_conditional_permission","license_url":TERMS,
              "license":e["license"],"source_kind":SCOPE,"scope_totals":[{k:v for k,v in t.items() if k!="rows"} for t in e["tables"]],
              "methodology_url":METHOD,"source_extract_kind":e["source_extract_kind"],
              "paid_release_gate":"before distribution or sale, advise prospective purchaser of free Bank source; no logo/third-party content"}
    entities=[{"entity_observation_id":holder,"reported_name":"Bank of Canada","entity_type":"central_bank",
               "canonical_entity_id":None,"resolution_status":"source_reported_unreconciled","source_document_id":doc}]
    positions=[]; securities=[]
    for t in e["tables"]:
        for row in t["rows"]:
            isin=row["reported_isin"]; security=stable_id("security",SOURCE,isin)
            securities.append({"security_id":security,"reported_isin":isin,
                "reported_issuer_name":t["reported_issuer_name"],"canonical_security_id":None,
                "resolution_status":"reported_isin_unreconciled","source_document_id":doc,
                "security_type":t["security_kind"],"maturity_date":row["maturity_date"],
                "coupon_rate_reported":row["coupon_rate_reported"],"native_currency":None})
            positions.append({"position_id":stable_id("position",doc,t["label"],isin),
                "source_document_id":doc,"holder_observation_id":holder,"reported_holder_name":"Bank of Canada",
                "ultimate_parent_id":None,"parent_rollup_status":"unknown_not_inferred",
                "security_id":security,"reported_issuer_name":t["reported_issuer_name"],"reported_isin":isin,
                "portfolio_as_of_date":ASOF,"portfolio_as_of_timestamp":t["as_of_timestamp"],
                "source_as_of_time_et":t["as_of_time_et"],"source_as_of_timezone_label":"ET",
                "original_public_filing_date":None,"latest_position_specific_amendment_date":None,
                "effective_or_transaction_date":None,"trade_date":None,"shares":None,"market_value":None,
                "ownership_pct":None,"native_currency":None,"par_currency":None,
                "reported_par_value":str(row["par_value"]),"reported_repo_loan_par_subset":
                   str(row["repo_loan_par_subset"]) if row["repo_loan_par_subset"] is not None else None,
                "repo_subset_additive":False,"position_measure":"par_value_not_market_value",
                "coverage_type":SCOPE,"source_scope":t["label"],"security_type":t["security_kind"],
                "aggregation_eligibility":"supplemental_fixed_income_only_no_equity_fund_parent_rollup_or_repo_addition",
                "confidence":"reported"})
    return finalized_bundle(root,SOURCE,extract_bytes,".json",metadata,positions,entities,securities,[],e["retrieved_at"])

def fetch(url,path,ledger):
    require(len(ledger)<2,"source request budget exhausted")
    stamp=datetime.now(timezone.utc).isoformat()
    proc=subprocess.run(["curl","--fail","--silent","--show-error","--proto","=https","--max-time","20",
      "--connect-timeout","8","--max-filesize","5000000","--retry","0","--user-agent","CapitalSignal/ownership bounded public source validation",
      "--output",str(path),"--write-out","%{http_code}\n%{url_effective}\n%{time_total}",url],capture_output=True,text=True)
    parts=proc.stdout.splitlines()
    payload=path.read_bytes() if path.exists() else b""
    ledger.append({"source_url":url,"requested_at":stamp,"status":parts[0] if parts else None,
                   "effective_url":parts[1] if len(parts)>1 else None,"elapsed_seconds":parts[2] if len(parts)>2 else None,
                   "bytes":len(payload),"sha256":digest(payload) if payload else None,"exit_code":proc.returncode})
    require(proc.returncode==0 and parts and parts[0]=="200" and urlsplit(parts[1]).hostname=="www.bankofcanada.ca","bounded source transport failed")
    return payload

def main():
    a=argparse.ArgumentParser()
    a.add_argument("--output",type=Path,required=True)
    a.add_argument("--replay",type=Path)
    args=a.parse_args(); root=args.output; root.mkdir(parents=True,exist_ok=True)
    if args.replay:
        print(stage(args.replay.read_bytes(),root)); return
    ledger=[]; raw_terms=root/".terms.tmp"; raw_source=root/".source.tmp"
    try:
        lic=fetch(TERMS,raw_terms,ledger); check_terms(lic)
        raw=fetch(URL,raw_source,ledger)
        retrieved=datetime.now(timezone.utc).isoformat()
        e=extract(raw,lic,retrieved,ledger); path=stage(dump(e),root)
        files=json.loads((path/"manifest.json").read_text())
        print(json.dumps({"stage_path":str(path),"counts":files["counts"],"source_sha256":files["source_sha256"],
                          "exact_transport_sha256":e["http_response_sha256"],"source_requests":len(ledger)}))
    finally:
        (root/"request-ledger.json").write_bytes(dump(ledger))
        raw_terms.unlink(missing_ok=True); raw_source.unlink(missing_ok=True)

if __name__=="__main__": main()
