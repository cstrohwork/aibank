"""Offline 13F pre/post/inverse evidence. No grant, path traversal or database writes."""
from collections import Counter
from hashlib import sha256
import io
import json
from pathlib import Path
import sys
from zipfile import ZipFile

import prepare_ownership_firm_singleton_scope89 as source

check, pinned, line = source.check, source.pinned, source.line
PRIOR = "66df7622b418239ad5f8cff3855ab80604cf0ce352231b7cde15329cf68dbb0c"
LEAD = "632cd261b6b172d061c15168b06b40057f0c586d820888e3b9eaa107a678a3a3"
RELOCATED = "23a003c53ef546e5a9e83244bd9fee22b08c2e6036d83360b5f80a317b619a86"
CANDIDATE = "9f5945cbfa0c528a89f065e395a6c3c58f0a34499ea5b4903e4a3365379d07f6"
ACTUAL = "f9313aa2f96c7ee3d712a23eda1207b470031391539a4bdb6e2cd6096a94cb23"
BUILDER = "7a277688427a639342f7522dd362affbaafb8af5bb8896491ddff6ec8fcc4ebc"


def member(z, name, digest):
    data = z.read(name)
    check(sha256(data).hexdigest() == digest, name)
    return json.loads(data)


def ranges(doc):
    return [[r["rows"], r["sha256"]] for r in doc["ranges"]]


def manifests(previous, lead):
    with ZipFile(io.BytesIO(pinned(previous, PRIOR))) as z:
        original = member(z, "scope88-private-review-reciprocal.json", source.SUCCESSOR)
    with ZipFile(io.BytesIO(pinned(lead, LEAD))) as z:
        before = member(z, "scope88-review-relocated.json", RELOCATED)
        after = member(z, "scope89-private-review-reciprocal.json", CANDIDATE)
        evidence = member(z, "actual.json", ACTUAL)
    # Ignore only the location of range 2. Never follow paths from manifests.
    moved = json.loads(line(original))
    moved["ranges"][2]["path"] = before["ranges"][2]["path"]
    check(moved == before, "relocation changed content")
    for k in ("domain","period","source_sha256","physical_tag","ordinals_sha256","schema"):
        check(before[k] == after[k], "identity drift")
    check(after["domain"] == "firm" and after["period"] == source.old.PERIOD and
          evidence["review_only"] and evidence["local_inverse_rollback"] and
          evidence["review_candidate"] == CANDIDATE and evidence["local_prior"] == RELOCATED and
          evidence["position_admissions"] == evidence["protected_host_reads"] == 0, "review scope")
    check([n for n,d in ranges(after)] == evidence["physical_range_rows"] ==
          [n for n,d in ranges(before)] and ranges(before)[::2] == ranges(after)[::2] and
          ranges(before)[1][1] != ranges(after)[1][1] == evidence["candidate_range"], "ranges")
    return before, after, evidence


def build(folder, previous, lead, out):
    pinned(Path(source.__file__), BUILDER)
    before, after, evidence = manifests(previous, lead)
    meta = json.loads(pinned(folder/"receipt.json", source.RECEIPT))
    def read(name):
        return json.loads(pinned(folder/name, meta["files"][name]))
    packets, routes = read("packets.json"), read("routes.json")
    check(meta["group"] == source.SUCCESSOR and meta["archive"] == source.ARCHIVE, "source")
    seen, ledger, changes, inputs = set(), {}, {}, {}
    totals = Counter()
    for accession, packet in packets.items():
        rows, reporter = packet["rows"], packet["reporter"]
        reasons = packet["reasons"]
        for row in rows:
            key = accession, row[7]
            check(key not in seen and row[6] == accession and row[2] == reporter and
                  row[11:] == ["original",None,None,None,None], "position key")
            seen.add(key)
        totals["held_positions" if reasons else "review_positions"] += len(rows)
        for axis in [reporter,*packet["targets"]]:
            proof = routes[axis]
            check(axis not in ledger and not proof["approved"] and
                  (proof["candidate"] is None) == bool(reasons), "prior denial")
            prior = [r[:11]+[None]*5 for r in rows if axis in (r[0],r[2])]
            check(source.old.seal([r[:11] for r in prior]) == proof["physical"] and
                  source.old.clocks(prior) == proof["observed_clocks"], "baseline")
            successor = prior
            if not reasons:
                inputs[axis] = [[],[],[]]
                inputs[axis][proof["part"]] = prior
                successor = proof["candidate"]["rows"]
                for r in successor:
                    k = r[6],r[7]
                    check(k in seen and changes.setdefault(k,r) == r, "reciprocal drift")
            totals["held_routes" if reasons else "review_routes"] += 1
            ledger[axis] = dict(accession=accession, reporter=reporter, part=proof["part"],
                count=len(prior), reasons=reasons, position=proof["physical"][1],
                prior=source.old.seal(prior)[1], successor=source.old.seal(successor)[1],
                export=False, admitted=False)
    expected = source.reconcile(folder, source.SUCCESSOR, inputs)
    check(all(expected[k] == routes[k]["candidate"]["rows"] for k in inputs), "proposal")
    check(ledger.keys() == routes.keys() and len(seen) == 2785 and
          totals["held_routes"] == evidence["new_denied_routes"] == 156 and
          len(changes) == totals["review_positions"] == evidence["clock_rows_in_detached_copy"] == 50,
          "denominator")
    out.mkdir(mode=0o700)
    files = {}
    for name,obj in (("ledger.json",ledger),("clocks.json",[changes[k] for k in sorted(changes)])):
        data = line(obj)
        (out/name).write_bytes(data)
        files[name] = sha256(data).hexdigest()
    receipt = dict(schema="firm-transition-90.1", source=source.RECEIPT, archive=source.ARCHIVE,
        scope88=source.SUCCESSOR, prior=RELOCATED, successor=CANDIDATE, lead=ACTUAL,
        prior_ranges=ranges(before), successor_ranges=ranges(after), domain="firm",
        period=after["period"], market_source=after["source_sha256"], accessions=len(packets),
        distinct_positions=len(seen), counts=totals, admitted=0, files=files)
    (out/"receipt.json").write_bytes(line(receipt))
    return receipt


def compare(folder, receipt_sha, manifest_bytes, range_digests, physical, phase):
    """#75 supplies independently authenticated physical hashes and ordered
    diagnostic reads by route and range. This does not authenticate a host.
    """
    meta = json.loads(pinned(folder/"receipt.json", receipt_sha))
    check(phase in ("prior","successor","inverse"), "phase")
    stage = "successor" if phase == "successor" else "prior"
    manifest = json.loads(manifest_bytes)
    check(sha256(manifest_bytes).hexdigest() == meta[stage] ==
          (CANDIDATE if stage == "successor" else RELOCATED), "manifest")
    check(ranges(manifest) == meta[stage+"_ranges"] and
          list(range_digests) == [d for n,d in ranges(manifest)], "physical hashes")
    ledger = json.loads(pinned(folder/"ledger.json",meta["files"]["ledger.json"]))
    check(physical.keys() == ledger.keys(), "route scope")
    for axis,proof in ledger.items():
        parts = physical[axis]
        check(len(parts) == 3 and all(len(p)==(proof["count"] if j==proof["part"] else 0)
              for j,p in enumerate(parts)), "part")
        check(source.old.seal(parts[proof["part"]]) == [proof["count"],proof[stage]], "row seal")


if __name__ == "__main__":
    sys.stdout.buffer.write(line(build(*map(Path,sys.argv[1:]))))
