"""Private diagnostic check for the exact Siena clock-only candidate. No grants."""
from collections import Counter
from hashlib import sha1
import gzip
import io
import json
from pathlib import Path
import sys
import tarfile
from zipfile import ZipFile

sys.path.insert(0,str(Path(__file__).resolve().parent))
import prepare_ownership_firm_siena_dependencies_scope93 as d

g = d.g
check, line, digest, pinned = d.check, d.line, d.digest, d.pinned
CODE = "5066d977d26eeb06981168109453f697b53859162d30421efc451974685c3c03"
LEAD = "5961fd7de42c5b274fbcecbffb4f5f46e0a4b937dc356d388518cc9c1563e2b1"
TARGET = "19bb0cb26ef672ad66d74a7ec6d1db6de9e91e3d33384f1fb8c12bf572fe1167"
CURRENT = "98599a64afe840ac3e9e65c5dcacab12936d81b2a23c7bbf3bba14677e45b238"
RESULT = "26565c21c7e822f63a4ebf5e1bbc7d5771c70abeff627d3302dbac3771b6eed3"


def records(folder):
    pinned(Path(d.__file__), CODE)
    receipt = json.loads(pinned(folder/"receipt.json",d.RECEIPT))
    check(receipt["base"] == g.BASE and receipt["proposal"] == d.PROPOSAL, "prior")
    def read(name):
        return json.loads(pinned(folder/name,receipt["files"][name]))
    return read("routes.json"), read("clocks.json")


def phases(portable, lead):
    with ZipFile(io.BytesIO(pinned(portable,g.PORTABLE))) as z:
        raw = z.read("successor-manifest.json")
        check(digest(raw) == g.BASE, "base")
        before = json.loads(raw)
    with ZipFile(io.BytesIO(pinned(lead,LEAD))) as z:
        raw, result = z.read("phase.json"), z.read("scope93-result.json")
        check(digest(raw) == TARGET and digest(result) == RESULT, "target")
        after, receipt = json.loads(raw), json.loads(result)
        delta = json.loads(z.read("range-delta.json"))
        check(digest(z.read("firm-1.scope93.delta")) == delta["delta_sha256"], "delta")
    check(receipt["phase_before_and_restored"] == g.BASE and
          receipt["proposed_manifest_sha256"] == TARGET and
          all(before[k] == after[k] for k in ("domain","period","schema","physical_tag",
              "source_sha256","ordinals_sha256")), "group")
    def pins(x):
        return [r["sha256"] for r in x["ranges"]] + [x[n]["sha256"] for n in ("routes","ordered")]
    a,b = pins(before), pins(after)
    check(len(a) == len(b) == 5 and a[0] == b[0] and a[2:] == b[2:] and
          a[1] == delta["before"] != delta["after"] == b[1] == receipt["proposed_range_1_sha256"],
          "phase assets")
    return receipt, a, b


def source(root, receipt, clocks):
    raw = pinned(root/"scope94/current.gz",CURRENT)
    check(sha1(b"blob %d\0"%len(raw)+raw).hexdigest() == receipt["archive_blob"], "archive")
    def firm(data):
        return {a:v for a,v in json.loads(gzip.decompress(data)).items() if v["form"].startswith("13F")}
    inventory = firm(raw)
    check(inventory == firm(pinned(root/"scope92/current.gz",g.LATEST)) and
          len(inventory) == receipt["firm_entries_unchanged"], "firm drift")
    meta = inventory[d.FILING]
    parser = g.module(root/"scope84/source/verify_firm_scope73_raw.py",g.old.PARSER)
    shard = root/"scope86/shards"/(meta["release_asset_sha256"][:8]+".tar")
    check(parser.digest(shard) == meta["release_asset_sha256"], "shard")
    with tarfile.open(shard,"r:") as tar:
        entries = json.load(tar.extractfile("MANIFEST.json"))
        index = {e["accession"]: e for e in entries}
        check(len(entries) == len(index), "manifest")
        report, lines, reasons = g.old.analyze(tar,index,meta,parser,list(clocks.values()))
    check(not reasons and not g.instrument_conflicts(lines) and
          len(lines) == len(clocks) == report["cover_rows"] == 101, "source veto")
    for x in lines:
        r = clocks["cusip:"+x["cusip"]]
        check(r[7] == x["ordinal"] and r[2] == d.REPORTER and r[11:] ==
              [None, report["filed_as_of"],None,report["accepted"],report["raw_sha256"]], "clock")
    return report, lines


