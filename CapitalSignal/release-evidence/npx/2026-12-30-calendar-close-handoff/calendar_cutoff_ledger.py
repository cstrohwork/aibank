"""Calendar 2026 N-PX source-metadata reconciliation, not release acceptance.

No network, SEC acquisition, runner dispatch, SQL writes or production changes.
Use already retained exact Git bytes; verify both independently reviewed manifests.
"""
import argparse
import collections
import datetime as dt
import gc
import gzip
import hashlib
import io
import json
import os
from pathlib import Path
import re
import subprocess

YEAR = 2026
ET_END_UTC = dt.datetime(2027, 1, 1, 5, tzinfo=dt.timezone.utc)
ARCH = "archive_state.json.gz"
PARTS = tuple(f"catalogue/2026Q{q}.json.gz" for q in (3, 1, 2, 4))
FILES = (ARCH, *PARTS)
FORMS = ("N-PX", "N-PX/A")
HEX40 = re.compile(r"[0-9a-f]{40}\Z")
HEX64 = re.compile(r"[0-9a-f]{64}\Z")
ACC = re.compile(r"[0-9]{10}-[0-9]{2}-[0-9]{6}\Z")
ROOT = "CapitalSignal/data/history/"
MAX_GZIP = 24_000_000
MAX_EXPANDED = 350_000_000


def require(ok, msg):
    if not ok:
        raise ValueError(msg)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def packed(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=True,
                      allow_nan=False).encode()


def digest(obj):
    return sha(packed(obj))


def git_blob(raw):
    return hashlib.sha1(b"blob " + str(len(raw)).encode() + b"\0" + raw).hexdigest()


def no_duplicate_keys(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, "duplicate JSON key: " + str(key))
        result[key] = value
    return result


def read_json(raw):
    return json.loads(raw, object_pairs_hook=no_duplicate_keys)


def utc(value):
    require(isinstance(value, str) and value.endswith("Z"), "UTC Z timestamp required")
    t = dt.datetime.fromisoformat(value[:-1] + "+00:00")
    require(t.utcoffset() == dt.timedelta(0), "UTC required")
    return t


def hexstr(value, pattern):
    return isinstance(value, str) and bool(pattern.fullmatch(value))


def validate_manifest(m):
    require(isinstance(m, dict) and m.get("schema") == "npx-cutoff-input-v1", "manifest schema")
    require(hexstr(m.get("main_commit"), HEX40), "exact main commit required")
    utc(m.get("observed_utc"))
    require(isinstance(m.get("source_review_url"), str) and
            m["source_review_url"].startswith("https://github.com/cstrohwork/aibank/"),
            "review provenance required (not verified by this tool)")
    pins = m.get("pins")
    require(isinstance(pins, dict) and set(pins) == set(FILES), "all five exact paths required")
    for path, p in pins.items():
        require(isinstance(p, dict) and hexstr(p.get("git_blob"), HEX40) and
                type(p.get("compressed_bytes")) is int and
                0 < p["compressed_bytes"] <= MAX_GZIP and
                ("sha256" not in p or hexstr(p["sha256"], HEX64)),
                "invalid pin " + path)
    return m


