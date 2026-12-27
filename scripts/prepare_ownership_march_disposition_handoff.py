#!/usr/bin/env python3
"""Private, offline accession/ordinal disposition transfer, never canonical admission.

Input is the exact three previously materialized source-witness archives. This
reopens exact retained raw SEC archive members and materializes direct currency
attribute evidence, preserving prior decisions and source dates. No upstream acquisition.
"""
import argparse
from collections import Counter, defaultdict
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from contextlib import ExitStack
from xml.etree import ElementTree as ET
import tarfile
import hashlib
from hashlib import sha1, sha256
from pathlib import Path
from zoneinfo import ZoneInfo
import gzip
import json
import re
import zipfile

PERIOD = "2026-03-31"
HOLD_CONFLICT = "whole_filing_valid_cusip_isin_conflict"
HOLD_SCOPE = "fund_series_identity_review"
REPEAT = "multiple_same_source_instrument_lines"
CURRENCY_HOLD = "ambiguous_or_invalid_source_denomination"
HEX64 = re.compile(r"[0-9a-f]{64}")
HEX40 = re.compile(r"[0-9a-f]{40}")
ACCESSION = re.compile(r"[0-9]{10}-[0-9]{2}-[0-9]{6}")
# Tuple: pinned package digest, manifest name, expected March filings/ordinals,
# consolidated filing manifest, row directories, normalized blob directory.
SPEC = (
    ("march105", "4cc8f577efef563b84e9fd8aea02683bca1d39a34b104b01058aef4cdd10fed1",
     "package-manifest.json", 105, 31849, "witness/filings.json", ("witness",), "input/fund"),
    ("march215", "4aeac1825d29c813e753d44f0172ed62e6937c16112fd88891ee6d569f351e9e",
     "PACKAGE_SHA256.json", 215, 59877, "output/filing-dispositions.json",
     ("output/batch-01", "output/batch-02"), "input/fund"),
    ("march298", "83924650cebe900ba4470d84e85a4536f32dea65236358ef3902f5bf6b88da9e",
     "PACKAGE-MANIFEST.json", 298, 90693, "prepared/filings.json",
     tuple(f"prepared/batch-{i:02d}" for i in range(1, 5)), "fund"),
)


