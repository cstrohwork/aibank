"""Private #75 input. Reconcile included NEW HOLDINGS against retained originals.

The overlap key mirrors build_ownership_market.py for this fixed firm cohort.
Two absent legs do not authorize restoring either one. No release writes.
"""
from collections import Counter, defaultdict
from decimal import Decimal
from pathlib import Path
import gzip
import json
import sys

from prepare_ownership_firm_role_bridge_scope66 import (
    MARKET, PROPOSAL, ANCHORS, digest, encode, pinned, require, cusip_valid
)

NORMALIZED = "e1e90a56ceede8f8096086f3ab34703e8b28b360a5385c3a5fc4179a59266265"
PERIOD = "2026-09-30"


def read_docs(root):
    files = sorted((root / "normalized").glob("*.json.gz"))
    pins = {p.name: digest(p.read_bytes()) for p in files}
    seal = "".join(f"{v}  normalized/{k}\n" for k, v in pins.items())
    require(len(files) == 28 and digest(seal.encode()) == NORMALIZED, "source drift")
    groups = defaultdict(dict)
    for path in files:
        doc = json.loads(gzip.decompress(pinned(path, pins[path.name])))
        require(path.name == doc["accession"] + ".json.gz" and
                doc["report_date"] == PERIOD and doc["value_unit"] == "USD" and
                doc["manager_cik"] == doc["cik"], "filing identity")
        leg = {("13F-HR", ""): "original", ("13F-HR/A", "NEW HOLDINGS"): "add"}[
            doc["form"], doc["amendment_type"]]
        group = groups["cik:" + doc["manager_cik"]]
        require(leg not in group, "competing filing")
        group[leg] = doc
    require(len(groups) == 14, "cohort")
    return groups, pins


def selected(root, reporters):
    proposal = root / "proposal"
    receipt = json.loads(pinned(proposal / "receipt.json", PROPOSAL))
    market = json.loads(pinned(root / "market.json", MARKET))
    require(receipt["domain"] == "firm" and receipt["period"] == PERIOD and
            market["outcomes_firm"]["ambiguous_additive_overlap"] == 8952, "market")
    rows = {}
    scanned = additions = 0
    for part in receipt["parts"]:
        for chunk in part["chunks"]:
            data = gzip.decompress(pinned(proposal / chunk["file"], chunk["sha256_gz"]))
            require(digest(data) == chunk["sha256_plain"], "stream mismatch")
            for line in data.splitlines():
                scanned += 1
                row = json.loads(line)
                if row[11] == "add":
                    additions += 1
                    require(row[2] in reporters, "unmapped amendment")
                if row[2] in reporters:
                    key = row[6], row[7]
                    require(key not in rows, "duplicate proposal ordinal")
                    rows[key] = row
    require((scanned, additions, len(rows)) == (3426627, 1031, 5670), "proposal bounds")
    return rows


def key_for(h):
    require(cusip_valid(h["cusip"]) and h["cusip"] != "000000000", "CUSIP")
    q, v = Decimal(h["shares"]), Decimal(str(h["value_usd"]))
    require(q.is_finite() and v.is_finite() and q > 0 and v >= 0, "economics")
    if h["put_call"]:
        require(h["put_call"] in ("Put", "Call") and h["share_type"] == "SH", "option")
        return None
    require(h["share_type"] in ("SH", "PRN"), "instrument")
    if h["share_type"] == "PRN":
        return None
    return h["cusip"], h["class"], q, v


def compare(row, h, doc, leg, ordinal):
    require(row[:4] == ["cusip:" + h["cusip"], h["issuer"], "cik:" + doc["manager_cik"],
                        doc["manager_name"]] and
            (Decimal(row[4]), Decimal(row[5])) == key_for(h)[2:] and
            row[6:] == [doc["accession"], ordinal, doc["filing_date"], doc["source"],
                        PERIOD, leg, None, None, None, None], "proposal tuple")


