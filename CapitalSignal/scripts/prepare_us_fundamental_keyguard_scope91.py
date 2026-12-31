"""Offline #227 inputs for #84. No endpoint, export, database creation or promotion.

Bind to independently authenticated generation metadata before use. Original
statement fields and excluded keys never authorize a calculated metric.
"""
import argparse
from collections import Counter, defaultdict
from datetime import date
import json
from pathlib import Path
import sys

import prepare_us_fundamental_restricted_scope90 as restricted
from prepare_us_fundamental_pilotbind_scope87 import check, encode, sha

pilot = restricted.prior.pilot
PRIOR = "ee78b08e2a8ccaf3f14eaf08dfe2250d7c17fcf8d29b5585c735ef554d2b44f7"
PARENT = "37dd98a503e50adee800b22369aecd6cf19e05d3"
# Separate denial inventory from #228 bb9ae1a1. No target periods invented.
CONTRACT = "1a94b26b241a1000ef446cc41efabbb3b92dfbb9"
SOURCES = ("issuer_guidance","third_party_consensus","capital_signal_model")
FORWARD = ("revenue","ebitda","operating_income","net_income","eps_diluted",
           "free_cash_flow","capital_expenditure")


def pinned(root,pin):
    header = (root/"receipt.json").read_bytes()
    check(sha(header)==pin,"receipt")
    meta = json.loads(header)
    payload = {k:(root/k).read_bytes() for k in meta["files"]}
    check({k:sha(v) for k,v in payload.items()}==meta["files"],"member hash")
    restricted.prior.six.verify(root,{**payload,"receipt.json":header})
    return meta,{k:json.loads(b) for k,b in payload.items()}


def sql_evidence(db,operands,cutoff):
    """Prove every input against whole SQL fact rows, including accession, tag and frame."""
    facts = Counter(sha(encode(dict(row))) for row in db.execute("SELECT * FROM fact"))
    provenance = {}
    for oid,obj in operands.items():
        check(sha(encode(obj)[:-1])==oid,"operand digest")
        src = obj["payload"]
        if obj["kind"]=="same_filing_comparative_ytd":
            points = [src["current"],src["prior"]]
            check(points[0]["accession"]==points[1]["accession"] and
                  points[0]["end_date"]>points[1]["end_date"],"comparative filing")
        else:
            check(obj["kind"]=="normalized_observation","unknown operand")
            points = src["inputs"]
        links = []
        for point in points:
            pin = sha(encode(point))
            check(facts[pin]==1 and point["accession"] and point["form"] in restricted.prior.FORMS
                  and point["taxonomy"]=="us-gaap" and date.fromisoformat(point["end_date"])<=
                  date.fromisoformat(point["filed"])<=date.fromisoformat(cutoff),"unbound source")
            links.append(dict(fact_sha256=pin,**{k:point[k] for k in (
                "cik","metric","unit","form","filed","accession","source_url","start_date","end_date","tag")}))
        check(links,"empty evidence")
        provenance[oid] = links
    return provenance


def market_denials(db,ledger):
    catalog = []
    for row in db.execute("SELECT * FROM market_input ORDER BY cik"):
        # Validate against the actual sealed row by name of issuer and reported dates.
        cik,day,disclosed,cache,raw = tuple(row)
        item = json.loads(raw)
        check((cik,day,disclosed)==(item["cik"],item["price_date"],item["disclosed_date"])
              and day<disclosed and item["price_basis"]=="issuer_reported_unadjusted_common_stock_close",
              "vintage")
        slots = [x for x in ledger if x["key"][0]==cik and x["key"][4] in
                 ("historical_fiscal_pe","point_in_time_valuation")]
        retro, = [x for x in slots if x["key"][4]=="historical_fiscal_pe"]
        check(len(slots)==14 and all(x["layer"]=="exclusions" and x["value"] is None for x in slots)
              and retro["key"][2]==item["fiscal_period_end"] and retro["status"]=="retrospective_only",
              "price exclusion")
        catalog.append(dict(cik=cik,price_date=day,disclosed=disclosed,source_sha256=cache,
                            sql_row_sha256=sha(encode(dict(row))),price_accession=item["price_accession"],
                            source_url=item["price_source_url"],basis=item["price_basis"],
                            value=None,reason="retrospective_only_no_current_price_shares_split_or_ev_bundle",
                            denied_keys=[x["key"] for x in slots]))
    check(len({x["cik"] for x in catalog})==len(catalog)==4,"market issuers")
    return catalog


