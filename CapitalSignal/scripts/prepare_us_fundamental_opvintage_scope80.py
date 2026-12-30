"""Map #607 numeric and held rows to prior 10-Q controls. Veto only."""
import sys
from collections import Counter
from datetime import date
from decimal import Context, Decimal, localcontext
from pathlib import Path

from prepare_us_fundamental_earnvintage_scope79 import (
    PERIODS, PINS, check, compare, encode, read, sha,
)

ROOT = Path(__file__).resolve().parents[1]
PARENT = "f26792e303155235595a64b32ea1975aa852a9d8"
MAIN = "f2b4943ca7e51fea5afb32ee865e26aa0f970687"
REFERENCE = "validation/2026-12-30-us-earnvintage-scope79.json"
REF_PIN = "9314e702b84789175caf4eb27c9cd2b6e282abb6"
ROLES = ("revenue", "gross_profit", "operating_income")
MARGINS = {"gross_margin": "gross_profit", "operating_margin": "operating_income"}


def precision_review(fact, earlier):
    """One-sided triage only. No rounding attribution or veto release."""
    places = int(fact["decimals"])
    current = Decimal(fact["numeric_value"])
    step = Decimal(10) ** -places
    check(current % step == 0, "off display grid")
    delta = current - Decimal(str(earlier["val"]))
    distance = abs(delta) * 2
    band = "inside" if distance < step else "boundary" if distance == step else "outside"
    return dict(fact_id=fact["fact_id"], decimals=places, delta_usd=format(delta, "f"),
                half_display_unit_usd=format(step / 2, "f"), prior_vs_display_band=band)


def evaluate(name, points):
    missing = next((o["missing_reason"] for o in points if o["missing_reason"]), None)
    if missing:
        return None, missing
    if len({o["days"] for o in points}) != 1:
        return None, "unequal_fiscal_duration_days"
    v = [Decimal(str(o["cache_tuple"]["val"])) for o in points]
    if name.endswith("_yoy"):
        if v[1] <= 0:
            return None, "negative_base" if v[1] else "zero_base"
        if v[0] < 0:
            return None, "sign_change"
        return v[0] / v[1] - 1, None
    check(all(d > 0 for d in v[1::2]), "nonpositive revenue")
    ratio = v[0] / v[1]
    if name.endswith("_bps"):
        ratio = (ratio - v[2] / v[3]) * 10000
    return ratio, None


def screen(m, obs, controls, src):
    name, period = m["metric"], m["period_type"]
    check(m["cik"] == src["cik"] and m["source_accession"] == src["accession"]
          and m["source_filing_date"] == src["official_filing_date"] and m["currency"] == "USD"
          and m["formula_version"] == "cs227-q3-62.1.0"
          and m["unit"] == ("bps" if name.endswith("_bps") else "ratio")
          and not m["canonical_admitted"] and not m["canonical_eligible"], "metric source")
    if name.endswith("_yoy"):
        roles, legs = (name.removesuffix("_yoy"),), (False, True)
    else:
        roles = (MARGINS[name.removesuffix("_yoy_bps")], "revenue")
        legs = (False, True) if name.endswith("_bps") else (m["period_end"].startswith("2025"),)
    points = [obs[period, role, b] for b in legs for role in roles]
    ids = [o["observation_id"] for o in points]
    check(m["operand_ids"] == ids and all(m[k] == points[0][k] for k in ("period_start", "period_end")),
          "operand lineage")
    expected, reason = evaluate(name, points)
    check(m["missing_reason"] == reason and (m["value"] is None) == (expected is None)
          and (reason or expected == Decimal(m["value"])), "parent arithmetic")
    blocked = {}
    for o in points:
        if o["comparative"]:
            oid = o["observation_id"]
            if controls[oid]["reason"]:
                blocked[oid] = controls[oid]["reason"]
    return dict(row_sha256=sha(encode(m)), metric=name, period_type=period, period_end=m["period_end"],
                operand_ids=ids, blocked_operands=blocked, parent_reason=reason,
                disposition="parent_held" if reason else "exclude" if blocked else "no_new_veto",
                canonical_eligible=False)


