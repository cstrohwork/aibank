"""Fail-closed #611 dependency screen. No substitute values or admissions."""
import gzip
import hashlib
import json
import os
import sys
from collections import Counter
from datetime import date
from decimal import Decimal, Context, localcontext
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PARENT = "417cec0aaf2f9834162cdf0dc82d16360d10288c"
MAIN = "663e4a09e5136c855905bc39899a6c43604364a2"
PINS = {
    "data/fundamentals/companyfacts/0000008063.json.gz": "6ebb959dff0768e0460e65a4d33701716f742f26",
    "data/fundamentals/companyfacts/0001034760.json.gz": "4d25f2f1911d06f046613070365277e86d4c532e",
    "data/fundamentals/companyfacts/0001041024.json.gz": "482a62352cbf18cf4f932a1bffdc00bce7befc54",
    "data/fundamentals/companyfacts/0001706946.json.gz": "06393d165200dd2615041ebb6e8bea34e9543f61",
    "data/fundamentals/companyfacts/0001769628.json.gz": "8f251fac8891e38072dada42e6b19fc6d9169027",
    "data/fundamentals/companyfacts/0001899287.json.gz": "fa89a8be457b7e92866d6273d3bad49be6ae6745",
    "validation/2026-12-29-us-earnings-scope64-0000008063.json": "e9642e77021ac099441b0c9a27b6f2a86531ea8f",
    "validation/2026-12-29-us-earnings-scope64-0001034760.json": "f87c01da5582d8fd22bf79497691214f6b588a60",
    "validation/2026-12-29-us-earnings-scope64-0001041024.json": "5ac6c311aaffd47d4e33ec14ef99163048c348ac",
    "validation/2026-12-29-us-earnings-scope64-0001706946.json": "3162dbf0cfbd7195ffe4b8c655fd5b0f46e72fc8",
    "validation/2026-12-29-us-earnings-scope64-0001769628.json": "c516cae061bce9b5c21d86e7854ae87f43463cb5",
    "validation/2026-12-29-us-earnings-scope64-0001899287.json": "2cd99c7309cbbc913edc5a4eab99752f1349b95a",
    "validation/2026-12-29-us-q3-scope62-0000008063.json": "94d4cfbe9557ddd1f4ddf1fc1951ea51ba1fb562",
    "validation/2026-12-29-us-q3-scope62-0001034760.json": "c57697985c396d463b3cb19c606877ad5e76a47b",
    "validation/2026-12-29-us-q3-scope62-0001041024.json": "cd19c76515cd3daf891f475c59ff0af90486fe44",
    "validation/2026-12-29-us-q3-scope62-0001706946.json": "8f768b9c555cd7c8304e4c85e66c6da28dd19881",
    "validation/2026-12-29-us-q3-scope62-0001769628.json": "7ed4b8470f50f1c1c8b6adca5b165b306677a989",
    "validation/2026-12-29-us-q3-scope62-0001899287.json": "e4f1814f970a6e94b366b6a874ee2062b37b002e",
    "validation/2026-12-30-us-ttmkeys-scope77.json": "b499fa36d6c189f2821a1de7fb2a024799dc25d0",
    "validation/2026-12-30-us-ytdcash-scope78.json": "118707d4f78491dba217a8962d972185a6928e00"
}
ROLES = ("net_income", "eps_basic", "eps_diluted", "revenue")
PERIODS = ("quarterly", "ytd")


def check(ok, message):
    if not ok:
        raise ValueError(message)


def encode(obj):
    return (json.dumps(obj, sort_keys=True, separators=(",", ":"), allow_nan=False) + "\n").encode()


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def read(path, pin):
    raw = path.read_bytes()
    check(hashlib.sha1(f"blob {len(raw)}\0".encode() + raw).hexdigest() == pin, str(path))
    return json.loads(gzip.decompress(raw) if path.suffix == ".gz" else raw), sha(raw)