def reconcile(pair, selected_rows):
    base, add = pair["original"], pair["add"]
    require(base["manager_cik"] == add["manager_cik"] and
            PERIOD < base["filing_date"] < add["filing_date"] <= "2026-12-29", "order or CIK")
    indices = {}
    for leg, doc in pair.items():
        idx = defaultdict(list)
        for n, h in enumerate(doc["holdings"], 1):
            key = key_for(h)
            if key:
                idx[key].append(n)
        indices[leg] = idx
    overlap = indices["original"].keys() & indices["add"].keys()
    if overlap:
        require(overlap == indices["original"].keys(), "partial base needs review")
    for leg, doc in sorted(pair.items()):
        other = "original" if leg == "add" else "add"
        for n, h in enumerate(doc["holdings"], 1):
            k = key_for(h)
            accession = doc["accession"]
            row = selected_rows.pop((accession, n), None)
            match = None
            if not k:
                reason = h["put_call"] or "PRN"
            elif k in overlap:
                require(len(indices[leg][k]) == len(indices[other][k]) == 1, "multiplicity")
                partner = indices[other][k][0]
                peer = pair[other]["holdings"][partner-1]
                match = [pair[other]["accession"], partner, peer["issuer"] == h["issuer"]]
                reason = "paired_" + leg
            else:
                reason = "hold_residual" if overlap else "review_" + leg
                require(row is not None, "unexplained omission")
                compare(row, h, doc, leg, n)
            require((row is not None) == (k is not None and k not in overlap), "unexpected inclusion")
            yield dict(accession=accession, source_row=n, revision=leg,
                       reporter_id="cik:" + doc["manager_cik"], security_id="cusip:" + h["cusip"],
                       portfolio_date=PERIOD, normalized_filing_date=doc["filing_date"],
                       first_public_filed_on=None, latest_public_update_on=None,
                       sec_accepted_at=None, effective_date=None, trade_date=None,
                       holding=h, paired_accession_ordinal_same_label=match,
                       proposal_tuple=row, disposition=reason)


def run(root, out):
    groups, pins = read_docs(root)
    rows = selected(root, set(groups))
    counts, anchors, by_manager = Counter(), defaultdict(Counter), {}
    ledger, holds = bytearray(), bytearray()
    aliases = 0
    for reporter, pair in sorted(groups.items()):
        scope = Counter()
        for record in reconcile(pair, rows):
            reason = record["disposition"]
            scope[reason] += 1
            symbol = ANCHORS.get(record["security_id"][6:])
            if symbol:
                anchors[symbol][reason] += 1
            ledger.extend(encode(record))
            if reason == "hold_residual":
                holds.extend(encode(record["proposal_tuple"]))
            if reason == "paired_original" and not record["paired_accession_ordinal_same_label"][2]:
                aliases += 1
        counts.update(scope)
        by_manager[reporter] = dict(counts=scope, sources={k: v["source"] for k, v in pair.items()})
    require(not rows and counts == Counter(paired_original=3313, paired_add=3313,
            hold_residual=215, review_original=4639, review_add=816, Put=34, Call=33, PRN=41),
            "denominator")
    result = dict(domain="firm", production_approved=False, admitted=0, portfolio=PERIOD,
                  market_sha256=MARKET, proposal_sha256=PROPOSAL, normalized_sha256=pins,
                  source_ordinals=sum(counts.values()), dispositions=counts, anchors=anchors,
                  pairs_with_label_difference=aliases, by_manager=by_manager,
                  ledger_sha256=digest(ledger), residual_sha256=digest(holds))
    out.mkdir()
    (out / "ledger.jsonl").write_bytes(ledger)
    (out / "hold.jsonl").write_bytes(holds)
    (out / "receipt.json").write_bytes(encode(result))


if __name__ == "__main__":
    run(Path(sys.argv[1]), Path(sys.argv[2]))
