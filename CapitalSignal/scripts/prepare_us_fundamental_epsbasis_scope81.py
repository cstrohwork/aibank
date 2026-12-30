"""Offline diluted EPS basis vetoes for #611. No valuation, rebasing or admission."""
import sys
from collections import Counter
from pathlib import Path

from prepare_us_fundamental_earnvintage_scope79 import ROOT, check, encode, read, sha

PARENT = "97c8c5ed6286e99adb7799a1dcbb3e78b9569ec4"
MAIN = "f2b4943ca7e51fea5afb32ee865e26aa0f970687"
SCREEN = "validation/2026-12-30-us-earnvintage-scope79.json"
PIN = "9314e702b84789175caf4eb27c9cd2b6e282abb6"
FIELD = "weighted_average_diluted_shares"
TAG = "WeightedAverageNumberOfDilutedSharesOutstanding"


def denominator(records, start, end, accession, filed, fy):
    hits = [r for r in records if r["accn"] == accession
            and r.get("start") == start and r["end"] == end]
    if len(hits) != 1:
        return None, "ambiguous_denominator" if hits else "missing_denominator"
    r = hits[0]
    check(r["form"] == "10-Q" and r["filed"] == filed and r["fy"] == fy
          and r["fp"] == "Q3" and start < end < filed, "period or vintage")
    check(r["taxonomy"] == "us-gaap" and r["tag"] == TAG and r["unit"] == "shares"
          and type(r["val"]) is int and r["val"] > 0, "denominator basis")
    return r, None


def period_control(p, observations, records, period):
    src = p["source"]
    points = [o for o in observations if o["period_type"] == period
              and o["role"] == "eps_diluted" and o["comparative"]]
    check(len(points) == 1, "comparative slot")
    point = points[0]
    key = point["observation_id"]
    control = p["controls"][key]
    check(control["role"] == point["role"] and control["period_type"] == period
          and point["cache_tuple"] == control["comparative"], "EPS lineage")
    start, end = point["period_start"], point["period_end"]
    check(p["prior_filed"] < src["official_filing_date"] and end.startswith("2025-"),
          "prior vintage")
    old, a = denominator(records, start, end, p["prior_accession"], p["prior_filed"], 2025)
    new, b = denominator(records, start, end, src["accession"], src["official_filing_date"], 2026)
    reason = a or b
    if not reason and old["val"] != new["val"]:
        reason = "changed_diluted_denominator"
    return dict(operand_id=key, start=start, end=end, earlier=old, comparative=new,
                prior_error=a, comparative_error=b, basis_hold=reason,
                eps_control_reason=control["reason"], split_basis="unverified")


def overlay(metric, row, control):
    check(sha(encode(metric)) == row["row_sha256"] and metric["operand_ids"] == row["operand_ids"]
          and metric["operand_ids"][-1] == control["operand_id"]
          and metric["metric"].startswith("eps_diluted_") and not metric["canonical_admitted"]
          and not metric["canonical_eligible"], "row lineage")
    parent = row["disposition"]
    check(parent in ("exclude", "parent_held", "no_new_veto")
          and (parent == "parent_held") == (metric["value"] is None)
          and metric["missing_reason"] == row["parent_reason"], "parent state")
    reason = control["basis_hold"]
    disposition = parent
    if parent == "no_new_veto" and reason:
        disposition = "additional_exclusion"
    if parent == "exclude":
        reason = control["eps_control_reason"]
        check(reason and reason == row["blocked_operands"][control["operand_id"]], "vintage veto")
    # Emit only suppressions in the existing metric schema. Never forward a number.
    held = None
    if disposition != "no_new_veto":
        held = metric if parent == "parent_held" else dict(
            metric, value=None, status="held", missing_reason=reason)
        check(held["value"] is None and held["missing_reason"], "missing hold")
    return dict(row_sha256=row["row_sha256"], metric=metric["metric"],
                period_type=metric["period_type"], disposition=disposition, held_row=held)


def panel(p, pins):
    cik = p["cik"]
    name = f"data/fundamentals/companyfacts/{cik}.json.gz"
    path = f"validation/2026-12-29-us-earnings-scope64-{cik}.json"
    cache, digest = read(ROOT / name, pins[name])
    earnings, eh = read(ROOT / path, pins[path])
    check(digest == p["cache_sha256"] and eh == p["earnings_sha256"]
          and cache["cik"] == earnings["cik"] == cik and earnings["source"] == p["source"],
          "panel lineage")
    controls = {period: period_control(p, earnings["observations"], cache["fields"][FIELD], period)
                for period in ("quarterly", "ytd")}
    screen = {r["row_sha256"]: r for r in p["rows"]}
    rows = [overlay(m, screen[sha(encode(m))], controls[m["period_type"]])
            for m in earnings["metrics"] if m["metric"].startswith("eps_diluted_")]
    check(len(rows) == 4 and len({r["row_sha256"] for r in rows}) == 4, "coverage")
    return dict(cik=cik, source=p["source"], cache_sha256=digest, earnings_sha256=eh,
                controls=controls, rows=rows)


def build():
    screen, digest = read(ROOT / SCREEN, PIN)
    issuers = [panel(p, screen["pins"]) for p in screen["issuers"]]
    check(len(issuers) == len({p["cik"] for p in issuers}) == 6, "cohort")
    counts = Counter(r["disposition"] for p in issuers for r in p["rows"])
    basis = Counter(c["basis_hold"] or "equal" for p in issuers for c in p["controls"].values())
    return dict(version="cs227-epsbasis-81.1.0", parent=PARENT, main=MAIN, screen_sha256=digest,
                issuers=issuers, counts=counts, basis_counts=basis, slots=sum(counts.values()),
                canonical_admitted=False, production_rows=0, independent_review="pending",
                method="Exact diluted denominator equality across filings for identical comparative dates. "
                       "Differences require review even if EPS agrees. No split, precision or cause inferred. "
                       "EPS only. No basic EPS or valuation use. Apply by original row SHA256. "
                       "Null held_row means no additional action, never clearance.")


if __name__ == "__main__":
    sys.stdout.buffer.write(encode(build()))