def paths(v):
    h = v["statement_history"]
    for prefix,series in restricted.history_slots(h):
        for i,end in enumerate(h["periods"]):
            yield end,prefix[-1],["statement_history",*prefix,i]
    end = v["normalized"]["period_end"]
    for table,rows in v["normalized"]["statements"].items():
        for i,row in enumerate(rows):
            yield end,row["metric"],["normalized","statements",table,i,"observation"]
    for group in ("observations","facts","derived"):
        for name in v["summary"][group]:
            yield v["summary"]["period_end"],name,["summary",group,name]


def native_index(docs,pack):
    """Path-specific controls. Source indices differ after restricted projection."""
    holds = {(x["key"][0],x["key"][1],tuple(x["path"])):x for x in pack["holds.json"]}
    check(len(holds)==len(pack["holds.json"])==50,"hold inventory")
    out = []
    for c,doc in sorted(docs.items()):
        for freq,view in sorted(doc["views"].items()):
            after = pack[c+".json"]["views"][freq]
            check(list(paths(view))==list(paths(after)),"catalogue changed")
            for end,name,path in paths(view):
                x,y = (restricted.locate(v,path) for v in (view,after))
                key = [c,freq,end,name]
                hold = holds.pop((c,freq,tuple(path)),None)
                if hold:
                    check(hold["key"]==key and x is not None and y is None and
                          sha(encode(x))==hold["source_sha256"],"hold bypass")
                    disposition = "deny_held"
                elif x is None:
                    check(y is None,"inserted value")
                    disposition = "deny_absent"
                else:
                    if path[0]=="statement_history":
                        def resolve(cell,v):
                            return cell[:4]+[[v["statement_history"]["sources"][j] for j in cell[4]]]
                        check(resolve(x,view)==resolve(y,after),"cell drift")
                    else:
                        check(x==y,"alias drift")
                    disposition = "statement_only"
                out.append(dict(key=key,path=path,original=sha(encode(x)),restricted=sha(encode(y)),
                                disposition=disposition,reason=hold["reason"] if hold else None))
    check(not holds,"missing path")
    return out


def metric_controls(pack,native,links):
    aliases = defaultdict(list)
    for i,x in enumerate(native):
        c,f,end,name = x["key"]
        if name.startswith("ttm_"):
            f,name = "ttm",name[4:]
        aliases[c,f,end,name].append(i)
    rows = []
    used = set()
    ledger = restricted.decisions(pack["metrics.json"],pack["exclusions.json"],pack["operands.json"])
    check(encode(ledger)==encode(pack["decisions.json"]),"partition drift")
    for x in ledger:
        key = list(x["key"])
        item = pack[x["layer"]+".json"][x["slot"]]
        check(sha(encode(item))==x["sha256"],"row digest")
        numeric = x["layer"]=="metrics"
        references = []
        if numeric:
            for oid in item["input_ids"]:
                used.add(oid)
                references.extend(links[oid])
            check(references and all(p["cik"]==key[0] and p["filed"]<=key[5] for p in references),
                  "issuer or vintage")
        # Comparisons and price slots cannot use native level observations.
        ids = aliases[tuple(key[:4])] if key[4]=="actual" else []
        rows.append(dict(key=key,disposition="metric_only" if numeric else "deny",
                         reason=x["reason"],row_sha256=x["sha256"],slot=x["slot"],layer=x["layer"],
                         source_ids=item["input_ids"] if numeric else [],
                         latest_input_filing=max((p["filed"] for p in references),default=None),
                         native_paths=ids,allow_native_fallback=False))
    check(used==links.keys(),"unused operand")
    return rows


def verify_input(control,key,row,layer):
    """Only a matching review metric may pass. No null, approximate key or alias fallback."""
    check(isinstance(control,dict) and control.get("disposition")=="metric_only" and
          layer=="metrics"==control.get("layer") and control.get("allow_native_fallback") is False,
          "denied")
    check(isinstance(row,dict) and all(k in row for k in pilot.FIELDS) and
          isinstance(key,(list,tuple)) and tuple(key)==tuple(control["key"])==pilot.key(row)
          and sha(encode(row))==control["row_sha256"],"input mismatch")


