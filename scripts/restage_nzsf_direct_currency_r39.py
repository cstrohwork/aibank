"""Zero source GET interpretation correction of exact NZSF direct artifact 17655367220."""
from pathlib import Path
from zipfile import ZipFile
import argparse,hashlib,json,re,tempfile
from collections import defaultdict
from decimal import Decimal
PRIOR_ID=17655367220
PRIOR_SHA="c3a17b81c6a915ad800cb7e7384a5c6847e699e04266bc1e3aa70dd3d7cdb5e6"
REV="nzsf-direct-valuation-not-native-v2"
def sha(x):return hashlib.sha256(x).hexdigest()
def encode(x):return (json.dumps(x,sort_keys=True,indent=2,ensure_ascii=False)+"\n").encode()
def jsonl(rows):return b"".join((json.dumps(r,sort_keys=True,ensure_ascii=False)+"\n").encode() for r in rows)
def decode_rows(b):return [json.loads(l) for l in b.splitlines()]
def restage(src:Path,out:Path):
    assert sha(src.read_bytes())==PRIOR_SHA,"prior ZIP digest mismatch"
    dates={}; issuer_checks={}; overlap=[]; payloads=0;total=0
    groups={"KMD Brands":"kmd brands","SKY Network Television":"sky network television","Skycity Entertainment Group":"skycity entertainment group",
            "Summerset Group Holdings":"summerset group holdings","Vista Group International":"vista group international",
            "Cloudberry Clean Energy ASA":"cloudberry clean energy asa","New Zealand King Salmon":"new zealand king salmon"}
    with ZipFile(src) as z:
        assert z.testzip() is None
        manifests=[n for n in z.namelist() if n.endswith("/manifest.json")]
        assert len(manifests)==2
        for mp in manifests:
            original_m=json.loads(z.read(mp));prefix=mp.rsplit("/",1)[0]
            data={}
            for filename,m in original_m["files"].items():
                b=z.read(prefix+"/"+filename)
                assert len(b)==m["bytes"] and sha(b)==m["sha256"],"prior file integrity"
                if m["rows"] is not None:assert len(b.splitlines())==m["rows"],"prior row count"
                data[filename]=b;payloads+=1
            doc=decode_rows(data["source_documents.jsonl"]);assert len(doc)==1
            doc=doc[0];date=doc["portfolio_as_of_date"];capture=doc["retrieved_at"]
            rows=decode_rows(data["positions.jsonl"])
            original_n=len(rows);assert original_n in (1002,1080) and len({r["position_id"] for r in rows})==original_n
            val=Decimal(0);counts={}
            for r in rows:
                assert r["portfolio_as_of_date"]==date and r["native_currency"]=="NZD"
                assert r["native_currency_basis"]=="reported GAAP valuation currency; underlying trading currency unknown"
                assert r["original_public_filing_date"] is None and r["latest_position_specific_amendment_date"] is None and r["trade_date"] is None
                # Preserve position IDs, quantities and original source facts; currency semantic disambiguation only.
                r["valuation_currency"]="NZD";r["valuation_currency_basis"]="reported GAAP valuation currency"
                r["native_currency"]=None;r["native_currency_basis"]="underlying instrument trading currency not disclosed"
                r["source_vintage_available_from"]=capture
                r["interpretation_revision"]=REV
                val+=Decimal(r["market_value"])
                name=r["reported_issuer_name"]
                for label,needle in groups.items():
                    if needle in name.casefold():overlap.append({"publisher_sph_issuer_name_candidate":label,"direct_reported_name":name,"direct_as_of_date":date,
                                                                  "direct_position_id":r["position_id"],"relation":"name_only_review_candidate_not_identity_link","nonadditive":True})
            for name,pattern in {"KDP":r"keurig|dr\s*pepper","AAPL":r"^apple inc$","NVDA":r"^nvidia corp$"}.items():
                matches=[{k:r.get(k) for k in ("reported_issuer_name","reported_isin","reported_ticker","reported_share_class","shares","market_value","valuation_currency","native_currency","position_id")} for r in rows if re.search(pattern,r["reported_issuer_name"],re.I)]
                issuer_checks.setdefault(name,{})[date]={"matches":matches,"status":"literal_name_only_held" if matches else "unavailable_not_zero"}
            doc["valuation_currency"]="NZD";doc["native_currency"]=None;doc["source_vintage_available_from"]=capture
            doc["interpretation_revision"]=REV;doc["supersedes_interpretation_artifact_id"]=PRIOR_ID
            data["positions.jsonl"]=jsonl(rows);data["source_documents.jsonl"]=jsonl([doc])
            m=dict(original_m);m["interpretation_revision"]=REV;m["supersedes_interpretation_artifact_id"]=PRIOR_ID
            m["files"]={k:{"bytes":len(b),"sha256":sha(b),"rows":original_m["files"][k]["rows"]} for k,b in data.items()}
            dest=out/prefix;dest.mkdir(parents=True,exist_ok=True)
            for filename,b in data.items():
                p=dest/filename
                if p.exists():assert p.read_bytes()==b,"idempotent replay mismatch"
                else:p.write_bytes(b)
            (dest/"manifest.json").write_bytes(encode(m))
            dates[date]={"positions":original_n,"holds":original_m["counts"]["quarantined"],
                         "source_vintage_available_from":capture,"source_document_id":doc["source_document_id"],
                         "source_position_ids_unchanged":True,"original_workbook_sha256":doc["original_workbook_sha256"],
                         "source_grand_total_nzd":doc["reported_source_grand_total_nzd"],"sum_reported_line_values_nzd":str(val),
                         "prior_manifest_sha256":sha(z.read(mp)),"corrected_manifest_sha256":sha((dest/"manifest.json").read_bytes()),
                         "unchanged_payloads":sorted(set(data)-{"positions.jsonl","source_documents.jsonl"})}
            total+=original_n
    assert total==2082 and len(overlap)==14 and len(dates)==2
    result={"status":"verified_zero_source_get_interpretation_restage","revision":REV,"prior_artifact_id":PRIOR_ID,"prior_zip_sha256":PRIOR_SHA,
            "source_requests":0,"new_source_documents":0,"new_source_positions":0,"position_observations_reinterpreted":total,"source_vintages":dates,
            "quarantine_entries":sum(v["holds"] for v in dates.values()),"prior_verified_manifest_payloads":payloads,
            "issuer_coverage_checks":issuer_checks,"publisher_sph_overlap_name_only_candidates":overlap,"canonical_eligible":0,"canonical_merge_performed":False,
            "marketwide_ownership_denominator":None,"limitations":"No source data or IDs added; prior source bytes and direct values unchanged. Direct valuations NZD, native instrument currency unknown. SPH names from independent publisher index; no source-record admission or cross-date position reconciliation."}
    out.mkdir(parents=True,exist_ok=True);(out/"restatement.json").write_bytes(encode(result));return result
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("input",type=Path);p.add_argument("--output",type=Path,required=True);a=p.parse_args()
    r=restage(a.input,a.output)
    with tempfile.TemporaryDirectory() as td:
        restage(a.input,Path(td))
        first={str(p.relative_to(a.output)):sha(p.read_bytes()) for p in a.output.rglob("*") if p.is_file()}
        other={str(p.relative_to(td)):sha(p.read_bytes()) for p in Path(td).rglob("*") if p.is_file()}
        assert first==other,"fresh output replay mismatch"
    print(json.dumps({"positions":r["position_observations_reinterpreted"],"payloads":r["prior_verified_manifest_payloads"],"source_requests":0,"replay_files":len(first)}))
