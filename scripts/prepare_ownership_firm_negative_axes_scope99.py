"""Firm-only deny evidence for partial and absent routes. Never grant or write SQL."""
from collections import Counter, defaultdict
import gzip
import hashlib
import json
from pathlib import Path
import sys
from time import perf_counter

sys.path.insert(0, str(Path(__file__).resolve().parent))
import prepare_ownership_firm_siena_dependencies_scope93 as dependencies
from prepare_ownership_firm_raw_clock_scope98 import base, prev, prior, check, pinned, line, single

MANIFEST = "69abeb4fad837fbf214fbd28db84eb92ceb90022281ce764884b7a5d8e70c51c"
PHASES = "b19db98f25446c29dacbbc9df62041d7e819292c24ab760168e200b892aac4c5"
VETO = "10f81b281e417b58983dd21d370875433eff6a2a20d968872be385460724348d"
digest = prev.digest


def feeds(root):
    folder = root/"scope87/out"
    header = json.loads(pinned(folder/"receipt.json", single.ORDINAL))
    transport = root/"Scope68"
    t = json.loads(pinned(transport/"transport/receipt.json",header["transport"]))
    name = "Scope68/transport/oracle.json"
    oracle = json.loads(pinned(root/name,prior.PINS[name]))
    check(oracle["domain"]=="firm" and oracle["source"]==base.PARQUET and
          oracle["period"]==base.PERIOD, "generation")
    reasons = {base.key(a,n):r for a,n,r in oracle["holds"]}
    check(len(reasons)==len(oracle["holds"])==9606 and
          Counter(reasons.values())==oracle["exclusions"], "negative denominator")

    class EverySecurity:
        def __contains__(self, k):
            return True

    ids = dependencies.exclusions(transport,t,folder,header,EverySecurity())
    check(len(ids)==len(reasons), "unmatched feeds")
    securities = {}
    for k,a,n,r in ids:
        check(reasons.pop((a,n))==r,"feed disposition")
        securities[a,n] = k
    meta = json.loads(pinned(root/"scope97/out/receipt.json",prior.RECEIPT))
    sources = json.loads(pinned(root/"scope97/out/held.json",meta["files"]["held.json"]))
    add = "scope95/out/sources.json"
    additive = json.loads(pinned(root/add, prior.PINS[add]))
    expected = {}
    for path, pin, encode in (
        ("scope97/out/excluded.jsonl",meta["files"]["excluded.jsonl"],line),
        ("scope95/out/veto.jsonl",VETO,prev.line)):
        for a,n,r,h in map(json.loads,pinned(root/path,pin).splitlines()):
            k = base.key(a,n)
            check(k not in expected and (a in sources)==(encode is line),"ordinal collision")
            expected[k] = (securities.pop(k),r,h,encode)
    check(not securities and sorted([a,n,v[1]] for (a,n),v in expected.items())==
          sorted(oracle["holds"]), "hold ledger mismatch")
    accs = {a for a,n in expected}
    refs = base.archive_refs(root/"scope94/current.gz",accs)
    evidence = {}
    for a,x in refs.items():
        m = sources.get(a) or additive[a]
        check(x["status"]=="archived" and x["accession"]==a and
              x["form"] in ("13F-HR","13F-HR/A") and "cik:"+x["cik"]==m["reporter"]
              and x["source"]==m["source"] and x["sha256"]==m["raw_sha256"]
              and x["filing_date"]==m.get("day",m.get("filed"))
              and x["release_asset_sha256"]==m["asset_sha256"] and
              x["raw_file"]==m.get("member",m.get("archive_member")), "archive metadata")
        evidence[a] = dict(form=x["form"],reporter=m["reporter"],day=x["filing_date"],
            source=m["source"],blob=m["blob"],raw_sha256=x["sha256"],member=x["raw_file"],
            tar=x["release_asset_sha256"],acceptance=None,trade_date=None)
    return expected,evidence


def validate(row,spec,source):
    sec,reason,h,encode = spec
    prior.identity(row,source)
    check(row[0]==sec and digest(encode(row))==h,"market tuple")
    return [row[6],row[7],sec,row[2],reason,digest(line(row))]


