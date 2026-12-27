#!/usr/bin/env python3
"""Offline #75 current October SEC N-PORT private handoff, no admissions.

Uses only retained ledger/archive and normalized cache; exact source ordinals,
separate fund share classes and security identifiers, currency attributes,
explicit current-period lineage and holding eligibility. No database/network.
"""
import argparse
from collections import Counter, defaultdict
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
import gzip
import hashlib
import io
import json
from pathlib import Path
import re
import tarfile
from xml.etree import ElementTree as ET

import prepare_ownership_march_raw_witness as w

MAIN = "54ca353f091ed93e0c672bf37ccc2898c00fc351"
LEDGER_BLOB = "067d5c11910959698b506e1b0d97894db52945da"
LEDGER_SHA = "926c5355ee6e42e3d63a8dd339690548009b18120aa6e610d7fcfa290c7c2eec"
NORMALIZED_TREE = "2c743fa3d585a3fd246f3d958a53062950cc659f"
FUND_TREE = "3527601623e75051ae7511c045211d9fe7e3446b"
MARKET_MANIFEST_BLOB = "3a87c2d64ad1d26024c9d64d329c4608da230ff1"
PERIOD = "2026-10-31"
CUTOFF = "2026-12-27"
SCOPE = {
    "0001099263-26-012363": ("0000313212", "S000001492", 75),
    "0001410368-26-136713": ("0000351601", "S000001591", 448),
    "0000035402-26-008285": ("0000754510", "S000007197", 132),
}
NS = "{http://www.sec.gov/edgar/nport}"
PILOTS = {"cusip:037833100": "AAPL", "cusip:49271V100": "KDP",
          "cusip:67066G104": "NVDA", "cusip:78409V104": "SPGI"}
COLUMNS = ("lane", "security_id", "issuer_name", "reporter_id", "reporter_name",
           "shares", "value_usd", "accession", "source_row", "filing_date",
           "source_url", "report_period")


def require(ok, label):
    if not ok:
        raise ValueError(label)


def pin(b):
    return {"bytes": len(b), "sha256": w.h(b), "git_blob": w.git(b)}


def stable(v):
    return json.dumps(v, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
                      allow_nan=False).encode()


def json_value(v):
    return json.loads(v, parse_float=Decimal)


def direct(node, tag, optional=False):
    found = [n for n in node if n.tag == NS + tag]
    local = [n for n in node if w.local(n) == tag.lower()]
    require(len(found) == len(local), "foreign_namespace:" + tag)
    if optional and not found:
        return None
    require(len(found) == 1, "direct_scope:" + tag)
    return found[0]


def scalar(node, tag, optional=False):
    n = direct(node, tag, optional)
    if n is None:
        return None
    require(not len(n) and n.text is not None, "scalar_scope:" + tag)
    return n.text.strip()


def currency(node, cached):
    """Recover explicitly reported currencyConditional attributes, never invent FX."""
    raw_direct = scalar(node, "curCd", True)
    conditional = direct(node, "currencyConditional", True)
    if conditional is not None:
        require(not len(conditional) and not (conditional.text or "").strip(),
                "currency_conditional_not_scalar")
        require(set(conditional.attrib) == {"curCd", "exchangeRt"}, "currency_conditional_attributes")
        raw_code = conditional.get("curCd")
        rate = w.number(conditional.get("exchangeRt"))
        require(rate is not None and rate > 0, "invalid_reported_exchange_rate")
        require(raw_direct is None, "conflicting_currency_contexts")
        basis = "source_conditional_attributes"
    else:
        raw_code, rate, basis = raw_direct, None, "direct_currency_code"
    require(raw_code is not None and re.fullmatch(r"[A-Z]{3}", raw_code), "native_currency_unavailable")
    held = bool(cached and cached != raw_code)
    return {"reported_native_currency": raw_code, "reported_exchange_rate": w.decstr(rate),
            "currency_source_basis": basis, "normalized_currency": cached or None,
            "conditional_currency_recovered": conditional is not None and not cached,
            "normalized_currency_disagrees": held, "reported_value_currency": "USD"}