class Reader:
    """Reads retained objects by SHA; shared input blobs parsed once.
    When a local Git repo is supplied, also verify the exact commit tree binding.
    A reviewed manifest alone cannot prove that its stated commit contained a blob.
    """
    def __init__(self, cache, repo=None):
        self.cache = Path(cache) if cache else None
        self.repo = Path(repo) if repo else None
        self.memo = {}
        self.env = dict(os.environ, GIT_NO_LAZY_FETCH="1", GIT_TERMINAL_PROMPT="0",
                        GIT_OPTIONAL_LOCKS="0")

    def git(self, args, limit):
        cmd = ["git", "--no-replace-objects", "-C", str(self.repo),
               "-c", "core.hooksPath=/dev/null", "-c", "protocol.allow=never", *args]
        # cat-file blob output is bounded by a preceding size check and reviewed pin.
        result = subprocess.run(cmd, capture_output=True, timeout=45, env=self.env, check=True)
        require(len(result.stdout) <= limit, "git output bound exceeded")
        return result.stdout

    def verify_tree(self, m):
        if self.repo is None:
            return False
        commit = m["main_commit"]
        require(self.git(["cat-file", "-t", commit], 16).strip() == b"commit", "not a commit")
        for path, p in m["pins"].items():
            entry = self.git(["ls-tree", "-z", commit, "--", ROOT + path], 512)
            expected = f"100644 blob {p['git_blob']}\t{ROOT + path}\0".encode()
            require(entry == expected, "local commit tree mismatch " + path)
        return True

    def load(self, path, pin):
        key = (path, pin["git_blob"], pin["compressed_bytes"])
        if key in self.memo:
            rows, info = self.memo[key]
            require("sha256" not in pin or pin["sha256"] == info["sha256"],
                    "conflicting SHA-256 for reused blob")
            return rows, info
        n, blob = pin["compressed_bytes"], pin["git_blob"]
        file = self.cache / (blob + ".gz") if self.cache else None
        if file is not None and file.is_file():
            with file.open("rb") as f:
                raw = f.read(n + 1)
        elif self.repo is not None:
            require(self.git(["cat-file", "-t", blob], 16).strip() == b"blob", "not a blob")
            require(int(self.git(["cat-file", "-s", blob], 32).strip()) == n,
                    "local object size mismatch")
            raw = self.git(["cat-file", "blob", blob], n)
        else:
            raise FileNotFoundError("retained blob missing: " + blob)
        require(len(raw) == n and git_blob(raw) == blob, "Git bytes mismatch " + path)
        strong = sha(raw)
        require("sha256" not in pin or pin["sha256"] == strong, "SHA-256 mismatch " + path)
        with gzip.GzipFile(fileobj=io.BytesIO(raw)) as f:
            data = f.read(MAX_EXPANDED + 1)
        require(len(data) <= MAX_EXPANDED, "expanded limit " + path)
        obj = read_json(data)
        rows, statistics = extract(path, obj)
        info = dict(statistics, path=path, git_blob=blob, compressed_bytes=n,
                    sha256=strong, uncompressed_bytes=len(data))
        del raw, data, obj
        gc.collect()
        self.memo[key] = (rows, info)
        return rows, info


def source_ref(row):
    # Literal source path only: never infer archive materialization from a catalogue URL.
    return {k: row[k] for k in ("source", "source_path", "archive_path", "raw_path",
                                 "tar_path", "member", "filename") if k in row}


def extract(path, obj):
    archive = path == ARCH
    require(isinstance(obj, dict if archive else list), "unexpected input structure " + path)
    result = collections.defaultdict(list)
    for key, x in (obj.items() if archive else enumerate(obj)):
        require(isinstance(x, dict), "non-object input row")
        if x.get("form") not in FORMS:
            continue
        date = x.get("filing_date")
        require(isinstance(date, str), "missing N-PX filing date")
        parsed = dt.date.fromisoformat(date)
        require(date == parsed.isoformat(), "noncanonical filing date")
        if parsed.year != YEAR:
            # A quarter catalogue purporting to cover calendar 2026 cannot hide a target
            # with another filing year. Fail closed; an archive naturally spans years.
            require(archive, "out-of-year N-PX in 2026 quarter catalogue")
            continue
        acc = x.get("accession")
        require(isinstance(acc, str) and bool(ACC.fullmatch(acc)), "invalid target accession")
        require(not archive or key == acc, "archive accession key mismatch")
        cik = str(x.get("cik", ""))
        require(cik.isascii() and cik.isdecimal() and 0 < len(cik) <= 10 and
                int(cik) > 0, "invalid target CIK")
        quarter = (parsed.month - 1) // 3 + 1
        row = {
            "cik": cik.zfill(10), "form": x["form"], "filing_date": date,
            "file": path, "metadata_sha256": digest(x), "source_ref": source_ref(x),
            "quarter_mismatch": not archive and path != f"catalogue/2026Q{quarter}.json.gz",
        }
        if archive:
            row.update(source_sha256=x.get("sha256"), raw_bytes=x.get("raw_bytes"),
                       status=x.get("status"))
        result[acc].append(row)
    return dict(result), {"all_records": len(obj), "target_records": sum(map(len, result.values())),
                          "distinct_target_accessions": len(result)}


def identity(row):
    return (row["cik"], row["form"], row["filing_date"])


