#!/usr/bin/env python3
"""Publish the exact normalized public SEC SQLite generation as durable immutable assets."""
import argparse
import hashlib
import json
import pathlib
import re
import subprocess
import tempfile
import zlib

PART_BYTES=512*1024*1024
def run(*args):
    return subprocess.check_output(args)
def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream,"sha256").hexdigest()
def metadata(path):
    return {"name":path.name,"bytes":path.stat().st_size,"sha256":sha(path)}

def verify_package(parts, snapshot):
    """Restore the single gzip stream in bounded memory and verify SQL identity."""
    expected_size = snapshot["bytes"]
    expected_digest = snapshot["sha256"]
    if type(expected_size) is not int or expected_size < 1 or not parts:
        raise ValueError("invalid SQL restoration bounds")
    decoder = zlib.decompressobj(16 + zlib.MAX_WBITS)
    digest = hashlib.sha256()
    size = 0
    block = 1024 * 1024
    for i, part in enumerate(parts):
        if (part.name != f"fundamentals.sqlite.gz.part-{i:03d}"
                or part.is_symlink() or not part.is_file()
                or not 1 <= part.stat().st_size <= PART_BYTES):
            raise ValueError("invalid SQL part sequence")
        with part.open("rb") as stream:
            while chunk := stream.read(block):
                while chunk:
                    if decoder.eof:
                        raise ValueError("trailing compressed SQL bytes")
                    try:
                        restored = decoder.decompress(chunk, block)
                    except zlib.error as exc:
                        raise ValueError("invalid compressed SQL stream") from exc
                    size += len(restored)
                    if size > expected_size:
                        raise ValueError("restored SQL exceeds pinned size")
                    digest.update(restored)
                    if decoder.unused_data:
                        raise ValueError("trailing compressed SQL bytes")
                    chunk = decoder.unconsumed_tail
    if not decoder.eof or size != expected_size or digest.hexdigest() != expected_digest:
        raise ValueError("restored SQL differs from pinned snapshot")
    return {"bytes": size, "sha256": digest.hexdigest()}


def package(db_dir, output, pin):
    snapshot=json.loads((db_dir/"current.json").read_text())
    name=snapshot["database"]
    digest=snapshot["sha256"]
    if name!="fundamentals-"+digest+".sqlite" or not re.fullmatch("[0-9a-f]{64}",digest):
        raise ValueError("invalid snapshot identity")
    db=db_dir/name
    if db.stat().st_size!=snapshot["bytes"] or sha(db)!=digest:
        raise ValueError("snapshot byte identity differs")
    if not re.fullmatch("[0-9a-f]{64}",pin):
        raise ValueError("invalid pinned input")
    # One compressed stream split into bounded chunks; the DB is not duplicated in Git.
    subprocess.run(["bash","-o","pipefail","-c",
        'gzip -n -1 -c "$1" | split -b 512M -d -a 3 - "$2"',"package",str(db),str(output/"fundamentals.sqlite.gz.part-")],check=True)
    parts=sorted(output.glob("fundamentals.sqlite.gz.part-*"))
    if not parts or any(p.stat().st_size<1 or p.stat().st_size>PART_BYTES for p in parts):
        raise RuntimeError("invalid database release part inventory")
    # Verify the actual compressed parts, not only the input database or part hashes.
    verify_package(parts, snapshot)
    tag="fundamentals-sql-"+digest[:24]
    identity={k:v for k,v in snapshot.items() if k not in ("published_at","previous_database")}
    manifest={"schema_version":1,"tag":tag,"database":identity,"source_input_fingerprint":pin,
              "parts":[metadata(p) for p in parts],"compression":"single gzip stream; concatenate parts in manifest order",
              "scope":"Normalized public SEC financial facts, issuer identities and available financial statement data. No holdings."}
    (output/"database-manifest.json").write_text(json.dumps(manifest,sort_keys=True,separators=(",",":"))+"\n")
    (output/"README.txt").write_text(
        "Download every numbered part in manifest order. Verify SHA-256 for each part, then run:\n"
        "cat fundamentals.sqlite.gz.part-* | gzip -dc > fundamentals.sqlite\n"
        "sha256sum fundamentals.sqlite\n"
        "Compare the result with database.sha256 in database-manifest.json. Open SQLite read-only.\n")
    return manifest