def bind(directory,trusted_pin,generation,projection,detached):
    """Use the independently reviewed receipt pin, never one read from the provided bundle."""
    meta,pack = pinned(directory,trusted_pin)
    check(meta["generation"]==generation and generation["sha256"]==pilot.DB and
          meta["projection"]==projection==restricted.prior.cells.PROJECTION and
          meta["prior"]==PRIOR and meta["fields"]==list(pilot.FIELDS),"generation")
    previous,views = pinned(detached,PRIOR)
    check(previous["generation"]==generation and previous["projection"]==projection,"detached binding")
    controls = pack["controls.json"]
    index = {tuple(x["key"]):x for x in controls}
    check(len(index)==len(controls)==608,"key collision")
    native = pack["native.json"]
    paths_by_key = {encode([x["key"],x["path"]]):x for x in native}
    check(len(paths_by_key)==len(native)==4004,"path collision")

    def validate_metric(key,row,layer):
        check(type(key) in (tuple,list) and all(type(v) is str for v in key),"key shape")
        verify_input(index.get(tuple(key)),key,row,layer)

    def validate_statement(key,path,item,layer):
        # Validate only inside the bound detached view with its own source list.
        record = paths_by_key.get(encode([key,path]))
        check(layer=="statement" and record and record["disposition"]=="statement_only"
              and sha(encode(item))==record["restricted"],"denied statement")
        view = views[key[0]+".json"]["views"][key[1]]
        check(encode(restricted.locate(view,path))==encode(item),"detached path")
    return validate_metric,validate_statement


def build(selector,manifest,projection,root):
    meta,pack = pinned(root,PRIOR)
    docs,index = restricted.prior.cells.projection(projection,manifest)
    native = native_index(docs,pack)
    with pilot.gate.sealed(pilot.gate.load(selector),manifest,pilot.MANIFEST) as (db,generation):
        check(generation==meta["generation"] and generation["sha256"]==index["generation"]["sha256"]
              and meta["projection"]==restricted.prior.cells.PROJECTION,"binding")
        links = sql_evidence(db,pack["operands.json"],meta["cutoff"])
        market = market_denials(db,pack["decisions.json"])
    controls = metric_controls(pack,native,links)
    denied = [x for x in controls if x["disposition"]=="deny"]
    # A denial matrix, never a set of forecast observations or target dates.
    forward = [dict(cik=c,source_type=s,metric=k,as_of=meta["cutoff"],value=None,
                    reason="no_approved_vintage_in_pilot")
               for c in sorted(docs) for s in SOURCES for k in FORWARD]
    files = {k+".json":encode(v) for k,v in (("controls",controls),("native",native),("links",links),
             ("market_holds",market),("forward_holds",forward))}
    proof = [x for group in links.values() for x in group]
    files["receipt.json"] = encode(dict(version="cs227-keyguard-91.1",parent=PARENT,prior=PRIOR,
        generation=generation,projection=meta["projection"],fields=pilot.FIELDS,
        cutoff=meta["cutoff"],projection_as_of=index["as_of"],selector=pilot.gate.SELECTOR,
        metrics=Counter(x["disposition"] for x in controls),native=Counter(x["disposition"] for x in native),
        denied_actuals_with_original_numeric=sum(any(native[i]["disposition"]!="deny_absent"
            for i in x["native_paths"]) for x in denied),
        denied_actuals_with_retained_numeric=sum(any(native[i]["disposition"]=="statement_only"
            for i in x["native_paths"]) for x in denied),
        operand_count=len(links),references=len(proof),facts=len({x["fact_sha256"] for x in proof}),
        filings=len({x["accession"] for x in proof}),market_holds=sum(len(x["denied_keys"]) for x in market),
        forward_contract=CONTRACT,forward_denials=len(forward),forecast_observations=0,
        admitted=0,approved=False,files={k:sha(v) for k,v in files.items()}))
    return files


if __name__=="__main__":
    parser = argparse.ArgumentParser()
    for name in ("selector","manifest","projection","prior"):
        parser.add_argument("--"+name,type=Path,required=True)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--out",type=Path)
    group.add_argument("--verify",type=Path)
    args = parser.parse_args()
    data = build(args.selector,args.manifest,args.projection,args.prior)
    if args.out:
        args.out.mkdir(mode=0o700)
        for name,b in data.items():
            with (args.out/name).open("xb") as stream:
                stream.write(b)
    restricted.prior.six.verify(args.out or args.verify,data)
    sys.stdout.buffer.write(data["receipt.json"])