def xml_fund(raw, ledger):
    meta, source_positions = w.originals(raw, ledger)
    require(meta["family"] == "fund" and meta["form"] == "NPORT-P", "not_original_fund")
    require(meta["portfolio_date"] == PERIOD and meta["public_filing_date"] <= CUTOFF
            and meta["knowledge_date"] <= CUTOFF, "wrong_current_portfolio_or_cutoff")
    header = raw.split(b"<DOCUMENT>", 1)[0]
    primary = []
    for doc in re.findall(rb"<DOCUMENT>(.*?)</DOCUMENT>", raw, re.S):
        types = re.findall(rb"^<TYPE>[ \t]*([^\r\n<]+)", doc, re.M)
        if types == [b"NPORT-P"]:
            xml = re.findall(rb"<XML>\s*(.*?)\s*</XML>", doc, re.S)
            require(len(xml) == 1, "primary_xml_scope")
            names = re.findall(rb"^<FILENAME>[ \t]*([^\r\n<]+)", doc, re.M)
            require(len(names)==1 and re.fullmatch(rb"[A-Za-z0-9_.-]+\.xml",names[0]),"primary_filename")
            primary.append((ET.fromstring(xml[0]),names[0].decode()))
    require(len(primary) == 1 and primary[0][0].tag == NS + "edgarSubmission", "primary_namespace")
    root, primary_filename = primary[0]
    head, form = direct(root, "headerData"), direct(root, "formData")
    require(scalar(head, "submissionType") == "NPORT-P" and scalar(head, "isConfidential") == "false",
            "nonpublic_or_wrong_form")
    gen = direct(form, "genInfo")
    items = direct(form, "invstOrSecs")
    rows = [n for n in items if n.tag == NS + "invstOrSec"]
    require(len(rows) == len(items) == len(source_positions)
            and [ET.tostring(n) for n in rows] == [ET.tostring(n) for n in source_positions],
            "position_scope_not_direct")
    fi = direct(head, "filerInfo")
    sci = direct(fi, "seriesClassInfo")
    series = scalar(sci, "seriesId")
    require(series == meta["series_id"] == scalar(gen, "seriesId"), "series_scope_conflict")
    require(scalar(gen, "repPdDate") == PERIOD, "portfolio_xml_date_conflict")
    xml_classes = [x.text.strip() for x in sci if x.tag == NS + "classId" and x.text and not len(x)]
    header_classes = [x.decode() for x in re.findall(rb"<CLASS-CONTRACT-ID>(C\d{9})\b", header)]
    require(xml_classes and len(set(xml_classes)) == len(xml_classes)
            and sorted(xml_classes) == sorted(header_classes), "class_roster_conflict")
    require(all(re.fullmatch(r"C\d{9}", s) for s in xml_classes), "class_identifier")
    require(set(re.findall(rb"<SERIES-ID>(S\d{9})\b", header)) == {series.encode()},
            "header_series_scope")
    require(scalar(gen, "regCik") == ledger["cik"], "reporter_cik")
    fi2 = direct(form, "fundInfo")
    assets = w.number(scalar(fi2, "totAssets"))
    meta.update(primary_xml_source_url=f"https://www.sec.gov/Archives/edgar/data/{int(ledger['cik'])}/{ledger['accession'].replace('-','')}/{primary_filename}",
                series_share_class_ids=sorted(xml_classes),
                series_share_class_scope="filing series roster; holdings not duplicated by class",
                total_assets_reported_usd=w.decstr(assets),
                report_period_end_field=scalar(gen, "repPdEnd"),
                is_final_filing=scalar(gen, "isFinalFiling"))
    return meta, rows


