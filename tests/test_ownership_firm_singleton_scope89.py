from copy import deepcopy
import json
import os
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import prepare_ownership_firm_singleton_scope89 as g


class Selection(unittest.TestCase):
    def test_firm_drift(self):
        one={"a":{"form":"13F-HR"}}
        for other in ({},{"a":{"form":"13F-HR/A"}},{**one,"b":{"form":"13F-NT"}}):
            with self.assertRaisesRegex(ValueError,"firm archive drift"):
                g.delta(one,other)
        self.assertEqual(g.delta(one,one)["unchanged_firm"],1)

    def test_band(self):
        f={n:dict(rows=n,revision="original",reporter=n) for n in (25,26,40,60,70,75,76)}
        p={n:"unassessed" for n in f}
        p[40]="hold"
        f[60]["revision"]="replace"
        f[71]=dict(f[70],revision="add")
        self.assertEqual(g.subset(f,p),{26,75})


@unittest.skipUnless(os.getenv("SINGLE89"),"private evidence required")
class Evidence(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder=Path(os.environ["SINGLE89"])
        cls.meta=json.loads(g.pinned(cls.folder/"receipt.json",g.RECEIPT))
        cls.packets=json.loads((cls.folder/"packets.json").read_bytes())
        cls.routes=json.loads((cls.folder/"routes.json").read_bytes())
        cls.packet=cls.packets["0001062993-26-005359"]
        cls.rid="cik:0001657428"
        cls.before={k:[[],[r[:11]+[None]*5 for r in cls.packet["rows"]
                       if k in (r[0],r[2])],[]] for k in [cls.rid,*cls.packet["targets"]]}

    def test_raw(self):
        packet=self.packet
        self.assertEqual(packet["reasons"],[])
        self.assertEqual(packet["report"]["portfolio_date"],"2026-09-30")
        self.assertEqual(sum(x["value"] for x in packet["lines"]),531716193)
        self.assertEqual([x["ordinal"] for x in packet["lines"]],list(range(1,51)))
        self.assertTrue(all(not x["issues"] and x["selected"] for x in packet["lines"]))

    def test_reciprocal(self):
        result=g.reconcile(self.folder,g.SUCCESSOR,self.before)
        self.assertEqual(len(result[self.rid]),50)
        for k,j in (("cusip:30262F205",26),("cusip:89389N103",44)):
            row,=result[k]
            self.assertIn(row,result[self.rid])
            self.assertEqual(row[7],j)
            self.assertEqual(row[12:15],["2026-10-15",None,"2026-10-15T10:11:30-04:00"])
            self.assertEqual(row[15],self.packet["report"]["raw_sha256"])

    def test_denials(self):
        self.assertEqual(len(self.routes),159)
        self.assertEqual(sum(len(v["rows"]) for v in self.packets.values() if v["reasons"]),2735)
        self.assertEqual(sum(len(v["lines"]) for v in self.packets.values()),2066)
        self.assertIn("filing_chain",self.packets["0001159363-26-000014"]["reasons"])
        for k,v in self.routes.items():
            self.assertFalse(v["approved"])
            self.assertEqual(v["candidate"] is None,k not in self.before)

    def test_range_and_order(self):
        for change in (lambda d:d.pop(self.rid),lambda d:d[self.rid][1].reverse(),
                       lambda d:d[self.rid].pop(),
                       lambda d:d[self.rid][0].extend(d[self.rid][1]),
                       lambda d:d.update({"other":[] })):
            altered=deepcopy(self.before)
            change(altered)
            with self.assertRaises(ValueError):
                g.reconcile(self.folder,g.SUCCESSOR,altered)

    def test_drift(self):
        with self.assertRaises(ValueError):
            g.reconcile(self.folder,g.old.GROUP,self.before)
        for i,value in ((4,"1"),(6,""),(7,3.0),(10,"2026-06-30"),(11,"original"),
                        (12,"2026-10-15"),(13,"2026-10-15"),(15,"0"*64)):
            altered=deepcopy(self.before)
            altered[self.rid][1][0][i]=value
            with self.assertRaisesRegex(ValueError,"physical drift"):
                g.reconcile(self.folder,g.SUCCESSOR,altered)
