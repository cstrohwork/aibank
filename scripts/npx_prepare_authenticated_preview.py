#!/usr/bin/env python3
"""Generate an opt-in private N-PX preview bundle only after complete readback.

No deployments, Worker/route/DNS changes, credentials, shared source writes,
or activation. Existing security owner must review the integration.
"""
import argparse,hashlib,json,re
from pathlib import Path
import npx_range_pack as pack

FILES=("research.html","research.js","research.css","opposition.css","range-client.mjs")
ROUTES={(k,s) for s in pack.SUPPORTED for k in pack.SUPPORTED[s]}
TICKERS={"cusip:67066G104":"NVDA","cusip:49271V100":"KDP"}

def req(x,msg):
    if not x:raise ValueError(msg)
def validated(index_path,receipt_path,readback_path,browser_path):
    index_path,receipt_path,readback_path,browser_path=map(Path,(index_path,receipt_path,readback_path,browser_path))
    idx,accepted,proof,browser=(json.loads(p.read_text()) for p in (index_path,receipt_path,readback_path,browser_path))
    source=(accepted["source_commit"],accepted["archive_commit"]);pins={str(r["partition"]):r["reader_database_sha256"] for r in accepted["per_partition_receipts"]}
    req(accepted["partitions_verified"]==64 and set(pins)==set(map(str,range(64))),"full raw/reader acceptance required")
    req(idx["schema"]==1 and idx["partitions"]==64 and idx["predecessor_release"]==accepted["release_tag"] and idx["predecessor_receipt_sha256"]==pack.sha(receipt_path) and idx["reader_pins"]==pins,"verified serving index required")
    req(all((d["source_commit"],d["archive_commit"])==source for d in (idx,proof,browser)),"mixed snapshot")
    sha=pack.sha(index_path);req(index_path.stat().st_size<=256001 and proof["serving_index_sha256"]==browser["serving_index_sha256"]==sha,"exact index readback and Chromium required")
    tag=proof["release_tag"];req(re.fullmatch(r"npx-serving-candidate-\d+-\d+",tag) and proof["predecessor_receipt_sha256"]==pack.sha(receipt_path),"serving readback identity")
    routes={(x["kind"],x["scope"]):x for x in idx["routes"]};proofs={(x["kind"],x["scope"]):x for x in proof["route_proofs"]}
    req(set(routes)==set(proofs)==ROUTES and len(idx["routes"])==len(proof["route_proofs"])==proof["verified_routes"]==14,"all 14 independently read back")
    assets=[{"name":"serving-index.json","bytes":index_path.stat().st_size,"sha256":sha}]
    for key,x in sorted(routes.items()):
        p=proofs[key];listed={a["name"]:a for a in x["assets"]};stem=f"npx-range-{key[0]}-{key[1]}"
        req(set(listed)=={stem+s for s in (".bin",".json",".directory.bin",".root.json",".spool-receipts.json")} and len(x["assets"])==5,"route roster")
        req(p["asset_pins"]==listed and p["release_tag"]==tag and p["partitions"]==list(range(64)) and p["rows"]==x["rows"] and p["groups"]==x["group_count"] and p["root_sha256"]==x["root_sha256"] and {k:v["reader_sha256"] for k,v in p["partition_row_sequence_pins"].items()}==pins,"route proof mismatch")
        assets.extend(listed[stem+s] for s in (".bin",".directory.bin",".root.json"))
    search=idx["search"];sproof=proof["search"];listed={a["name"]:a for a in search["assets"]}
    req(set(listed)=={"npx-search.bin","npx-search.root.json"} and len(search["assets"])==2 and sproof["rows"]==search["rows"] and sproof["pack_sha256"]==listed["npx-search.bin"]["sha256"] and sproof["root_sha256"]==search["root_sha256"]==listed["npx-search.root.json"]["sha256"],"search proof mismatch")
    assets.extend(listed.values());req(len(assets)==45 and len({a["name"] for a in assets})==45 and all(re.fullmatch("[a-f0-9]{64}",a["sha256"]) and 0<a["bytes"]<=1500000000 for a in assets),"serving allowlist")
    req(browser["browser_errors"]==[] and browser["mobile_no_overflow"] is True and browser["KDP_filtered_CSV_rows"]==accepted["annual_2026_issuer_probes"]["KDP"] and browser["KDP_first_SEC_source"].startswith("https://www.sec.gov/Archives/"),"actual browser export/source/mobile gate")
    qs=browser["queries"]
    for cusip,ticker in TICKERS.items():
        matching=[q for q in qs if q["args"].get("kind")=="proposals" and q["args"].get("security")==cusip and not q["args"].get("investor") and not q["args"].get("topic")]
        req(matching and all(q["observed_rows"]==accepted["annual_2026_issuer_probes"][ticker] for q in matching),"issuer source count not verified "+ticker)
    browser_routes={(q["args"]["kind"],s) for q in qs for s in ("security","investor","topic") if q["args"].get(s)}
    req(ROUTES<=browser_routes and all(browser["search_probe_counts"].get(x,0)>0 for x in ("nvidia","keurig dr pepper")),"browser route/search gate")
    return tag,assets

def build(index_path,receipt_path,readback_path,browser_path,static,out):
    tag,assets=validated(index_path,receipt_path,readback_path,browser_path)
    static,out=Path(static),Path(out);texts={name:(static/name).read_bytes().decode("utf-8") for name in FILES}
    req(all(0<len(t)<=200000 for t in texts.values()),"bounded static content")
    config={"releaseTag":tag,"assets":assets,"staticText":texts}
    raw=("/* Nonproduction, opt-in authenticated preview candidate. No deployment or route activation. */\nexport const PREVIEW_CANDIDATE=Object.freeze("+json.dumps(config,ensure_ascii=True,separators=(",",":"))+");\n").encode()
    with out.open("xb") as f:f.write(raw)
    return {"scope":"Candidate bundle only; no deployment or security authorization","release_tag":tag,"asset_count":len(assets),"bundle_sha256":hashlib.sha256(raw).hexdigest(),"bundle_bytes":len(raw),
        "static_sha256":{name:pack.sha(static/name) for name in FILES},"accepted_receipt_sha256":pack.sha(Path(receipt_path)),"full_readback_sha256":pack.sha(Path(readback_path)),"browser_receipt_sha256":pack.sha(Path(browser_path))}

def main():
    a=argparse.ArgumentParser(description=__doc__)
    for x in ("index","accepted","readback","browser","static","out"):a.add_argument("--"+x,type=Path,required=True)
    v=a.parse_args();print(json.dumps(build(v.index,v.accepted,v.readback,v.browser,v.static,v.out),indent=2))
if __name__=="__main__":main()
