"""Reconcile detached legacy model inputs with the protected four-issuer pilot.

Only historical review inputs are produced. No implicit shares, forecasts,
price extrapolation, endpoint, fallback, SQL creation or admission.
"""
import argparse
from collections import Counter
from datetime import date, timedelta
from hashlib import sha1
import json
from pathlib import Path
import sys

import prepare_us_fundamental_keyguard_scope91 as guard
from prepare_us_fundamental_pilotbind_scope87 import check, encode, sha

PARENT = "22f0affb4ad9a3350709fa9a09fea36dd320cac0"
MAIN = "e2ce8d61b35d51663f62e1e973af124563a79ec2"
GUARD = "dca3225fa5b1d5eb3d329a7f43678f0e7ccec7e795838bb4a5b78ae3c54d2f5e"
PINS = {
    "0000320193": "25327c1176449b0e2a7ddf6e07b7290481a642ae",
    "0000064040": "d6242db78756b515b94de7c231aa69c08bd000f6",
    "0001418135": "00d3f364fda03e11c288af3b79179d786561dec2",
    "0001045810": "427dad629391cc7b5114855bf8eeb038a683a038"
}
DIRECT = ("revenue","operating_income","operating_cash_flow","capital_expenditure",
          "net_income","eps_diluted")
MODEL = ("revenue_yoy","net_margin")
FORMATS = {"10-K","10-K/A","10-Q","10-Q/A"}
SHARE_TAGS = {("dei","EntityCommonStockSharesOutstanding"),("us-gaap","CommonStockSharesOutstanding")}


def read_model(folder,cik):
    b = (folder/(cik+".json")).read_bytes()
    check(sha1(b"blob %d\0"%len(b)+b).hexdigest()==PINS[cik],"model cache drift")
    d = json.loads(b)
    check(d["cik"]==cik and d["ready"] is True and d["retrieved_at"]<=d["dataset_updated_at"],"identity")
    return d


def resolve(db,cik,metric,f,cutoff):
    check(date.fromisoformat(f["end"])<=date.fromisoformat(f["filed"])<=date.fromisoformat(cutoff),
          "vintage")
    check(type(f["val"]) in (int,float) and float(f["val"])==f["val"],"precision")
    rows = list(db.execute(
        "SELECT * FROM fact WHERE cik=? AND metric=? AND start_date=? AND end_date=? "
        "AND filed=? AND accession=? AND form=? AND taxonomy=? AND tag=? AND unit=? AND value=?",
        (cik,metric,f.get("start") or "",f["end"],f["filed"],f["accn"],f["form"],
         f["taxonomy"],f["tag"],f["unit"],f["val"])))
    check(len(rows)==1,"missing or ambiguous fact")
    return sha(encode(dict(rows[0])))


def comparable(a,b):
    """Strict FY pair for legacy revenue baseline. No assumed 53-week adjustment."""
    start,end = date.fromisoformat(b["start"]),date.fromisoformat(b["end"])
    first,last = date.fromisoformat(a["start"]),date.fromisoformat(a["end"])
    check(last+timedelta(days=1)==start and all(n in (364,365,366) for n in
          ((last-first).days+1,(end-start).days+1)) and a["val"]>0 and b["val"]>0 and
          a["form"] in ("10-K","10-K/A") and a["unit"]=="USD" and
          all(a[k]==b[k] for k in ("accn","filed","tag","taxonomy","unit","form")),"incomparable FY")


def actual_shares(f):
    return (f["form"] in FORMATS and (f["taxonomy"],f["tag"]) in SHARE_TAGS and
            not f.get("start") and f["unit"]=="shares" and f["val"]>0 and
            type(f["val"]) in (int,float) and int(f["val"])==f["val"])


def history(db,doc,cutoff):
    result = {}
    for metric,points in sorted(doc["history"].items()):
        for i,f in enumerate(points):
            pin = resolve(db,doc["cik"],metric,f,cutoff)
            check(pin not in result and f["filed"]<=doc["retrieved_at"][:10],"duplicate or lookahead")
            result[pin] = dict(cik=doc["cik"],path=["history",metric,i],input_sha256=sha(encode(f)),
                               fact_sha256=pin,form=f["form"],accession=f["accn"],filed=f["filed"],
                               start=f.get("start"),end=f["end"],taxonomy=f["taxonomy"],tag=f["tag"],
                               unit=f["unit"],source_url=doc["source_url"],
                               status="source_only" if f["form"] in FORMATS else "held_form")
    return result


