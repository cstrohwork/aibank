"""Isolated compatibility replay of real already-retained 39 SEC originals.

This is read-only against every input and repository. All writer functions run
only against a temporary sandbox copy; no publication, network, admission,
shared archive write, queue or workflow. The simulated "archived" state never
leaves the sandbox. Existing shared writer owns any actual adoption.
"""
import argparse
import gzip
import hashlib
import io
import json
import os
from pathlib import Path
import re
import shutil
import tarfile
import tempfile
from unittest.mock import patch
from verify_retained_gap_reuse import verify, decode, sha, git_blob, pinned, packed

CODE_PINS = {
    "sec_history.py": ("23c5e50729ce26b5b035169a603606330bf6e35a","346cd7479df39703b3424cb8d205994a336e7367c36594c212edf3e1d8d6a4d1"),
    "release_history.py": ("32e9a5713993c7e4ade383c0bc6476d63338ed3b","0636edc6d4c2290e0d863743b20be231de2f5bb5598bef661cbc17db577424a3"),
    "sec_worker_control.py": ("41065a4a5ccb994d554635d84424e5cda827798a","f39599db8ba8fb96b03e2377212f0b564838a274bfdf0327148d6a0a0570b23a"),
}
SOURCE_COMMIT = "1dab3808470368ed29380250b944394837f911cb"
TAR_URL = "https://github.com/cstrohwork/aibank/releases/download/npx-partition-candidate-52136029223-1/npx-isolated-gap-originals.tar"
RECEIPT_URL = "https://github.com/cstrohwork/aibank/releases/download/npx-partition-candidate-52136029223-1/gap-receipt.json"
MOCK = "offline-replay://temporary-shared-shard"
def require(condition, reason):
    if not condition:
        raise ValueError(reason)