def verify_remote_assets(tag, folder, state):
    """Require exact remote SHA256 evidence, never size-only acceptance."""
    expected = {p.name: metadata(p) for p in folder.iterdir()}
    assets = state["assets"]
    actual = {a["name"]: a for a in assets}
    if (len(actual) != len(assets) or set(expected) != set(actual)
            or any(actual[k]["size"] != v["bytes"] for k, v in expected.items())):
        raise RuntimeError("release asset inventory mismatch")
    for k, v in expected.items():
        asset = actual[k]
        reported = asset.get("digest")
        if reported is not None and reported != "":
            if reported != "sha256:" + v["sha256"]:
                raise RuntimeError("release digest mismatch for " + k)
        else:
            # Older gh/API versions omit digest. Read one part at a time
            # and hash in bounded memory. No second complete SQL copy.
            with tempfile.TemporaryDirectory() as directory:
                remote = pathlib.Path(directory) / k
                run("gh", "release", "download", tag, "--pattern", k,
                    "--output", str(remote))
                if (not remote.is_file() or remote.is_symlink()
                        or remote.stat().st_size != v["bytes"]
                        or sha(remote) != v["sha256"]):
                    raise RuntimeError("remote release bytes mismatch for " + k)


def verify_remote_manifest(tag, folder):
    with tempfile.TemporaryDirectory() as directory:
        remote = pathlib.Path(directory) / "manifest.json"
        run("gh", "release", "download", tag, "--pattern",
            "database-manifest.json", "--output", str(remote))
        if remote.read_bytes() != (folder / "database-manifest.json").read_bytes():
            raise RuntimeError("published manifest readback differs")


def publish(folder, manifest):
    tag=manifest["tag"]
    check=subprocess.run(["gh","release","view",tag],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    if check.returncode:
        run("gh","release","create",tag,"--target",manifest["database"]["source_revision"],"--draft",
            "--title","Capital Signal normalized fundamentals "+tag,
            "--notes","Immutable normalized public SEC financial database; split compressed SQLite and verified manifest. No holdings.")
    state=json.loads(run("gh","release","view",tag,"--json","isDraft,assets"))
    if state["isDraft"]:
        run("gh","release","upload",tag,*[str(p) for p in sorted(folder.iterdir())],"--clobber")
    state=json.loads(run("gh","release","view",tag,"--json","isDraft,assets"))
    # Each local part has passed full ordered-stream restoration.
    # A matching remote SHA256 for every part proves identical bytes.
    phase = "draft_verification" if state["isDraft"] else "existing_release_verification"
    try:
        verify_remote_assets(tag, folder, state)
        verify_remote_manifest(tag, folder)
        if state["isDraft"]:
            # The edit request itself can fail after the server changed the
            # state. Treat every failure from this point as ambiguous until
            # an exclusive recovery verifies the exact tag and asset bytes.
            phase = "promotion_requested"
            run("gh","release","edit",tag,"--draft=false","--latest=false")
            phase = "post_promotion_verification"
            published = json.loads(run("gh","release","view",tag,"--json","isDraft,assets"))
            if published["isDraft"]:
                raise RuntimeError("database release remains draft")
            # Asset ID and update timestamp are not byte identity. When the
            # provider omits SHA256, re-download even an unchanged ID.
            verify_remote_assets(tag, folder, published)
            verify_remote_manifest(tag, folder)
    except Exception:
        # A published or ambiguously promoted tag is not safe to modify
        # automatically. Keep the previous site pointer and record only
        # scalar recovery evidence in the existing job log; never log
        # exception content, asset payloads or credentials.
        if phase != "draft_verification":
            print("FUNDAMENTALS_SQL_RELEASE_HOLD " + json.dumps({
                "tag": tag, "phase": phase, "publication_allowed": False,
                "projection_pointer_advanced": False,
                "recovery": "exclusive exact-tag readback; no automatic retag, clobber or delete"
            }, sort_keys=True), flush=True)
        raise
    return "https://github.com/cstrohwork/aibank/releases/tag/"+tag

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--database-dir",type=pathlib.Path,required=True)
    parser.add_argument("--projection",type=pathlib.Path,required=True)
    parser.add_argument("--pin",required=True)
    args=parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="fundamentals-sql-release-") as directory:
        folder=pathlib.Path(directory)
        manifest=package(args.database_dir,folder,args.pin)
        path=args.projection/"manifest.json"
        index=json.loads(path.read_text())
        if index["generation"]["sha256"]!=manifest["database"]["sha256"] or index["source_input_fingerprint"]!=args.pin:
            raise RuntimeError("projection and database generations differ")
        url=publish(folder,manifest)
        index["database_release"]={"tag":manifest["tag"],"url":url,
            "manifest_url":url.replace("/tag/","/download/")+"/database-manifest.json",
            "sha256":manifest["database"]["sha256"],"bytes":manifest["database"]["bytes"],
            "compressed_bytes":sum(p["bytes"] for p in manifest["parts"]),"part_count":len(manifest["parts"])}
        path.write_text(json.dumps(index,sort_keys=True,separators=(",",":"),allow_nan=False)+"\n")
        print("FUNDAMENTALS_DURABLE_DATABASE_RELEASE",json.dumps(index["database_release"]),flush=True)
if __name__=="__main__":
    main()
