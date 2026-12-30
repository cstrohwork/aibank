import json
import os
from pathlib import Path
import sys
import unittest
from tempfile import TemporaryDirectory

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import prepare_us_fundamental_sourcebind_scope86 as s

RECEIPT = Path(__file__).resolve().parents[1]/"validation/2026-12-30-us-sourcebind-scope86.json"


class SourceBind(unittest.TestCase):
    def test_unsupported(self):
        for lexical in ("1,23", "Infinity", "(25)", "1,020", "1e7"):
            with self.assertRaises(ValueError):
                s.amount(s.et.fromstring(f"<n>{lexical}</n>"))

    def test_scale_and_sign(self):
        n = s.et.fromstring('<n xmlns:ixt="http://www.xbrl.org/inlineXBRL/transformation/2020-02-12" '
                            'scale="3" sign="-" format="ixt:num-dot-decimal">52,911</n>')
        self.assertEqual(s.amount(n), -52911000)
        n.set("format","ixt:unknown")
        with self.assertRaises(ValueError):
            s.amount(n)

    def test_nested(self):
        n = s.et.fromstring('<n xmlns:us-gaap="http://fasb.org/us-gaap/2026" '
                            'name="us-gaap:EarningsPerShareBasic" sign="-">'
                            '<n name="us-gaap:EarningsPerShareDiluted" sign="-">0.06</n></n>')
        self.assertEqual(str(s.amount(n)), "-0.06")
        n[0].set("scale","3")
        with self.assertRaises(ValueError):
            s.amount(n)

    def test_unit(self):
        u = s.et.fromstring('<unit xmlns="http://www.xbrl.org/2003/instance" '
                            'xmlns:i="http://www.xbrl.org/2003/iso4217"><measure>i:USD</measure></unit>')
        self.assertTrue(s.unit_ok(u,"USD"))
        self.assertFalse(s.unit_ok(u,"USD/shares"))
        u[0].text = "i:EUR"
        self.assertFalse(s.unit_ok(u,"USD"))

    def test_context(self):
        ctx = s.et.fromstring('<context xmlns="http://www.xbrl.org/2003/instance">'
                              '<entity><identifier scheme="http://www.sec.gov/CIK">7</identifier>'
                              '</entity><period><startDate>2026-07-01</startDate>'
                              '<endDate>2026-09-30</endDate></period></context>')
        t = dict(start="2026-07-01", end="2026-09-30")
        self.assertTrue(s.matches(ctx,"7",t))
        self.assertFalse(s.matches(ctx,"8",t))
        self.assertFalse(s.matches(ctx,"7",dict(t,start="2026-01-01")))
        s.et.SubElement(ctx[0],s.X+"segment")
        self.assertFalse(s.matches(ctx,"7",t))

    def test_untrusted_receipt(self):
        with TemporaryDirectory() as tmp:
            (Path(tmp)/"receipt.json").write_bytes(b"{}")
            with self.assertRaisesRegex(ValueError,"pack receipt"):
                s.pack_at(Path(tmp))

    @unittest.skipUnless(os.getenv("SCOPE86_PACK") and os.getenv("SCOPE86_TAR"),"retained private inputs")
    def test_exact_originals(self):
        pack, tar = Path(os.environ["SCOPE86_PACK"]),Path(os.environ["SCOPE86_TAR"])
        receipt, proof = s.build(pack,shard=tar)
        self.assertEqual(receipt,RECEIPT.read_bytes())
        self.assertEqual(json.loads(receipt)["occurrences"],104)
        data = s.pack_at(pack)
        self.assertEqual(set(json.loads(proof)["bindings"]),{s.sha(s.encode(m)) for m in data["metrics"]})
        blobs = s.members(data["sources"],tar,None)
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            for cik,b in blobs.items():
                ref = data["sources"][cik]
                path = folder/(ref["source"]["accession"]+".txt.gz")
                path.write_bytes(b)
            member_receipt, other = s.build(pack,directory=folder)
            self.assertEqual(other,proof)
            self.assertEqual(json.loads(member_receipt)["source_mode"],"pinned_members")
            path.write_bytes(b[:-1]+bytes([b[-1]^1]))
            with self.assertRaisesRegex(ValueError,"member pin"):
                s.build(pack,directory=folder)

    @unittest.skipUnless(os.getenv("SCOPE86_PACK") and os.getenv("SCOPE86_TAR"),"retained private inputs")
    def test_mutation(self):
        p = s.pack_at(Path(os.environ["SCOPE86_PACK"]))
        blobs = s.members(p["sources"],Path(os.environ["SCOPE86_TAR"]),None)
        cik = "0000008063"
        ref = p["sources"][cik]
        root = s.parse(blobs[cik],ref)
        o = next(x for x in p["operands"].values() if x["observation"]["cik"]==cik)
        ids = {n.get("id"):n for n in root.iter() if n.get("id")}
        facts = {}
        for n in root.iter(s.IX+"nonFraction"):
            facts.setdefault(n.get("name"),[]).append(n)
        s.verify(root,ids,facts,o,ref["source"])
        target = ids[o["observation"]["placement"]["displayed_fact_id"]]
        row = next(target.iterancestors("{http://www.w3.org/1999/xhtml}tr"))
        row.set("id","changed")
        with self.assertRaisesRegex(ValueError,"statement placement"):
            s.verify(root,ids,facts,o,ref["source"])
        target.text = "1"
        with self.assertRaisesRegex(ValueError,"numeric value"):
            s.verify(root,ids,facts,o,ref["source"])