def main(args):
    pins = decode(args.pins.read_bytes())
    src = Path(__file__).resolve().parent
    for name,(blob,h) in CODE_PINS.items():
        b=(src/name).read_bytes()
        require(git_blob(b)==blob and sha(b)==h,"exact shared writer code drift "+name)
    import sec_history as sec
    import sec_worker_control as recovery
    import release_history as publisher
    observed = verify(vars(args),pins)
    allrows = observed["available_for_writer_reuse"]+observed["already_shared"]
    prior = decode(pinned(args.release_receipt,pins["release_receipt"],100_000))["captured"]
    cat = decode(gzip.decompress(pinned(args.catalogue,pins["catalogue"],30_000_000)))
    catalogue={row["accession"]:row for row in cat if row.get("form") in ("N-PX","N-PX/A")}
    del cat
    retained = pinned(args.tar,pins["tar"],1_000_000)
    require(len(allrows)==39 and len(observed["available_for_writer_reuse"])==30,"unexpected scope")
    missing={r["accession"] for r in observed["available_for_writer_reuse"]}
    already={r["accession"] for r in observed["already_shared"]}
    rows={r["accession"]:r for r in allrows}
    # Fake transport returns only bytes in memory. Even a stray request aborts;
    # patch network primitives as well as helper, so accidental network cannot pass.
    counts={"isolated_direct_fetch":0,"local_republished_fetch":0}
    simulated_shard=None
    def blocked(*a,**kw):raise AssertionError("network forbidden")
    def fake_fetch(url,limit=None):
        if url==TAR_URL:
            counts["isolated_direct_fetch"]+=1
            return retained
        if url==MOCK and simulated_shard is not None:
            counts["local_republished_fetch"]+=1
            return simulated_shard
        raise AssertionError("unexpected synthetic request "+url)
    with tempfile.TemporaryDirectory(prefix="npx-shared-writer-compat-",dir=args.scratch) as temp, \
            patch.object(sec,"fetch",side_effect=fake_fetch), \
            patch("urllib.request.urlopen",side_effect=blocked), \
            patch("urllib.request.OpenerDirector.open",side_effect=blocked), \
            patch("socket.create_connection",side_effect=blocked), \
            patch("subprocess.run",side_effect=blocked):
        temp=Path(temp); root=temp/"data"; history=root/"history"; stage=temp/"checkpoint"
        history.mkdir(parents=True); stage.mkdir()
        shutil.copyfile(args.archive,history/"archive_state.json.gz")
        fixture={}
        rawsha={}
        with tarfile.open(fileobj=io.BytesIO(retained), mode="r:") as tar:
            for k,row in sorted(rows.items()):
                ci=row["cik"]; require(re.fullmatch(r"[0-9]{10}",ci) is not None,"CIK")
                path=f"history/raw/2026/{ci}/{k}.txt.gz"
                original=tar.extractfile(row["tar_member"]).read()
                require(sha(original)==row["gzip_sha256"] and len(original)==row["gzip_bytes"],"gzip mismatch")
                f=stage/Path(path).relative_to("history")
                f.parent.mkdir(parents=True,exist_ok=True); f.write_bytes(original)
                c=catalogue[k]
                require(c["source"]==row["source_url"] and c["cik"]==ci and c["form"]==row["form"]
                        and c["filing_date"]==row["filing_date"],"catalogue identity")
                fixture[k]=dict(c,status="archived",raw_file=path,sha256=row["raw_sha256"],
                    raw_bytes=row["raw_bytes"],archive_bytes=row["gzip_bytes"],normalized_files=[],
                    normalizer_version=sec.NORMALIZER_VERSION,acquired_at=prior[k]["acquired_at"],
                    retained_original_gzip_sha256=row["gzip_sha256"],
                    retained_original_asset_url=TAR_URL,retained_original_asset_sha256=pins["tar"]["sha256"],
                    retained_original_member=row["tar_member"],retained_original_receipt_url=RECEIPT_URL,
                    retained_original_receipt_sha256=pins["release_receipt"]["sha256"],
                    npx_prior_parse_state=row["prior_independent_parse_state"],
                    npx_prior_parse_hold=row["prior_independent_error"])
                rawsha[k]=row["raw_sha256"]
        sec.save(stage/"archive_state.json.gz",fixture)
        # Direct pointer to old flat tar violates actual canonical member contract.
        failures=[]
        for k in sorted(missing):
            candidate=dict(fixture[k],release_asset_url=TAR_URL,release_asset_sha256=pins["tar"]["sha256"])
            try: sec.read_original(temp/"empty",candidate)
            except KeyError:failures.append(k)
            else:raise ValueError("flat isolated member unexpectedly satisfied canonical path")
        require(set(failures)==missing,"flat member mismatch proof")
        sec.release_bytes.cache_clear()
        restored_count=recovery.recover_folder(root,stage)
        require(restored_count==len(missing),"shared recovery adopted unexpected count")
        current=sec.load(history/"archive_state.json.gz")
        # Read and compare every prior archive row; no previous source metadata may change.
        before=sec.load(args.archive)
        require(set(current)-set(before)==missing and not(set(before)-set(current)),"sandbox roster changed unexpectedly")
        require(all(current[k]==v for k,v in before.items()),"existing archive row changed")
        previous_count=len(before); del before
        for k in missing:
            f=root/current[k]["raw_file"]
            require(f.is_file() and sha(f.read_bytes())==rows[k]["gzip_sha256"],"local recovered bytes")
            require(sha(sec.read_original(root,current[k]))==rawsha[k],"local reader checksum")
        require(all(not (root/fixture[k]["raw_file"]).exists() for k in already),"already shared fixture rewritten")
        pack=temp/"fixture.tar"
        digest=publisher.package(root,{k:current[k] for k in sorted(missing)},pack)
        simulated_shard=pack.read_bytes()
        require(sha(simulated_shard)==digest,"simulated pack hash")
        with tarfile.open(fileobj=io.BytesIO(simulated_shard),mode="r") as tar:
            names=[m.name for m in tar.getmembers()]
            require(set(names)=={"MANIFEST.json"}|{fixture[k]["raw_file"] for k in missing}
                    and len(names)==31,"simulated manifest exact paths")
            manifest_bytes=tar.extractfile("MANIFEST.json").read()
            manifest=decode(manifest_bytes)
            require(len(manifest)==30 and {m["accession"] for m in manifest}==missing,"manifest roster")
            for m in manifest:
                k=m["accession"]
                require(m=={"accession":k,"member":fixture[k]["raw_file"],"sha256":rawsha[k],"source":rows[k]["source_url"]},"manifest exact row")
                require(sha(tar.extractfile(m["member"]).read())==rows[k]["gzip_sha256"],"manifest gzip bytes")
        # Actual production reader logic, local synthetic transport only, no provider reads.
        for k in sorted(missing):
            candidate=dict(current[k],release_asset_url=MOCK,release_asset_sha256=digest)
            require(sha(sec.read_original(temp/"empty",candidate))==rawsha[k],"canonical package reader failed")
        sec.release_bytes.cache_clear()
        # Existing recovery function is idempotent for identical checkpoint when local copies already present.
        require(recovery.recover_folder(root,stage)==0,"repeat recovery wrote duplicates")
        return {"schema":"npx-retained-originals-existing-writer-compatibility-v1",
                "actual_current_main":pins["main"],"actual_isolated_tar_sha256":pins["tar"]["sha256"],
                "existing_writer_source_commit":SOURCE_COMMIT,"existing_writer_code_pins":CODE_PINS,
                "actual_verified_retained_originals":39,"actual_existing_shared_matches":len(already),
                "actual_missing_shared_rows":len(missing),"actual_source_raw_bytes":observed["remaining_retained_raw_bytes"],
                "actual_source_gzip_bytes":observed["remaining_retained_gzip_bytes"],
                "local_simulated_recovery_rows":restored_count,"local_original_rows_preserved_exact":previous_count,
                "direct_flat_member_failures":failures,"local_recovered_reader_successes":len(missing),
                "local_canonical_tar_bytes":len(simulated_shard),"local_canonical_tar_sha256":digest,
                "local_manifest_file_sha256":sha(manifest_bytes),"local_manifest_canonical_json_sha256":sha(packed(manifest)),"local_pack_reader_successes":len(missing),
                "synthetic_fetch_calls":counts,"local_repeat_writes":0,
                "local_projected_member_map":[{n:v for n,v in fixture[k].items() if n not in ("status","normalizer_version","normalized_files")} for k in sorted(missing)],
                "local_projection_is_not_shared_archive":True,"actual_sec_requests":0,"actual_network_requests":0,
                "actual_shared_writes":0,"actual_release_uploads":0,"actual_canonical_vote_admission":0,
                "production_acceptance":False,
                "warning":"Current recover_folder skips already-archived rows without digest identity comparison; exact current preflight must precede adoption and conflicts are held, not silently skipped. The local projection is intentionally not a shared archive state or publication."}

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for arg in ("pins","archive","catalogue","release_receipt","independent_receipt","tar","scratch"):
        p.add_argument("--"+arg.replace("_","-"),required=True,type=Path)
    print(json.dumps(main(p.parse_args()),sort_keys=True,indent=2))
