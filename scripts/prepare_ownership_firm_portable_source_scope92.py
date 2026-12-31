"""Private 13F source packets for unassessed routes in the portable firm group."""
from collections import Counter, defaultdict
import csv
import gzip
from hashlib import sha256
import io
import json
from pathlib import Path
import re
import sys
import tarfile
from types import ModuleType
from zipfile import ZipFile

PORTABLE = "01be250212ab0b5f39a0e6fa176b2f2163b78991b526e5e0ac7850020faf3047"
BASE = "11b5a13a194c4b1af143fb15efda45ee17e2273b179aa1edfe429493b44bc327"
INVERSE = "7debfef789d5bc7761e67d48b3bf14cfb6dbe68564e866c664f5fbdff60518f4"
ARCHIVE = "8de4506f4d5599e72f9d801c399a6d24a942b87b9fb64199ecf10ce611689376"
CODE = "6a1a034b3b2b50b9faa3a01f3cd160f816da545bdd9aa329796c46d9426b296f"


def digest(data):
    return sha256(data).hexdigest()


def module(path, pin):
    data = path.read_bytes()
    if digest(data) != pin:
        raise ValueError("source verifier")
    mod = ModuleType(path.stem)
    exec(compile(data, path.name, "exec"), vars(mod))
    return mod


old = module(Path(__file__).with_name("prepare_ownership_firm_singleton_scope88.py"), CODE)
line, check, pinned = old.line, old.check, old.pinned


def phase(root, bundle, ordinal):
    with ZipFile(io.BytesIO(pinned(bundle, PORTABLE))) as z:
        raw = z.read("successor-manifest.json")
        check(digest(raw) == BASE and digest(z.read("prior-manifest.json")) == INVERSE, "phase")
        manifest = json.loads(raw)
    check(manifest["period"] == old.PERIOD and manifest["domain"] == "firm" and
          manifest["source_sha256"] == ordinal["source"] and
          [r["rows"] for r in manifest["ranges"]] == ordinal["ranges"], "generation")

    def read(name):
        blob = pinned(root / ("successor-" + name + ".jsonl.gz"), manifest[name]["sha256"])
        return list(map(json.loads, gzip.decompress(blob).splitlines()))

    policies, proofs = read("routes"), read("ordered")
    gates = dict(policies)
    order = {x["identity"]: x for x in proofs}
    check(len(gates) == len(order) == len(proofs) == len(policies) == 27138, "identity")
    for k, gate in gates.items():
        check(order[k]["policy_sha256"] == digest(line(gate)) and
              order[k]["status"] == gate["status"] and gate["before_paging"] is True and
              gate["rows"] == order[k]["whole"][0], "policy binding")
    return gates, order


def select(base, transport, filings, order):
    counts = Counter(v["reporter"] for v in filings.values())
    eligible = {a for a, f in filings.items() if f["revision"] == "original"
                and 76 <= f["rows"] <= 250 and counts[f["reporter"]] == 1
                and order[f["reporter"]]["status"] == "unassessed"}
    targets = {k for k, v in order.items() if k.startswith("cusip:") and
               v["whole"][0] == 1 and v["status"] == "unassessed"}
    rows = defaultdict(list)
    for part, spec in enumerate(transport["parts"]):
        for item in spec["chunks"]:
            buf = gzip.decompress(pinned(base / item["file"], item["sha256_gz"]))
            check(digest(buf) == item["sha256_plain"], "transport")
            for raw in buf.splitlines(keepends=True):
                r = json.loads(raw.decode())
                if r[6] in eligible:
                    f = filings[r[6]]
                    check(part == f["part"] and r[2] == f["reporter"] and r[10:12] ==
                          [old.PERIOD, "original"], "existing clock or role")
                    rows[r[6]].append((r, raw))
    check(rows.keys() == eligible, "missing accession")
    selected = {}
    for a, pairs in sorted(rows.items()):
        positions = [r for r, _ in pairs]
        ids = [r[0] for r in positions if r[0] in targets]
        check(len(positions) == filings[a]["rows"], "row count")
        if ids:
            source = {r[7]: raw for r, raw in pairs}
            check(len(source) == len(pairs) and digest(b"firm/13F/scope59/v1\n" +
                  b"".join(source[n] for n in sorted(source))) == filings[a]["leaf"], "ordinal")
            selected[a] = dict(reporter=filings[a]["reporter"], rows=positions, targets=ids)
    return selected, len(eligible), len(targets)