def verify_lineage(context, series, accession, registrant_cik):
    # All normalized cached NPORT records of the relevant registrants since
    # portfolio date are enumerated; not a statement about missing archive data.
    relevant = [r for r in context if r["registrant_cik"] == registrant_cik and r["portfolio_date"] >= PERIOD]
    if any(not re.fullmatch(r"S\d{9}",r.get("series_id") or "") or r["series_id"]=="S000000000" for r in relevant):
        return False, "unresolved_series_within_current_registrant_window"
    same = [r for r in relevant if r["series_id"] == series and r["portfolio_date"] == PERIOD]
    if len(same) != 1 or same[0]["accession"] != accession or same[0]["form"] != "NPORT-P":
        return False, "ambiguous_retained_same_series_portfolio_lineage"
    later = [r for r in relevant if r["series_id"] == series and r["portfolio_date"] > PERIOD]
    if later:
        return False, "later_retained_portfolio_exists"
    return True, None


def project_position(n, row, catalog, meta, ordinal, lineage_ok):
    # Existing independent source witness checks exact cache quantities, USD,
    # context and literal identifiers; recover supported conditional FX separately.
    v, reasons = w.position(n, row, "fund")
    c = currency(n, row.get("currency_code"))
    if c["normalized_currency_disagrees"]:
        reasons.append("native_currency_cache_conflict")
    if v["cache_float_projection"]:
        reasons.append("cache_rounded_source_amount")
    cusip = v["cusip_reported"] or ""
    sid = "cusip:" + cusip if w.cusip_valid(cusip) else None
    if not sid:
        reasons.append("canonical_cusip_unresolved_isin_only_or_missing")
    elif sid not in catalog:
        reasons.append("security_key_not_witnessed_in_retained_market_catalog")
    if v["asset_category"] != "EC" or v["quantity_unit"] != "NS" or v["payoff_profile"] != "Long":
        reasons.append("not_long_common_equity_number_of_shares")
    try:
        qty, usd = w.number(v["quantity"], True), w.number(v["value_usd"], True)
        if qty is None or qty <= 0 or usd is None or usd < 0:
            reasons.append("ineligible_quantity_or_value")
    except InvalidOperation:
        reasons.append("invalid_quantity_or_value")
    if not lineage_ok:
        reasons.append("unverified_current_retained_lineage")
    country = scalar(n, "invCountry", True)
    if not country or not re.fullmatch(r"[A-Z]{2}", country):
        reasons.append("reported_investment_country_unavailable")
    v.update(**c, accession=meta["accession"], source_row=ordinal,
             reporter_id=meta["reporter_id"], registrant_id=meta["registrant_id"],
             security_id_candidate=sid, alternate_source_id_candidate=v["security_id_candidate"],
             existing_market_security_key_witness=(sid in catalog if sid else False),
             source_reported_investment_country=country,
             portfolio_date=meta["portfolio_date"], public_filing_date=meta["public_filing_date"],
             accepted_at=meta["accepted_at"], knowledge_date=meta["knowledge_date"],
             source_url=meta["source_uri"], raw_submission_sha256=meta["source_sha256"],
             source_row_xml_sha256=w.h(ET.tostring(n)), normalized_row_sha256=w.h(stable(
                 {k: str(x) if isinstance(x, Decimal) else x for k, x in row.items()})),
             latest_source_filing_date=meta["public_filing_date"],
             first_public_disclosure_candidate=None, latest_position_specific_update_candidate=None,
             separately_sourced_effective_date=None, trade_date=None,
             scope="SEC series-level reported portfolio, not beneficial lookthrough or class rollup",
             holds=sorted(set(reasons)))
    return v


