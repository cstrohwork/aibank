"""Offline regression tests for current fund handoff; synthetic fixtures not counted."""
import copy
import sys
from pathlib import Path
import unittest
from xml.etree import ElementTree as ET

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import prepare_ownership_current_october_fund_handoff as h


def node(body):
    return ET.fromstring('<invstOrSec xmlns="http://www.sec.gov/edgar/nport">'+body+'</invstOrSec>')


def context(**kw):
    return dict(dict(registrant_cik="0000313212",series_id="S000001492",accession="a",
                     portfolio_date=h.PERIOD,form="NPORT-P"),**kw)


class TestCurrentFund(unittest.TestCase):
    def test_currency_attribute_exact_not_usd_conversion(self):
        d=h.currency(node('<currencyConditional curCd="EUR" exchangeRt="0.895456"/>'),None)
        self.assertEqual((d["reported_native_currency"],d["reported_exchange_rate"],
                          d["reported_value_currency"]),("EUR","0.895456","USD"))
        self.assertTrue(d["conditional_currency_recovered"])

    def test_currency_direct_and_cache_disagreement(self):
        d=h.currency(node('<curCd>USD</curCd>'),"EUR")
        self.assertTrue(d["normalized_currency_disagrees"])
        self.assertFalse(d["conditional_currency_recovered"])
        self.assertEqual(d["reported_native_currency"],"USD")

    def test_currency_malformed_mutations(self):
        for xml in ('<curCd>USD</curCd><currencyConditional curCd="EUR" exchangeRt="1"/>',
                    '<currencyConditional curCd="EUR"/>',
                    '<currencyConditional curCd="EUR" exchangeRt="0"/>',
                    '<currencyConditional curCd="EUR" exchangeRt="NaN"/>',
                    '<currencyConditional curCd="eur" exchangeRt="1"/>',
                    '<currencyConditional curCd="EUR" exchangeRt="1" other="bad"/>',
                    '<curCd>USD</curCd><curCd>EUR</curCd>',
                    '<curCd xmlns="urn:wrong">USD</curCd>',''):
            with self.subTest(xml=xml):
                with self.assertRaises((ValueError,ArithmeticError)):
                    h.currency(node(xml),None)

    def test_original_lineage_exact(self):
        self.assertEqual(h.verify_lineage([context(),context(series_id="S000001591",accession="b")],
                                          "S000001492","a","0000313212"),(True,None))

    def test_duplicate_original_amendment_later_unknown_scope(self):
        for r in (context(accession="b"),context(accession="b",form="NPORT-P/A"),
                  context(accession="b",portfolio_date="2026-11-30"),
                  context(accession="b",series_id=None)):
            self.assertFalse(h.verify_lineage([context(),r],"S000001492","a","0000313212")[0])
        self.assertTrue(h.verify_lineage([context(),context(registrant_cik="0000754510",series_id=None)],
                                         "S000001492","a","0000313212")[0])

    def test_snapshot_exact_and_no_reorder(self):
        d=dict(accession="a",series_id="s",fund_id="s",identity_basis="sec_series_id",report_date=h.PERIOD,
               source="source",filing_date="2026-12-23",registrant_cik="0000313212",reported_position_count=2,
               fund_name="Fund",holdings=[{"value":12,"cusip":"a"},{"value":45,"cusip":"b"}])
        self.assertEqual(h.snapshot_correspondence(copy.deepcopy(d),d),2)
        self.assertEqual(h.snapshot_correspondence(dict(d,source="primary"),d,"primary"),2)
        for altered in (dict(d,accession="b"),dict(d,source="wrong"),dict(d,holdings=d["holdings"][::-1]),
                        dict(d,holdings=[dict(d["holdings"][0],value=13),d["holdings"][1]])):
            with self.assertRaises(ValueError):
                h.snapshot_correspondence(altered,d)

    @staticmethod
    def row(a,ordinal,sid,reporter="series:S000001492",holds=None):
        return dict(accession=a,source_row=ordinal,security_id_candidate=sid,reporter_id=reporter,
                    public_filing_date="2026-12-23",portfolio_date=h.PERIOD,
                    issuer="Issuer",quantity="100",value_usd="200",source_url="source",holds=holds or [])

    def test_repeated_key_held_while_other_reporter_distinct(self):
        rows=[self.row("a",1,"cusip:a"),self.row("a",2,"cusip:a"),
              self.row("b",1,"cusip:a","series:S000001591")]
        h.classify_duplicates(rows)
        self.assertEqual([r["candidate_status"] for r in rows],["held","held","source_witnessed_admission_candidate"])
        self.assertIsNone(rows[0]["first_public_disclosure_candidate"])
        self.assertEqual(rows[2]["first_public_disclosure_candidate"],"2026-12-23")

    def test_reciprocal_ledger_preserves_scope_and_no_hold_leak(self):
        rows=[self.row("a",1,"cusip:a"),self.row("a",2,"cusip:b"),
              self.row("b",1,"cusip:a","series:S000001591"),
              self.row("b",2,"cusip:c","series:S000001591",["unsupported"])]
        h.classify_duplicates(rows)
        m={"a":{"reporter_name":"A"},"b":{"reporter_name":"B"}}
        i,r=h.reciprocal(rows,m)
        self.assertEqual(len(i),3);self.assertEqual(len(r),3)
        self.assertEqual({(x["accession"],x["source_row"]) for x in i},
                         {(x["accession"],x["source_row"]) for x in r})
        self.assertTrue(all(set(x)==set(h.COLUMNS) for x in i))
        self.assertNotIn(("b",2),{(x["accession"],x["source_row"]) for x in i})

    def test_duplicate_candidate_ordinal_rejected(self):
        rows=[self.row("a",1,"cusip:a"),self.row("a",1,"cusip:b")]
        h.classify_duplicates(rows)
        with self.assertRaisesRegex(ValueError,"duplicate_candidate_ordinal"):
            h.reciprocal(rows,{"a":{"reporter_name":"A"}})


if __name__=="__main__":
    unittest.main()