def excluded(base, t, expected):
    rows = gzip.decompress(pinned(base/"input/firm-checkpoint-variance.tsv.gz", old.VARIANCE))
    counts = Counter(x["market_security"] for x in csv.DictReader(rows.decode().splitlines(),
                                                                  delimiter="\t"))
    for file, pin in (("input/prior.jsonl", old.PRIOR), ("hold.jsonl", t["hold_sha256"])):
        counts.update(json.loads(x)[0] for x in pinned(base/file, pin).splitlines())
    check(sum(counts.values()) == expected, "exclusions")
    return counts


def instrument_conflicts(lines):
    # Negative evidence only. Never infer security type from an issuer string.
    return [v["ordinal"] for v in lines if v["selected"] and v["title"].upper() in old.CLASS
            and re.search(r"\b(ETF|ETN|ADR|ADS|PFD|WARRANTS?|PREFERRED)\b", v["issuer"], re.I)]


def holds(reasons, a, b, blocked):
    result = set(reasons)
    if b["conflicts"]:
        result.add("generic_class_requires_review")
    if any(r[12:] != [None]*4 for r in b["rows"]):
        result.add("existing_clock")
    if b["recent"] != [a]:
        result.add("filing_chain")
    if any(blocked[k] for k in b["targets"]):
        result.add("excluded_security_dependency")
    return sorted(result)


LATEST = "e74c91eb442cdc09cd768ef3497f9087da390be11fd0fbacd04353d6a3955480"
NEW = "0000949853-26-000021"
ORIGINAL = "0000949853-26-000013"


def delta(before, after):
    def firm(x):
        return {a: v for a, v in x.items() if v["form"].startswith("13F")}
    prev, current = firm(before), firm(after)
    check(current.keys()-prev.keys() == {NEW} and
          all(current.get(a) == v for a, v in prev.items()), "unexpected firm drift")
    return len(prev), len(current)


def verify_period(parser, path, meta):
    # The archive can use the acceptance day. Preserve it verbatim, and separately
    # pin the expected official day for the SEC parser's exact header comparison.
    a = meta["accession"]
    filed = {ORIGINAL:"2026-11-16", NEW:"2026-12-31"}[a]
    check(parser.digest(path) == meta["release_asset_sha256"], "period shard")
    with tarfile.open(path, "r:") as tar:
        manifest = json.load(tar.extractfile("MANIFEST.json"))
        index = {m["accession"]: m for m in manifest}
        check(len(index) == len(manifest), "duplicate member")
        nodes, report = parser.read_source(tar, index, dict(meta, filing_date=filed))
        raw = gzip.decompress(tar.extractfile(meta["raw_file"]).read())
    roots = [old.ET.fromstring(x) for x in re.findall(rb"<XML>\s*(.*?)\s*</XML>",raw,re.S)]
    cover, = [x for x in roots if x.tag.endswith("}edgarSubmission")]
    stamp = old.datetime.strptime(report["sec_acceptance_header"], "%Y%m%d%H%M%S")
    period = old.datetime.fromisoformat(report["portfolio_date"])
    check(parser.text(cover, ".//{*}periodOfReport") == period.strftime("%m-%d-%Y") and
          period < stamp and stamp.date().isoformat() <= filed and
          report["table_rows_less_cover"] == report["table_value_less_cover"] == 0,
          "portfolio or totals")
    report.update(archive_day=meta["filing_date"], normalized=meta["normalized_files"],
                  date_conflict=meta["filing_date"] != filed,
                  accepted=stamp.replace(tzinfo=old.ZoneInfo("America/New_York")).isoformat(),
                  submission_effective=parser.iso(parser.sec_header(raw, b"EFFECTIVENESS DATE")),
                  xml_digests=[digest(old.ET.tostring(x)) for x in nodes])
    return report