def compare(o, fields):
    t = o["cache_tuple"]
    if o["missing_reason"]:
        return None, o["missing_reason"]
    matches = [r for r in fields[o["role"]] if r["fy"] == 2025 and r["fp"] == "Q3"
               and r.get("start") == t["start"] and r["end"] == t["end"]]
    if len(matches) != 1:
        return None, "ambiguous_prior" if matches else "missing_prior"
    prior = matches[0]
    check(prior["end"] < prior["filed"] < t["filed"] and prior["form"] == "10-Q"
          and prior["accn"] and prior["accn"] != t["accn"], "prior source")
    if any(prior[k] != t[k] for k in ("tag", "unit", "taxonomy")):
        return prior, "different_basis"
    if Decimal(str(prior["val"])) != Decimal(str(t["val"])):
        return prior, "eps_basis_review" if o["role"].startswith("eps") else "changed_comparative"
    return prior, None


def check_cache(old, new):
    check({k: v for k, v in old.items() if k != "retrieved_at"} ==
          {k: v for k, v in new.items() if k != "retrieved_at"}, "cache content drift")


def screen(m, obs, controls, src):
    name, period = m["metric"], m["period_type"]
    check(m["cik"] == src["cik"] and m["source_accession"] == src["accession"]
          and m["source_filing_date"] == src["official_filing_date"] and m["currency"] == "USD"
          and not m["canonical_eligible"] and not m["canonical_admitted"], "metric source")
    margin = name in ("net_margin", "net_margin_yoy_bps")
    roles = ("net_income", "revenue") if margin else (name.split("_yoy")[0],)
    prior = m["period_end"].startswith("2025")
    legs = (prior,) if name == "net_margin" else (False, True)
    points = [obs[period, r, p] for p in legs for r in roles]
    ids = [o["observation_id"] for o in points]
    check(ids == m["operand_ids"] and all(m[k] == points[0][k] for k in ("period_start", "period_end")),
          "dependency mismatch")
    held = m["value"] is None
    check(held == bool(m["missing_reason"]), "null reason")
    if not held:
        check(all(not o["missing_reason"] for o in points) and len({o["days"] for o in points}) == 1,
              "invalid numeric operands")
        v = [Decimal(str(o["cache_tuple"]["val"])) for o in points]
        if margin:
            check(all(x > 0 for x in v[1::2]), "denominator")
            expected = v[0] / v[1]
            if len(v) == 4:
                expected = (expected - v[2] / v[3]) * 10000
        else:
            check(name == roles[0] + "_yoy_delta", "unexpected growth")
            expected = v[0] - v[1]
        check(Decimal(m["value"]) == expected, "parent arithmetic")
    blocked = {i: controls[i]["reason"] for i in ids if i in controls and controls[i]["reason"]}
    return dict(row_sha256=sha(encode(m)), metric=name, period_type=period, period_end=m["period_end"],
                operand_ids=ids, blocked_operands=blocked, parent_reason=m["missing_reason"],
                disposition="parent_held" if held else "exclude" if blocked else "no_new_veto",
                canonical_eligible=False)


