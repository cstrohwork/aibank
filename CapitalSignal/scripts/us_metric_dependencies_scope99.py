"""Offline statement-backed metric review. No release, caller grants or fallback."""
from collections import Counter, defaultdict
from datetime import date, timedelta
from hashlib import sha256
import json
from pathlib import Path
import sys
from time import perf_counter

PACK = "ae71cadcf3ebdfb5efb0544fc347157438c68e912aaefef09a1c4df092ee3837"
POLICY = "bb7da1b4d525f0d7bac2e78ba6e5df321b50e9748c284504e10974f0b37483af"
FIELDS = ("cik","period_type","period_end","metric","calculation","as_of","formula_version")
COMPOSITES = {
    "free_cash_flow": ("operating_cash_flow","capital_expenditure","subtract"),
    "operating_income_plus_da_proxy": ("operating_income","depreciation_amortization","add"),
    "gross_margin": ("gross_profit","revenue","divide"),
    "net_margin": ("net_income","revenue","divide"),
    "operating_margin": ("operating_income","revenue","divide"),
    "fcf_margin": ("free_cash_flow","revenue","divide"),
}
YEARS = {"yoy":1,"qoq":0,"cagr_1y":1,"cagr_3y":3,"cagr_5y":5}
day = date.fromisoformat
ONE = timedelta(days=1)


def check(ok,reason):
    if not ok:
        raise ValueError(reason)


def line(x):
    return (json.dumps(x,sort_keys=True,separators=(",",":"),allow_nan=False)+"\n").encode()


def sha(raw):
    return sha256(raw).hexdigest()


def read(path,pin):
    b = path.read_bytes()
    check(sha(b)==pin,"digest "+path.name)
    return json.loads(b)


def amount(x):
    # Scope98 JS serialization, limited to these pinned USD and per-share amounts.
    n = x["value"]
    return sha(line([int(n) if n==int(n) else n,x["unit"],x["start_date"],x["end_date"]]))


def history(root,pack):
    meta = read(root/"receipt.json",POLICY)
    check(meta["input"]=={"receipt":PACK,"generation":pack["generation"],
                          "projection":pack["projection"]} and not meta["approved"],"generation")
    ledger = read(root/"out/inventory.json",meta["inventory_sha256"])
    proofs = read(root/"out/reconciliation.json",meta["proof_sha256"])
    index = {x["id"]:x for x in proofs}
    found,seen = {},set()
    for row in ledger:
        key = tuple(row["key"])
        ident = row["id"]
        if row["status"]!="statement_only":
            check(ident is None and row["reason"],"denial")
            continue
        check(ident not in seen and ident in index and not row["reason"],"path")
        seen.add(ident)
        if row["path"][:2]==["statement_history","statements"]:
            check(key not in found and row["path"][3]==key[3],"history collision")
            found[key] = index[ident]
    check(len(ledger)==4004 and len(found)==1935 and len(seen)==len(proofs)==2372,"inventory")
    return found


def link(oid,obj,links,facts,paths,cutoff):
    check(sha(line(obj)[:-1])==oid,"operand")
    v = obj["payload"]
    bridge = obj["kind"]=="same_filing_comparative_ytd"
    check(bridge or obj["kind"]=="normalized_observation","kind")
    points = [v["current"],v["prior"]] if bridge else v["inputs"]
    ids = [sha(line(p)) for p in points]
    check(ids==[r["fact_sha256"] for r in links] and ids,"source order")
    cik = points[0]["cik"]
    for p,r in zip(points,links,strict=True):
        check(all(p[k]==val for k,val in r.items() if k!="fact_sha256") and
              p["cik"]==cik and p["metric"]==v["metric"] and p["taxonomy"]=="us-gaap"
              and p["end_date"]<=p["filed"]<=cutoff,"lineage")
    result = dict(cik=cik,metric=v["metric"],source_ids=ids,links=links,statement_id=None)
    if bridge:
        check(points[0]["accession"]==points[1]["accession"],"bridge filing")
        return dict(result,reason="comparative_ytd_outside_statement_policy")
    span = (day(v["end_date"])-day(v["start_date"])).days+1
    freq = "annual" if 350<=span<=380 else "quarterly"
    check(freq=="annual" or 80<=span<=100,"span")
    key = cik,freq,v["end_date"],v["metric"]
    proof = paths.get(key)
    if proof is None:
        return dict(result,reason="missing_statement_history")
    check(proof["source_ids"]==ids and all(facts[i]==p for i,p in zip(ids,points)) and
          proof["amount_sha256"]==amount(v) and proof["method"]==v["method"],"statement binding")
    return dict(result,reason=None,statement_id=proof["id"],key=key,method=v["method"],
                amount_sha256=proof["amount_sha256"])


