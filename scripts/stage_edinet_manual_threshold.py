#!/usr/bin/env python3
"""Offline-only EDINET single-corporate threshold facts; no website crawler/API.

EDINET's Dec 11 2026 terms prohibit mechanical website acquisition. Input is
a small set of individually selected public PDF downloads already on disk.
Raw PDFs may contain third-party text and personal contacts; do not publish
them. Only corporate/numeric facts and original PDF digest enter the handoff.
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
from datetime import date
from decimal import Decimal
from pathlib import Path

from international_ownership_stage import (
    StageError, finalized_bundle, iso_timestamp, sha256_bytes, stable_id,
)

SOURCE = "edinet_manual_threshold"
TERMS = "https://disclosure2dl.edinet-fsa.go.jp/guide/static/disclosure/WZEK0030.html"
PDL = "https://www.digital.go.jp/resources/open_data/public_data_license_v1.0"
FAQ = "https://disclosure2dl.edinet-fsa.go.jp/guide/static/disclosure/WZEK0090_001.html"
URL_ROOT = "https://disclosure2dl.edinet-fsa.go.jp/searchdocument/pdf/"
ATTRIBUTION = "CapitalSignal extracted factual data from Japan FSA EDINET public filing; PDL1.0; transformed by CapitalSignal"
MAX_DOCS = 6
MAX_BYTES = 2 * 1024 * 1024
JDATE = r"(\d{4})年(\d{1,2})月(\d{1,2})日"
NUMBER = r"([0-9][0-9,]*)"
KEYS = {"format", "document_id", "source_url", "pdf_sha256", "pdf_bytes", "retrieved_at",
        "form", "report_number", "issuer_name", "securities_code", "filer_name", "filer_edinet_code",
        "partnership_name", "joint_holder_count", "obligation_date", "filing_date", "denominator_date",
        "reported_total", "potential_total", "issued_shares", "reported_pct", "previous_pct",
        "warrant_equivalents", "convertible_equivalents", "explicit_zero_stock", "acquisition_funds_jpy_thousands"}


def one(pattern, text, label, flags=re.M):
    results = list(re.finditer(pattern, text, flags))
    if len(results) != 1:
        raise StageError(f"missing or ambiguous {label}")
    return results[0]


def jd(match):
    return date(*(int(x) for x in match.groups())).isoformat()


def integer(s):
    if not re.fullmatch(r"\d+|\d{1,3}(?:,\d{3})+", s):
        raise StageError("invalid source integer")
    return int(s.replace(",", ""))


def value_after(label, text):
    # Code is printed between label and total for both 2025 and 2026 forms.
    return integer(one(r"^\s*"+label+r"\s*\n\s*[A-Z]{0,2}\s+"+NUMBER+r"\s*$",
                       text, label)[1])


def parse_pdf(pdf: Path, retrieved_at: str) -> dict:
    doc_id = pdf.stem
    if not re.fullmatch(r"S[0-9A-Z]{7}", doc_id):
        raise StageError("filename must be EDINET document identifier")
    raw = pdf.read_bytes()
    if not raw.startswith(b"%PDF-") or not 0 < len(raw) <= MAX_BYTES:
        raise StageError("invalid or oversized manual PDF")
    text = subprocess.run(["pdftotext", "-layout", str(pdf), "-"], check=True,
                          capture_output=True, timeout=30).stdout.decode("utf-8")
    return extract(text, doc_id, raw, retrieved_at)


def extract(text: str, doc_id: str, raw: bytes, retrieved_at: str) -> dict:
    # Only single legal-entity, two supported layouts. Fail closed otherwise.
    if not re.fullmatch(r"S[0-9A-Z]{7}", doc_id):
        raise StageError("invalid document identifier")
    cover = text.split("\f", 1)[0]
    if "EDINET提出書類" not in cover:
        raise StageError("not an EDINET disclosure")
    form = one(r"^【提出書類】\s+(大量保有報告書|変更報告書)(?:\s*(?:\((\d+)\)|No\.(\d+)))?\s*$", cover, "report type")
    count = int(one(r"^【提出者及び共同保有者の総数（名）】\s+(\d+)\s*$", cover, "holder count")[1])
    if count != 1:
        raise StageError("joint-holder layout requires reconciliation")
    header = one(r"^\s*(.+株式会社)\((E\d{5})\)\s*$", cover, "corporate EDINET filer")
    filer, code = header[1].strip(), header[2]
    if not re.search(r"個人・法人の別\s+法人（株式会社）", text):
        raise StageError("non-corporate or unrecognized filer")
    holder = one(r"^\s*氏名又は名称\s+(.+株式会社)\s*$", text, "reported corporate holder")[1].strip()
    if holder != filer:
        raise StageError("corporate header and holder disagree")
    # Only capture a legal partnership name, never representative/contact lines.
    partnership = re.search(r"^【氏名又は名称】\s+([^\n]+投資事業有限責任組合\d+号)\s*\n\s*無限責任組合員\s+(.+株式会社)\s*$", cover, re.M)
    if partnership and partnership[2].strip() != filer:
        raise StageError("general partner identity differs")
    issuer = one(r"^\s*発行者の名称\s+(.+株式会社)\s*$", text, "listed issuer")[1].strip()
    sec_code = one(r"^\s*証券コード\s+([0-9A-Z]{4})\s*$", text, "securities code")[1]
    obligation = jd(one(r"^【報告義務発生日】\s+"+JDATE+r"\s*$", cover, "obligation date"))
    filing = jd(one(r"^【提出日】\s+"+JDATE+r"\s*$", cover, "filing date"))
    denominator = jd(one(r"^\s*（"+JDATE+r"現在）\s*$", text, "denominator date"))
    # The two known rendered layouts use T/U/V and AB/AD/AE respectively.
    total = value_after("保有株券等の数（総数）", text)
    issued = value_after("発行済株式等総数（株・口）", text)
    old = obligation < "2026-05-01"
    if old:
        potential = value_after("保有潜在株券等の数", text)
        pct = one(r"上記提出者の株券等保有割合（％）\s*\n\s*(\d+\.\d{2})\s*\n\s*（T/", text, "old percentage")[1]
    else:
        # New layout has a multi-line potential total formula. Explicit
        # zero holder has empty potential fields; distinguish from inferred zero.
        p = re.search(r"保有潜在株券等の数\s*\n（A\+B[^\n]*?\s+(\d[\d,]*)\s*\n\s*\+M", text)
        potential = integer(p[1]) if p else None
        ae = re.search(r"^\s*提出者及び共同保有者の保有潜在株券等の\s*\n\s*AE\s*([\d,]+)?[ \t]*\n\s*数",text,re.M)
        af = re.search(r"^\s*保有潜在株券等のうち共同保有者間で引渡\s*\n[^\n]*AF[ \t]*([\d,]+)?[ \t]*\n",text,re.M)
        if ae is None or af is None or (integer(ae[1]) if ae[1] else None)!=potential or af[1] is not None:
            raise StageError("unreconciled post-May 2026 potential denominator or deduction")
        pct = one(r"上記提出者の株券等保有割合（％）\s*\n\s*(\d+\.\d{2})\s*\n\s*（AB/", text, "new percentage")[1]
    prior = re.search(r"直前の報告書に記載された\s*\n\s*(\d+\.\d{2})\s*\n\s*株券等保有割合", text)
    stock = re.search(r"^株券又は投資証券等（株・口）[ \t]+([^\n]+)$", text, re.M)
    stock_zero = bool(stock and stock[1].strip() == "0")
    warrant = re.search(r"\bH\s+"+NUMBER+r"(?:\s+O)?\s*$", text, re.M)
    convertible = re.search(r"\bI\s+"+NUMBER+r"(?:\s+P)?\s*$", text, re.M)
    funds = integer(one(r"^取得資金合計（千円）[^\n]*?\s+"+NUMBER+r"\s*$", text, "acquisition funds (thousand JPY)")[1])
    result = {"format":"edinet-factual-extract-v1", "document_id":doc_id,
              "source_url":URL_ROOT+doc_id+".pdf", "pdf_sha256":sha256_bytes(raw),
              "pdf_bytes":len(raw), "retrieved_at":iso_timestamp(retrieved_at,field="retrieved_at"),
              "form":"initial" if form[1]=="大量保有報告書" else "change",
              "report_number":int(form[2] or form[3]) if (form[2] or form[3]) else None,
              "issuer_name":issuer, "securities_code":sec_code, "filer_name":filer,
              "filer_edinet_code":code, "partnership_name":partnership[1] if partnership else None,
              "joint_holder_count":count,"obligation_date":obligation,"filing_date":filing,
              "denominator_date":denominator,"reported_total":total,"potential_total":potential,
              "issued_shares":issued,"reported_pct":pct,"previous_pct":prior[1] if prior else None,
              "warrant_equivalents":integer(warrant[1]) if warrant else None,
              "convertible_equivalents":integer(convertible[1]) if convertible else None,
              "explicit_zero_stock":stock_zero,"acquisition_funds_jpy_thousands":funds}
    check(result)
    return result


def check(f):
    if set(f)!=KEYS or f["format"]!="edinet-factual-extract-v1":
        raise StageError("unexpected facts or potentially sensitive field")
    if (not re.fullmatch(r"S[0-9A-Z]{7}", f["document_id"]) or
        f["source_url"]!=URL_ROOT+f["document_id"]+".pdf" or
        not re.fullmatch(r"[a-f0-9]{64}", f["pdf_sha256"]) or
        not 0 < f["pdf_bytes"] <= MAX_BYTES):
        raise StageError("invalid source provenance")
    if (f["joint_holder_count"]!=1 or not re.fullmatch(r"E\d{5}", f["filer_edinet_code"]) or
        not re.fullmatch(r"[0-9A-Z]{4}", f["securities_code"]) or
        not f["filer_name"].endswith("株式会社") or not f["issuer_name"].endswith("株式会社") or
        (f["partnership_name"] is not None and not re.fullmatch(r"[^\n]+投資事業有限責任組合\d+号", f["partnership_name"]))):
        raise StageError("identity or joint-holder ambiguity")
    if not (date.fromisoformat(f["denominator_date"])==date.fromisoformat(f["obligation_date"])<=date.fromisoformat(f["filing_date"])):
        raise StageError("chronology mismatch")
    if f["form"] not in ("initial","change") or (f["form"]=="initial" and f["report_number"] is not None):
        raise StageError("unhandled amendment/filing form")
    if f["form"]=="change" and (not f["report_number"] or f["previous_pct"] is None):
        raise StageError("change lineage missing")
    total, potential, issued = f["reported_total"],f["potential_total"],f["issued_shares"]
    if not all(type(v) is int and v>=0 for v in (total,issued,f["acquisition_funds_jpy_thousands"])) or issued<=0:
        raise StageError("invalid integer fact")
    if total:
        # Only fully reconciled potential-instrument positions; never plain shares.
        if (potential!=total or f["explicit_zero_stock"] or
            not all(type(x) is int and x>=0 for x in (f["warrant_equivalents"],f["convertible_equivalents"])) or
            f["warrant_equivalents"]+f["convertible_equivalents"]!=total or not f["partnership_name"]):
            raise StageError("non-potential or mixed instrument components unsupported")
    elif not f["explicit_zero_stock"] or potential not in (0,None) or any(
        f[x] not in (None,0) for x in ("warrant_equivalents","convertible_equivalents")):
        raise StageError("zero is not explicitly supported")
    if not re.fullmatch(r"\d+\.\d{2}",f["reported_pct"]) or abs(
        Decimal(total)*100/(issued+(potential or 0))-Decimal(f["reported_pct"]))>Decimal("0.01"):
        raise StageError("reported percentage does not reconcile")
    iso_timestamp(f["retrieved_at"],field="retrieved_at")


def stage_facts(facts: list[dict], output: Path) -> list[Path]:
    if not 1<=len(facts)<=MAX_DOCS or len({f["document_id"] for f in facts})!=len(facts):
        raise StageError("manual batch budget exceeded or duplicate document")
    for f in facts: check(f)
    bundles=[]
    for f in sorted(facts,key=lambda r:(r["filing_date"],r["document_id"])):
        holder=stable_id("reported-holder",SOURCE,f["filer_edinet_code"],f["partnership_name"])
        sec=stable_id("reported-security",SOURCE,f["securities_code"])
        pos=stable_id("position-observation",SOURCE,f["document_id"],f["pdf_sha256"])
        prior=[p for p in facts if p["form"]=="initial" and p["filer_edinet_code"]==f["filer_edinet_code"]
               and p["partnership_name"]==f["partnership_name"] and p["issuer_name"]==f["issuer_name"]
               and p["securities_code"]==f["securities_code"] and p["filing_date"]<f["filing_date"]
               and p["reported_pct"]==f["previous_pct"]]
        linked = prior[0] if f["form"]=="change" and f["report_number"]==1 and len(prior)==1 else None
        initial=f if f["form"]=="initial" else linked
        # Bind the derived vintage to its actual linkage inputs. A later-found
        # initial report creates a new immutable derived vintage rather than
        # overwriting the previous one; same source position ID for deduplication.
        evidence={"facts":f,"matched_initial":(
            {k:initial[k] for k in ("document_id","pdf_sha256","filing_date","reported_pct")}
            if initial else None),"adapter_contract":"edinet-manual-threshold-v1"}
        raw=(json.dumps(evidence,sort_keys=True,ensure_ascii=False)+"\n").encode()
        digest=sha256_bytes(raw)
        source_id=stable_id("source",SOURCE,f["document_id"],f["pdf_sha256"],digest)
        q=[]
        if f["form"]=="change" and linked is None:
            q.append({"source_document_id":source_id,"reason":"initial_or_prior_report_unresolved",
                      "reported_edinet_filer_code":f["filer_edinet_code"],"reported_security_code":f["securities_code"]})
        # Fund/manager/legal-holder classification and cross-entity ownership are
        # not equivalent; do not aggregate this source total with components or 13F.
        q.append({"source_document_id":source_id,"reason":"corporate_filer_partnership_or_joint_holder_rollup_unresolved",
                  "reported_edinet_filer_code":f["filer_edinet_code"],"reported_partnership_name":f["partnership_name"]})
        doc={"source_document_id":source_id,"source":SOURCE,"jurisdiction":"JP","source_url":f["source_url"],
             "source_record_id":f["document_id"],"source_sha256":digest,"original_pdf_sha256":f["pdf_sha256"],
             "original_pdf_bytes":f["pdf_bytes"],"source_payload_kind":"redacted_derived_factual_extract_not_original_pdf",
             "retrieved_at":f["retrieved_at"],"license_url":PDL,"source_terms_url":TERMS,"source_faq_url":FAQ,
             "license_status":"PDL1.0 factual data; third-party rights retained; no mechanical website acquisition",
             "attribution":ATTRIBUTION,"frequency":"event_driven_threshold_disclosure",
             "coverage_type":"selected_manual_threshold_reports_not_full_portfolio",
             "reported_filing_date":f["filing_date"],"portfolio_as_of_date":None,
             "document_type":f["form"],"document_number":f["report_number"],
             "public_dissemination_timestamp":None}
        entity={"entity_id":holder,"reported_name":f["filer_name"],"reported_edinet_code":f["filer_edinet_code"],
                "reported_partnership_name":f["partnership_name"],"entity_type":"corporate_threshold_filer",
                "canonical_entity_id":None,"resolution_status":"unresolved_filer_fund_firm_not_beneficial_owner",
                "source_document_id":source_id}
        security={"security_id":sec,"reported_issuer_name":f["issuer_name"],"reported_local_security_code":f["securities_code"],
                  "reported_isin":None,"reported_share_class":None,"canonical_security_id":None,
                  "resolution_status":"local_code_issuer_unreconciled_instrument_share_class","source_document_id":source_id}
        position={"position_id":pos,"source_document_id":source_id,"source_record_id":f["document_id"],
                  "holder_observation_id":holder,"security_id":sec,"reported_holder_name":f["filer_name"],
                  "reported_partnership_name":f["partnership_name"],"reported_issuer_name":f["issuer_name"],
                  "reported_local_security_code":f["securities_code"],"reported_isin":None,"reported_share_class":None,
                  "portfolio_as_of_date":None,"reported_threshold_position_date":f["obligation_date"],
                  "reported_threshold_position_date_basis":"report obligation and issued denominator date coincide",
                  "reported_denominator_date":f["denominator_date"],"reported_filing_date":f["filing_date"],
                  "original_public_filing_date":initial["filing_date"] if initial else None,
                  "original_public_filing_date_basis":"stated submission date of retrieved public initial report; dissemination time unverified" if initial else None,
                  "original_public_filing_source_record_id":initial["document_id"] if initial else None,
                  "latest_position_specific_disclosure_date":f["filing_date"],
                  "latest_position_specific_amendment_date":None,"trade_date":None,
                  "reported_threshold_share_equivalent_count":str(f["reported_total"]),
                  "reported_potential_share_equivalents":str(f["potential_total"]) if f["potential_total"] is not None else None,
                  "reported_warrant_equivalents":str(f["warrant_equivalents"]) if f["warrant_equivalents"] is not None else None,
                  "reported_convertible_equivalents":str(f["convertible_equivalents"]) if f["convertible_equivalents"] is not None else None,
                  "reported_issued_share_denominator":str(f["issued_shares"]),
                  "reported_threshold_holding_pct":f["reported_pct"],"previous_reported_pct":f["previous_pct"],
                  "shares":None,"voting_rights":None,"market_value":None,"native_currency":"JPY",
                  "native_currency_basis":"reported acquisition funding, not position market value",
                  "reported_acquisition_funds":str(f["acquisition_funds_jpy_thousands"]*1000),
                  "reported_acquisition_funds_currency":"JPY","reported_acquisition_funds_original_unit":"JPY thousands",
                  "ultimate_parent_id":None,"parent_rollup_status":"unresolved_filer_partnership",
                  "coverage_type":"threshold_not_full_portfolio",
                  "aggregation_eligibility":"withheld_nonadditive_potential_instruments_or_joint_relationship",
                  "confidence":"reported_threshold_total_unreconciled"}
        bundle=finalized_bundle(output,SOURCE,raw,".json",doc,[position],[entity],[security],q,f["retrieved_at"])
        verify_bundle(bundle, {"source_documents.jsonl":[doc],"positions.jsonl":[position],
                               "entities.jsonl":[entity],"securities.jsonl":[security],"quarantine.jsonl":q},raw)
        bundles.append(bundle)
    return bundles


def verify_bundle(bundle, expected_rows, raw):
    manifest=json.loads((bundle/"manifest.json").read_text(encoding="utf-8"))
    expected={"source.json":raw}
    for name,rows in expected_rows.items():
        expected[name]="".join(json.dumps(row,sort_keys=True,ensure_ascii=False)+"\n" for row in rows).encode()
    if set(manifest["files"])!=set(expected) or manifest["source_sha256"]!=sha256_bytes(raw):
        raise StageError("unexpected manifest vintage")
    for name,payload in expected.items():
        entry=manifest["files"][name]
        count=None if name=="source.json" else len(expected_rows[name])
        if ((bundle/name).read_bytes()!=payload or entry["sha256"]!=sha256_bytes(payload)
                or entry["bytes"]!=len(payload) or entry["rows"]!=count):
            raise StageError("immutable bundle verification failed: "+name)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    sub=p.add_subparsers(dest="cmd",required=True)
    x=sub.add_parser("extract");x.add_argument("pdf_dir",type=Path);x.add_argument("output",type=Path)
    y=sub.add_parser("stage");y.add_argument("facts",type=Path);y.add_argument("output",type=Path)
    a=p.parse_args()
    if a.cmd=="extract":
        from datetime import datetime,timezone
        pdfs=sorted(a.pdf_dir.glob("S*.pdf"))
        if not 1<=len(pdfs)<=MAX_DOCS: raise StageError("manual batch budget exceeded")
        facts=[parse_pdf(pdf,datetime.fromtimestamp(pdf.stat().st_mtime,timezone.utc).isoformat()) for pdf in pdfs]
        a.output.write_text(json.dumps(facts,indent=2,sort_keys=True,ensure_ascii=False)+"\n",encoding="utf-8")
    else:
        for b in stage_facts(json.loads(a.facts.read_text(encoding="utf-8")),a.output): print(b)

if __name__=="__main__": main()
