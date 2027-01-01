"""Scope110 private firm evidence. INPUT_DIR CLOCKED_SQLITE NEW_JSON.
No acquisition, serving, writes to SQLite, inferred unit conversion or date filling.
"""
from collections import Counter
from datetime import date
from decimal import Decimal
from fractions import Fraction
import gzip
import hashlib
import json
from pathlib import Path
from statistics import median
import sys
import time

import firm_omissions_scope105 as source
import firm_revision_scope107 as rev
from firm_route_scope108 import AXES, PAGE
from firm_revision_scope107 import check, encode, sha

MAIN = "1b865c0c733f5fb33cf6d07fc3f8fd24e2c2eb80"
PHYSICAL = "be597f07b6b6d0371a4d8001f48009c3a80de0be8b0378222a296efad10dcd91"
GEN = rev.TARGET + ("firm-current-private-scope109-clock-review-e5f4d9581dd0f34a",)
CIK = "0001848237"
OWNER = "cik:" + CIK
CURRENT = "0001848237-26-000014"
CUTOFF = "d4daae6b577abbe4a03fa7a92bb65b6867bb5697641aa9760c2d1e0028ba619c"
PINS = {
    "0001848237-26-000007": "8438f6023d369e837a587b05b93ce89136a45818f7c0bd4bab477087320139c3",
    "0001848237-26-000009": "a6d7e5a666865ff25335c251bcfe2f4ffa8e83df54e6da17d384ec7caf4b9ea7",
    "0001848237-26-000013": "6ac118da9f31a1548c84af12d68105712dc0077bc6751ed7fb78ab13798231d1",
    CURRENT: "eee8369312323b529e8fb96aed52d7f0d4cd294fc400beaf4d0931e6e6e3e7e6",
}
DUE = ("2025-12-31", "2026-03-31", "2026-06-30", "2026-09-30")
CLOCKS = dict(first_public_filed_on=None, latest_public_update_on=None, sec_accepted_at=None,
              raw_sha256=None, position_effective_date=None, trade_date=None)


def materialize(root):
    env = source.methods(root)
    evidence = (root/"cutoff.json").read_bytes()
    check(sha(evidence) == CUTOFF, "cutoff evidence")
    prior = json.loads(evidence)
    periods = {f["accession"]: f["date"] for f in prior["prior_archive_matches"]}
    periods[prior["accession"]] = prior["portfolio_date"]
    check(periods.keys() == PINS.keys() and len(set(periods.values())) == len(PINS)
          and prior["same_period_prior_archive_filings"] == 0, "cutoff chain")
    docs, lines, rejected = {}, [], []
    for a, pin in PINS.items():
        packed = (root/(a+".json.gz")).read_bytes()
        check(sha(packed) == pin, "source pin "+a)
        raw = gzip.decompress(packed)
        doc = json.loads(raw)
        day, period = doc["filing_date"], doc["report_date"]
        kind = env["revision_kind"](doc)
        check(doc["cik"] == doc["manager_cik"] == CIK and doc["name"] == doc["manager_name"]
              and doc["accession"] == a and period == periods[a] and doc["form"] == "13F-HR"
              and kind == "original" and not doc["amendment_type"] and not doc.get("accepted_at")
              and date.fromisoformat(period) <= date.fromisoformat(day) <= date(2026, 12, 31)
              and doc["source"] == f"https://www.sec.gov/Archives/edgar/data/{int(CIK)}/{a}.txt"
              and doc["value_unit"] == doc["legacy_value_thousands_field_contains"] == "USD", "filing")
        check(env["resolve"]([(a, day, None, kind)]) == {a: "effective"}, "single original")
        reasons, seen = Counter(), set()
        docs[a] = dict(portfolio_date=period, normalized_filing_date=day, revision=kind,
                       form=doc["form"], source_url=doc["source"], reporter_id=OWNER,
                       normalized_sha256=sha(raw), gzip_sha256=pin, rows=len(doc["holdings"]),
                       git_blob=source.git_object(b"blob", packed).hex(), screen=reasons)
        for r in env["position_rows"](doc, "firm"):
            _, j, sid, issuer, cls, qty, unit, option, usd = r
            literal = doc["holdings"][j-1]
            check(literal["value_usd"] == literal["value_thousands"], "denomination drift")
            why = source.classify(r, doc)
            reasons[why] += 1
            if why != "eligible_before_revision_and_overlap":
                rejected.append(dict(accession=a, source_row=j, raw_line=literal, reason=why))
                continue
            check(sid not in seen and issuer and cls and unit == "SH" and option is None, "identity")
            seen.add(sid)
            row = (sid, issuer, OWNER, doc["manager_name"], format(qty, ".12f"), format(usd, ".12f"),
                   a, j, day, doc["source"], period)
            check(Decimal(row[4]) == qty and Decimal(row[5]) == usd, "decimal loss")
            holds = ["raw_header_and_form_unverified", "manager_attribution_unverified"]
            if not usd:
                holds.append("reported_zero_value")
            lines.append(dict(row=row, tuple_sha256=sha(encode(row)), share_class=cls, share_type=unit,
                              revision=kind, status="original", clocks=dict(CLOCKS), holds=holds,
                              exportable=False))
        check(sum(reasons.values()) == docs[a]["rows"], "denominator")
    check(docs[CURRENT]["git_blob"] == prior["new_git_blob"] and
          docs[CURRENT]["screen"] == prior["literal_screen"], "intake drift")
    return docs, lines, rejected