def is_pin(r):
    return (r.get("status") == "archived" and hexstr(r.get("source_sha256"), HEX64) and
            type(r.get("raw_bytes")) is int and r["raw_bytes"] > 0)


def contents(r):
    return (r.get("source_sha256"), r.get("raw_bytes"))


def compact(rows):
    # Preserve multiplicity, all conflicting locations and literal source provenance.
    return sorted(rows, key=packed)


def snapshot(reader, m):
    verified = reader.verify_tree(m)
    cat = collections.defaultdict(list)
    arch = {}
    inputs = {}
    for path in (*PARTS, ARCH):
        rows, pin = reader.load(path, m["pins"][path])
        inputs[path] = pin
        if path == ARCH:
            arch = rows
        else:
            for acc, records in rows.items():
                cat[acc].extend(records)
    result = {}
    for acc in sorted(set(cat) | set(arch)):
        c, a = compact(cat.get(acc, [])), compact(arch.get(acc, []))
        records = c + a
        conflicts = []
        if len({identity(r) for r in records}) != 1:
            conflicts.append("identity_disagreement")
        if any(r["quarter_mismatch"] for r in c):
            conflicts.append("catalogue_quarter_mismatch")
        if len({packed(r["source_ref"]) for r in c}) > 1:
            conflicts.append("catalogue_source_ref_disagreement")
        if len(a) > 1:
            conflicts.append("duplicate_archive_key")
        pin = bool(len(a) == 1 and is_pin(a[0]))
        state = ("held_conflict" if conflicts else "archive_only_pinned" if pin and not c else
                 "catalogue_and_archive_pinned" if pin else
                 "catalogue_only" if not a else "archive_metadata_unpinned")
        result[acc] = {"catalogue": c, "archive": a, "status": state,
                       "source_pin_in_archive_metadata": pin, "conflicts": conflicts}
    return result, inputs, verified


def summarize(rows):
    known, pinned, clean, missing = sorted(rows), [], [], []
    states = collections.Counter()
    by_q_form, pinned_by_q_form = collections.Counter(), collections.Counter()
    conflict_keys = []
    for acc, item in rows.items():
        states[item["status"]] += 1
        if item["source_pin_in_archive_metadata"]:
            pinned.append(acc)
        else:
            missing.append(acc)
        if item["conflicts"]:
            conflict_keys.append(acc)
            continue
        r = (item["catalogue"] or item["archive"])[0]
        q = (int(r["filing_date"][5:7]) - 1) // 3 + 1
        by_q_form[(q, r["form"])] += 1
        if item["source_pin_in_archive_metadata"]:
            clean.append(acc)
            pinned_by_q_form[(q, r["form"])] += 1
    def nested(counter):
        return {f"Q{q}": {f: counter[q, f] for f in FORMS} for q in range(1, 5)}
    return {
        "known": len(known), "archived_source_metadata_pinned": len(pinned),
        "identity_clean_source_metadata_pinned": len(clean),
        "catalogue_only": sum(not x["archive"] for x in rows.values()),
        "archive_only": sum(not x["catalogue"] for x in rows.values()),
        "not_source_pinned": len(missing), "held_conflicts": len(conflict_keys),
        "state_counts": dict(sorted(states.items())),
        "identity_clean_known_by_quarter_form": nested(by_q_form),
        "identity_clean_pinned_by_quarter_form": nested(pinned_by_q_form),
        "known_accession_roster_sha256": digest(known),
        "archived_pinned_roster_sha256": digest(sorted(pinned)),
        "unarchived_or_unpinned_roster_sha256": digest(sorted(missing)),
        "conflict_roster_sha256": digest(sorted(conflict_keys)),
        "full_ledger_sha256": digest(rows),
    }