def isolate(current, amendment):
    check(current["cik"] == amendment["cik"] == "0000949853"
          and current["form"] == "13F-HR" and amendment["form"] == "13F-HR/A"
          and current["portfolio_date"] == old.PERIOD and amendment["portfolio_date"] == "2025-06-30"
          and amendment["amendment_type"] == "RESTATEMENT" and amendment["date_conflict"]
          and amendment["normalized"] == [], "period or conflict drift")
    return dict(original=current, amendment=amendment, current_replacements=0, admitted=0,
                holds=["different_portfolio", "archive_filed_day_conflict", "missing_normalized"])


def build(root, bundle, archive, out):
    base, ordinal = root/"Scope68", root/"scope87/out"
    meta = json.loads(pinned(ordinal/"receipt.json", old.ORDINAL))
    gates, order = phase(root/"scope91/out", bundle, meta)
    f = json.loads(gzip.decompress(pinned(ordinal/"filings.json.gz", meta["files"]["filings.json.gz"])))
    t = json.loads(pinned(base/"transport/receipt.json", meta["transport"]))
    check(meta["generation"] == old.GEN and meta["source"] == t["source"], "source")
    blocked = excluded(base, t, meta["excluded"])
    packets, reporters, singles = select(base/"transport", t, f, order)
    inventory = json.loads(gzip.decompress(pinned(archive, ARCHIVE)))
    latest = json.loads(gzip.decompress(pinned(root/"scope92/current.gz", LATEST)))
    before, after = delta(inventory, latest)
    inventory = latest
    recent = defaultdict(list)
    for a, x in inventory.items():
        if x["form"].startswith("13F") and x["filing_date"] >= old.PERIOD:
            recent[x["cik"]].append(a)
    residual = root/"scope86/final"
    m = json.loads(pinned(residual/"receipt.json", old.POLICY))
    available = {v["archive_sha256"] for n in ("reports.json", "excluded.json")
                 for v in json.loads(pinned(residual/n, m["files"][n])).values()}
    groups = defaultdict(list)
    for a, b in packets.items():
        x = inventory[a]
        check(x["status"] == "archived" and x["sha256"] == f[a]["raw_sha256"] and
              "cik:"+x["cik"] == b["reporter"] and x["form"] == "13F-HR", "archive identity")
        b.update(archive=x["release_asset_sha256"], raw=x["sha256"], recent=sorted(recent[x["cik"]]),
                 report=None, lines=[], conflicts=[])
        b["reasons"] = holds({"outside_retained_shards"}, a, b, blocked)
        if b["archive"] in available:
            groups[b["archive"]].append(a)
    parser = module(root/"scope84/source/verify_firm_scope73_raw.py", old.PARSER)
    delta_proof = isolate(verify_period(parser, root/"scope86/shards/536f2297.tar", inventory[ORIGINAL]),
                          verify_period(parser, root/"scope92/372457b0.tar", inventory[NEW]))
    original = f[ORIGINAL]
    gate = gates[original["reporter"]]
    check(original["raw_sha256"] == delta_proof["original"]["raw_sha256"] and
          original["rows"] == gate["rows"] == delta_proof["original"]["table_rows"] == 87
          and original["day"] == delta_proof["original"]["filed_as_of"]
          and gate["status"] == "unassessed" and NEW not in f, "current dependency")
    delta_proof.update(ordinal=original, policy_sha256=digest(line(gate)))
    for pin, ids in sorted(groups.items()):
        path = root/"scope86/shards"/(pin[:8]+".tar")
        check(parser.digest(path) == pin, "shard")
        with tarfile.open(path, "r:") as tar:
            entries = json.load(tar.extractfile("MANIFEST.json"))
            index = {x["accession"]: x for x in entries}
            check(len(entries) == len(index), "manifest")
            for a in ids:
                b = packets[a]
                report, lines, reasons = old.analyze(tar, index, inventory[a], parser, b["rows"])
                b["conflicts"] = instrument_conflicts(lines)
                b.update(report=report, lines=lines, reasons=holds(reasons, a, b, blocked))
    routes, evidence = {}, []
    counts = Counter()
    for a, b in packets.items():
        report = b["report"]
        indexed = {v["ordinal"]: v for v in b["lines"]}
        for r in b["rows"]:
            source = indexed.get(r[7])
            check(not report or (source and source["selected"]), "line link")
            evidence.append(dict(key=[a,r[7]], reporter=r[2], security=r[0],
                revision=r[11], portfolio=r[10], filed=r[8], raw_sha256=b["raw"],
                source_sha256=digest(line(source)) if source else None,
                sec_accepted_at=report["accepted"] if report else None,
                submission_effective=report["submission_effective"] if report else None,
                first_public_filed_on=None if b["reasons"] else report["filed_as_of"],
                latest_public_update_on=None, position_effective=None, trade_date=None,
                class_conflict=r[7] in b["conflicts"], reasons=b["reasons"], admitted=False))
        for k in [b["reporter"], *b["targets"]]:
            check(k not in routes and gates[k]["status"] == "unassessed", "previous decision")
            rows = [r for r in b["rows"] if k in (r[0], r[2])]
            route = old.route(k, f[a]["part"], rows, order, None if b["reasons"] else b["report"])
            route.update(accession=a, policy_sha256=order[k]["policy_sha256"], reasons=b["reasons"])
            routes[k] = route
        for label, n in (("rows",len(b["rows"])), ("reporters",1), ("targets",len(b["targets"]))):
            counts[label] += n
            counts[label + ("_held" if b["reasons"] else "_review")] += n
            if b["report"]:
                counts[label+"_sourced"] += n
    check(counts["rows_held"]+counts["rows_review"] == counts["rows"] > 0, "denominator")
    out.mkdir(mode=0o700)
    files = {}
    for name, data in (("delta.json", delta_proof), ("evidence.json", evidence), ("packets.json", packets), ("routes.json", routes)):
        raw = line(data)
        (out/name).write_bytes(raw)
        files[name] = digest(raw)
    receipt = dict(version="firm-92.1", domain="firm", period=old.PERIOD, previous=ARCHIVE, archive=LATEST,
                   firm_before=before, firm_after=after,
                   verifier=CODE, parser=old.PARSER, ordinal=old.ORDINAL, transport=meta["transport"],
                   portable=PORTABLE, base=BASE, inverse=INVERSE, retained=old.POLICY,
                   eligible_reporters=reporters, unassessed_singletons=singles, shards=len(groups),
                   xml_rows=sum(len(b["lines"]) for b in packets.values()), counts=counts,
                   reasons=Counter(r for b in packets.values() for r in b["reasons"]),
                   files=files, admitted=0, host_reads=0)
    (out/"receipt.json").write_bytes(line(receipt))
    return receipt


