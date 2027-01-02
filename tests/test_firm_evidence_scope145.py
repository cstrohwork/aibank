"""Run with Scope144's five inputs followed by SOURCE_ZIP PHYSICAL_ZIP NEW_PRIVATE_DIR."""
import gzip
import json
from pathlib import Path
import sys
import time
import unittest
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import firm_reciprocal_scope144 as firm

check = unittest.TestCase()
root, anchor, bridge, official, watch, packet, physical, output = sys.argv[1:]
start = time.perf_counter()
projection, batch = firm.prepare(root, anchor, bridge, official, watch, packet)
check.assertTrue(batch["zip_read_here"] and batch["raw_replayed_here"])
result = firm.verify_review(physical, batch)
elapsed = time.perf_counter() - start
check.assertEqual(firm.digest(projection), firm.PROJECTION)
check.assertFalse(result["release_authorized"])
check.assertEqual(result["scopes"], 340)
check.assertRaisesRegex(ValueError, "input digest", firm.prepare, root, anchor, bridge, official, watch, physical)
check.assertRaisesRegex(ValueError, "input digest", firm.verify_review, packet, batch)
with ZipFile(packet) as archive:
    packed = archive.read(firm.RAW_MEMBER)
raw = gzip.decompress(packed)
pin = firm.digest(raw)
check.assertEqual(pin, batch["disclosure_inputs"][0]["raw_filing_sha256"])
check.assertNotEqual(pin, firm.digest(packed))
check.assertRaisesRegex(ValueError, "packed digest", firm.unpack_checked, packed, pin, pin)
check.assertRaisesRegex(ValueError, "decoded digest", firm.unpack_checked, packed, firm.PACKED, firm.PACKED)
check.assertRaisesRegex(ValueError, "gzip required", firm.unpack_checked, raw, pin, pin)
corrupt = packed[:-8] + bytes([packed[-8]^1]) + packed[-7:]
check.assertRaisesRegex(ValueError, "invalid gzip", firm.unpack_checked, corrupt, firm.digest(corrupt), pin)
check.assertRaisesRegex(ValueError, "packed digest", firm.unpack_checked, gzip.compress(raw, 1, mtime=0),
                        firm.PACKED, pin)
modified = dict(batch, disclosure_inputs=[dict(r, first_public_filed_on="2026-11-06")
                                          for r in batch["disclosure_inputs"]])
check.assertRaisesRegex(ValueError, "physical witness", firm.verify_review, physical, modified)
scope = ("reporter_id", firm.REPORTER)


def page(rows):
    doc = dict(lane="firm", report_date=firm.PERIOD, database_sha256=firm.CHECKPOINT,
               generation=firm.REVIEW, positions=rows, next=None)
    return [(doc,firm.exported(rows),firm.CHECKPOINT,None)]


def probe(rows):
    return firm.compare(batch, scope, page(rows), firm.CHECKPOINT, firm.REVIEW, review=True)


for rows in (batch["before"],batch["after_expected"]):
    check.assertRaisesRegex(ValueError, "bounded positions", probe, rows)
rows = [dict(row, sec_accepted_at=firm.ACCEPTED) for row in batch["before"]]
check.assertEqual(probe(rows),249)
check.assertRaisesRegex(ValueError, "review phase", firm.compare, batch, scope,
                        page(batch["after_expected"]), firm.CHECKPOINT, firm.REVIEW)
for n in batch["denied"]:
    check.assertRaisesRegex(ValueError, "denied accession", probe,
                            [dict(rows[0], accession=n["accession"], source_row=n["source_row"]), *rows[1:]])
dest = Path(output)
dest.mkdir(mode=0o700)
out = dest / "review.json"
with out.open("xb") as fh:
    fh.write(firm.compact(result)+b"\n")
check.assertEqual(json.loads(out.read_bytes()), result)
print(json.dumps(dict(elapsed=elapsed, denials=len(batch["denied"]), scopes=result["scopes"],
                      pages=len(result["reporter_pages"]), sha256=firm.digest(out.read_bytes()),
                      size=out.stat().st_size, admitted=0)))
