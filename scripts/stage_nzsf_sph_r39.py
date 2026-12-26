"""NZ Super Fund own SPH table, bounded attributed factual stage only (#75).

No linked exchange filing retrieval. A filing-date relevant-interest observation
is not a complete portfolio, a position-specific amendment, or a trade.
"""
from __future__ import annotations
import argparse, hashlib, json, re, subprocess, tempfile, time, random
from datetime import datetime, timezone
from decimal import Decimal
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin, urlsplit, urlunsplit
from international_ownership_stage import finalized_bundle, stable_id, sha256_bytes

SOURCE="nz_super_substantial_product_holdings"
URL="https://www.nzsuperfund.nz/publications/disclosures/substantial-product-holdings/"
LICENSE="https://www.nzsuperfund.nz/copyright/"
ATTRIBUTION="© Guardians of New Zealand Superannuation; NZ Super Fund"
LABELS=("date last sph filing made","issuer name","percentage holding at date of filing","exchange")
COVERAGE="publisher_selected_relevant_interest_events_not_full_portfolio"
EXPECTED_COUNT=19
MAX_BYTES=2_000_000
MAX_ATTEMPTS=4

def now(): return datetime.now(timezone.utc).isoformat()
def enc(x): return (json.dumps(x,sort_keys=True,ensure_ascii=False,indent=2)+"\n").encode()
def clean(t): return " ".join("".join(t).split())
class TableParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.tables=[]; self.table=None; self.row=None; self.cell=None; self.hidden=0; self.visible=[]
    def handle_starttag(self,tag,attrs):
        if tag in ("script","style"): self.hidden+=1
        if self.hidden: return
        if tag=="table":
            if self.table is not None: raise ValueError("nested table")
            self.table=[]
        elif tag=="tr" and self.table is not None: self.row=[]
        elif tag in ("td","th") and self.row is not None: self.cell={"text":[],"hrefs":[]}
        elif tag=="a" and self.cell is not None:
            h=dict(attrs).get("href")
            if h: self.cell["hrefs"].append(h)
    def handle_data(self,t):
        if not self.hidden:
            self.visible.append(t)
            if self.cell is not None: self.cell["text"].append(t)
    def handle_endtag(self,tag):
        if tag in ("script","style") and self.hidden: self.hidden-=1; return
        if self.hidden:return
        if tag in ("td","th") and self.cell is not None:
            self.row.append((clean(self.cell["text"]),self.cell["hrefs"])); self.cell=None
        elif tag=="tr" and self.row is not None:
            self.table.append(self.row); self.row=None
        elif tag=="table" and self.table is not None:
            self.tables.append(self.table); self.table=None

def parse(raw):
    p=TableParser();p.feed(raw.decode("utf-8","strict"));p.close();return p

def verify_license(raw):
    t=clean(parse(raw).visible).lower()
    for clause in ("reproduce this copyright material free of charge without further permission",
                   "reproduce the material accurately","do not use the material in a derogatory manner or a misleading context",
                   "acknowledge the source and copyright status of the material","does not extend to any material on this site"):
        if clause not in t: raise ValueError("license clause missing: "+clause)
    return True

def parse_rows(raw, expected_count=EXPECTED_COUNT):
    p=parse(raw)
    tables=[table for table in p.tables if any(tuple(v[0].casefold() for v in row)==LABELS for row in table)]
    if len(tables)!=1: raise ValueError("expected exactly one SPH table")
    t=tables[0]; h=next(i for i,r in enumerate(t) if tuple(v[0].casefold() for v in r)==LABELS)
    rows=[]
    for cells in t[h+1:]:
        if not any(c[0] for c in cells): continue
        if len(cells)!=4: raise ValueError("unexpected column count")
        (date,_),(issuer,links),(pct,_),(exchange,_)=cells
        try: d=datetime.strptime(date,"%d %B %Y").date().isoformat()
        except ValueError as e: raise ValueError("invalid displayed filing date") from e
        if not issuer or not re.fullmatch(r"\d{1,3}(?:\.\d{1,6})?",pct) or not 0<=Decimal(pct)<=100:
            raise ValueError("invalid reported issuer or percentage")
        if exchange not in ("NZX Main Board","Oslo Børs"): raise ValueError("unexpected exchange")
        if len(links)!=1: raise ValueError("expected a single issuer notice link")
        link=urlsplit(urljoin(URL,links[0]))
        if link.scheme not in ("https","http"): raise ValueError("invalid displayed external notice link")
        # Never retrieve notices or advertise signed/session query tokens. Link fingerprint
        # distinguishes source references without retaining query secrets.
        link_public=(urlunsplit((link.scheme,link.netloc,link.path,"","")) if not link.query and not link.fragment else None)
        rows.append({"source_row_ordinal":len(rows)+1,"reported_last_sph_filing_date":d,
                     "reported_issuer_name":issuer,"reported_holding_pct_at_filing":pct,
                     "reported_exchange":exchange,"linked_notice_url":link_public,
                     "linked_notice_href_sha256":sha256_bytes(links[0].encode()),
                     "linked_notice_host":link.hostname})
    if len(rows)!=expected_count: raise ValueError(f"row-count changed from {expected_count} to {len(rows)}; stop for review")
    if len({(r["reported_last_sph_filing_date"],r["reported_issuer_name"],r["reported_holding_pct_at_filing"],r["reported_exchange"]) for r in rows})!=len(rows):
        raise ValueError("duplicate exact source tuples")
    if [r["reported_last_sph_filing_date"] for r in rows]!=sorted((r["reported_last_sph_filing_date"] for r in rows),reverse=True):
        raise ValueError("unexpected event order")
    return rows