def scan(path,expected,sources):
    import pyarrow as pa
    import pyarrow.compute as pc
    import pyarrow.parquet as pq
    counts = Counter()
    selected = pa.array(list(sources))
    pending = expected.copy()
    rows = []
    with path.open("rb") as f:
        check(hashlib.file_digest(f,"sha256").hexdigest()==base.PARQUET,"market bytes")
        f.seek(0)
        p = pq.ParquetFile(f)
        check(p.schema_arrow.names==["lane"]+prev.COLUMNS.split(","),"schema")
        for batch in p.iter_batches(batch_size=32768,use_threads=False):
            check(not any(batch.column(i).null_count for i in (0,1,3,7,8,11)) and
                  pc.all(pc.equal(batch.column(0),"firm")).as_py() and
                  pc.all(pc.equal(batch.column(11),base.PERIOD)).as_py(),"domain or date")
            for col in (1,3):
                for pair in pc.value_counts(batch.column(col)).to_pylist():
                    counts[pair["values"]] += pair["counts"]
            matching = batch.filter(pc.is_in(batch.column(7),selected))
            for row in zip(*(c.to_pylist() for c in matching.columns[1:]),strict=True):
                k = base.key(row[6],row[7])
                if k in expected:
                    check(k in pending,"duplicate negative")
                    rows.append(validate(row,pending.pop(k),sources[k[0]]))
    check(not pending,"missing negative")
    return sorted(rows), counts


def sidecars(root):
    phase = json.loads(pinned(root/"scope94/out/receipt.json",PHASES))
    pins = phase["before_and_restored"][-2:]
    check(pins==phase["proposed"][-2:] and phase["base"]==base.GROUPS["before"]
          and phase["target"]==base.GROUPS["proposed"],"phase")
    def read(kind,pin):
        data = pinned(root/f"scope91/out/successor-{kind}.jsonl.gz",pin)
        return map(json.loads,gzip.decompress(data).splitlines())
    policy = dict(read("routes",pins[0]))
    # Policy uses its own tuple ordering. Bind both pinned file hashes
    # independently, and require identical partition sizes and total rows.
    seals = {}
    for proof in read("ordered",pins[1]):
        k = proof["identity"]
        gate = policy[k]
        check(k not in seals and proof["policy_sha256"]==digest(prev.line(gate)) and
              proof["status"]==gate["status"] and gate["before_paging"] is True and
              [v[0] for v in proof["parts"]]==[v[0] for v in gate["parts"]] and
              len(proof["parts"])==3 and proof["whole"][0]==gate["rows"]
              and sum(x[0] for x in proof["parts"])==gate["rows"],"ordered proof")
        seals[k] = (gate["rows"],gate["status"],proof["policy_sha256"],digest(prev.line(proof)))
    check(len(seals)==len(policy)==27138,"sidecars")
    return seals,pins


def reconcile(rows,counts,seals):
    indices = defaultdict(list)
    for i,(_,_,sec,rep,_,_) in enumerate(rows):
        indices[sec].append(i)
        indices[rep].append(i)
    check(indices.keys()<=counts.keys() and seals.keys()<=counts.keys(),"unmatched axis")
    affected = {}
    stats = {}
    for prefix,total in (("cusip:",18436),("cik:",8761)):
        axis = Counter()
        for k,n in sorted(counts.items()):
            if not k.startswith(prefix):
                continue
            physical,status,policy,ordered = seals.get(k,(0,"absent",None,None))
            ids = indices.get(k,[])
            check(n==physical+len(ids) and n>0,"partial axis")
            axis["routes"] += 1
            axis["market"] += n
            axis["physical"] += physical
            axis["excluded"] += len(ids)
            if ids:
                check(status in ("hold","unassessed","absent"),"exclusion conflicts with grant")
                axis[status] += 1
                axis["affected_review_rows"] += physical
                affected[k] = dict(market=n,physical=physical,sidecar=status,policy=policy,
                    ordered=ordered,negative_indices=ids,must_deny=True)
        check(axis["routes"]==total and axis["market"]==3436018 and
              axis["physical"]==3426412 and axis["excluded"]==9606,"axis denominator")
        stats[prefix[:-1]] = axis
    check(len(counts)==27197 and sum(len(x["negative_indices"]) for x in affected.values())
          ==2*len(rows),"axis coverage")
    return affected,stats