def growth(a,b,calc,margin):
    years = YEARS[calc]
    if margin:
        check(calc in ("yoy","qoq"),"margin horizon")
        return 100*(a-b),"percentage_points"
    check(not (a*b<0),"sign_change")
    check(b!=0,"zero_growth_base")
    check(a>=0 and b>0,"negative_growth_basis")
    check(years<=1 or a>0,"zero_cagr_endpoint")
    return ((a/b)**(1/years)-1 if years>1 else a/b-1),"ratio"


def calculate(row,bindings,operands):
    cik,freq,end,name,calc,cutoff,version = [row[k] for k in FIELDS]
    ids = row["input_ids"]
    check(all(bindings[i]["cik"]==cik and not bindings[i]["reason"] for i in ids),"unbound")
    check(row["currency"]=="USD" and row["status"]=="available" and end==row["end_date"]
          and version=="cs227-actual-metric-batch-1.1.0","definition")
    pos = 0

    def take(metric):
        nonlocal pos
        check(pos<len(ids),"missing operand")
        oid = ids[pos]
        pos += 1
        x = operands[oid]["payload"]
        check(x["metric"]==metric and amount(x)==bindings[oid]["amount_sha256"] and
              sha(line(operands[oid])[:-1])==oid,"component")
        return (x["value"],day(x["start_date"]),day(x["end_date"]),
                [metric,x["inputs"][0]["tag"],x["unit"]],x["unit"],x["method"])

    def level(metric):
        if metric in COMPOSITES:
            left,right,op = COMPOSITES[metric]
            a,s,e,l,u,_ = level(left)
            b,t,f,r,w,_ = level(right)
            check((s,e,u)==(t,f,w) and u=="USD","component interval")
            if op=="divide":
                check(b>0,"revenue denominator")
                return a/b,s,e,[metric,l,r],"ratio",op
            return (a-b if op=="subtract" else a+b),s,e,[metric,l,r],u,op
        a,s,e,basis,u,method = take(metric)
        if freq!="ttm":
            check((freq=="annual")==((e-s).days>=349),"frequency")
            return a,s,e,basis,u,method
        check(metric!="eps_diluted" and u=="USD","trailing unit")
        if (e-s).days>=349:
            return a,s,e,basis,u,"reported_full_fy_ending_ttm_date"
        for _ in range(3):
            b,t,f,prior,w,_ = take(metric)
            check(f+ONE==s and prior==basis and w==u and 80<=(f-t).days+1<=100,"quarter chain")
            a,s = a+b,t
        check(350<=(e-s).days+1<=380,"trailing duration")
        return a,s,e,basis,u,"four_contiguous_quarters"

    a,s,e,basis,u,method = level(name)
    check((s.isoformat(),e.isoformat())==(row["start_date"],end),"current period")
    if calc!="actual":
        b,t,f,prior,w,_ = level(name)
        years = YEARS[calc]
        check(basis==prior and u==w and abs(((e-s)-(f-t)).days)<=8,"comparability")
        if calc=="qoq":
            check(freq=="quarterly" and f+ONE==s,"adjacency")
        else:
            check((calc=="yoy" or freq=="annual") and
                  all(abs((x-y).days-365.2425*years)<=14 for x,y in ((e,f),(s,t))),"fiscal alignment")
        if name=="eps_diluted":
            check(len({r["accession"] for i in ids for r in bindings[i]["links"]})==1,"EPS basis")
        a,u = growth(a,b,calc,name.endswith("_margin"))
        method,basis = "reported_growth_not_organic",["comparable_periods",basis]
    check(pos==len(ids) and (basis,u,method)==(row["basis"],row["unit"],row["method"]),"formula")
    check(a==row["value"],"result")
    return a


