#!/usr/bin/env python3
"""Cache-only #227 exact #558 18-issuer cursor; reuse pinned #535/#541 math.

No source acquisition, production, canonical admission or prices/estimates.
"""
import argparse
import collections
import gzip
import json
from pathlib import Path

import prepare_us_fundamental_same_filing_yoy as yoy
import prepare_us_fundamental_ttm_bridge_290_309 as ttm

VERSION = "cs227-russell-review-cursor-metrics-1.0.0"
ASOF = "2026-12-28"
SOURCE = "df735dd9433f3bbc8ed32caabba3c9173a7ecdf4"
PARENT = "307ed432ffcfd76b9663bab1c00b032463b2d833"
SOURCE_MAIN = "b3ac9d8bd3bf505404f4ba30bb06ce08469222c9"
PREFIX = "2026-12-28-us-russell-review-cursor-metrics-"
RECEIPT_PREFIX = "2026-12-28-us-current-statement-russell-only-"
RECEIPTS = dict(zip(
    ("369-392", "393-440", "441-488", "489-548", "549-608"),
    ("7984797f12a60f3ffe6351c9928a276e3606d0f6b57e8ade1432ce43079662f6",
     "37e9d8885c6ef082f316ea621303ea3e5f3f4b14d8769175a2b8d56c3be615af",
     "36ba246a72cc806565eb7b438859508d0853ee8cd4ea90524848da1193ebff3f",
     "e0bff874db9636fa522d04f6186b0295ccf95c368b500a412a4cde957781facd",
     "c7bd88e2bf7c1917b7f4867fc2b672c8271e4d78191c3ddeee7c40d42a59f381")))
SCOPE = ("0001638290", "0002042694", "0001377789", "0001084869",
         "0001511737", "0001952073", "0001040470", "0001565687",
         "0001576942", "0000880807", "0001626450", "0001275187",
         "0001412408", "0001334933", "0001006655", "0001576873",
         "0001657853", "0001173420")
HELPERS = {"prepare_us_fundamental_same_filing_yoy.py": "694b345f699185bed371319f7939cb032e4a4197",
           "prepare_us_fundamental_ttm_bridge_290_309.py": "ff6d4720effaf79125a2939ef32618529da0b78f"}
LEASE = [8169270400,8169270666,8169270897]
CATALOG = {"version": VERSION, "yoy_version": yoy.VERSION, "ttm_version": ttm.VERSION,
           "yoy": "Direct same-filing, same concept/unit, comparable fiscal duration and year-over-year dates; no organic-growth assertion.",
           "ttm": "Additive USD FY + current YTD - same-filing prior YTD with exact original prior YTD witness; EPS not additive; FCF requires matching component vintage and periods."}


def read_scope(statements):
    desc, recs, pins = {}, {}, {}
    for bounds, digest in RECEIPTS.items():
        path = statements / (RECEIPT_PREFIX + bounds + "-receipt.json")
        pins[path.name] = yoy.pin(path)
        yoy.need(pins[path.name]["sha256"] == digest, "receipt mismatch: " + bounds)
        recs[bounds] = json.loads(path.read_bytes())
        for d in recs[bounds]["cohorts"]:
            yoy.need(d["path"] not in desc, "duplicate cohort")
            desc[d["path"]] = d
    final = recs["549-608"]
    cursor = final["completed_bounded_pool"]["review_priority"]
    units = cursor["units"]
    yoy.need(tuple(u["cik"] for u in units) == SCOPE and len(set(SCOPE)) == 18, "cursor changed")
    yoy.need(cursor["candidate_rows"] == 925 and sum(u["counts"]["candidate"] for u in units) == 925, "source candidates")
    yoy.need(sum(u["counts"]["source_hold"] for u in units) == 515 and all(set(u["counts"]) == {"candidate","source_hold"} for u in units), "source holds")
    for u in units:
        yoy.need(u["cik"] in desc[u["cohort"]]["ciks"], "cohort membership")
    return units, desc, pins


def verify_rows(rows, ev, cik):
    expected = {(f,m,"yoy") for f in ("annual","quarterly") for m in yoy.METRICS} | {("ttm",m,"actual") for m in ttm.METRICS}
    yoy.need(len(rows) == len(expected) == 25 and {(r["period_type"],r["metric"],r["calculation"]) for r in rows} == expected, "slot conservation")
    for eid, item in ev.items():
        yoy.need(yoy.sha(item) == eid, "evidence hash")
    for r in rows:
        yoy.need(r["cik"] == cik and r["currency"] == "USD" and r["status"], "metric identity")
        yoy.need(all(i in ev for i in r["input_ids"]), "orphan witness")
        if r["status"] == "available":
            yoy.need(yoy.finite(r["value"]) and bool(r["input_ids"]) and yoy.day(r["start_date"]) <= yoy.day(r["end_date"]) == yoy.day(r["period_end"]), "available measure")
        else:
            yoy.need(r["value"] is None, "held measure")