def classify_duplicates(rows):
    groups = defaultdict(list)
    for row in rows:
        if row.get("security_id_candidate"):
            groups[(row["reporter_id"], row["security_id_candidate"])].append(row)
    for group in groups.values():
        if len(group) > 1:
            for row in group:
                row["holds"] = sorted(set(row["holds"] + ["repeated_security_key_in_series_no_aggregation"]))
    for row in rows:
        row["candidate_status"] = "source_witnessed_admission_candidate" if not row["holds"] else "held"
        if not row["holds"]:
            row["first_public_disclosure_candidate"] = row["public_filing_date"]
            row["latest_position_specific_update_candidate"] = row["public_filing_date"]
            row["event_candidate"] = "original"
        else:
            row["first_public_disclosure_candidate"] = None
            row["latest_position_specific_update_candidate"] = None
            row["event_candidate"] = None
    return rows


def reciprocal(rows, meta_by_acc):
    cols = []
    for row in rows:
        if row["candidate_status"] != "source_witnessed_admission_candidate":
            continue
        m = meta_by_acc[row["accession"]]
        cols.append(dict(zip(COLUMNS, ("fund", row["security_id_candidate"], row["issuer"],
                    row["reporter_id"], m["reporter_name"], row["quantity"], row["value_usd"],
                    row["accession"], row["source_row"], row["public_filing_date"], row["source_url"],
                    row["portfolio_date"]))))
    def key(r):
        return r["accession"], r["source_row"]
    require(len({key(r) for r in cols}) == len(cols), "duplicate_candidate_ordinal")
    issuer = sorted(cols, key=lambda r: (r["security_id"], r["reporter_id"], *key(r)))
    reporter = sorted(cols, key=lambda r: (r["reporter_id"], r["security_id"], *key(r)))
    require(sorted(issuer, key=key) == sorted(reporter, key=key), "reciprocal_mismatch")
    return issuer, reporter


def checked_tree(path, sha):
    b = path.read_bytes()
    t = json.loads(b)
    require(t["sha"] == sha and t.get("truncated") is False, "pinned_complete_tree")
    require(len({x["path"] for x in t["tree"]}) == len(t["tree"]), "duplicate_tree_path")
    # Reconstruct exact Git tree bytes, not merely trust the response's SHA label.
    data = b"".join((x["mode"].lstrip("0") + " " + x["path"]).encode() + b"\0" +
                    bytes.fromhex(x["sha"]) for x in sorted(t["tree"],key=lambda x:
                    x["path"] + ("/" if x["type"] == "tree" else "")))
    require(hashlib.sha1(f"tree {len(data)}\0".encode()+data).hexdigest() == sha, "tree_identity")
    return {x["path"]: x for x in t["tree"]}


def exact_blob(path, tree_entry):
    b = path.read_bytes()
    require(w.git(b) == tree_entry["sha"] and len(b) == tree_entry["size"], "source_blob_pin")
    return b


def context_census(root, ledger, normalized):
    ciks = {x[0] for x in SCOPE.values()}
    selection = {a:r for a,r in ledger.items() if r.get("cik") in ciks and
                 r.get("form", "").startswith("NPORT") and PERIOD <= r.get("filing_date", "") <= CUTOFF}
    require(len(selection) <= 100 and set(SCOPE) <= set(selection), "bounded_complete_context")
    ctx = []
    for a,r in sorted(selection.items()):
        name = a + ".json.gz"
        require(r["status"] == "archived" and r.get("normalized_files") == ["history/normalized/funds/"+name],
                "retained_context_missing_normalized_source")
        p = root/name
        if not p.exists():
            p = root/"context"/name
        b = exact_blob(p, normalized[name])
        q = json_value(gzip.decompress(b))
        require(q["accession"] == a and q["registrant_cik"] == r["cik"]
                and q["filing_date"] == r["filing_date"] and q["form"] == r["form"], "context_identity")
        date.fromisoformat(q["report_date"])
        require(q["report_date"] <= q["filing_date"], "context_chronology")
        ctx.append(dict(accession=a, registrant_cik=r["cik"], series_id=q.get("series_id"),
                        form=q["form"], portfolio_date=q["report_date"], filing_date=q["filing_date"],
                        normalized=pin(b), raw_sha256=r["sha256"]))
    return ctx


