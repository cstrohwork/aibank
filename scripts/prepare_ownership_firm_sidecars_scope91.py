"""Recover exact detached local review sidecars. Never install or authorize them."""
from collections import Counter
import gzip
from hashlib import sha256
import json
from pathlib import Path
import sys
from time import perf_counter
from zipfile import ZipFile

POLICY = "b151fe805068ef0009ae4ea07825a1d43de1aaa17b2a97e4c17db5e8a7a29304"
ORDER = "f272dadf495fffa1955862a9ce77aeb47d21e4b46e395556fceab3f627380de1"
TRANSITION = "d2b4358e2a74ec396dae8459f259f0a0e79faf0944ecb89e09ad37939924a969"
P88 = "1440f8ff40d8f7872b6a37252bd9a405723b99ae14d842a13551637d3ea324e8"
P89 = "dfa5e17ce04bf02abd5fa517820c249552a9e485f1727cb6179e58b4cc00c5d0"
LEDGER = "cd13111ffcc26db43a1b87a105a780c1f190164b16bb5b2b4cd0b5a869875af6"
LEAD = "632cd261b6b172d061c15168b06b40057f0c586d820888e3b9eaa107a678a3a3"
PRIOR = "23a003c53ef546e5a9e83244bd9fee22b08c2e6036d83360b5f80a317b619a86"
AFTER = "9f5945cbfa0c528a89f065e395a6c3c58f0a34499ea5b4903e4a3365379d07f6"
PREVIOUS = "fa91a732b6fd71428cfaf584c2be441aee7d51931e855777ac81a095298a8b45"
CURRENT = "8de4506f4d5599e72f9d801c399a6d24a942b87b9fb64199ecf10ce611689376"
OLD = {"cik:0002054410","cusip:09077B104","cusip:92941V308"}
NEW = {"cik:0001657428","cusip:30262F205","cusip:89389N103"}


def check(ok, msg):
    if not ok:
        raise ValueError(msg)


def line(obj):
    return (json.dumps(obj,sort_keys=True,separators=(",",":"),allow_nan=False)+"\n").encode()


def digest(data):
    return sha256(data).hexdigest()


def pinned(path,pin):
    b = path.read_bytes()
    check(digest(b)==pin,"digest "+path.name)
    return b


def records(data):
    return list(map(json.loads,gzip.decompress(data).splitlines()))


def firm(path,pin):
    archive = json.loads(gzip.decompress(pinned(path,pin)))
    return {k:v for k,v in archive.items() if v["form"].startswith("13F")}


def manifests(lead):
    from io import BytesIO
    with ZipFile(BytesIO(pinned(lead,LEAD))) as z:
        a = z.read("scope88-review-relocated.json")
        b = z.read("scope89-private-review-reciprocal.json")
    check(digest(a)==PRIOR and digest(b)==AFTER,"manifest")
    return json.loads(a), json.loads(b)


def baseline(root):
    policy = dict(records(pinned(root/"scope84/final/routes.jsonl.gz",POLICY)))
    proofs = records(pinned(root/"scope85/out/ordered.jsonl.gz",ORDER))
    transitions = records(pinned(root/"scope86/final/policy.jsonl.gz",TRANSITION))
    check(len(policy)==len(proofs)==len(transitions)==27138,"denominator")
    for proof,(k,old,new,direct,deps,pin) in zip(proofs,transitions,strict=True):
        gate = policy[k]
        check(proof["identity"]==k and digest(line(proof))==pin and
              proof["policy_sha256"]==digest(line(gate)),"route lineage")
        check(old==gate["status"]==proof["status"] and old in ("hold","unassessed")
              and new==("hold" if direct or deps else old),"prior disposition")
        gate.update(status=new,scope86_direct=direct,scope86_dependencies=deps)
        proof.update(status=new,policy_sha256=digest(line(gate)))
    return policy,proofs


def reconstruct(policy,proofs,targets,changed,manifest):
    # Simulated flags only, constrained by independent whole-file hashes.
    for proof in proofs:
        k = proof["identity"]
        if k not in changed:
            continue
        g, source = policy[k], targets[k]
        check(g["status"]==proof["status"]=="unassessed" and source["approved"] is False
              and proof["whole"]==source["physical"],"prior hold or positions")
        c = source["candidate"]
        g["status"] = "approved" if c else "hold"
        proof.update(status=g["status"],policy_sha256=digest(line(g)))
        if c:
            proof["clocks_sha256"] = c["clocks_sha256"]
    result = {}
    for field,items in (("routes",sorted(policy.items())),("ordered",proofs)):
        data = gzip.compress(b"".join(map(line,items)),compresslevel=9,mtime=0)
        check(digest(data)==manifest[field]["sha256"],"reconstruction "+field)
        result[field] = data
    return result


