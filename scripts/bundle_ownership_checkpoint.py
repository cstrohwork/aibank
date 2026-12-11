#!/usr/bin/env python3
"""Package or verify a private ownership checkpoint handoff."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil
from tempfile import TemporaryDirectory
from time import perf_counter

from audit_ownership_shadow import audited_date_evidence, identity_quarantine
from ownership_store import open_store
from restore_ownership_snapshot import restore_snapshot
from stage_ownership_product import validate_checkpoint
from verify_ownership_snapshot import checked_snapshot_file, read_manifest, verify_snapshot


def file_record(path):
    if path.is_symlink() or not path.is_file():
        raise ValueError(f"missing or indirect checkpoint file: {path.name}")
    with path.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    return {"sha256": digest, "bytes": path.stat().st_size}


def validate_evidence(audit, paths):
    if (
        audit.get("schema_version") != 2 or not audit.get("verify_only") or audit.get("failures")
        or audit.get("sample_per_form") is not None or not audit.get("database_sha256")
    ):
        raise ValueError("handoff requires a complete verified checkpoint audit")
    expected = {
        name: audit[field]
        for name, field in (("filing-date-audit.json", "filing_date_audit_sha256"),
                            ("identity-audit.json", "identity_quarantine_audit_sha256"))
        if audit.get(field)
    }
    if set(paths) != set(expected):
        raise ValueError("handoff evidence does not match the checkpoint audit")
    evidence_ref = audit.get("evidence_source_commit", audit["source_commit"])
    if "filing-date-audit.json" in expected:
        audited_date_evidence(paths["filing-date-audit.json"].read_bytes(),
                              expected["filing-date-audit.json"], evidence_ref, audit["quarter"])
    if "identity-audit.json" in expected:
        accessions = identity_quarantine(paths["identity-audit.json"].read_bytes(),
                                         expected["identity-audit.json"], evidence_ref, audit["quarter"])
        if accessions != {row["accession"] for row in audit.get("identity_quarantine", [])}:
            raise ValueError("handoff does not substantiate the recorded quarantine")


def inspect_bundle(bundle, digest):
    if bundle.is_symlink() or not bundle.is_dir():
        raise ValueError("ownership bundle must be a direct directory")
    if not re.fullmatch(r"[0-9a-f]{64}", digest) or file_record(bundle / "bundle.json")["sha256"] != digest:
        raise ValueError("ownership bundle manifest checksum differs")
    manifest = json.loads((bundle / "bundle.json").read_bytes())
    if manifest.get("schema_version") != 1:
        raise ValueError("unsupported ownership bundle manifest")
    snapshot = bundle / "snapshot"
    if snapshot.is_symlink():
        raise ValueError("ownership snapshot directory must be contained in the bundle")
    tables, entries = read_manifest(snapshot, manifest["snapshot_manifest_sha256"])
    audit_path = bundle / "audit.json"
    audit = json.loads(audit_path.read_bytes())
    if (audit["source_commit"], audit["quarter"]) != (manifest["source_commit"], manifest["quarter"]):
        raise ValueError("bundle and audit identify different source checkpoints")
    paths = [bundle / "bundle.json", audit_path, snapshot / "manifest.json"]
    paths.extend(checked_snapshot_file(snapshot, table, entries[table]) for table in tables)
    evidence = {
        name: bundle / name for name in ("filing-date-audit.json", "identity-audit.json")
        if (bundle / name).exists()
    }
    paths.extend(evidence.values())
    actual = {p.relative_to(bundle).as_posix(): file_record(p) for p in paths[1:]}
    if actual != manifest["files"]:
        raise ValueError("ownership bundle file checksum or inventory differs")
    if {p for p in bundle.rglob("*") if not p.is_dir() or p.is_symlink()} != set(paths):
        raise ValueError("unexpected files in the ownership bundle")
    validate_evidence(audit, evidence)
    return {"source_commit": manifest["source_commit"], "quarter": manifest["quarter"],
            "snapshot_manifest_sha256": manifest["snapshot_manifest_sha256"],
            "files": len(actual), "bytes": sum(x["bytes"] for x in actual.values())}


def package(db, snapshot, audit_path, evidence, destination):
    if destination.exists() or destination.is_symlink():
        raise FileExistsError(destination)
    audit = json.loads(audit_path.read_bytes())
    validate_checkpoint(db, audit)
    validate_evidence(audit, evidence)
    tables = verify_snapshot(db, snapshot)
    sources = {"audit.json": audit_path, "snapshot/manifest.json": snapshot / "manifest.json", **evidence}
    sources.update({f"snapshot/{table}.parquet": snapshot / f"{table}.parquet" for table in tables})
    entries = {name: file_record(source) for name, source in sources.items()}
    manifest = {
        "schema_version": 1, "source_commit": audit["source_commit"], "quarter": audit["quarter"],
        "snapshot_manifest_sha256": entries["snapshot/manifest.json"]["sha256"], "files": entries,
    }
    payload = (json.dumps(manifest, indent=2, sort_keys=True) + "\n").encode()
    digest = hashlib.sha256(payload).hexdigest()
    with TemporaryDirectory(prefix=".ownership-bundle-", dir=destination.parent) as temporary:
        staged = Path(temporary) / "bundle"
        (staged / "snapshot").mkdir(parents=True)
        for name, source in sources.items():
            shutil.copyfile(source, staged / name)
        (staged / "bundle.json").write_bytes(payload)
        result = inspect_bundle(staged, digest)
        staged.chmod(0o700)
        staged.rename(destination)
    return dict(result, bundle_manifest_sha256=digest)


def restore_bundle(bundle, destination, digest, reserve_free_bytes=0):
    if reserve_free_bytes < 0:
        raise ValueError("minimum remaining space cannot be negative")
    if destination.exists() or destination.is_symlink():
        raise FileExistsError(destination)
    free_before = shutil.disk_usage(destination.parent).free
    if free_before < reserve_free_bytes:
        raise ValueError("destination filesystem already has less free space than the requested reserve")
    started = perf_counter()
    evidence = inspect_bundle(bundle, digest)
    with TemporaryDirectory(prefix=".ownership-receive-", dir=destination.parent) as temporary:
        staged = Path(temporary) / "candidate.duckdb"
        tables = restore_snapshot(bundle / "snapshot", staged, evidence["snapshot_manifest_sha256"])
        # Check the complete received set again before making the candidate visible.
        inspect_bundle(bundle, digest)
        database = file_record(staged)
        free_after = shutil.disk_usage(destination.parent).free
        if free_after < reserve_free_bytes:
            raise ValueError("retaining the restored database would leave less free space than the requested reserve")
        destination.hardlink_to(staged)
    return {
        **evidence,
        "bundle_manifest_sha256": digest,
        "restored_database": database,
        "tables": tables,
        "storage": {
            "free_bytes_before_restore": free_before,
            "free_bytes_with_restored_database": free_after,
            "requested_reserve_free_bytes": reserve_free_bytes,
        },
        "elapsed_seconds": round(perf_counter() - started, 3),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="mode", required=True)
    create = sub.add_parser("package")
    for name in ("database", "snapshot", "audit", "destination"):
        create.add_argument(name, type=Path)
    create.add_argument("--filing-date-audit", type=Path)
    create.add_argument("--identity-audit", type=Path)
    verify = sub.add_parser("verify")
    verify.add_argument("bundle", type=Path)
    verify.add_argument("--bundle-sha256", required=True)
    restore = sub.add_parser("restore")
    restore.add_argument("bundle", type=Path)
    restore.add_argument("destination", type=Path)
    restore.add_argument("--bundle-sha256", required=True)
    restore.add_argument("--reserve-free-bytes", type=int, default=0,
                         help="minimum remaining free space on the destination filesystem")
    args = parser.parse_args()
    if args.mode == "verify":
        result = inspect_bundle(args.bundle, args.bundle_sha256)
    elif args.mode == "restore":
        try:
            result = restore_bundle(args.bundle, args.destination, args.bundle_sha256, args.reserve_free_bytes)
        except (OSError, ValueError) as error:
            parser.error(str(error))
    else:
        evidence = {
            name: path for name, path in (("filing-date-audit.json", args.filing_date_audit),
                                          ("identity-audit.json", args.identity_audit))
            if path is not None
        }
        with open_store(args.database, read_only=True) as db:
            result = package(db, args.snapshot, args.audit, evidence, args.destination)
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