def snapshot_correspondence(snapshot, normalized, primary_source=None):
    require(all(snapshot.get(k) == normalized[k] for k in
                ("accession","series_id","fund_id","identity_basis","report_date",
                 "filing_date","registrant_cik","reported_position_count","fund_name")), "snapshot_identity")
    require(snapshot.get("source") in {normalized["source"], primary_source} and snapshot.get("source") is not None,
            "snapshot_source_accession_link")
    # Derived snapshot has exact selected accession and conserved ordinal order.
    # It may contain additional presentation fields, but source fields must agree.
    raw = normalized["holdings"]; view = snapshot["holdings"]
    require(len(raw) == len(view), "snapshot_count_mismatch")
    for a,b in zip(raw, view):
        require(all(k in b and b[k] == v for k,v in a.items()), "snapshot_ordinal_drift")
    return len(raw)


def write_jsonl(path, rows):
    raw = b"".join(stable(r) + b"\n" for r in rows)
    path.write_bytes(gzip.compress(raw, mtime=0))
    return {"rows":len(rows), **pin(path.read_bytes()), "uncompressed_sha256":w.h(raw)}


def prepare(root, shards, out):
    if out.exists() and any(out.iterdir()):
        raise ValueError("output_must_be_empty")
    out.mkdir(parents=True, exist_ok=True)
    ledger_b = (root/"current-ledger.gz").read_bytes()
    require(w.h(ledger_b) == LEDGER_SHA and w.git(ledger_b) == LEDGER_BLOB, "ledger_pin")
    ledger = json.loads(gzip.decompress(ledger_b))
    normalized = checked_tree(root/"normalized-funds-tree.json", NORMALIZED_TREE)
    fund_tree = checked_tree(root/"funds-tree.json", FUND_TREE)
    context = context_census(root, ledger, normalized)
    market_b = (root/"market-manifest.json").read_bytes()
    require(w.git(market_b) == MARKET_MANIFEST_BLOB, "market_manifest_pin")
    market = json.loads(market_b); cat_b = (root/"catalog.json.gz").read_bytes()
    desc = market["assets"]["catalog.json.gz"]
    require(w.h(cat_b) == desc["sha256"] and len(cat_b) == desc["bytes"], "market_catalog_pin")
    cat = json.loads(gzip.decompress(cat_b))
    require(len(cat) == desc["rows"], "market_catalog_count")
    catalog = {x[1]: x for x in cat if x[0] == "security"}
    require(len(catalog) == sum(x[0] == "security" for x in cat)
            and all(catalog[k][-1] == v for k,v in PILOTS.items()), "prior_market_security_identity")
    rows, filings, raw_pins, rejected = [], [], {}, []
    for a,(cik,sid,expected_n) in sorted(SCOPE.items()):
        r = ledger[a]
        require(r["cik"] == cik and r["form"] == "NPORT-P" and r["status"] == "archived",
                "target_ledger_identity")
        name = a + ".json.gz"; b = exact_blob(root/name, normalized[name])
        d = json_value(gzip.decompress(b))
        require(d["series_id"] == d["fund_id"] == sid and d["identity_basis"] == "sec_series_id"
                and d["reported_position_count"] == len(d["holdings"]) == expected_n
                and d["source"] == r["source"] == f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/{a}.txt"
                and d["report_date"] == PERIOD, "target_cache_scope")
        roster = sorted(k for k in fund_tree if k.startswith(sid+"-") and k.endswith(".json"))
        latest = sid+"-"+PERIOD+".json"
        require(roster and roster[-1] == latest, "not_latest_retained_selected_snapshot")
        snap_b = exact_blob(root/latest, fund_tree[latest])
        snap = json_value(snap_b)
        asset = shards/(r["release_asset_sha256"]+".tar")
        require(asset.stat().st_size <= 160_000_000, "shard_bound")
        with asset.open("rb") as f:
            require(hashlib.file_digest(f,"sha256").hexdigest() == r["release_asset_sha256"], "shard_sha")
        with tarfile.open(asset,"r:") as tar:
            members = [m for m in tar.getmembers() if m.name == r["raw_file"]]
            require(len(members)==1 and members[0].isfile() and members[0].size==r["archive_bytes"],"member_scope")
            member=tar.extractfile(members[0]).read()
        with gzip.GzipFile(fileobj=io.BytesIO(member)) as f:
            raw=f.read(r["raw_bytes"]+1)
        require(len(raw)==r["raw_bytes"] and w.h(raw)==r["sha256"],"raw_submission_pin")
        meta, nodes = xml_fund(raw,r)
        require(meta["series_id"]==sid and meta["portfolio_date"]==d["report_date"]
                and meta["public_filing_date"]==d["filing_date"] and len(nodes)==expected_n
                and w.number(meta["total_assets_reported_usd"])==w.number(d["total_assets_reported"]),
                "raw_cache_fund_identity")
        try:
            n = snapshot_correspondence(snap,d,meta["primary_xml_source_url"])
        except ValueError as exc:
            n=0
            snapshot_error=str(exc)
        else:
            snapshot_error=None
        l_ok,l_reason=verify_lineage(context,sid,a,cik)
        meta.update(normalized=pin(b),source_position_count=len(nodes),
                    snapshot=pin(snap_b),snapshot_rows_exact=n,snapshot_error=snapshot_error,
                    series_snapshot_roster=roster,lineage_ok=l_ok,lineage_hold_reason=l_reason,
                    retained_current_original_scope="bounded exact normalized registry window, not entire SEC history")
        filings.append(meta)
        raw_pins[a]={"tar_sha256":r["release_asset_sha256"],"tar_bytes":asset.stat().st_size,
                     "raw_member":r["raw_file"],"compressed_member":pin(member),"raw":pin(raw)}
        (out/(a+".raw.txt.gz")).write_bytes(member)
        for ordinal,(node,cache_row) in enumerate(zip(nodes,d["holdings"]),1):
            try:
                v=project_position(node,cache_row,catalog,meta,ordinal,l_ok)
            except (ValueError,InvalidOperation,ArithmeticError) as exc:
                # Never drop an ordinal if a row can not be normalized.
                v={"accession":a,"source_row":ordinal,"reporter_id":meta["reporter_id"],
                   "security_id_candidate":None,"public_filing_date":meta["public_filing_date"],
                   "raw_source_xml_sha256":w.h(ET.tostring(node)), "holds":["row_rejected:"+str(exc)],
                   "first_public_disclosure_candidate":None,"latest_position_specific_update_candidate":None,
                   "separately_sourced_effective_date":None,"trade_date":None}
                rejected.append({"accession":a,"source_row":ordinal,"reason":str(exc)})
            if snapshot_error:
                v["holds"]=sorted(set(v["holds"]+["selected_snapshot_"+snapshot_error]))
            rows.append(v)
    require(len(rows)==sum(x[2] for x in SCOPE.values()),"bounded_ordinal_conservation")
    classify_duplicates(rows)
    issuer,reporter=reciprocal(rows,{m["accession"]:m for m in filings})
    counts=Counter(r["candidate_status"] for r in rows)
    reasons=Counter(reason for r in rows for reason in r["holds"])
    per_fund={}
    for m in filings:
        rr=[r for r in rows if r["accession"]==m["accession"]]
        per_fund[m["series_id"]]={"source_rows":len(rr),"candidate_rows":sum(not x["holds"] for x in rr),
            "held_rows":sum(bool(x["holds"]) for x in rr),"currency_recovered":sum(bool(x.get("conditional_currency_recovered")) for x in rr),
            "direct_isin_recovered":sum(bool(x.get("isin_attribute_recovery")) for x in rr),
            "us_reported_investment_country_candidates":sum(not x["holds"] and x.get("source_reported_investment_country")=="US" for x in rr),
            "candidate_value_usd_exact":str(sum((w.number(x["value_usd"]) for x in rr if not x["holds"]),Decimal(0)))}
    output_pins={
        "source_rows.jsonl.gz":write_jsonl(out/"source_rows.jsonl.gz",rows),
        "issuer_candidates.jsonl.gz":write_jsonl(out/"issuer_candidates.jsonl.gz",issuer),
        "reporter_candidates.jsonl.gz":write_jsonl(out/"reporter_candidates.jsonl.gz",reporter),
        "filing_witnesses.jsonl.gz":write_jsonl(out/"filing_witnesses.jsonl.gz",filings),
        "context_census.jsonl.gz":write_jsonl(out/"context_census.jsonl.gz",context),
        "rejected_rows.jsonl.gz":write_jsonl(out/"rejected_rows.jsonl.gz",rejected),
    }
    receipt={"status":"private_source_witnessed_candidate_not_canonical",
        "main_revision":MAIN,"ledger":pin(ledger_b),"ledger_records":len(ledger),
        "normalized_funds_tree":NORMALIZED_TREE,"selected_fund_snapshot_tree":FUND_TREE,
        "market_manifest":pin(market_b),"market_catalog":pin(cat_b),"retained_market_tag":market["tag"],
        "market_catalog_security_keys":len(catalog),"scope":{"period":PERIOD,"cutoff":CUTOFF,
            "filing_denominator":3,"context_normalized_filing_denominator":len(context),"source_ordinal_denominator":655,
            "canonical_equity_candidate_scope":"long EC/NS with positive quantity, nonnegative USD and witnessed existing CUSIP key; fund series not duplicated by share class"},
        "counts":dict(counts),"hold_reasons_nonexclusive":dict(reasons),"per_fund":per_fund,
        "raw_source_pins":raw_pins,"rejected_source_rows":len(rejected),
        "source_cache_ordinal_comparisons":len(rows),"snapshot_exact_ordinals":sum(m["snapshot_rows_exact"] for m in filings),
        "cache_mismatch_rows":sum(any(k.startswith("cache_") and k.endswith("_mismatch") for k in r["holds"]) for r in rows),
        "raw_conditional_currency_recovered":sum(bool(r.get("conditional_currency_recovered")) for r in rows),
        "raw_direct_isin_recovered":sum(bool(r.get("isin_attribute_recovery")) for r in rows),
        "source_reported_us_investment_country_candidates":sum(not r["holds"] and r.get("source_reported_investment_country")=="US" for r in rows),
        "source_reported_non_us_investment_country_candidates":sum(not r["holds"] and r.get("source_reported_investment_country")!="US" for r in rows),
        "series_share_class_roster_counts":{m["series_id"]:len(m["series_share_class_ids"]) for m in filings},
        "reciprocal_candidates":len(issuer),"pilot_candidate_counts":dict(Counter(PILOTS[r["security_id"]] for r in issuer if r["security_id"] in PILOTS)),
        "canonical_admitted":0,"approved_market_denominator":None,
        "source_context_limit":"Exact complete retained normalized current ledger window only; no claim of SEC universe completeness or first public dates outside archive.",
        "output_pins":output_pins}
    (out/"receipt.json").write_bytes(stable(receipt)+b"\n")
    return receipt


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--input",type=Path,required=True);p.add_argument("--shards",type=Path,required=True)
    p.add_argument("--output",type=Path,required=True)
    a=p.parse_args();r=prepare(a.input,a.shards,a.output)
    print(json.dumps({k:r[k] for k in ("counts","hold_reasons_nonexclusive","per_fund","reciprocal_candidates","pilot_candidate_counts","rejected_source_rows")},sort_keys=True))


if __name__=="__main__":
    main()
