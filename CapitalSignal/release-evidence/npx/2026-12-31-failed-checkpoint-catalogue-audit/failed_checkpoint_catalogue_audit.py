"""Read-only N-PX metadata triage before a failed checkpoint's temp extraction is deleted.

No download, raw recovery, catalogue mutation, deletion inference, or admission.
Caller must independently establish artifact origin and extraction/file pins.
"""
import argparse, datetime as dt, gzip, hashlib, io, json, pathlib, re

FILES = {f"catalogue/2026Q{i}.json.gz" for i in range(1,5)} | {"catalogue/2027Q1.json.gz"}
FORMS = {"N-PX", "N-PX/A"}
ACC = re.compile(r"[0-9]{10}-[0-9]{2}-[0-9]{6}")
SHA = re.compile(r"[0-9a-f]{64}")
MAX_COMPRESSED=24_000_000
MAX_EXPANDED=350_000_000

def require(ok, message):
    if not ok:
        raise ValueError(message)

def sha(b):
    return hashlib.sha256(b).hexdigest()

def pinned(path, expected, limit):
    require(isinstance(expected, str) and SHA.fullmatch(expected), "invalid expected SHA-256")
    require(path.is_file() and not path.is_symlink(), "input must be regular non-symlink file")
    with path.open("rb") as stream:
        b=stream.read(limit+1)
    require(len(b)<=limit, "input exceeds bound")
    require(sha(b)==expected, "input digest mismatch: "+path.name)
    return b

def unpinned_manifest(path):
    with path.open("rb") as f:
        b=f.read(200_001)
    require(len(b)<=200_000, "manifest exceeds bound")
    return json.loads(b)

def identity(row):
    date=dt.date.fromisoformat(row["filing_date"])
    require(date.isoformat()==row["filing_date"], "noncanonical filing date")
    cik=row["cik"]
    require(isinstance(cik,str) and re.fullmatch(r"[0-9]{1,10}",cik) and int(cik)>0,"invalid CIK")
    require(row["form"] in FORMS,"invalid form")
    return (cik.zfill(10),row["form"],date.isoformat())

def audit(root, manifest, ledger_bytes):
    require(manifest.get("schema")=="npx-failed-checkpoint-audit-input-v1", "manifest schema")
    require(sha(ledger_bytes)==manifest["ledger_sha256"], "ledger digest mismatch")
    ledger=json.loads(ledger_bytes)
    require(ledger.get("schema")=="npx-calendar-cutoff-ledger-v1","ledger schema")
    records=ledger["current_full_ledger"]
    require(len(records)==ledger["current_summary"]["known"],"ledger count mismatch")
    source=manifest["source"]
    require(source["kind"] in {"fixture","retained_main_replay","failed_checkpoint"},"source kind")
    if source["kind"]=="failed_checkpoint":
        require(all(type(source.get(k)) is int and source[k]>0 for k in ("run_id","job_id","artifact_id")),"missing source identifiers")
        require(re.fullmatch(r"[0-9a-f]{40}",source["head_sha"]),"missing head pin")
        require(SHA.fullmatch(source["artifact_sha256"]),"missing artifact digest")
    paths=manifest["catalogue_sha256"]
    require(isinstance(paths,dict) and paths and set(paths)<=FILES,"unsupported or empty catalogue list")
    require(root.is_dir() and not root.is_symlink() and (root/"catalogue").is_dir() and not (root/"catalogue").is_symlink(),"invalid extraction directory")
    observed={}
    counts={}
    for name, digest in sorted(paths.items()):
        compressed=pinned(root/name,digest,MAX_COMPRESSED)
        with gzip.GzipFile(fileobj=io.BytesIO(compressed)) as f:
            data=f.read(MAX_EXPANDED+1)
        require(len(data)<=MAX_EXPANDED,"expanded input exceeds bound")
        rows=json.loads(data)
        require(isinstance(rows,list),"catalogue must be a list")
        n=0
        for row in rows:
            require(isinstance(row,dict),"invalid catalogue row")
            if row.get("form") not in FORMS:
                continue
            ident=identity(row)
            accession=row["accession"]
            require(isinstance(accession,str) and ACC.fullmatch(accession),"invalid accession")
            quarter=f"{ident[2][:4]}Q{(int(ident[2][5:7])-1)//3+1}"
            obs={"identity":list(ident),"file":name,"file_sha256":digest,
                 "quarter_mismatch":name!=f"catalogue/{quarter}.json.gz",
                 "discovery_source":row.get("discovery_source"),
                 "feed_observed_at":row.get("feed_observed_at"),
                 "source":row.get("source"),"url":row.get("url"),
                 "row_sha256":sha(json.dumps(row,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode())}
            observed.setdefault(accession,[]).append(obs)
            n+=1
        counts[name]={"all_records":len(rows),"target_records":n,"sha256":digest}
        del data,rows
    states={}
    held={}
    for acc, obs in sorted(observed.items()):
        idents={tuple(o["identity"]) for o in obs}
        if not any(o["identity"][2].startswith("2026-") for o in obs) and acc not in records:
            label="outside_calendar_review_only"
        elif len(idents)!=1 or any(o["quarter_mismatch"] for o in obs):
            label="checkpoint_identity_or_quarter_conflict_hold"
        elif any(o["source"] != f"https://www.sec.gov/Archives/edgar/data/{int(o['identity'][0])}/{acc}.txt" for o in obs):
            label="checkpoint_source_link_conflict_hold"
        elif acc not in records:
            label="new_checkpoint_identity_verify_with_shared_writer"
        else:
            prior=records[acc]
            prior_ids={identity(r) for r in prior["catalogue"]+prior["archive"]}
            known_sources={r["source_ref"].get("source") for r in prior["catalogue"]+prior["archive"]}
            if prior.get("conflicts") or idents!=prior_ids or known_sources!={o["source"] for o in obs}:
                label="retained_identity_conflict_hold"
            elif not prior["source_pin_in_archive_metadata"]:
                label="known_unpinned_source_gap_shared_writer"
            elif not prior["catalogue"]:
                label="known_archive_only_identity_no_duplicate_acquisition"
            else:
                label="known_pinned_identity_no_duplicate_acquisition"
        states[label]=states.get(label,0)+1
        if label!="known_pinned_identity_no_duplicate_acquisition":
            held[acc]={"disposition":label,"observations":obs,"retained_status":records.get(acc,{}).get("status")}
    return {"schema":"npx-failed-checkpoint-audit-v1","source":source,
            "source_origin_independently_proven_by_this_tool":False,
            "ledger_sha256":sha(ledger_bytes),"ledger_main":ledger["current_manifest"]["main_commit"],
            "catalogue_files":counts,"all_four_calendar_inputs_present":FILES-{"catalogue/2027Q1.json.gz"}<=set(paths),
            "observed_distinct_target_accessions":len(observed),"dispositions":states,"review_items":held,
            "missing_from_checkpoint_not_interpreted_as_deletion":True,
            "sec_requests":0,"shared_writes":0,"raw_admissions":0,"canonical_admission":False,"calendar_close_accepted":False}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for n in ("root","manifest","ledger","output"):
        p.add_argument("--"+n,type=pathlib.Path,required=True)
    a=p.parse_args()
    m=unpinned_manifest(a.manifest)
    b=pinned(a.ledger,m["ledger_sha256"],32_000_000)
    result=audit(a.root,m,b)
    with a.output.open("x") as f:
        json.dump(result,f,sort_keys=True,indent=2); f.write("\n")

if __name__=="__main__":
    main()
