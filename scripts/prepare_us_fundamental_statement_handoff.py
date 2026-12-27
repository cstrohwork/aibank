#!/usr/bin/env python3
"""Prepare current, source-witnessed normalized US statement candidates (#227).

Read-only retained cache replay using the existing normalizer's transient harness.
No source acquisition, market values, canonical writes, or admission. The output
contains normalized-statements 3.0 views plus a separate disposition ledger.
"""
import argparse
import collections
import datetime as dt
import gzip
import hashlib
import json
import math
from pathlib import Path
import re
import sqlite3

import security_fundamentals_db as sf
from ingest_sp1500_fundamentals import TAGS

VERSION = "us-current-statement-witness-v1"
FORMS = {"10-K", "10-K/A", "10-Q", "10-Q/A"}
ANCHORS = ("revenue", "operating_income", "net_income")
NORMALIZER_BLOBS = {
    "security_fundamentals_db.py": "9695026ab1c2b0fc12e259d93bd4f21c33508e2d",
    "ingest_sp1500_fundamentals.py": "3c42841c58903f4aab744dc015a37f16d2b3b6bb",
}


def canonical(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def digest(obj):
    return hashlib.sha256(canonical(obj)).hexdigest()


def pin(path):
    b = path.read_bytes()
    return {"bytes": len(b), "sha256": hashlib.sha256(b).hexdigest(),
            "git_blob": hashlib.sha1(f"blob {len(b)}\0".encode() + b).hexdigest()}


def day(s):
    if not isinstance(s, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", s):
        raise ValueError("invalid date")
    return dt.date.fromisoformat(s)


def number(v):
    return type(v) in (int, float) and math.isfinite(v)


def raw_key(m, p):
    return (m, p["taxonomy"], p["tag"], p["unit"], p.get("start") or "",
            p["end"], p["filed"], p["accn"], p["form"], p.get("fy"),
            p.get("fp"), p.get("frame") or "", p["val"])


def input_key(i):
    return (i["metric"], i["taxonomy"], i["tag"], i["unit"], i["start_date"],
            i["end_date"], i["filed"], i["accession"], i["form"], i["fiscal_year"],
            i["fiscal_period"], i["frame"], i["value"])


class Sources:
    """Independent exact cache witness index; never use normalized DB as witness."""
    def __init__(self, record, cik, asof):
        self.cik, self.asof = cik, asof
        self.url = f"https://data.sec.gov/api/xbrl/companyfacts/CIK{cik}.json"
        if record["cik"] != cik or record["source_url"] != self.url:
            raise ValueError("source identity mismatch")
        self.keys = set()
        self.by_metric = collections.defaultdict(list)
        self.vintages = collections.defaultdict(set)
        for m, facts in record["fields"].items():
            for p in facts:
                if not number(p.get("val")):
                    continue
                try:
                    k = raw_key(m, p)
                    self.keys.add(k)
                    self.by_metric[m].append(k)
                    # Within a selected concept/context/date, more than one
                    # accession or value cannot be ordered by filed date alone.
                    self.vintages[k[:7]].add((k[7], k[-1]))
                except (KeyError, TypeError):
                    continue

    def input_reason(self, metric, i, forms=FORMS):
        try:
            if (i["cik"] != self.cik or i["metric"] != metric or i["source_url"] != self.url
                    or i["taxonomy"] != "us-gaap" or i["tag"] not in TAGS.get(metric, ())
                    or (metric == "net_income" and i["tag"] != "NetIncomeLoss")
                    or i["unit"] != sf.UNITS.get(metric, "USD") or i["form"] not in forms
                    or not re.fullmatch(r"\d{10}-\d{2}-\d{6}", i["accession"])
                    or not number(i["value"])):
                return "unsupported_source_concept_identity_or_unit"
            end, filed = day(i["end_date"]), day(i["filed"])
            if end > filed or filed > day(self.asof):
                return "source_chronology_invalid"
            if (i["start_date"] == "") != (metric in sf.INSTANT):
                return "source_instant_duration_mismatch"
            if i["start_date"] and day(i["start_date"]) > end:
                return "source_chronology_invalid"
            k = input_key(i)
            if k not in self.keys:
                return "source_input_not_exactly_witnessed"
            if len(self.vintages[k[:7]]) != 1:
                return "source_same_day_concept_conflict"
        except (KeyError, TypeError, ValueError):
            return "malformed_source_input"
        return None


def direct_reason(src, metric, obs, period_end, period_type, start=None):
    """Check direct observation, including exact period, arithmetic and form."""
    try:
        if obs["method"] not in ("reported", "reported_discrete") or len(obs["inputs"]) != 1:
            return "unsupported_direct_method"
        i = obs["inputs"][0]
        reason = src.input_reason(metric, i)
        if reason:
            return reason
        if (not number(obs["value"]) or obs["value"] != i["value"]
                or obs["unit"] != i["unit"] or obs["start_date"] != i["start_date"]
                or obs["end_date"] != i["end_date"] or i["end_date"] != period_end):
            return "direct_observation_mismatch"
        if metric in sf.INSTANT:
            return None
        days = (day(period_end) - day(i["start_date"])).days + 1
        if period_type == "annual":
            if not (350 <= days <= 380 and i["form"] in ("10-K", "10-K/A")
                    and i["fiscal_period"] == "FY"):
                return "not_comparable_fiscal_year"
        elif not (66 <= days <= 111 and i["form"] in ("10-Q", "10-Q/A")
                  and i["fiscal_period"] in ("Q1", "Q2", "Q3")):
            return "not_discrete_interim_10q"
        if start is not None and i["start_date"] != start:
            return "duration_does_not_match_fiscal_anchor"
    except (KeyError, TypeError, ValueError):
        return "malformed_observation"
    return None



def corroborated_annual_net_income(src, obs, period_end, start):
    """Recover an exact agreeing annual-period 10-K witness from proxy drift.

    The normalizer can prefer a later DEF 14A fact over the original 10-K.
    Do not treat the proxy as a 10-K, or select an older disagreeing value.
    Both source inputs must be present and the most recent eligible 10-K
    consideration must be uniquely witnessed; unresolved disagreement is held.
    """
    if not obs or obs.get("method") != "reported" or len(obs.get("inputs", [])) != 1:
        return None, "unsupported_proxy_observation"
    i = obs["inputs"][0]
    if (i.get("form") != "DEF 14A" or i.get("start_date") != start
            or i.get("end_date") != period_end or obs.get("start_date") != start
            or obs.get("end_date") != period_end or obs.get("unit") != i.get("unit")
            or not number(obs.get("value")) or obs["value"] != i.get("value")):
        return None, "unsupported_proxy_observation"
    reason = src.input_reason("net_income", i, {"DEF 14A"})
    if reason:
        return None, reason
    keys = [k for k in src.by_metric["net_income"]
            if k[1:6] == ("us-gaap", "NetIncomeLoss", "USD", start, period_end)
            and k[8] in ("10-K", "10-K/A") and k[10] == "FY"
            and k[6] <= i["filed"]]
    if not keys:
        return None, "proxy_without_matching_10k_period"
    latest = max(k[6] for k in keys)
    keys = [k for k in keys if k[6] == latest]
    if len({(k[7], k[-1]) for k in keys}) != 1:
        return None, "proxy_matching_10k_ambiguous"
    k = min(keys, key=lambda k: (k[11], k[8]))
    if k[-1] != i["value"]:
        return None, "proxy_10k_value_disagreement"
    fields = ("metric", "taxonomy", "tag", "unit", "start_date", "end_date", "filed",
              "accession", "form", "fiscal_year", "fiscal_period", "frame", "value")
    witness = dict(zip(fields, k), cik=src.cik, source_url=src.url)
    replacement = {"value": k[-1], "unit": k[3], "start_date": k[4],
                   "end_date": k[5], "method": "reported", "inputs": [witness]}
    reason = direct_reason(src, "net_income", replacement, period_end, "annual", start)
    return (None, reason) if reason else (replacement, None)


def anchor(src, view):
    """An exact unambiguous FY/interim start from at least one income anchor."""
    anchors = {}
    for row in view["statements"]["income_statement"]:
        m, o = row["metric"], row["observation"]
        if m not in ANCHORS or not o:
            continue
        if direct_reason(src, m, o, view["period_end"], view["period_type"]) is None:
            anchors[m] = {"start_date": o["start_date"], "input": o["inputs"][0]}
    starts = {a["start_date"] for a in anchors.values()}
    if len(starts) != 1:
        return None, anchors
    return next(iter(starts)), anchors


def difference_reason(src, metric, obs, period_end, start):
    """Only same-vintage discrete quarter derivations pass this admission lane."""
    try:
        if metric not in sf.ADDITIVE_CASH_FLOW or len(obs["inputs"]) != 2:
            return "unsupported_cash_flow_derivation"
        a, b = obs["inputs"]
        for i in a, b:
            reason = src.input_reason(metric, i)
            if reason:
                return reason
        if (not number(obs["value"]) or obs["value"] != a["value"] - b["value"]
                or obs["unit"] != a["unit"] or obs["start_date"] != start
                or obs["end_date"] != period_end or a["end_date"] != period_end
                or a["tag"] != b["tag"] or a["taxonomy"] != b["taxonomy"]
                or a["unit"] != b["unit"] or a["start_date"] != b["start_date"]
                or a["fiscal_year"] != b["fiscal_year"]
                or a["filed"] < b["filed"]
                or day(b["end_date"]) + dt.timedelta(days=1) != day(start)
                or not 66 <= (day(period_end) - day(start)).days + 1 <= 111
                or a["form"] not in ("10-Q", "10-Q/A")
                or a["fiscal_period"] not in ("Q2", "Q3")):
            return "incompatible_ytd_operands"
        # Different 10-Q accessions can have legitimate interim restatements.
        # Keep the exact proof in the cache replay ledger, never silently admit.
        if a["accession"] != b["accession"] or a["filed"] != b["filed"]:
            return "mixed_ytd_filing_vintages_review"
        if obs.get("mixed_filing_vintages") is not False:
            return "mixed_vintage_flag_mismatch"
    except (KeyError, TypeError, ValueError):
        return "malformed_ytd_observation"
    return None


def candidate_view(src, view):
    """Return untouched normalizer row shapes, nulling non-cleared observations."""
    start, anchors = anchor(src, view)
    ledger, tables = [], {}
    for statement, rows in view["statements"].items():
        table = []
        if tuple(r["metric"] for r in rows) != sf.NORMALIZED_CATALOG[statement]:
            raise ValueError("catalog mismatch")
        for row in rows:
            m, o = row["metric"], row["observation"]
            prepared = o
            prep_method = "unaltered_normalizer_observation"
            if o is None:
                reason = "normalizer_unavailable_missing_or_ambiguous"
            elif start is None:
                reason = "missing_or_conflicting_fiscal_anchor"
            elif (m == "net_income" and view["period_type"] == "annual"
                  and o.get("inputs", [{}])[0].get("form") == "DEF 14A"):
                prepared, reason = corroborated_annual_net_income(src, o, view["period_end"], start)
                prep_method = "exact_10k_witness_corroborates_later_proxy" if prepared else "proxy_10k_review_hold"
            elif o["method"] in ("reported", "reported_discrete"):
                reason = direct_reason(src, m, o, view["period_end"], view["period_type"], start)
            elif o["method"] == "cumulative_difference" and view["period_type"] == "quarterly":
                reason = difference_reason(src, m, o, view["period_end"], start)
            elif o["method"].startswith("filed_"):
                reason = "retained_filed_table_row_requires_context_review"
            else:
                reason = "scope_change_or_other_derivation_requires_review"
            status = "candidate" if reason is None else ("source_hold" if o is None else "review_hold")
            rec = {"statement": statement, "metric": m, "disposition": status, "reason": reason,
                   "normalizer_method": o["method"] if o else None,
                   "preparation_method": prep_method if o else None,
                   "candidate_source_accessions": sorted({i["accession"] for i in prepared["inputs"]}) if reason is None else [],
                   "normalizer_observation_sha256": digest(o) if o is not None else None,
                   "source_accessions": sorted({i["accession"] for i in o.get("inputs", [])
                                                if isinstance(i, dict) and i.get("accession")}) if o else []}
            ledger.append(rec)
            table.append({"metric": m, "status": "available" if reason is None else "unavailable",
                          "observation": prepared if reason is None else None})
        tables[statement] = table
    if len(ledger) != 40 or len({r["metric"] for r in ledger}) != 40:
        raise ValueError("unexpected catalog denominator")
    counts = collections.Counter(r["disposition"] for r in ledger)
    out = {**view, "statements": tables, "coverage": {**view["coverage"], "available": counts["candidate"]}}
    return {"view": out, "fiscal_anchor_start": start, "fiscal_anchor_witnesses": anchors,
            "dispositions": ledger, "counts": dict(sorted(counts.items()))}


def prepare(cache, expected, ciks, asof, revision):
    day(asof)
    if not re.fullmatch(r"[0-9a-f]{40}", revision) or not 1 <= len(ciks) <= 16 or len(set(ciks)) != len(ciks):
        raise ValueError("exact revision and bounded unique cohort required")
    scripts = Path(__file__).resolve().parent
    code_pins = {name: pin(scripts / name) for name in NORMALIZER_BLOBS}
    if any(code_pins[n]["git_blob"] != h for n, h in NORMALIZER_BLOBS.items()):
        raise ValueError("normalizer changed; re-review before replay")
    manifest = {k: {v["path"]: v for v in vlist} for k, vlist in expected.items()}
    issuers = {}
    db = sqlite3.connect(":memory:")
    db.row_factory = sqlite3.Row
    db.executescript(sf.SCHEMA)
    try:
        for cik in sorted(ciks):
            if not re.fullmatch(r"\d{10}", cik):
                raise ValueError("invalid CIK")
            paths = {"companyfacts": cache / "companyfacts" / (cik + ".json.gz"),
                     "filed_statements": cache / "filed_statements" / (cik + ".json")}
            pins = {}
            for k, path in paths.items():
                x = manifest[k].get(path.name)
                if x is None and k == "filed_statements" and not path.exists():
                    pins[k] = None
                    continue
                if x is None or not path.exists():
                    raise ValueError("missing or unexpected retained source: " + str(path))
                p = pin(path)
                if p["git_blob"] != x["sha"] or p["bytes"] != x["size"]:
                    raise ValueError("retained source pin mismatch: " + str(path))
                pins[k] = p
            raw = json.loads(gzip.decompress(paths["companyfacts"].read_bytes()))
            src = Sources(raw, cik, asof)
            sf.ingest(db, paths["companyfacts"], paths["filed_statements"] if pins["filed_statements"] else None)
            periods = {}
            for t in ("annual", "quarterly"):
                view = sf.normalized_statements(db, cik, t, asof)
                periods[t] = candidate_view(src, view)
            issuers[cik] = {"entity_name": raw["entity_name"], "source_pins": pins,
                            "retained_cache_retrieved_at": raw["retrieved_at"],
                            "native_currency_scope": "USD facts only", "periods": periods}
    finally:
        db.close()
    all_rows = [d for i in issuers.values() for p in i["periods"].values() for d in p["dispositions"]]
    counts = collections.Counter(d["disposition"] for d in all_rows)
    reasons = collections.Counter(d["reason"] for d in all_rows if d["reason"])
    return {"schema_version": 1, "preparation_version": VERSION,
            "status": "candidate_for_independent_review_not_production",
            "source_revision": revision, "as_of": asof, "normalizer_pins": code_pins,
            "catalog": {k: list(v) for k, v in sf.NORMALIZED_CATALOG.items()},
            "issuer_denominator": len(ciks), "slot_denominator": 80 * len(ciks),
            "disposition_counts": dict(sorted(counts.items())), "hold_reasons": dict(sorted(reasons.items())),
            "canonical_admitted": 0, "issuers": issuers,
            "limitations": ["Exact retained extracted SEC facts, not independently authenticated original filings.",
                            "Only the selected latest annual and latest directly supported interim view; no invented Q4. Exact agreeing annual-period 10-K net-income witnesses can replace later proxy observations; disagreement remains held.",
                            "No currency conversion, market inputs, earnings estimates or ownership data.",
                            "Weighted-average diluted shares is a statement line only, never actual market-cap shares.",
                            "Held normalized observations remain reproducible by pinned inputs; null in candidate views.",
                            "Separate statement-slot denominator, not additive to #227 growth metric coverage."]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache", required=True, type=Path)
    parser.add_argument("--pins", required=True, type=Path)
    parser.add_argument("--as-of", required=True)
    parser.add_argument("--revision", required=True)
    parser.add_argument("--cik", required=True, action="append")
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    result = prepare(args.cache, json.loads(args.pins.read_text()), args.cik, args.as_of, args.revision)
    # Immutable output: refuse to replace any existing differing artifact.
    data = canonical(result) + b"\n"
    if args.output.exists() and args.output.read_bytes() != data:
        raise ValueError("immutable output already exists with different bytes")
    args.output.write_bytes(data)
    print(json.dumps({k: result[k] for k in ("issuer_denominator", "slot_denominator",
        "disposition_counts", "hold_reasons")}, sort_keys=True))


if __name__ == "__main__":
    main()