def build(root,portable,lead,out):
    routes,clocks = records(root/"scope93/out")
    receipt,a,b = phases(portable,lead)
    report,lines = source(root,receipt,clocks)
    header = json.loads(pinned(root/"scope87/out/receipt.json",g.old.ORDINAL))
    gates,order = g.phase(root/"scope91/out",portable,header)
    ledger = {}
    for k,v in routes.items():
        gate,o = gates[k],order[k]
        check(gate["status"] == v["status"] in ("unassessed","hold") and
              digest(line(gate)) == o["policy_sha256"] == v["policy"] and
              o["whole"] == v["whole"] and o["parts"] == v["parts"], "link")
        ledger[k] = dict(policy=gate,ordered=o,shared=v["shared"],deny=True)
    counts = Counter(v["policy"]["status"] for v in ledger.values())
    check(len(ledger)==102 and counts=={"hold":40,"unassessed":62}, "scope")
    out.mkdir(mode=0o700)
    files = {}
    for name, obj in (("ledger",ledger),("source",dict(report=report,lines=lines))):
        raw = line(obj)
        (out/(name+".json")).write_bytes(raw)
        files[name+".json"] = digest(raw)
    meta = dict(schema="firm-policy-94.1",domain="firm",base=g.BASE,target=TARGET,
                before_and_restored=a,proposed=b,source=d.RECEIPT,lead=LEAD,archive=CURRENT,
                raw=report["raw_sha256"],rows=len(lines),routes=len(routes),counts=counts,
                files=files,admitted=0,host_reads=0)
    (out/"receipt.json").write_bytes(line(meta))
    return meta


def policies(routes, observations):
    check(observations.keys() == routes.keys(),"route coverage")
    for k,v in routes.items():
        pin, _ = observations[k]
        check(type(pin) is str and pin == v["policy"] and v["status"] in ("hold","unassessed"),
              "policy digest")


def compare(folder, expected_proposal, before, proposed, inverse):
    """Scope93 signature. #75 must supply hashes from actual verified sidecars."""
    check(expected_proposal == proposed[0] == TARGET and before[0] == inverse[0] == g.BASE,
          "phase digest")
    routes,_ = records(folder)
    for _,obs in (before, proposed, inverse):
        policies(routes,obs)
    d.compare(folder,TARGET,before,proposed,inverse)


RECEIPT = "b19db98f25446c29dacbbc9df62041d7e819292c24ab760168e200b892aac4c5"


def observe(folder,phase,manifest,assets,observations):
    """Reduce independently observed sidecar objects to the comparison layout.
    Reject any change to a denial, even if the caller also changes its digest.
    Never consult embedded paths or use expected objects as observations.
    """
    meta = json.loads(pinned(folder/"receipt.json",RECEIPT))
    check(phase in ("before","proposed","inverse"), "phase")
    target = phase == "proposed"
    pin = TARGET if target else g.BASE
    check(digest(manifest) == pin and list(assets) ==
          meta["proposed" if target else "before_and_restored"], "assets")
    ledger = json.loads(pinned(folder/"ledger.json",meta["files"]["ledger.json"]))
    check(observations.keys() == ledger.keys(), "coverage")
    result = {}
    for k,(gate,order,denied,parts) in observations.items():
        exp = ledger[k]
        check(denied is True and line(gate)==line(exp["policy"]) and
              line(order)==line(exp["ordered"]), "denial evidence")
        result[k] = (digest(line(gate)),parts)
    return pin,result


if __name__ == "__main__":
    print(build(*map(Path,sys.argv[1:])))
