import datetime as dt
import json
import pathlib
import os
import sqlite3
import sys
import unittest

sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/"scripts"))
import prepare_fundamentals_metric_batch as m
import security_fundamentals_db as sf


def raw(metric,value,start,end,filed="2026-02-20",acc="0000000001-26-000001",
        tag=None,unit="USD"):
    tag=tag or {"revenue":"RevenueFromContractWithCustomerExcludingAssessedTax",
                "operating_cash_flow":"NetCashProvidedByUsedInOperatingActivities",
                "capital_expenditure":"PaymentsToAcquirePropertyPlantAndEquipment",
                "eps_diluted":"EarningsPerShareDiluted"}[metric]
    return dict(metric=metric, value=value, start_date=start,end_date=end, filed=filed,
                accession=acc,taxonomy="us-gaap",tag=tag,unit=unit,form="10-K",
                source_url="https://data.sec.gov/api/xbrl/companyfacts/CIK0000000001.json",
                cik="0000000001",frame="",fiscal_year=2025,fiscal_period="FY")

def obs(p):
    return {"value":p["value"],"unit":p["unit"],"start_date":p["start_date"],
            "end_date":p["end_date"],"method":"reported","inputs":[p]}

class MetricBatchTests(unittest.TestCase):
    def setUp(self):
        self.b=m.Batch("2026-12-26")

    def p(self,v,st="2025-01-01",end="2025-12-31",basis=None,unit="USD"):
        return m.point(v,unit,st,end,basis or ["revenue","Revenue","USD"],[])

    def test_raw_vintage_duration_and_currency(self):
        p=raw("revenue",12,"2025-01-01","2025-12-31")
        self.assertEqual(self.b.raw("revenue",obs(p),"annual","2025-12-31")["value"],12)
        for field,value in (("filed","2027-01-01"),("tag","OtherRevenue"),("unit","EUR"),("form","8-K")):
            self.assertIsNone(self.b.raw("revenue",obs(dict(p,**{field:value})),"annual","2025-12-31")["value"])
        self.assertIsNone(self.b.raw("revenue",obs(p),"quarterly","2025-12-31")["value"])

    def test_exact_cash_flow_difference_and_sign(self):
        a=raw("operating_cash_flow",200,"2026-01-01","2026-06-30",filed="2026-07-20")
        b=raw("operating_cash_flow",70,"2026-01-01","2026-03-31",filed="2026-04-20")
        o={"value":130,"unit":"USD","start_date":"2026-04-01","end_date":"2026-06-30",
           "method":"cumulative_difference","inputs":[a,b]}
        self.assertEqual(self.b.raw("operating_cash_flow",o,"quarterly","2026-06-30")["value"],130)
        self.assertIsNone(self.b.raw("operating_cash_flow",dict(o,value=131),"quarterly","2026-06-30")["value"])
        cap=raw("capital_expenditure",-1,"2025-01-01","2025-12-31")
        self.assertEqual(self.b.raw("capital_expenditure",obs(cap),"annual","2025-12-31")["status"],"negative_expense_payment_basis")

    def test_growth_sign_basis_and_fiscal(self):
        a=self.p(20)
        b=self.p(10,"2024-01-01","2024-12-31")
        self.assertEqual(self.b.comparison(a,b,"revenue",1)["value"],1)
        for av,bv,status in ((-5,10,"sign_change"),(10,-5,"sign_change"),(3,0,"zero_growth_base"),(-4,-3,"negative_growth_basis")):
            self.assertEqual(self.b.comparison(dict(a,value=av),dict(b,value=bv),"revenue",1)["status"],status)
        self.assertEqual(self.b.comparison(a,dict(b,basis=["revenue","Other","USD"]),"revenue",1)["status"],"incompatible_concept_currency_or_scope")
        self.assertEqual(self.b.comparison(a,dict(b,start_date="2024-02-01"),"revenue",1)["status"],"noncomparable_fiscal_duration")
        prior=self.p(10,"2022-01-01","2022-12-31")
        self.assertAlmostEqual(self.b.comparison(a,prior,"revenue",3)["value"],2**(1/3)-1)
        self.assertIsNone(self.b.comparison(dict(a,value=0),prior,"revenue",3)["value"])

    def test_fiscal_53_week_and_qoq(self):
        cur=self.p(110,"2025-01-05","2026-01-10")
        prev=self.p(100,"2024-01-07","2025-01-04")
        self.assertAlmostEqual(self.b.comparison(cur,prev,"revenue",1)["value"],.1)
        q=self.p(11,"2026-04-01","2026-06-30")
        p=self.p(10,"2026-01-01","2026-03-31")
        self.assertAlmostEqual(self.b.comparison(q,p,"revenue",0,qoq=True)["value"],.1)
        self.assertIsNone(self.b.comparison(q,dict(p,end_date="2026-03-30"),"revenue",0,qoq=True)["value"])

    def test_margin_and_fcf(self):
        a=self.p(90); b=self.p(100)
        self.assertEqual(self.b.combine(a,b,"free_cash_flow","subtract")["value"],-10)
        self.assertEqual(self.b.combine(a,b,"gross_margin","divide")["value"],.9)
        self.assertIsNone(self.b.combine(a,dict(b,value=0),"gross_margin","divide")["value"])
        self.assertIsNone(self.b.combine(a,dict(b,end_date="2025-12-30"),"gross_margin","divide")["value"])
        prior=self.p(.8,"2024-01-01","2024-12-31",unit="ratio")
        cur=self.p(.9,unit="ratio")
        self.assertAlmostEqual(self.b.comparison(cur,prior,"gross_margin",1)["value"],10)
        self.assertEqual(self.b.comparison(cur,prior,"gross_margin",1)["unit"],"percentage_points")

    def test_eps_share_basis(self):
        a=raw("eps_diluted",2,"2025-01-01","2025-12-31",unit="USD/shares")
        b=raw("eps_diluted",1,"2024-01-01","2024-12-31",unit="USD/shares")
        p=self.b.raw("eps_diluted",obs(a),"annual",a["end_date"])
        q=self.b.raw("eps_diluted",obs(b),"annual",b["end_date"])
        self.assertEqual(self.b.comparison(p,q,"eps_diluted",1)["value"],1)
        b["accession"]="0000000001-25-000001"
        q=self.b.raw("eps_diluted",obs(b),"annual",b["end_date"])
        self.assertEqual(self.b.comparison(p,q,"eps_diluted",1)["status"],"eps_share_split_basis_unverified")
        self.assertIsNone(self.b.trailing({},"eps_diluted","2025-12-31")["value"])

    def test_contiguous_ttm(self):
        periods=[("2025-01-01","2025-03-31"),("2025-04-01","2025-06-30"),
                 ("2025-07-01","2025-09-30"),("2025-10-01","2025-12-31")]
        rows={e:{"revenue":self.p(10,s,e)} for s,e in periods}
        self.assertEqual(self.b.trailing(rows,"revenue","2025-12-31")["value"],40)
        rows["2025-06-30"]["revenue"]["basis"]=["other"]
        self.assertIsNone(self.b.trailing(rows,"revenue","2025-12-31")["value"])
        del rows["2025-06-30"]
        self.assertEqual(self.b.trailing(rows,"revenue","2025-12-31")["status"],"missing_contiguous_discrete_quarter")

    def test_annual_ytd_bridge_exact_comparative_and_later_restatement(self):
        db=sqlite3.connect(":memory:");db.row_factory=sqlite3.Row;db.executescript(sf.SCHEMA)
        db.execute("INSERT INTO issuer VALUES (?,?,?,?,?)",("0000000001","Fixture","url","2026-12-26","0"))
        f=raw("revenue",100,"2025-01-01","2025-12-31")
        fy=self.b.raw("revenue",obs(f),"annual","2025-12-31")
        annual={"2025-12-31":{"revenue":fy}}
        def put(p):
            keys=("cik","metric","taxonomy","tag","unit","start_date","end_date","filed","accession","form","fiscal_year","fiscal_period","frame","value","source_url")
            db.execute("INSERT INTO fact VALUES ("+",".join("?"*len(keys))+")",[p[k] for k in keys])
        cur=raw("revenue",90,"2026-01-01","2026-09-30",filed="2026-10-20",acc="0000000001-26-000003")
        prev=raw("revenue",70,"2025-01-01","2025-09-30",filed=cur["filed"],acc=cur["accession"])
        for p in (cur,prev): p["form"]="10-Q";put(p)
        val=self.b.annual_ytd_bridge(db,"0000000001","revenue","2026-09-30",annual)
        self.assertEqual(val["value"],120)
        self.assertEqual(val["start_date"],"2025-10-01")
        self.assertEqual(val["method"],"fy_plus_current_ytd_minus_comparative_ytd")
        self.assertEqual(self.b.annual_ytd_bridge(db,"0000000001","revenue","2025-12-31",annual)["value"],100)
        put(dict(prev,value=71,filed="2026-11-01",accession="0000000001-26-000004"))
        self.assertEqual(self.b.annual_ytd_bridge(db,"0000000001","revenue","2026-09-30",annual)["status"],"later_prior_ytd_restated")
        db.close()

    def test_missing_is_not_zero_and_point_in_time_no_proxy(self):
        self.assertIsNone(m.missing("unknown")["value"])
        self.assertIsNone(m.point(float("nan"),"USD","2025-01-01","2025-12-31",[],[])["value"])
        # Code never converts weighted-average share observation into market cap.
        self.assertIn("market_cap",m.VALUATION)
        self.assertIn("actual shares",m.CATALOG["market"])