def read_pair(pair,manifest):
    check(set(pair)=={"routes","ordered"},"pair")
    for name,data in pair.items():
        check(digest(data)==manifest[name]["sha256"],"sidecar "+name)
    gates = records(pair["routes"])
    order = records(pair["ordered"])
    p = dict(gates)
    o = {r["identity"]:r for r in order}
    check(len(p)==len(gates)==len(o)==len(order)==27138 and p.keys()==o.keys(),"identity")
    for k,v in p.items():
        # Scope84 hashes a sorted multiset. Scope85 hashes the route sequence.
        # Each digest is pinned in its own manifest member. Only counts coincide.
        counts = [n for n,_ in v["parts"]]
        check(v["status"]==o[k]["status"] and digest(line(v))==o[k]["policy_sha256"]
              and len(counts)==3 and counts==[n for n,_ in o[k]["parts"]] and
              sum(counts)==v["rows"]==o[k]["whole"][0] and v["before_paging"] is True,"pair linkage")
    return p,o


def audit(before,after,ledger,targets):
    p,o = before
    q,r = after
    check(list(p)==list(q) and list(o)==list(r) and ledger.keys()==targets.keys(),"route order")
    check({k for k in p if p[k]["status"]=="approved"}==OLD and
          {k for k in q if q[k]["status"]=="approved"}==OLD|NEW,"review set")
    delta = {}
    for k in p:
        if k not in ledger:
            check(p[k]==q[k] and o[k]==r[k],"unrelated drift")
            continue
        status = "approved" if k in NEW else "hold"
        check(p[k]["status"]=="unassessed" and q[k]==dict(p[k],status=status)
              and bool(ledger[k]["reasons"])==(status=="hold"),"unexpected policy")
        expected = dict(o[k],status=status,policy_sha256=digest(line(q[k])))
        if k in NEW:
            expected["clocks_sha256"] = targets[k]["candidate"]["clocks_sha256"]
        check(expected==r[k] and r[k]["whole"]==[ledger[k]["count"],ledger[k]["position"]],
              "unexpected proof")
        delta[k] = dict(source=ledger[k]["accession"],prior="unassessed",local_only=status,
                        reasons=ledger[k]["reasons"],admitted=False)
    return delta


def build(root,lead,current,out):
    prev = firm(root/"scope89/current.gz",PREVIOUS)
    check(prev==firm(current,CURRENT),"firm archive drift")
    count = len(prev)
    del prev
    a,b = manifests(lead)
    policies,proofs = baseline(root)
    old = json.loads(pinned(root/"scope88/out/routes.json",P88))
    new = json.loads(pinned(root/"scope89/out/routes.json",P89))
    ledger = json.loads(pinned(root/"scope90/out/ledger.json",LEDGER))
    prior = reconstruct(policies,proofs,old,OLD,a)
    after = reconstruct(policies,proofs,new,set(new),b)
    before_pair = read_pair(prior,a)
    after_pair = read_pair(after,b)
    delta = audit(before_pair,after_pair,ledger,new)
    out.mkdir(mode=0o700)
    files = {}
    def save(name,data):
        (out/name).write_bytes(data)
        files[name] = digest(data)
    for name,pair in (("prior",prior),("successor",after)):
        for field,data in pair.items():
            save(name+"-"+field+".jsonl.gz",data)
    save("changes.json",line(delta))
    receipt = dict(version="firm-91.1",domain="firm",period=a["period"],prior=PRIOR,
        successor=AFTER,archive=CURRENT,previous=PREVIOUS,unchanged_firm_entries=count,
        total=len(policies),unchanged=len(policies)-len(delta),local_changes=Counter(
            x["local_only"] for x in delta.values()),successor_status=Counter(
            v["status"] for v in after_pair[0].values()),files=files,admitted=0,host_reads=0)
    (out/"receipt.json").write_bytes(line(receipt))
    return receipt


if __name__=="__main__":
    t = perf_counter()
    sys.stdout.buffer.write(line(build(*map(Path,sys.argv[1:]))))
    print("elapsed_s",round(perf_counter()-t,3),file=sys.stderr)