RECEIPT = "8ef75eb4f9ac8c898ebe8b24c940fd7b4ad6fd95c897f293223fb48ae0ab7d91"


def reconcile(folder, phase_digest, physical):
    """#75 supplies authenticated pre-change projections. Returns proposals only."""
    check(phase_digest == BASE, "portable successor")
    receipt = json.loads(pinned(folder/"receipt.json", RECEIPT))
    check(receipt["base"] == BASE and receipt["archive"] == LATEST, "generation")
    routes = json.loads(pinned(folder/"routes.json", receipt["files"]["routes.json"]))
    required = {k for k, v in routes.items() if v["candidate"] is not None}
    check(required and required == physical.keys(), "route coverage")
    result = {}
    for k in sorted(required):
        v = routes[k]
        parts = physical[k]
        i = v["part"]
        check(len(parts) == 3 and all(isinstance(rows, (list,tuple)) and
              len(rows) == (v["physical"][0] if j == i else 0)
              for j, rows in enumerate(parts)), "part coverage")
        rows = parts[i]
        check(not v["reasons"] and not v["approved"] and
              all(len(r) == 16 and list(r[11:]) == [None]*5 for r in rows) and
              old.seal([r[:11] for r in rows]) == v["physical"] and
              old.clocks(rows) == v["observed_clocks"], "range drift")
        proposed = v["candidate"]["rows"]
        check(line([r[:11] for r in proposed]) == line([r[:11] for r in rows]) and
              old.clocks(proposed) == v["candidate"]["clocks_sha256"], "proposal")
        result[k] = proposed
    for k in required:
        if k.startswith("cusip:"):
            row, = result[k]
            check(row[0] == k and row in result[row[2]], "reciprocal")
    return result


if __name__ == "__main__":
    print(build(*map(Path, sys.argv[1:])))