@unittest.skipUnless(os.environ.get("CS227_PILOT_CACHE"), "exact pilot cache not provided")
class ActualPilotReplay(unittest.TestCase):
    def test_actual_pinned_rows_and_evidence(self):
        cache=pathlib.Path(os.environ["CS227_PILOT_CACHE"])
        path=pathlib.Path(__file__).resolve().parents[1]/"CapitalSignal/validation/2026-12-26-us-metric-batch-pilot.json"
        saved=json.loads(path.read_text())
        actual=m.prepare(cache,m.PILOT,saved["as_of"],saved["source_revision"])
        self.assertEqual(saved,actual)
        self.assertEqual(len(actual["rows"]),608)
        self.assertEqual(actual["coverage"]["available"],312)
        self.assertEqual(actual["coverage"]["withheld"],296)
        self.assertEqual(sum(v["stored_facts"] for v in actual["issuers"].values()),26455)
        self.assertEqual(sum(v["stored_filed_statements"] for v in actual["issuers"].values()),24)
        def row(cik,f,met,calc):
            return next(r for r in actual["rows"] if (r["cik"],r["period_type"],r["metric"],r["calculation"])==(cik,f,met,calc))
        for cik, expected in (("0000320193",478834000000),("0001045810",361808000000),("0001418135",23128000000)):
            self.assertEqual(row(cik,"ttm","revenue","actual")["value"],expected)
        self.assertIsNone(row("0000064040","ttm","revenue","actual")["value"])
        for cik,num in (("0000320193",136056000000),("0001418135",2327000000)):
            self.assertEqual(row(cik,"ttm","free_cash_flow","actual")["value"],num)
        self.assertEqual(sum(r["value"] is not None for r in actual["rows"] if r["calculation"]=="historical_fiscal_pe"),4)
        self.assertTrue(all(r["value"] is None for r in actual["rows"] if r["calculation"]=="point_in_time_valuation"))
        for ident,e in actual["evidence"].items():
            self.assertEqual(m.sha(e),ident)
        for r in actual["rows"]:
            self.assertEqual(r["value"] is None,r["status"]!="available")
            self.assertTrue(all(i in actual["evidence"] for i in r["input_ids"]))
            if r["value"] is not None:
                self.assertTrue(r["input_ids"])
        self.assertEqual(actual["coverage"]["estimate_rows"],0)

if __name__=="__main__": unittest.main()