def build(root,out):
    market = json.loads(pinned(root/"scope99/manifest.json",MANIFEST))
    check(market["assets"]["ownership-firm.parquet"]["sha256"]==base.PARQUET and
          market["report_period"]==base.PERIOD,"generation")
    expected,sources = feeds(root)
    rows,counts = scan(root/"scope96/ownership-firm.parquet",expected,sources)
    seals,pins = sidecars(root)
    affected,stats = reconcile(rows,counts,seals)
    files = {}
    out.mkdir(mode=0o700)
    for name,doc in (("negative",rows),("accessions",sources),("deny",affected)):
        data = line(doc)
        (out/(name+".json")).write_bytes(data)
        files[name+".json"] = digest(data)
    summary = dict(schema="firm-negative-99.1",domain="firm",period=base.PERIOD,
        manifest=MANIFEST,generation=market["tag"],source=base.PARQUET,archive=prev.ARCHIVE,
        normalized_tree=prev.TREE,groups=base.GROUPS,sidecars=pins,axes=stats,
        sources=len(sources),negative_rows=len(rows),reasons=Counter(r[4] for r in rows),
        routes=len(affected),admitted=0,approvals=0,files=files)
    (out/"receipt.json").write_bytes(line(summary))
    return summary


RECEIPT = "187ec8234230af6caf7f685a2ad84a39b23214caaf2af717b033eb74c716d00e"


def packet(folder):
    info = json.loads(pinned(folder/"receipt.json",RECEIPT))
    data = {k:json.loads(pinned(folder/k,v)) for k,v in info["files"].items()}
    return data["deny.json"], data["negative.json"]


def verify(deny,negative,orders,observations,diagnostics):
    """All routes must deny before paging and export. Check the hidden subset in full."""
    check(deny.keys()==observations.keys(),"incomplete denial evidence")
    for k,flags in observations.items():
        check(len(flags)==2 and all(v is True for v in flags),"page or export exposed")
    focus = {k for k,v in deny.items() if v["sidecar"]!="hold"}
    check(diagnostics.keys()==focus,"diagnostic routes")
    excluded = {base.key(r[0],r[1]) for r in negative}
    for k,parts in diagnostics.items():
        check(len(parts)==3,"missing range")
        if deny[k]["sidecar"]=="absent":
            check(k not in orders and all(len(p)==0 for p in parts),"absent route appeared")
            continue
        proof = orders[k]
        check(digest(prev.line(proof))==deny[k]["ordered"],"route changed")
        for i,part in enumerate(parts):
            for row in part:
                check(len(row)==11 and row[0]==k and base.key(row[6],row[7]) not in excluded,
                      "unexpected projection")
            check(single.seal(part)==proof["parts"][i],"part order")
        whole = sorted((r for part in parts for r in part),key=lambda r:(r[2],r[6],r[7]))
        check(single.seal(whole)==proof["whole"],"whole order")
    return len(deny),len(focus)


def observe(folder,phase94,phase,manifest,assets,ordered,observations,diagnostics):
    meta = json.loads(pinned(phase94/"receipt.json",PHASES))
    expected = meta["proposed" if phase=="proposed" else "before_and_restored"]
    check(phase in base.GROUPS and digest(manifest)==base.GROUPS[phase] and
          list(assets)==expected,"phase assets")
    orders = {x["identity"]:x for x in map(json.loads,gzip.decompress(
        pinned(ordered,expected[-1])).splitlines()) if x["identity"] in diagnostics}
    return verify(*packet(folder),orders,observations,diagnostics)


if __name__=="__main__":
    start = perf_counter()
    print(build(*map(Path,sys.argv[1:])))
    print(perf_counter()-start)