def diff(old, new):
    # Full exact key list, not a truncated display sample.
    changes = {}
    for acc in sorted(set(old) | set(new)):
        a, b = old.get(acc), new.get(acc)
        if a == b:
            continue
        reasons = []
        if a is None:
            reasons.append("newly_observed")
        elif b is None:
            reasons.append("no_longer_observed_hold")
        else:
            if bool(a["catalogue"]) != bool(b["catalogue"]):
                reasons.append("catalogue_presence_changed")
            if bool(a["archive"]) != bool(b["archive"]):
                reasons.append("archive_presence_changed")
            ap, bp = a["source_pin_in_archive_metadata"], b["source_pin_in_archive_metadata"]
            if ap != bp:
                reasons.append("new_archive_source_pin" if bp else "archive_source_pin_regression_hold")
            if ap and bp and contents(a["archive"][0]) != contents(b["archive"][0]):
                reasons.append("archive_source_bytes_changed_hold")
            if {identity(r) for r in a["archive"] + a["catalogue"]} != {
                    identity(r) for r in b["archive"] + b["catalogue"]}:
                reasons.append("identity_changed_hold")
            if a["conflicts"] != b["conflicts"]:
                reasons.append("conflict_set_changed_review")
            if not reasons:
                reasons.append("metadata_only_changed")
        if b and b["conflicts"]:
            reasons.append("current_conflict_hold")
        changes[acc] = {"reasons": reasons, "prior": a, "current": b}
    return changes


def compare(reader, old, new):
    validate_manifest(old)
    validate_manifest(new)
    require(utc(old["observed_utc"]) <= utc(new["observed_utc"]), "observation order")
    a, ai, av = snapshot(reader, old)
    b, bi, bv = snapshot(reader, new)
    aa, bb = summarize(a), summarize(b)
    # Optional prior physical archive receipt invariants, independently observed.
    crosscheck = old.get("prior_physical_receipt_summary")
    if crosscheck is not None:
        required = ("known", "archived_source_metadata_pinned", "catalogue_only", "archive_only",
                    "not_source_pinned", "known_accession_roster_sha256",
                    "archived_pinned_roster_sha256", "unarchived_or_unpinned_roster_sha256")
        require(isinstance(crosscheck, dict) and set(crosscheck) == set(required),
                "invalid physical receipt comparison fields")
        require(all(aa[k] == crosscheck[k] for k in required),
                "prior physical receipt count/roster mismatch")
    changes = diff(a, b)
    return {
        "schema": "npx-calendar-cutoff-ledger-v1",
        "calendar_filing_year": YEAR,
        "cutoff_utc": ET_END_UTC.isoformat(),
        "scope": "retained Git source metadata only; not SEC completeness, raw byte replay, parse, or serving",
        "prior_manifest": old, "current_manifest": new,
        "prior_tree_locally_verified": av, "current_tree_locally_verified": bv,
        "prior_physical_receipt_crosscheck": crosscheck is not None,
        "observed_at_or_after_calendar_end": utc(new["observed_utc"]) >= ET_END_UTC,
        "final_shared_sec_intake_independently_verified": False,
        "calendar_close_accepted": False,
        "release_admission_authorized": False,
        "production_writes": False,
        "prior_inputs": ai, "current_inputs": bi, "prior_summary": aa, "current_summary": bb,
        "unique_path_blob_reads": len(reader.memo),
        "changed_accession_count": len(changes),
        "change_reason_counts": dict(sorted(collections.Counter(
            reason for x in changes.values() for reason in x["reasons"]).items())),
        "changes_sha256": digest(changes), "changes": changes,
        "current_full_ledger": b,
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--prior", required=True, type=Path)
    p.add_argument("--current", required=True, type=Path)
    p.add_argument("--cache", type=Path, help="existing retained files named <git_blob>.gz")
    p.add_argument("--repo", type=Path, help="existing complete local Git object store (no fetch)")
    p.add_argument("--output", required=True, type=Path)
    args = p.parse_args()
    require(args.cache or args.repo, "existing local cache or Git required")
    old, new = [read_json(x.read_bytes()) for x in (args.prior, args.current)]
    receipt = compare(Reader(args.cache, args.repo), old, new)
    # Refuse overwriting any evidence or existing candidate.
    with args.output.open("xb") as out:
        out.write(packed(receipt) + b"\n")
        out.flush()
        os.fsync(out.fileno())
    print(json.dumps({"output_sha256": sha(args.output.read_bytes()),
                      "current_summary": receipt["current_summary"],
                      "changed_accessions": receipt["changed_accession_count"],
                      "calendar_close_accepted": False,
                      "release_admission_authorized": False}, sort_keys=True))


if __name__ == "__main__":
    main()