def calculate(cik, u, raw):
    rows, ev = [], {}
    for f, v in sorted(u["periods"].items()):
        ds = {d["metric"]:d for d in v["dispositions"]}
        obs = {r["metric"]:r["observation"] for z in v["view"]["statements"].values() for r in z}
        for m in yoy.METRICS:
            rows.append(yoy.metric_row(cik, f, v, ds[m], obs[m], raw["fields"].get(m, []), ev))
    rows.extend(ttm.issuer(cik, u, raw, ev))
    verify_rows(rows, ev, cik)
    return rows, ev


def authenticated_unit(statements, cache, unit, desc):
    cik = unit["cik"]
    p = statements / unit["cohort"]
    expected = {k:desc[k] for k in ("bytes","sha256","git_blob")}
    yoy.need(yoy.pin(p) == expected, "statement cohort pin")
    j = json.loads(p.read_bytes())
    yoy.need(j["as_of"] == ASOF and set(j["issuers"]) == set(desc["ciks"]), "statement roster")
    u = j["issuers"][cik]
    yoy.need(yoy.sha(u) == unit["issuer_view_sha256"], "issuer view pin")
    counts = collections.Counter(d["disposition"] for v in u["periods"].values() for d in v["dispositions"])
    yoy.need(dict(counts) == unit["counts"], "source statement counts")
    rawpath = cache / (cik + ".json.gz")
    rawpin = yoy.pin(rawpath)
    yoy.need(rawpin == unit["raw_source_pin"] == u["source_pins"]["companyfacts"], "raw source pin")
    raw = json.loads(gzip.decompress(rawpath.read_bytes()))
    yoy.need(raw["cik"] == cik and raw["source_url"] == f"https://data.sec.gov/api/xbrl/companyfacts/CIK{cik}.json", "raw identity")
    return u, raw, dict(statement_cohort=unit["cohort"], statement_cohort_pin=expected,
                        issuer_view_sha256=unit["issuer_view_sha256"], raw_source_pin=rawpin,
                        statement_counts=dict(counts))


def build(statements, cache, output):
    for name, blob in HELPERS.items():
        yoy.need(yoy.pin(Path(__file__).parent / name)["git_blob"] == blob, "helper source drift")
    units, desc, receipt_pins = read_scope(statements)
    yoy.need(not output.exists(), "immutable output exists")
    output.mkdir()
    all_counts, by_period, by_metric = collections.Counter(), collections.Counter(), collections.Counter()
    panels, valid, all_evidence = [], set(), 0
    for index in range(0,len(units),3):
        source_units, rows, ev = {}, [], {}
        for unit in units[index:index+3]:
            cik=unit["cik"]
            u, raw, source_units[cik] = authenticated_unit(statements,cache,unit,desc[unit["cohort"]])
            r, e = calculate(cik,u,raw)
            rows.extend(r)
            ev.update(e)
        counts = collections.Counter(r["status"] for r in rows)
        all_counts.update(counts)
        all_evidence += len(ev)
        for r in rows:
            by_period[r["period_type"]+":"+r["status"]] += 1
            if r["status"] == "available":
                valid.add(r["cik"])
                by_metric[r["period_type"]+":"+r["metric"]] += 1
        coverage = {"slots":len(rows), "status_counts":dict(counts), "canonical_admitted":0}
        payload = dict(schema_version=1,status="candidate_for_independent_review_not_production",as_of=ASOF,
                       source_revision=SOURCE,catalog=CATALOG,source_units=source_units,rows=rows,evidence=ev,coverage=coverage,
                       limitations=["Source cursor is a preparation screen, not approved US denominator or original filing authentication.",
                                    "No estimate, valuation, FX, QoQ, CAGR, production or admission assertion. Reported EPS growth is not independent split-basis proof."])
        panels.append({**yoy.write(output/(PREFIX+f"{index//3+1:02d}.json"),payload),"ciks":list(source_units),"coverage":coverage})
    yoy.need(sum(all_counts.values()) == 450 and sum(by_metric.values()) == all_counts["available"], "total conservation")
    return yoy.write(output/(PREFIX+"receipt.json"), dict(schema_version=1,catalog=CATALOG,as_of=ASOF,parent=PARENT,
             source_revision=SOURCE,source_main=SOURCE_MAIN,source_receipt_pins=receipt_pins,helper_git_pins=HELPERS,
             lease_comments=LEASE,scope_ciks=list(SCOPE),candidate_issuer_denominator=18,approved_us_denominator=None,
             statement_source_candidates=925,statement_source_holds=515,metric_slot_denominator=450,
             status_counts=dict(all_counts),period_status_counts=dict(by_period),available_by_period_metric=dict(by_metric),
             issuers_with_any_available=len(valid),evidence_items=all_evidence,structural_rejects=0,
             canonical_admitted=0,estimate_rows=0,valuation_rows=0,cohorts=panels))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for k in ("statements","cache","output"):
        p.add_argument("--"+k,type=Path,required=True)
    a=p.parse_args()
    print(build(a.statements,a.cache,a.output))