def shares(db,doc,cutoff,records,market):
    cik = doc["cik"]
    points = doc["history"]["shares_outstanding"]
    check(all(actual_shares(x) for x in points),"unsupported shares")
    ordered = sorted(points,key=lambda f:(f["end"],f["filed"]))
    last = ordered[-1]
    pins = [resolve(db,cik,"shares_outstanding",x,cutoff) for x in ordered]
    check(set(pins)<=records.keys(),"unlinked share point")
    sql = list(db.execute("SELECT * FROM fact WHERE cik=? AND metric='shares_outstanding' AND filed<=? "
                          "ORDER BY end_date DESC,filed DESC LIMIT 2",(cik,cutoff)))
    check(sql and sha(encode(dict(sql[0])))==pins[-1] and
          (len(sql)==1 or (sql[0]["end_date"],sql[0]["filed"])!=(sql[1]["end_date"],sql[1]["filed"])),
          "latest share vintage")
    check(market["cik"]==cik and market["value"] is None and len(market["denied_keys"])==14,
          "market guard")
    return dict(cik=cik,points=[dict(source_id=k,reported_count=int(x["val"]),dated=x["end"],
                filed=x["filed"],accession=x["accn"],basis=[x["taxonomy"],x["tag"]])
                for x,k in zip(ordered,pins,strict=True)],latest_id=pins[-1],
                price_date=market["price_date"],price_disclosed=market["disclosed"],
                price_accession=market["price_accession"],price_source=market["source_url"],
                price_basis=market["basis"],market_guard_sha256=sha(encode(market)),
                exact_price_date_points=[k for k,x in zip(pins,ordered) if x["end"]==market["price_date"]],
                price=None,split_alignment=None,class_allocation=None,enterprise_value=None,
                valuation_allowed=False,reason=market["reason"])


def annual(db,doc,cutoff,records,controls,pack,links,validate):
    c = doc["cik"]
    baseline = doc["baseline"]
    end = baseline["end"]
    facts = baseline["facts"]
    check(set(facts)<=set(DIRECT) and all(k in facts for k in ("revenue","net_income","eps_diluted")),
          "baseline scope")
    source = {}
    for k,f in facts.items():
        check(f["start"]==baseline["start"] and f["end"]==end and
              doc["history"][k][-1]==f,"fiscal baseline")
        source[k] = [resolve(db,c,k,f,cutoff)]
    prev,now = doc["history"]["revenue"][-2:]
    comparable(prev,now)
    source["revenue_yoy"] = [resolve(db,c,"revenue",prev,cutoff),*source["revenue"]]
    source["net_margin"] = source["net_income"]+source["revenue"]
    for name in DIRECT+MODEL:
        metric,calc = ("revenue","yoy") if name=="revenue_yoy" else (name,"actual")
        control = controls[c,"annual",end,metric,calc]
        key = control["key"]
        pins = source.get(name,[])
        flags = []
        if not pins:
            flags.append("absent_in_model_baseline")
        if any(records[k]["status"]!="source_only" for k in pins):
            flags.append("unsupported_form")
        if control["disposition"]=="deny":
            flags.append(control["reason"])
        value,unit = None,None
        if not flags:
            row = pack["metrics.json"][control["slot"]]
            validate(key,row,"metrics")
            lineage = [x["fact_sha256"] for oid in row["input_ids"] for x in links[oid]]
            check(sorted(lineage)==sorted(pins),"source substitution")
            if name=="revenue_yoy":
                expected = now["val"]/prev["val"]-1
            elif name=="net_margin":
                expected = facts["net_income"]["val"]/now["val"]
            else:
                expected = facts[name]["val"]
            check(row["value"]==expected,"amount drift")
            value,unit = row["value"],row["unit"]
        yield dict(key=key,field=name,source_ids=pins,guard_sha256=sha(encode(control)),
                   original_row_sha256=control["row_sha256"],value=value,unit=unit,
                   status="held" if flags else "historical_review_only",reasons=flags,
                   allow_model_fallback=False)