def build(pack,policy,out):
    receipt = read(pack/"receipt.json",PACK)
    data = {n:read(pack/n,h) for n,h in receipt["files"].items()}
    paths = history(policy,receipt)
    operands = data["operands.json"]
    bindings = {i:link(i,v,data["links.json"][i],data["sources.json"],paths,receipt["cutoff"])
                for i,v in operands.items()}
    reviews,decisions,keys = [],[],set()
    counts = defaultdict(Counter)
    for control in data["controls.json"]:
        key = tuple(control["key"])
        row = data[control["layer"]+".json"][control["slot"]]
        check(key not in keys and control["allow_native_fallback"] is False and
              sha(line(row))==control["row_sha256"],"control")
        keys.add(key)
        ids = control["source_ids"]
        reason = control["reason"]
        slot = None
        if control["layer"]=="metrics":
            check(tuple(row[k] for k in FIELDS)==key and ids==row["input_ids"] and not reason
                  and key[5]==receipt["cutoff"],"metric key")
            reason = next((bindings[i]["reason"] for i in ids if bindings[i]["reason"]),None)
            if not reason:
                calculate(row,bindings,operands)
                slot = len(reviews)
                reviews.append(row)
        else:
            check(control["layer"]=="exclusions" and tuple(row["key"])==key and
                  reason==row["reason"] and reason and row["value"] is None and not ids,"hold")
        counts[key[1]]["held" if reason else "review"] += 1
        decisions.append(dict(key=key,operand_ids=ids,slot=slot,reason=reason,
                              prior_sha256=control["row_sha256"],value=None,exportable=False))
    check(len(keys)==608 and len(bindings)==189 and
          {i for x in decisions for i in x["operand_ids"]}==bindings.keys(),"coverage")
    out.mkdir(mode=0o700)
    files = {}
    for name,obj in (("dependencies",bindings),("decisions",decisions),("review",reviews)):
        raw = line(obj)
        (out/(name+".json")).write_bytes(raw)
        files[name+".json"] = sha(raw)
    summary = dict(schema="us-metric-dependencies-99.1",pack=PACK,policy=POLICY,files=files,
        cutoff=receipt["cutoff"],generation=receipt["generation"],projection=receipt["projection"],
        counts=counts,calculations=Counter(r["calculation"] for r in reviews),review=len(reviews),
        denied=len(keys)-len(reviews),operands=len(bindings),bound=sum(not x["reason"] for x in bindings.values()),
        references=sum(len(x["source_ids"]) for x in bindings.values()),prior_denied=len(data["exclusions.json"]),
        forward_nulls=len(data["forward_holds.json"]),admitted=0,approved=False)
    (out/"receipt.json").write_bytes(line(summary))
    return summary


RECEIPT = "b0e56a1047d8b1155f66317a386feea776d250e9872b6af50306438bf69764f0"


def dependency_check(folder,policy):
    """Private diagnostic only. Never returns values or permission.
    #84 independently authenticates selection, audience and artifact outside this module.
    """
    receipt = read(folder/"receipt.json",RECEIPT)
    observed = read(policy/"receipt.json",POLICY)
    inventory = read(policy/"out/inventory.json",observed["inventory_sha256"])
    ids = {r["id"] for r in inventory if r["id"]}
    def load(name):
        return read(folder/name,receipt["files"][name])
    dependencies = load("dependencies.json")
    reviews = load("review.json")
    ledger = {tuple(r["key"]):r for r in load("decisions.json")}

    def missing(key,selected):
        check(type(key) in (list,tuple) and len(key)==7 and all(type(x) is str for x in key)
              and tuple(key) in ledger,"unknown metric")
        check(type(selected) in (list,tuple) and all(type(i) is str and i in ids for i in selected)
              and list(selected)==sorted(set(selected)),"invalid statement selection")
        decision = ledger[tuple(key)]
        check(decision["slot"] is not None and decision["reason"] is None,"held metric")
        row = reviews[decision["slot"]]
        check(sha(line(row))==decision["prior_sha256"],"review drift")
        required = {dependencies[i]["statement_id"] for i in decision["operand_ids"]}
        check(required and required<=ids,"unknown dependency")
        return sorted(required.difference(selected))
    return missing


if __name__=="__main__":
    start = perf_counter()
    sys.stdout.buffer.write(line(build(*map(Path,sys.argv[1:]))))
    print("seconds",round(perf_counter()-start,6),file=sys.stderr)