def fetch(url, ledger):
    for attempt in (1,2):
        if len(ledger)>=MAX_ATTEMPTS: raise RuntimeError("bounded request budget exhausted")
        with tempfile.TemporaryDirectory() as td:
            f=Path(td)/"body"
            start=now(); t=time.monotonic()
            p=subprocess.run(["curl","-sS","--fail","--proto","=https","--connect-timeout","12","--max-time","30","--max-filesize",str(MAX_BYTES),"--retry","0","-w","%{http_code}","-o",str(f),url],
                             capture_output=True,text=True,timeout=35)
            raw=f.read_bytes() if f.exists() else b""
            status=p.stdout.strip()
            ledger.append({"url":url,"start":start,"elapsed_seconds":round(time.monotonic()-t,3),
                           "http_status":status,"curl_exit":p.returncode,"bytes":len(raw),
                           "sha256":sha256_bytes(raw) if raw else None})
            if p.returncode==0 and status=="200" and 0<len(raw)<=MAX_BYTES: return raw
            transient=p.returncode in (6,7,28,35,52,56) or status in ("500","502","503","504")
            if attempt==1 and transient:
                time.sleep(2+random.random());continue
            raise RuntimeError(f"source retrieval failed HTTP={status}, curl={p.returncode}")
    raise RuntimeError("unreachable")

def stage(extract, out):
    rows=extract["rows"]; captured=extract["retrieved_at"]; encoded=enc(extract)
    sid=stable_id("source",SOURCE,URL,sha256_bytes(encoded))
    holder=stable_id("entity-observation",SOURCE,"NZ Super Fund")
    common={"source":SOURCE,"jurisdiction":"NZ","coverage_type":COVERAGE,"frequency":"event_driven_publisher_sph_summary",
            "source_url":URL,"source_document_id":sid,"source_vintage_available_from":captured,
            "original_public_filing_date":None,"latest_position_specific_amendment_date":None,
            "portfolio_as_of_date":None,"trade_date":None,"native_currency":None}
    source={**common,"source_sha256":sha256_bytes(encoded),"raw_page_sha256":extract["raw_page_sha256"],
            "raw_page_bytes":extract["raw_page_bytes"],"license_page_sha256":extract["license_page_sha256"],
            "license_page_bytes":extract["license_page_bytes"],"retrieved_at":captured,"license_url":LICENSE,
            "license_status":"permitted_attributed_publisher_facts_only","source_attribution":ATTRIBUTION,
            "source_record_id":"nzsf-sph-summary","source_document_publication_date":None,
            "source_row_denominator":len(rows),"marketwide_ownership_denominator":None,
            "source_row_denominator_basis":"exact selected rows in publisher table; not market or official filing census"}
    entity={**common,"entity_observation_id":holder,"reported_name":"NZ Super Fund",
            "entity_type":"institutional_fund_as_reported","canonical_entity_id":None,
            "ultimate_parent_id":None,"resolution_status":"unresolved"}
    positions=[]; securities=[]; holds=[]
    for r in rows:
        ordinal=r["source_row_ordinal"]; local=stable_id("source-security",sid,ordinal)
        event=r["reported_last_sph_filing_date"]
        positions.append({**common,**r,"holder_observation_id":holder,"reported_holder_name":"NZ Super Fund",
                          "position_id":stable_id("position",sid,ordinal),"security_id":local,
                          "reported_position_as_of_date":event,
                          "reported_position_as_of_date_basis":"publisher column percentage holding at date of filing",
                          "source_document_publication_date":None,"shares":None,"market_value":None,
                          "ownership_percentage":None,"voting_pct":None,"ultimate_parent_id":None,
                          "reported_isin":None,"reported_security_class":None,
                          "linked_notice_independently_retrieved":False,
                          "aggregation_eligibility":"none_issuer_event_unreconciled",
                          "canonical_eligible":False})
        securities.append({**common,"security_id":local,"reported_issuer_name":r["reported_issuer_name"],
                           "reported_exchange":r["reported_exchange"],"reported_isin":None,
                           "canonical_security_id":None,"resolution_status":"issuer_event_class_unknown"})
        holds.append({"source_document_id":sid,"position_id":positions[-1]["position_id"],
                      "security_id":local,"source_row_ordinal":ordinal,
                      "reasons":["issuer class/identity and relevant-interest basis unresolved",
                                 "publisher summary not original official filing; temporal lineage unknown",
                                 "not additive with fund direct-equity portfolio or other threshold observations"]})
    return finalized_bundle(out,SOURCE,encoded,".json",source,positions,[entity],securities,holds,captured)