def panel(ref):
    cik = ref["cik"]
    path = f"validation/2026-12-29-us-q3-scope62-{cik}.json"
    cp = f"data/fundamentals/companyfacts/{cik}.json.gz"
    inc, ih = read(ROOT / path, PINS[path])
    cache, ch = read(ROOT / cp, PINS[cp])
    src = inc["source"]
    check(src == ref["source"] and cache["cik"] == src["cik"] == cik and src["form"] == "10-Q"
          and ih == ref["income_sha256"] and ch == ref["cache_sha256"], "panel source")
    obs, controls = {}, {}
    for o in inc["observations"]:
        key = period, role, prior = o["period_type"], o["role"], o["comparative"]
        oid, t = o["observation_id"], o["cache_tuple"]
        check(key not in obs and o["cik"] == cik and o["source_accession"] == src["accession"]
              and o["source_filing_date"] == src["official_filing_date"]
              and not o["canonical_admitted"] and not o["canonical_eligible"], "observation")
        obs[key] = o
        if o["missing_reason"]:
            check(t is None and role == "gross_profit", "unexpected missing")
        else:
            check(cache["fields"][role].count(t) == 1 and t["accn"] == src["accession"]
                  and t["filed"] == src["official_filing_date"] and t["form"] == "10-Q"
                  and t["fy"] == 2026 and t["fp"] == "Q3" and t["taxonomy"] == "us-gaap"
                  and t["unit"] == "USD" and t["start"] == o["period_start"] and t["end"] == o["period_end"]
                  and t["end"].startswith("2025" if prior else "2026")
                  and o["days"] == (date.fromisoformat(t["end"]) - date.fromisoformat(t["start"])).days + 1,
                  "cache tuple")
            witness = o["original_fact_witness"]
            displayed = [f for f in witness["occurrences"] if f["fact_id"] == o["placement"]["displayed_fact_id"]]
            check(len(displayed) == 1 and not displayed[0]["hidden"]
                  and Decimal(displayed[0]["numeric_value"]) == Decimal(str(t["val"]))
                  and displayed[0]["taxonomy_qname"] == "us-gaap:" + t["tag"], "display witness")
        if prior:
            earlier, reason = compare(o, cache["fields"])
            if earlier:
                check((earlier["accn"], earlier["filed"]) == (ref["prior_accession"], ref["prior_filed"]),
                      "prior filing mismatch")
            controls[oid] = dict(role=role, period_type=period, comparative=t, earlier=earlier, reason=reason)
            if role == "revenue":
                check(controls[oid] == ref["controls"][oid], "scope79 revenue mismatch")
            if reason == "changed_comparative":
                controls[oid]["precision_review"] = precision_review(displayed[0], earlier)
    check(set(obs) == {(p, r, b) for p in PERIODS for r in ROLES for b in (True, False)}
          and len({o["observation_id"] for o in obs.values()}) == 12, "coverage")
    for p, r, b in obs:
        check(all(obs[p, r, b][k] == obs[p, "revenue", b][k] for k in ("period_start", "period_end", "days")),
              "unaligned periods")
    rows = [screen(m, obs, controls, src) for m in inc["metrics"]]
    check(len(rows) == len({(r["metric"], r["period_type"], r["period_end"]) for r in rows}) == 18,
          "metric coverage")
    return dict(cik=cik, source=src, prior_accession=ref["prior_accession"], prior_filed=ref["prior_filed"],
                prior_ledger_status=ref["prior_ledger_status"], income_sha256=ih, cache_sha256=ch,
                controls=controls, rows=rows)


def build():
    ref, rh = read(ROOT / REFERENCE, REF_PIN)
    with localcontext(Context(prec=50)):
        panels = [panel(p) for p in ref["issuers"]]
    rows = [r for p in panels for r in p["rows"]]
    check(len({r["row_sha256"] for r in rows}) == 108 and len({p["cik"] for p in panels}) == 6,
          "duplicate rows")
    pins = {k: v for k, v in PINS.items() if k.endswith(".gz") or "q3-scope62" in k}
    pins[REFERENCE] = REF_PIN
    return dict(version="cs227-opvintage-80.1.0", parent=PARENT, main=MAIN, pins=pins,
                reference_sha256=rh, ledger_revision=ref["ledger_revision"], ledger_sha256=ref["ledger_sha256"],
                issuers=panels, slots=len(rows), counts=Counter(r["disposition"] for r in rows),
                control_counts=Counter(c["reason"] or "equal" for p in panels for c in p["controls"].values()),
                independent_review="pending", canonical_admitted=0, production_rows=0,
                limits="Veto only. Join #607 rows by SHA256 of compact sorted JSON plus LF. "
                       "Keep existing holds. Earlier cache controls are not original verification. "
                       "Display band compares prior cache point to current fact +/- half unit only. "
                       "Do not replace values or infer restatements from differences.")


if __name__ == "__main__":
    payload = encode(build())
    with open(sys.argv[1], "xb") as out:
        out.write(payload)
