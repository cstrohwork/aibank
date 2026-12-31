from collections import Counter
import gzip
import json
import os
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import prepare_ownership_firm_replacement_completeness_scope96 as g


class Boundaries(unittest.TestCase):
    def test_untrusted_manifest(self):
        for phase in ("before","proposed","inverse","other"):
            with self.assertRaisesRegex(ValueError,"phase pin"):
                g.compare_ranges(None,phase,b"{}",[])

    def test_schema(self):
        with self.assertRaisesRegex(ValueError,"schema"):
            g.verify({},[[]])


@unittest.skipUnless(os.getenv("SCOPE96"),"private packet required")
class Packet(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root = Path(os.environ["SCOPE96"])
        cls.sources,cls.rows = g.load_packet(cls.root)
        cls.rejected = list(map(json.loads,(cls.root/"rejected.jsonl").read_bytes().splitlines()))

    def test_partition(self):
        self.assertEqual(len(self.sources),80)
        self.assertEqual(g.verify(self.rows,reversed(self.rows.values())),110223)
        self.assertEqual(Counter(x[2] for x in self.rejected),
            dict(instrument=1313,invalid_identifier=9,quantity_or_value=21))
        all_keys = set(self.rows)
        for a,n,reason,pin in self.rejected:
            self.assertNotIn((a,n),all_keys)
            all_keys.add((a,n))
        self.assertEqual(len(all_keys),111566)
        for a,d in self.sources.items():
            self.assertFalse(d["approved"])
            self.assertIsNone(d["trade_date"])
            self.assertIsNone(d["latest_position_update"])
            self.assertTrue(all((a,i) in all_keys for i in range(1,sum(d["counts"].values())+1)))

    def test_every_filing(self):
        for a in self.sources:
            part = {k:r for k,r in self.rows.items() if k[0]==a}
            with self.assertRaisesRegex(ValueError,"1 whole accessions"):
                g.verify(part,[])
            with self.assertRaisesRegex(ValueError,"missing 1 rows"):
                g.verify(part,list(part.values())[1:])

    def test_ordinal_or_economics(self):
        original = next(iter(self.rows.values()))
        for i in range(11):
            row = original.copy()
            row[i] = False if i==7 else "wrong"
            with self.assertRaises(ValueError):
                g.verify(self.rows,[row])
        with self.assertRaisesRegex(ValueError,"duplicate"):
            g.verify(self.rows,[original,original])

    def test_reinsert(self):
        for reason in {r[2] for r in self.rejected}:
            bad = next(iter(self.rows.values())).copy()
            bad[6:8] = next(r[:2] for r in self.rejected if r[2]==reason)
            with self.assertRaisesRegex(ValueError,"excluded"):
                g.verify(self.rows,[bad])

    @unittest.skipUnless(os.getenv("ROOT96"),"private sources required")
    def test_source_rebuild(self):
        reports,rows,excluded = g.load_sources(Path(os.environ["ROOT96"]))
        self.assertEqual(rows,self.rows)
        self.assertEqual(reports,self.sources)
        self.assertEqual(sorted(excluded),self.rejected)
        self.assertEqual(g.verify(rows,g.market_rows(
            Path(os.environ["ROOT96"])/"scope96/ownership-firm.parquet",reports)),110223)