def panel(path, ledger, ytd):
    cik = Path(path).name[:10]
    def load(key):
        return read(ROOT / key, PINS[key])

    earn, eh = load(f"validation/2026-12-29-us-earnings-scope64-{cik}.json")
    inc, ih = load(f"validation/2026-12-29-us-q3-scope62-{cik}.json")
    cache, digest = load(path)
    old, oh = read(Path(os.environ["SCOPE79_PRIOR"]) / Path(path).name, ytd["pins"][path])
    check_cache(old, cache)
    cash = next(p for p in ytd["issuers"] if p["cik"] == cik)
    src = earn["source"]
    check(src == inc["source"] == cash["source"] and src["cik"] == cache["cik"] == cik
          and src["official_filing_date"] == "2026-11-12" and src["form"] == "10-Q"
          and earn["archive_member_pin"] == inc["archive_member_pin"]
          and earn["cache_pin"]["sha256"] == inc["cache_pin"]["sha256"] == cash["cache_sha256"] == oh
          and cash["income_sha256"] == ih, "panel lineage")
    rev = [o for o in inc["observations"] if o["role"] == "revenue"]
    check(sorted(o["observation_id"] for o in rev) == sorted(earn["scope62_revenue_operand_ids"]), "revenue")
    obs, controls, filings = {}, {}, set()
    for o in earn["observations"] + rev:
        key = period, role, prior = o["period_type"], o["role"], o["comparative"]
        oid, t = o["observation_id"], o["cache_tuple"]
        check(key not in obs and o["cik"] == cik and o["source_accession"] == src["accession"]
              and o["source_filing_date"] == src["official_filing_date"]
              and not o["canonical_admitted"] and not o["canonical_eligible"], "observation")
        obs[key] = o
        if not o["missing_reason"]:
            check(cache["fields"][role].count(t) == 1 and t["accn"] == src["accession"]
                  and t["filed"] == src["official_filing_date"] and t["form"] == "10-Q"
                  and t["fy"] == 2026 and t["fp"] == "Q3" and t["taxonomy"] == "us-gaap"
                  and t["unit"] == ("USD/shares" if role.startswith("eps") else "USD")
                  and t["start"] == o["period_start"] and t["end"] == o["period_end"]
                  and t["end"].startswith("2025" if prior else "2026")
                  and o["days"] == (date.fromisoformat(t["end"]) - date.fromisoformat(t["start"])).days + 1,
                  "tuple mismatch")
        if prior:
            earlier, reason = compare(o, cache["fields"])
            if earlier:
                filings.add((earlier["accn"], earlier["filed"]))
            if role == "revenue" and period == "ytd":
                ref = cash["controls"][oid]
                check(earlier == ref["normalized_control"] and t == ref["comparative"] and
                      reason == ("changed_comparative" if ref["missing_reason"] else None), "scope78")
            controls[oid] = dict(role=role, period_type=period, comparative=t, earlier=earlier, reason=reason)
    check(set(obs) == {(p, r, b) for p in PERIODS for r in ROLES for b in (True, False)}
          and len({o["observation_id"] for o in obs.values()}) == 16 and len(filings) == 1, "coverage")
    for p, r, b in obs:
        check(all(obs[p, r, b][k] == obs[p, "revenue", b][k] for k in ("period_start", "period_end", "days")),
              "unaligned periods")
    acc, filed = filings.pop()
    evidence = ledger["filings"][acc]
    check(evidence["cik"] == cik and evidence["filed"] == filed and evidence["form"] == "10-Q", "ledger")
    rows = [screen(m, obs, controls, src) for m in earn["metrics"]]
    check(len(rows) == len({(r["metric"], r["period_type"], r["period_end"]) for r in rows}) == 18,
          "metric coverage")
    return dict(cik=cik, source=src, prior_accession=acc, prior_filed=filed, prior_ledger_status=evidence["status"],
                earnings_sha256=eh, income_sha256=ih, cache_sha256=digest, prior_cache_sha256=oh,
                controls=controls, rows=rows)


def build():
    ledger, ytd = [read(ROOT / p, PINS[p])[0] for p in sorted(PINS) if p.startswith("validation/2026-12-30")]
    with localcontext(Context(prec=50)):
        panels = [panel(p, ledger, ytd) for p in PINS if p.endswith(".gz")]
    rows = [r for p in panels for r in p["rows"]]
    check(len({r["row_sha256"] for r in rows}) == 108, "duplicate rows")
    return dict(version="cs227-earnvintage-79.1.0", parent=PARENT, main=MAIN, pins=PINS,
                prior_cache_revision=ytd["cache_revision"], ledger_revision=ledger["ledger_revision"],
                ledger_sha256=ledger["ledger_sha256"], issuers=panels, slots=len(rows),
                counts=Counter(r["disposition"] for r in rows),
                control_counts=Counter(c["reason"] or "equal" for p in panels for c in p["controls"].values()),
                independent_review="pending", canonical_admitted=0, production_rows=0,
                limits="Veto only. Join #611 rows by SHA256 of compact sorted JSON plus LF. "
                       "No new veto does not clear original review. Ledger statuses from #637 only. "
                       "Do not infer splits, rounding, restatements or replace comparative values.")


if __name__ == "__main__":
    payload = encode(build())
    with open(sys.argv[1], "xb") as out:
        out.write(payload)
