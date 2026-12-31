import os
from pathlib import Path
import sqlite3
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import prepare_ownership_firm_additive_completeness_scope95 as gate


class Boundaries(unittest.TestCase):
    def test_phase(self):
        with self.assertRaisesRegex(ValueError,"phase"):
            gate.verify({},[],"release")

    def test_empty_row(self):
        with self.assertRaisesRegex(ValueError,"ordinal"):
            gate.verify({},[[]],"review")


@unittest.skipUnless(os.getenv("ADDITIVE95"), "private packet required")
class Packet(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root = Path(os.environ["ADDITIVE95"])
        cls.packet = cls.root/"scope95/out"
        cls.rows,cls.sources = gate.load_packet(cls.packet)
        cls.market = [x["market_row"] for x in cls.rows.values() if x["market_row"]]
        cls.review = [x["market_row"] for x in cls.rows.values() if x["review_expected"]]

    def test_actual_physical(self):
        db = self.root/"scope95/review.sqlite"
        self.assertEqual(sum(gate.physical(db,self.rows,self.sources).values()),6796)
        conn = sqlite3.connect(db.resolve().as_uri()+"?mode=ro&immutable=1",uri=True)
        try:
            with self.assertRaisesRegex(ValueError,"current generation"):
                gate.compare_current(self.packet,conn,"market")
            with self.assertRaisesRegex(ValueError,"excluded ordinal"):
                gate.reciprocal(conn,self.rows,self.sources,"review")
        finally:
            conn.close()

    def test_membership(self):
        for phase,rows,count in (("market",self.market,34),("review",self.review,16)):
            self.assertEqual(len(gate.verify(self.rows,reversed(rows),phase)),count)
            with self.assertRaisesRegex(ValueError,"missing 1 ordinals"):
                gate.verify(self.rows,rows[1:],phase)
            with self.assertRaisesRegex(ValueError,"repeated"):
                gate.verify(self.rows,rows+[rows[-1]],phase)
            for a in {r[6] for r in rows}:
                with self.assertRaisesRegex(ValueError,"1 whole accessions"):
                    gate.verify(self.rows,(r for r in rows if r[6]!=a),phase)

    def test_peer_veto(self):
        for reason in (gate.OVERLAP,"ineligible_instrument","unresolved_security_identifier"):
            sample = next(x for x in self.rows.values() if x["disposition"]==reason)
            bad = self.market[0].copy()
            bad[6:8] = [sample["accession"],sample["source_row"]]
            with self.assertRaisesRegex(ValueError,"excluded ordinal"):
                gate.verify(self.rows,[bad],"market")

    def test_tuple(self):
        for i in range(11):
            bad = self.market[0].copy()
            bad[i] = False if i==7 else "wrong"
            with self.assertRaises(ValueError):
                gate.verify(self.rows,[bad]+self.market[1:],"market")

    def test_holds(self):
        held = [x["market_row"] for x in self.rows.values()
                if x["market_row"] and not x["review_expected"]]
        self.assertEqual(len(held),1341)
        with self.assertRaisesRegex(ValueError,"missing 1341 ordinals including 18 whole"):
            gate.verify(self.rows,self.review,"market")
        for reason in ("partial_add_portfolio","additive_chain_review_hold"):
            row = next(x["market_row"] for x in self.rows.values() if x["disposition"]==reason)
            with self.assertRaisesRegex(ValueError,"excluded ordinal"):
                gate.verify(self.rows,[row]+self.review,"review")