def canonical(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()


def digest(b):
    return sha256(b).hexdigest()


def git_blob(b):
    return sha1(f"blob {len(b)}\0".encode() + b).hexdigest()


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def unique_object(pairs):
    result = {}
    for k, v in pairs:
        require(k not in result, "duplicate_json_key")
        result[k] = v
    return result


def parse(b):
    return json.loads(b, object_pairs_hook=unique_object)


def readjson(z, name):
    return parse(z.read(name))


def jsonlines(z, name):
    with gzip.GzipFile(fileobj=z.open(name)) as f:
        for line in f:
            yield parse(line)


def verify_zip(path, pin, manifest):
    with open(path, "rb") as f:
        require(hashlib.file_digest(f, "sha256").hexdigest() == pin, "package_pin")
    z = zipfile.ZipFile(path)
    try:
        names = z.namelist()
        require(len(names) == len(set(names)), "duplicate_zip_member")
        m = readjson(z, manifest)
        require(set(m) == set(names) - {manifest}, "package_manifest_coverage")
        for n, p in m.items():
            b = z.read(n)  # ZIP read verifies member CRC.
            require(digest(b) == (p["sha256"] if isinstance(p, dict) else p),
                    "package_member_pin")
            if isinstance(p, dict):
                require(p["bytes"] == len(b), "package_member_size")
        return z, len(m)
    except Exception:
        z.close()
        raise


def keyed_rows(rows):
    result = {}
    for r in rows:
        k = (r["accession"], r["ordinal"])
        require(ACCESSION.fullmatch(k[0]) and type(k[1]) is int and k[1] > 0, "row_key")
        require(k not in result, "duplicate_ordinal")
        result[k] = r
    return result


def check_rejects(rows, rejects):
    rr = keyed_rows(rows)
    rej = keyed_rows(rejects)
    expected = {k: r["holds"] for k, r in rr.items() if r["holds"]}
    require(expected == {k: r["holds"] for k, r in rej.items()}, "reject_ledger_mismatch")


def local_day(timestamp):
    dt = datetime.fromisoformat(timestamp)
    require(dt.tzinfo is not None, "naive_acceptance")
    return dt.astimezone(ZoneInfo("America/New_York")).date().isoformat()


def normalize_date(s):
    require(isinstance(s, str) and date.fromisoformat(s).isoformat() == s, "invalid_date")
    return s


def local(node):
    return node.tag.rsplit("}", 1)[-1].lower()


def direct_nodes(node, tag):
    return [n for n in node if local(n) == tag.lower()]


def direct_text(node, tag):
    ns = direct_nodes(node, tag)
    require(len(ns) <= 1, "ambiguous_direct_element:" + tag)
    return (ns[0].text or "").strip() if ns else ""


def decimal_or_none(value):
    if value in (None, "", "N/A"):
        return None
    d = Decimal(str(value))
    require(d.is_finite(), "nonfinite_source_value")
    return d


def denomination(node):
    """Direct security denomination only; never derivative leg or FX inference."""
    direct = direct_nodes(node, "curcd")
    attr = direct_nodes(node, "currencyconditional")
    texts = [(n.text or "").strip() for n in direct]
    literal_choices = [{"currency": n.get("curCd"), "exchange_rate": n.get("exchangeRt")}
                       for n in attr]
    raw_code, rate, basis = None, None, None
    invalid = len(direct) + len(attr) > 1
    if len(direct) == 1 and not attr:
        raw_code, basis = texts[0], "direct_curCd_text"
    elif len(attr) == 1 and not direct:
        raw_code, rate, basis = (literal_choices[0]["currency"],
                                 literal_choices[0]["exchange_rate"],
                                 "direct_currencyConditional_attributes")
        try:
            invalid = invalid or decimal_or_none(rate) is None or decimal_or_none(rate) <= 0
        except (InvalidOperation, ValueError):
            invalid = True
    if basis == "direct_curCd_text" and raw_code == "N/A":
        # Explicit SEC non-applicability (e.g. number of derivative contracts)
        # is neither an invalid currency nor a blank to be filled from USD.
        raw_code, basis = None, "direct_curCd_reported_not_applicable"
    elif basis and not re.fullmatch("[A-Z]{3}", raw_code or ""):
        invalid = True
    return {"source_denomination_currency": raw_code if not invalid else None,
            "source_exchange_rate_reported": rate if not invalid else None,
            "source_denomination_basis": basis if not invalid else None,
            "direct_currency_texts": texts, "direct_conditional_literals": literal_choices,
            "source_denomination_hold": invalid}


def primary_positions(raw, accession, accepted, official):
    header = raw.split(b"<DOCUMENT>", 1)[0]
    def exactly(pattern, expected):
        matches = re.findall(pattern, header, re.M | re.I)
        require(len(matches) == 1 and matches[0].decode("ascii").strip() == expected,
                "source_header_mismatch")
    exactly(rb"^ACCESSION NUMBER:[ \t]*([^\r\n]+)", accession)
    exactly(rb"^CONFORMED SUBMISSION TYPE:[ \t]*([^\r\n]+)", "NPORT-P")
    exactly(rb"^CONFORMED PERIOD OF REPORT:[ \t]*([^\r\n]+)", PERIOD.replace("-", ""))
    exactly(rb"^FILED AS OF DATE:[ \t]*([^\r\n]+)", official.replace("-", ""))
    stamp = datetime.fromisoformat(accepted).astimezone(ZoneInfo("America/New_York")).strftime("%Y%m%d%H%M%S")
    exactly(rb"<ACCEPTANCE-DATETIME>([^\r\n<]+)", stamp)
    roots = []
    for m in re.finditer(rb"<DOCUMENT>(.*?)</DOCUMENT>", raw, re.I | re.S):
        block = m.group(1)
        kind = re.search(rb"<TYPE>\s*([^\r\n<]+)", block, re.I)
        if kind is None or kind.group(1).strip().upper() != b"NPORT-P":
            continue
        xml = re.findall(rb"<XML>\s*(.*?)\s*</XML>", block, re.I | re.S)
        require(len(xml) == 1, "ambiguous_primary_xml")
        roots.append(ET.fromstring(xml[0]))
    require(len(roots) == 1, "primary_xml_count")
    periods = [(x.text or "").strip() for x in roots[0].iter() if local(x) in {"reppddate", "reportdate", "reportingperiod"}]
    require(periods and set(periods) == {PERIOD}, "primary_xml_period")
    return [x for x in roots[0].iter() if local(x) in {"invstorsec", "investmentorsecurity"}]


def source_currency_rows(tar, member, compressed_sha, raw_sha, accession, accepted, official, rows):
    require(member and tar.getmember(member).isfile(), "source_member_not_file")
    compressed = tar.extractfile(member).read()
    require(digest(compressed) == compressed_sha, "compressed_member_pin")
    raw = gzip.decompress(compressed)
    require(digest(raw) == raw_sha, "raw_original_pin")
    positions = primary_positions(raw, accession, accepted, official)
    require(len(positions) == len(rows), "raw_position_count")
    result = []
    for r, node in zip(rows, positions):
        require(direct_text(node, "cusip").upper() == (r.get("cusip_reported") or "").upper()
                and direct_text(node, "assetCat") == (r.get("asset_category") or "")
                and direct_text(node, "units") == (r.get("quantity_unit") or "")
                and decimal_or_none(direct_text(node, "balance")) == decimal_or_none(r.get("quantity"))
                and decimal_or_none(direct_text(node, "valUSD")) == decimal_or_none(r.get("value_usd")),
                "raw_ordinal_economic_or_identity_mismatch")
        c = denomination(node)
        prior_currency = direct_text(node, "curCd") or None
        require(prior_currency == r.get("currency"), "prior_currency_witness_disagreement")
        c["raw_source_ordinal_xml_sha256"] = digest(ET.tostring(node, encoding="utf-8"))
        c["conditional_currency_recovered"] = bool(c["source_denomination_currency"] and
            c["source_denomination_basis"] == "direct_currencyConditional_attributes" and not prior_currency)
        result.append(c)
    return result


def group_rows(rows):
    # Same source instrument + same unit, not economic equivalence. Distinct
    # denominations are retained, never converted or silently added.
    groups = defaultdict(list)
    for r in rows:
        if r.get("security_id_candidate"):
            groups[(r["security_id_candidate"], r.get("quantity_unit"))].append(r)
    return {k: v for k, v in groups.items() if len(v) > 1}


def classify_group(rows):
    currencies = {x.get("source_denomination_currency", x.get("currency")) for x in rows}
    fields = ("quantity", "quantity_unit", "value_usd", "source_denomination_currency", "isin_reported",
              "position_title", "asset_category", "payoff_profile", "cusip_reported")
    signatures = Counter(tuple(r.get(k, r.get("currency") if k == "source_denomination_currency" else None) for k in fields) for r in rows)
    return {
        "reported_denomination_currencies": sorted(currencies - {None, ""}),
        "multiple_reported_currencies": len(currencies - {None, ""}) > 1,
        "currency_missing": bool(currencies & {None, ""}),
        "same_observed_tuple_repetitions": sum(n - 1 for n in signatures.values()),
        "distinct_observed_tuples": len(signatures),
        "all_ec_ns": all(r.get("asset_category") == "EC" and r.get("quantity_unit") == "NS" for r in rows),
        "resolution": "held_nonadditive_review_not_economic_duplicate_proof",
    }


def make_dispositions(rows, *, scope_held=False):
    # Contradictory identifiers quarantine the entire original. For earlier
    # cohorts these were row-only holds. CIK fallback is source evidence only,
    # not a series mapping, and remains a separate explicit review reason.
    whole = []
    if any("cusip_isin_conflict" in r["holds"] for r in rows):
        whole.append(HOLD_CONFLICT)
    if scope_held or any(not (r.get("reporter_id_candidate") or "").startswith("series:") for r in rows):
        whole.append(HOLD_SCOPE)
    groups = group_rows(rows)
    repeated = {r["ordinal"] for rr in groups.values() for r in rr}
    result = {}
    for r in rows:
        original = sorted(set(r["holds"]))
        effective = set(original) | set(whole)
        if r["ordinal"] in repeated:
            effective.add(REPEAT)
        if r.get("source_denomination_hold"):
            effective.add(CURRENCY_HOLD)
        result[r["ordinal"]] = (original, sorted(effective))
    return whole, groups, result


def load_cohort(path, spec, archives):
    name, pin, manifest, expected_filings, expected_rows, filing_path, batches, cache_dir = spec
    z, count = verify_zip(path, pin, manifest)
    with z:
        filings = readjson(z, filing_path)
        all_rows, filing_rejects = [], {}
        for b in batches:
            rows = list(jsonlines(z, b + "/rows.jsonl.gz"))
            rejects = list(jsonlines(z, b + "/rejects.jsonl.gz"))
            check_rejects(rows, [r for r in rejects if r["ordinal"] is not None])
            all_rows.extend(rows)
            for rr in rejects:
                if rr["ordinal"] is None:
                    a = rr["accession"]
                    require(a not in filing_rejects and a in filings and ACCESSION.fullmatch(a),
                            "filing_reject_key")
                    filing_rejects[a] = rr
        special = {}
        if name == "march215":
            special = {r["accession"]: r for r in readjson(z, "output/held-scope-witnesses.json")}
            all_rows.extend(jsonlines(z, "output/held-scope-rows.jsonl.gz"))
            # Reopen the already-pinned retained ledger for the one supplemental
            # filing; it carries the original raw archive member path/pin.
            ledger = json.loads(gzip.decompress(z.read("input/ledger.json.gz")))
            special_ledger = {a: ledger[a] for a in special}
            del ledger
        require(set(filing_rejects) == set(special), "filing_reject_coverage")
        rr = keyed_rows(all_rows)
        by_acc = defaultdict(list)
        for (a, _), r in rr.items():
            require(a in filings, "row_filing_missing")
            if r["portfolio_date"] == PERIOD and r.get("family", "fund") == "fund" and not r.get("context_only"):
                by_acc[a].append(r)
        require(len(by_acc) == expected_filings and sum(map(len, by_acc.values())) == expected_rows,
                "priority_scope_denominator")
        # Current raw witness disposition ledger is an additional independent
        # pin, not reconstructed by counting rows.
        existing = None
        if name == "march298":
            existing = keyed_rows(jsonlines(z, "prepared/row-dispositions.jsonl.gz"))
            require(set(existing) == {(a, r["ordinal"]) for a, rs in by_acc.items() for r in rs},
                    "effective_ledger_coverage")
        files, transfers, groups = [], [], []
        for a, rows in sorted(by_acc.items()):
            f = filings[a]
            require(f["accession"] == a, "filing_key")
            rows.sort(key=lambda r: r["ordinal"])
            cache_b = z.read(f"{cache_dir}/{a}.json.gz")
            cache = parse(gzip.decompress(cache_b))
            cache_sha, cache_git = digest(cache_b), git_blob(cache_b)
            require(cache["accession"] == a and cache["report_date"] == PERIOD and
                    cache["form"] == "NPORT-P", "cache_scope")
            require(len(cache["holdings"]) == f["cached_position_count"] == len(rows) ==
                    cache["reported_position_count"], "cache_count")
            require([r["ordinal"] for r in rows] == list(range(1, len(rows)+1)), "ordinal_gap")
            scope_held = a in special
            if scope_held:
                s = special[a]
                require(s["row_count"] == len(rows) and s["source_sha256"] == f["source_sha256"]
                        and filing_rejects[a]["cached_rows"] == len(rows)
                        and filing_rejects[a]["holds"] == [f["reason"]], "held_scope_pin")
                pins = readjson(z, "output/cohort-pins.json")["records"]
                pp = [p for p in pins if p["path"].endswith("/" + a + ".json.gz")]
                require(len(pp) == 1 and pp[0]["sha"] == cache_git and pp[0]["sha256"] == cache_sha
                        and pp[0]["size"] == len(cache_b), "held_cache_pin")
                raw_sha = s["source_sha256"]
                raw_member_sha = s["compressed_member_sha256"]
                accepted, official = s["accepted_at"], s["official_filing_date"]
                reporter = None
                ledger_row = special_ledger[a]
                require(ledger_row["status"] == "archived" and ledger_row["accession"] == a
                        and ledger_row["form"] == "NPORT-P" and ledger_row["filing_date"] == official
                        and ledger_row["sha256"] == raw_sha and ledger_row["source"] == cache["source"],
                        "held_ledger_pin")
                shard, raw_member, source_uri = (ledger_row["release_asset_sha256"],
                                                 ledger_row["raw_file"], ledger_row["source"])
                require(HEX64.fullmatch(shard), "held_shard_pin")
            else:
                require(f["form"] == "NPORT-P" and f["portfolio_date"] == PERIOD and
                        f["family"] == "fund" and not f["context_only"] and
                        f["normalized_git_blob"] == cache_git and f["source_position_count"] == len(rows),
                        "filing_cache_pin")
                raw_sha, raw_member_sha = f["source_sha256"], f["compressed_member_sha256"]
                accepted, official = f["accepted_at"], f["public_filing_date"]
                reporter = f["reporter_id"]
                shard, raw_member, source_uri = f["shard_sha256"], f["raw_member"], f["source_uri"]
                require(HEX64.fullmatch(shard) and source_uri == cache["source"], "source_shard_pin")
            require(HEX64.fullmatch(raw_sha) and HEX64.fullmatch(raw_member_sha)
                    and HEX40.fullmatch(cache_git), "source_pin_format")
            require(normalize_date(official) == cache["filing_date"], "official_cache_date")
            knowledge = max(official, local_day(accepted))
            verified_currency = source_currency_rows(archives[shard], raw_member, raw_member_sha,
                raw_sha, a, accepted, official, rows)
            require(len(verified_currency) == len(rows), "currency_denominator")
            raw_witness_digests = {r["ordinal"]: digest(canonical(r)) for r in rows}
            for r, c in zip(rows, verified_currency):
                r.update(c)
            whole, repeated, effective = make_dispositions(rows, scope_held=scope_held)
            for _, group in sorted(repeated.items(), key=lambda x: str(x[0])):
                groups.append({"accession": a, "portfolio_date": PERIOD, "source_sha256": raw_sha,
                               "normalized_git_blob": cache_git,
                               "security_id_candidate": group[0]["security_id_candidate"],
                               "quantity_unit": group[0].get("quantity_unit"),
                               "ordinals": sorted(r["ordinal"] for r in group), **classify_group(group)})
            for r in rows:
                ordinal = r["ordinal"]
                require(r["accepted_at"] == accepted and r["public_filing_date"] == official
                        and r.get("knowledge_date", knowledge) == knowledge
                        and r.get("reporter_id_candidate") == reporter, "row_filing_dates_or_scope")
                require(all(r.get(k) is None for k in ("first_public_disclosure",
                        "latest_position_specific_update", "effective_date", "trade_date")),
                        "unverified_position_date")
                orig, reasons = effective[ordinal]
                prior = orig[:]
                if existing is not None:
                    e = existing[(a, ordinal)]
                    require(e["portfolio_date"] == PERIOD and e["canonical_eligible"] is False
                            and e["disposition"] == ("held" if e["reasons"] else "source_witness_candidate"),
                            "prior_disposition")
                    prior = sorted(set(e["reasons"]))
                    require(set(prior) == set(orig) | ({HOLD_CONFLICT} if HOLD_CONFLICT in whole else set()),
                            "prior_whole_filing_disagreement")
                    require(set(prior) <= set(reasons), "hold_demoted")
                transfers.append({
                    "accession": a, "ordinal": ordinal, "portfolio_date": PERIOD, "family": "fund",
                    "source_sha256": raw_sha, "compressed_member_sha256": raw_member_sha,
                    "raw_shard_sha256": shard, "normalized_git_blob": cache_git,
                    "normalized_sha256": cache_sha, "normalized_ordinal_sha256":
                        digest(canonical(cache["holdings"][ordinal-1])),
                    "source_witness_row_sha256": raw_witness_digests[ordinal],
                    "source_witness_package_sha256": pin, "previous_reasons": prior,
                    "transfer_reasons": reasons, "canonical_eligible": False,
                    "disposition": "held" if reasons else "source_witness_candidate",
                    "asset_category": r.get("asset_category"), "quantity_unit": r.get("quantity_unit"),
                    "cusip_reported": r.get("cusip_reported"), "isin_reported": r.get("isin_reported"),
                    "all_reported_isins": r.get("all_reported_isins"), "currency": r.get("currency"),
                    "quantity": r.get("quantity"), "value_usd": r.get("value_usd"),
                    "source_denomination_currency": r["source_denomination_currency"],
                    "source_exchange_rate_reported": r["source_exchange_rate_reported"],
                    "source_denomination_basis": r["source_denomination_basis"],
                    "source_denomination_hold": r["source_denomination_hold"],
                    "direct_currency_texts": r["direct_currency_texts"],
                    "direct_conditional_literals": r["direct_conditional_literals"],
                    "conditional_currency_recovered": r["conditional_currency_recovered"],
                    "cached_currency_code": cache["holdings"][ordinal-1].get("currency_code"),
                    "raw_source_ordinal_xml_sha256": r["raw_source_ordinal_xml_sha256"],
                    "reporter_id_candidate": reporter, "security_id_candidate": r.get("security_id_candidate"),
                    "public_filing_date": official, "accepted_at": accepted, "knowledge_date": knowledge,
                    "first_public_disclosure": None, "latest_position_specific_update": None,
                    "effective_date": None, "trade_date": None,
                })
            files.append({"accession": a, "portfolio_date": PERIOD, "family": "fund", "form": "NPORT-P",
                          "source_sha256": raw_sha, "compressed_member_sha256": raw_member_sha,
                          "raw_shard_sha256": shard, "raw_member": raw_member, "source_uri": source_uri,
                          "normalized_git_blob": cache_git, "normalized_sha256": cache_sha,
                          "reporter_id_candidate": reporter, "accepted_at": accepted,
                          "public_filing_date": official, "knowledge_date": knowledge,
                          "source_witness_package_sha256": pin, "position_count": len(rows),
                          "whole_filing_review_reasons": whole})
        return files, transfers, groups, count


def write_gzip(path, rows):
    with open(path, "wb") as f:
        with gzip.GzipFile(filename="", mode="wb", fileobj=f, mtime=0) as out:
            for r in rows:
                out.write(canonical(r) + b"\n")


def prepare(inputs, out, raw_archives):
    # Reject reuse of output directory, never overwrite a prior handoff.
    require(len(inputs) == 3, "expected_three_pinned_packages")
    with ExitStack() as stack:
        archives = {}
        for path in raw_archives:
            with open(path, "rb") as f:
                raw_pin = hashlib.file_digest(f, "sha256").hexdigest()
            require(raw_pin not in archives, "duplicate_raw_archive")
            archives[raw_pin] = stack.enter_context(tarfile.open(path, "r:"))
        return build(inputs, out, archives)


def build(inputs, out, archives):
    all_files, all_rows, all_groups, summaries = [], [], [], []
    for path, spec in zip(inputs, SPEC):
        files, transfers, groups, manifest_pins = load_cohort(path, spec, archives)
        reasons = Counter(r for t in transfers for r in t["transfer_reasons"])
        summary = {
            "cohort": spec[0], "input_sha256": spec[1], "package_payload_pins": manifest_pins,
            "filings": len(files), "ordinals": len(transfers), "previous_held": sum(bool(t["previous_reasons"]) for t in transfers),
            "held": sum(bool(t["transfer_reasons"]) for t in transfers),
            "newly_held_from_prior_narrow_pass": sum(not t["previous_reasons"] and bool(t["transfer_reasons"]) for t in transfers),
            "source_witness_candidates": sum(not t["transfer_reasons"] for t in transfers),
            "conflict_filings": sum(HOLD_CONFLICT in f["whole_filing_review_reasons"] for f in files),
            "conflict_rows": sum(f["position_count"] for f in files if HOLD_CONFLICT in f["whole_filing_review_reasons"]),
            "scope_review_filings": sum(HOLD_SCOPE in f["whole_filing_review_reasons"] for f in files),
            "scope_review_rows": sum(f["position_count"] for f in files if HOLD_SCOPE in f["whole_filing_review_reasons"]),
            "conditional_currency_recovered_rows": sum(t["conditional_currency_recovered"] for t in transfers),
            "conditional_currency_recovered_cache_blank_rows": sum(t["conditional_currency_recovered"] and not t["cached_currency_code"] for t in transfers),
            "conditional_currency_recovered_candidate_rows": sum(t["conditional_currency_recovered"] and not t["transfer_reasons"] for t in transfers),
            "missing_source_denomination_rows": sum(not t["source_denomination_currency"] for t in transfers),
            "source_denomination_hold_rows": sum(t["source_denomination_hold"] for t in transfers),
            "reported_not_applicable_denomination_rows": sum(t["source_denomination_basis"] == "direct_curCd_reported_not_applicable" for t in transfers),
            "held_ec_ns": sum(bool(t["transfer_reasons"]) and t["asset_category"] == "EC" and t["quantity_unit"] == "NS" for t in transfers),
            "reason_occurrences_nonadditive": dict(reasons),
            "repeated_groups": len(groups), "repeated_group_rows": sum(len(g["ordinals"]) for g in groups),
            "multiple_reported_currency_groups": sum(g["multiple_reported_currencies"] for g in groups),
            "same_observed_tuple_groups": sum(g["same_observed_tuple_repetitions"] > 0 for g in groups),
            "repeated_ec_ns_groups": sum(g["all_ec_ns"] for g in groups),
            "repeated_ec_ns_rows": sum(len(g["ordinals"]) for g in groups if g["all_ec_ns"]),
        }
        summaries.append(summary)
        all_files.extend(files)
        all_rows.extend(transfers)
        all_groups.extend(groups)
    require(len({f["accession"] for f in all_files}) == len(all_files) == 618, "cross_cohort_accession_overlap")
    require(len(keyed_rows(all_rows)) == 182419, "cross_cohort_ordinal_denominator")
    # Cross-cohort competing series originals would require a new filing-scope
    # hold. Fail closed rather than silently picking a source in this package.
    series_originals = Counter(f["reporter_id_candidate"] for f in all_files
                              if (f["reporter_id_candidate"] or "").startswith("series:"))
    require(max(series_originals.values(), default=0) <= 1, "competing_originals_across_cohorts")
    out.mkdir(parents=True, exist_ok=False)
    all_files.sort(key=lambda r: r["accession"])
    all_rows.sort(key=lambda r: (r["accession"], r["ordinal"]))
    all_groups.sort(key=lambda r: (r["accession"], min(r["ordinals"])))
    write_gzip(out/"filings.jsonl.gz", all_files)
    # Bounded per-cohort partitions, deterministic sort.
    for spec in SPEC:
        partition = [r for r in all_rows if r["source_witness_package_sha256"] == spec[1]]
        write_gzip(out/(spec[0]+"-row-dispositions.jsonl.gz"), partition)
    write_gzip(out/"repeated-source-groups.jsonl.gz", all_groups)
    write_gzip(out/"held-ordinals.jsonl.gz", [r for r in all_rows if r["transfer_reasons"]])
    payloads = {p.name: digest(p.read_bytes()) for p in sorted(out.iterdir())}
    accrual = {
        "status": "private_source_disposition_transfer_not_canonical_admission",
        "portfolio_date": PERIOD, "cohorts": summaries, "filings": len(all_files),
        "ordinals": len(all_rows), "canonical_admitted_rows": 0, "canonical_eligible_rows": 0,
        "scope_remainder": 0, "payload_sha256": payloads,
        "observed_series_original_conflicts": 0, "raw_shard_sha256": sorted(archives),
        "source_evidence_boundary": "pinned prior source-witness rows, normalized Git blob bytes, exact raw archive and compressed/original member bytes reopened; direct ordinal values and denomination revalidated",
        "limitations": ["no canonical holder/security resolution, no all-vintage coverage or admission",
                        "whole-filing native conflict and series review held; no auto-release",
                        "direct source denomination and exchange-rate literals separate from filed USD valuation; no inferred native balance or FX",
                        "exact observed tuples are not economic duplicates; no quantities aggregated",
                        "first/last position-specific dates, effective/trade dates remain null",
                        "unknown outside-cohort source scope, no full market denominator"],
    }
    (out/"receipt.json").write_bytes(canonical(accrual)+b"\n")
    return accrual


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("march105", type=Path)
    parser.add_argument("march215", type=Path)
    parser.add_argument("march298", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--raw-archives", type=Path, nargs=3, required=True)
    args = parser.parse_args()
    result = prepare([args.march105, args.march215, args.march298], args.output, args.raw_archives)
    print(json.dumps(result, sort_keys=True, indent=2))


if __name__ == "__main__":
    main()