def digest(rows):
    h = hashlib.sha256()
    for r in rows:
        h.update(encode(r))
    return h.hexdigest()


def route(db, axis, key, extra):
    # Counterfactual native order only. No admission and no inferred public shard order.
    other = 2-axis
    def order(r):
        return r[other], r[6], r[7]
    existing = list(db.execute(AXES[axis], (key,)))
    check(existing == sorted(existing, key=order) and all(r[axis] == key and r[10] == rev.PERIOD
          for r in existing+extra), "axis")
    check(all(r[2] == OWNER and r[6] == CURRENT for r in extra), "addition scope")
    check(not any(r[2] == OWNER or r[6] == CURRENT for r in existing), "not absent")
    staged = sorted(existing+extra, key=order)
    check(len({r[6:8] for r in staged}) == len(staged), "duplicate ordinal")
    delta = [[i+1, i//PAGE+1, r[7], sha(encode(r))] for i, r in enumerate(staged) if r[6] == CURRENT]
    restored = staged.copy()
    for rank, _, ordinal, pin in reversed(delta):
        r = restored.pop(rank-1)
        check(r[6:8] == (CURRENT, ordinal) and sha(encode(r)) == pin, "inverse key")
    check(restored == existing, "inverse")
    return dict(rows_before=len(existing), before=digest(existing), hypothetical=digest(staged),
                inverse=digest(restored), insert_rank_page_ordinal_sha=delta), existing


def scale(rows, row):
    # Same report date and CUSIP, exactly one positive line per comparator.
    # A discrepancy is a veto for source review, never a conversion factor.
    counts = Counter(x[2] for x in rows)
    values = [Fraction(x[5])/Fraction(x[4]) for x in rows
              if counts[x[2]] == 1 and Decimal(x[5]) > 0 and Decimal(x[4]) > 0]
    if len(values) < 10 or Decimal(row[5]) <= 0:
        return dict(peers=len(values), ratio=None, reason="insufficient_comparators")
    ratio = median(values)*Fraction(row[4])/Fraction(row[5])
    return dict(peers=len(values), ratio=str(ratio),
                reason="unit_scale_review" if ratio >= 100 or ratio <= Fraction(1, 100) else None)


def build(root, path):
    docs, lines, rejects = materialize(root)
    new = [x for x in lines if x["row"][6] == CURRENT]
    with rev.open_verified(path, PHYSICAL) as db:
        check(list(db.execute("SELECT * FROM generation")) == [GEN], "generation")
        for table in ("positions", "position_disclosure", "position_exclusion", "filing_revision"):
            check(not db.execute("SELECT 1 FROM "+table+" WHERE accession=?", (CURRENT,)).fetchone(),
                  "existing accession")
        denied = list(db.execute("SELECT * FROM position_exclusion ORDER BY accession, source_row"))
        check(len(denied) == 9606 and not any(r[3] == OWNER for r in denied), "denied owner")
        reporter, old = route(db, 2, OWNER, [x["row"] for x in new])
        check(not old, "already published")
        securities = {}
        for line in new:
            r = line["row"]
            sid = r[0]
            proof, existing = route(db, 0, sid, [r])
            negatives = [d for d in denied if d[2] == sid]
            proof.update(unit_check=scale(existing, r), existing_exclusions=len(negatives),
                         exclusion_sha256=digest(negatives), preserve_route_denial=bool(negatives))
            if proof["unit_check"]["reason"]:
                line["holds"].append(proof["unit_check"]["reason"])
            securities[sid] = proof
        check(sorted(x[2:] for x in reporter["insert_rank_page_ordinal_sha"]) ==
              sorted(x[2:] for p in securities.values() for x in p["insert_rank_page_ordinal_sha"]),
              "reciprocity")
    ledger = {}
    for period in sorted(set(DUE) | {d["portfolio_date"] for d in docs.values()}):
        acc = [a for a, d in docs.items() if d["portfolio_date"] == period]
        rows = [x["row"] for x in lines if x["row"][6] in acc]
        failed = [x for x in rejects if x["accession"] in acc]
        count = sum(docs[a]["rows"] for a in acc)
        check(len(rows)+len(failed) == count, "period reconciliation")
        ledger[period] = dict(accessions=acc, retained_rows=count if acc else None, in_target=period in DUE,
                              review_only=len(rows), rejected=len(failed), accepted=0,
                              reason="pending_source_verification" if acc else "missing_retained_period",
                              fingerprint=digest(rows) if acc else None)
    return dict(main=MAIN, baseline=PHYSICAL, generation=GEN, cutoff_sha256=CUTOFF, filings=docs,
                ledger=ledger, positions=lines, rejected=rejects, reporter=reporter, securities=securities,
                scope="single reporter, original filings only, separate portfolio dates",
                accepted=0, exportable=False, production=False)


if __name__ == "__main__":
    start = time.perf_counter()
    data = encode(build(Path(sys.argv[1]), Path(sys.argv[2])))
    with Path(sys.argv[3]).open("xb") as f:
        f.write(data)
    print(sha(data), len(data), round(time.perf_counter()-start, 5))
