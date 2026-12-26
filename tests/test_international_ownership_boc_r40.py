import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import international_ownership_boc_r40 as b

def html_fixture():
    rows=b.REFERENCE.strip().splitlines(); off=0
    out=["<html>"]
    for label,(width,n,total,repo,clock,kind,issuer) in b.SPECS.items():
        header=["Maturity"] + ([] if kind=="treasury_bill" else ["Coupon rate"])+["ISIN (International Securities Identification Number)","Par value"]+([] if repo is None else ["Of which on repo/loan"])
        out.extend([f"<h3>{label}</h3>",f"<p>As of date: June 30, 2026, {clock} (ET)</p>","<table><tr>"+"".join(f"<th>{x}</th>" for x in header)+"</tr>"])
        for line in rows[off:off+n]:
            cells=line.split()
            if kind=="treasury_bill": cells.append("")
            cells=["" if x=="-" else x for x in cells]
            out.append("<tr>"+"".join(f"<td>{x}</td>" for x in cells)+"</tr>")
        off+=n
        before=2 if kind=="treasury_bill" else 3
        out.append(f'<tr><td colspan="{before}"></td><td>{total:,}</td>'+ (f"<td>{repo:,}</td>" if repo is not None else "")+"</tr></table>")
    return ("".join(out)+"</html>").encode()

class TestBoC(unittest.TestCase):
    def test_scope_validation_and_idempotent_stage(self):
        parsed=b.parse_html(html_fixture())
        self.assertEqual([len(t["rows"]) for t in parsed],[18,27,7])
        ex={"source":b.SOURCE,"source_url":b.URL,"http_response_sha256":hashlib.sha256(html_fixture()).hexdigest(),
            "retrieved_at":"2026-12-26T00:00:00+00:00","tables":parsed,"frequency":"monthly_archive_month_end_settlement_snapshot",
            "currency_basis":"source table par value header has no explicit currency unit","license":{"attribution":b.ATTRIBUTION},
            "source_extract_kind":"synthetic parser test only"}
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            dest=b.stage(b.dump(ex),root)
            self.assertEqual(dest,b.stage(b.dump(ex),root))
            manifest=json.loads((dest/"manifest.json").read_text())
            self.assertEqual(manifest["counts"],{"source_documents":1,"entities":1,"positions":52,"securities":52,"quarantined":0})
            for name, meta in manifest["files"].items():
                self.assertEqual(hashlib.sha256((dest/name).read_bytes()).hexdigest(),meta["sha256"])
            positions=[json.loads(l) for l in (dest/"positions.jsonl").read_text().splitlines()]
            self.assertEqual(len({p["reported_isin"] for p in positions}),52)
            self.assertTrue(all(p[k] is None for p in positions for k in ("trade_date","effective_or_transaction_date","original_public_filing_date","latest_position_specific_amendment_date","native_currency","par_currency","shares","market_value")))
            self.assertEqual(sum(p["source_as_of_time_et"]=="06:15" for p in positions),7)
            self.assertEqual(sum(p["reported_repo_loan_par_subset"] is not None for p in positions),7)
    def test_tampering_or_wrong_date_fails_closed(self):
        for old,new in [(b"590000000",b"590000001"),(b"CA1350Z7EQ39",b"CA1350Z7ES94"),(b"06:15",b"06:00")]:
            with self.assertRaises(b.StageError): b.parse_html(html_fixture().replace(old,new,1))
    def test_permissions_without_terms_fails_closed(self):
        with self.assertRaises(b.StageError): b.check_terms(b"<html>Permission unknown</html>")
if __name__=="__main__": unittest.main()