def build(selector,manifest,guards,restricted,models):
    meta,data = guard.pinned(guards,GUARD)
    prior,pack = guard.pinned(restricted,guard.PRIOR)
    cutoff = meta["cutoff"]
    check(meta["generation"]==prior["generation"] and cutoff==prior["cutoff"],"pilot")
    controls = {tuple(x["key"][:5]):x for x in data["controls.json"]}
    check(len(controls)==len(data["controls.json"])==608 and
          all(x["key"][5]==cutoff for x in controls.values()),"vintage ambiguity")
    market = {x["cik"]:x for x in data["market_holds.json"]}
    histories,baselines,shares_by_issuer,veto = {},[],[],[]
    native = guard.pilot.gate.load(selector)
    with guard.pilot.gate.sealed(native,manifest,guard.pilot.MANIFEST) as (db,generation):
        validate,_ = guard.bind(guards,GUARD,generation,meta["projection"],restricted)
        for c in sorted(PINS):
            doc = read_model(models,c)
            records = history(db,doc,cutoff)
            check(not histories.keys() & records.keys(),"cross-issuer collision")
            histories.update(records)
            panel = list(annual(db,doc,cutoff,records,controls,pack,data["links.json"],validate))
            baselines.extend(panel)
            shares_by_issuer.append(shares(db,doc,cutoff,records,market[c]))
            veto.append(dict(cik=c,model_blob=PINS[c],dataset_updated_at=doc["dataset_updated_at"],
                      legacy_ready=doc["ready"],baseline_end=doc["baseline"]["end"],
                      held_fields=[r["field"] for r in panel if r["reasons"]],
                      implied_shares=None,valuation=None,allow_raw_export=False,
                      block_reasons=["no_approved_forecast_vintage","no_implied_shares",
                                     "no_verified_price_share_class_split_ev_bundle"]))
    forward = data["forward_holds.json"]
    check(len(forward)==84 and all(x["value"] is None for x in forward) and
          {(x["cik"],x["source_type"],x["metric"]) for x in forward}==
          {(c,s,k) for c in PINS for s in guard.SOURCES for k in guard.FORWARD},"forward layer")
    files = {k+".json":encode(v) for k,v in (("sources",histories),("baseline",baselines),
             ("shares",shares_by_issuer),("legacy_denials",veto),("forward_holds",forward))}
    files["receipt.json"] = encode(dict(version="cs227-modelsources-92.1",main=MAIN,parent=PARENT,
        guard=GUARD,restricted=guard.PRIOR,source_blobs=PINS,cutoff=cutoff,generation=generation,
        source_revision=meta["generation"]["source_revision"],projection=meta["projection"],
        sources=Counter(x["status"] for x in histories.values()),baseline=Counter(x["status"] for x in baselines),
        fields=len(baselines),dated_shares=sum(len(x["points"]) for x in shares_by_issuer),
        matching_price_dates=sum(len(x["exact_price_date_points"]) for x in shares_by_issuer),
        legacy_denials=len(veto),forward_denials=len(forward),market_denials=meta["market_holds"],
        approved=False,forecasts=0,admitted=0,files={k:sha(v) for k,v in files.items()}))
    return files


if __name__=="__main__":
    parser = argparse.ArgumentParser()
    for name in ("selector","manifest","guard","restricted","models"):
        parser.add_argument("--"+name,type=Path,required=True)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--out",type=Path)
    group.add_argument("--verify",type=Path)
    args = parser.parse_args()
    data = build(args.selector,args.manifest,args.guard,args.restricted,args.models)
    if args.out:
        args.out.mkdir(mode=0o700)
        for name,b in data.items():
            with (args.out/name).open("xb") as stream:
                stream.write(b)
    guard.restricted.prior.six.verify(args.out or args.verify,data)
    sys.stdout.buffer.write(data["receipt.json"])