def verify_bundle(p):
    manifest=json.loads((p/"manifest.json").read_text())
    for f,entry in manifest["files"].items():
        raw=(p/f).read_bytes()
        if len(raw)!=entry["bytes"] or sha256_bytes(raw)!=entry["sha256"]: raise ValueError("manifest mismatch")
        if entry["rows"] is not None and len(raw.splitlines())!=entry["rows"]:raise ValueError("row count mismatch")
    return manifest

def main():
    a=argparse.ArgumentParser();a.add_argument("--output",type=Path,required=True);a.add_argument("--offline-extract",type=Path);args=a.parse_args()
    args.output.mkdir(parents=True,exist_ok=True); ledger=[]
    try:
        if args.offline_extract: extract=json.loads(args.offline_extract.read_text())
        else:
            license_raw=fetch(LICENSE,ledger);verify_license(license_raw)
            page=fetch(URL,ledger); capture=now();rows=parse_rows(page)
            extract={"source":SOURCE,"source_url":URL,"license_url":LICENSE,"attribution":ATTRIBUTION,
                     "retrieved_at":capture,"raw_page_sha256":sha256_bytes(page),"raw_page_bytes":len(page),
                     "license_page_sha256":sha256_bytes(license_raw),"license_page_bytes":len(license_raw),"rows":rows,
                     "raw_html_retained":False,"external_notice_requests":0}
        bundle=stage(extract,args.output/"staged");m=verify_bundle(bundle)
        with tempfile.TemporaryDirectory() as td:
            replay=stage(extract,Path(td))
            if {f.name:sha256_bytes(f.read_bytes()) for f in bundle.iterdir()}!={f.name:sha256_bytes(f.read_bytes()) for f in replay.iterdir()}:
                raise ValueError("non-deterministic replay")
        receipt={"status":"verified_source_stage","capture":extract["retrieved_at"],
                 "source_requests":len(ledger),"ledger":ledger,"counts":m["counts"],
                 "canonical_eligible":0,"marketwide_ownership_denominator":None,
                 "source_selected_rows":len(extract["rows"]),"raw_page_sha256":extract["raw_page_sha256"],
                 "raw_page_bytes":extract["raw_page_bytes"],"license_page_sha256":extract["license_page_sha256"],
                 "license_page_bytes":extract["license_page_bytes"],"bundle":str(bundle.relative_to(args.output)),
                 "manifest_sha256":sha256_bytes((bundle/"manifest.json").read_bytes()),
                 "payload_count":len(m["files"]),"exact_replay_files":len(list(bundle.iterdir())),
                 "external_notice_requests":0,"canonical_merge_performed":False}
        (args.output/"receipt.json").write_bytes(enc(receipt))
    except Exception as e:
        (args.output/"failure.json").write_bytes(enc({"status":"failed_closed","reason":str(e),"ledger":ledger,
                                                     "source_requests":len(ledger),"canonical_eligible":0,
                                                     "source_positions_verified":0}))
        raise
if __name__=="__main__": main()
