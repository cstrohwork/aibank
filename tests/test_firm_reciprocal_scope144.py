"""Run from project root with MAIN ANCHOR BRIDGE WINDOW WATCH NEW_PRIVATE_DIR [RETAINED_ZIP]."""
import json
import sys
import time
import unittest
from pathlib import Path
from base64 import urlsafe_b64encode

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from firm_reciprocal_scope144 import (ACCESSION, DENY, REPORTER, PERIOD, compact, compare,
                                     digest, exported, prepare, scopes)

check = unittest.TestCase()
root, anchor, bridge, window, watch, output, *optional = sys.argv[1:]
start = time.perf_counter()
projection, batch = prepare(root, anchor, bridge, window, watch, *optional)
elapsed = time.perf_counter()-start
positive = batch["after_expected"]
check.assertEqual([r["source_row"] for r in positive if r["security_id"] in {
    "cusip:037833100", "cusip:49271V100", "cusip:67066G104", "cusip:78409V104"}], [18, 137, 164, 187])
check.assertEqual(len(scopes(batch)), 340)
check.assertEqual(len(set(r["source_row"] for r in positive)), 249)
check.assertEqual(len(batch["denied"]), 137)
check.assertFalse(batch["approved"])
reporter = ("reporter_id", REPORTER)
# Test-only envelope. This digest is never used as evidence of a checkpoint.
fixture = digest(b"fixture only")
generation = "offline-test"


def page(rows, pin=fixture, token=None):
    doc = dict(lane="firm", report_date=PERIOD, database_sha256=pin, generation=generation,
               positions=rows, next=token)
    return doc, exported(rows), pin, token


def test(scope, pages, pin=fixture, before=False):
    return compare(batch, scope, pages, pin, generation, before=before)


for before in (True, False):
    rows = batch["before"] if before else positive
    pin = batch["parent"] if before else fixture
    counts = []
    for scope in scopes(batch):
        field, value = scope
        group = [r for r in rows if r[field] == value]
        counts.append(test(scope, [page(group, pin)], pin, before))
    check.assertEqual(counts[:2], [249, 0])
    check.assertEqual(sum(counts[2:]), 249)
last = positive[49]
cursor = urlsafe_b64encode(compact(["firm", fixture, *reporter, PERIOD, last["security_id"],
                                    ACCESSION, last["source_row"]])).decode().rstrip("=")
head = page(positive[:50], token=cursor)
tail = page(positive[50:])
check.assertEqual(test(reporter, [head, tail]), 249)
for pages in ([head], [head, page(positive[49:])], [head, page(positive[51:])],
              [head, page(positive[50:], batch["parent"])], [page(batch["before"])],
              [page(positive, token=cursor)], [page(positive[::-1])]):
    check.assertRaises(ValueError, test, reporter, pages)
valid = page(positive)
for key, value in [("sec_accepted_at", "2026-11-05T18:01:34Z"), ("native_currency", "USD"),
                   ("position_first_public_filed_on", None), ("position_latest_public_update_on", "2026-11-06"),
                   ("report_date", "2025-09-30"), ("quantity", "0"), ("source_row", True)]:
    check.assertRaises(ValueError, test, reporter, [page([dict(positive[0], **{key:value}), *positive[1:]])])
for change in ({"lane":"fund"}, {"generation":"other"}, {"next":"invalid"}):
    check.assertRaises(ValueError, test, reporter, [(dict(valid[0], **change), *valid[1:])])
denials = 0
for n in [*batch["denied"], dict(batch["denied"][0], source_row=138)]:
    contaminated = dict(positive[0], accession=DENY, source_row=n["source_row"],
                        reporter_id=n["reporter_id"], security_id=n["security_id"],
                        report_date=n["portfolio"], filing_date=n["filing_date"])
    for scope in (("security_id", n["security_id"]), ("reporter_id", n["reporter_id"])):
        with check.assertRaisesRegex(ValueError, "denied accession"):
            test(scope, [page([contaminated])])
        empty = page([])
        with check.assertRaisesRegex(ValueError, "CSV parity"):
            test(scope, [(empty[0], exported([contaminated]), *empty[2:])])
        denials += 2
check.assertEqual(denials, 552)
dest = Path(output)
dest.mkdir(mode=0o700)


def save(name, raw):
    path = dest / name
    with path.open("xb") as fh:
        fh.write(raw)
    check.assertEqual(path.read_bytes(), raw)
    return [len(raw), digest(raw)]


print(json.dumps(dict(elapsed=elapsed, denials=denials, scopes=len(scopes(batch)),
                      projection=save("projection.csv", projection),
                      expected=save("expected.csv", exported(positive)),
                      batch=save("comparison.json", compact(batch)+b"\n"),
                      zip_read=batch["zip_read_here"], admitted=batch["admitted"])))
