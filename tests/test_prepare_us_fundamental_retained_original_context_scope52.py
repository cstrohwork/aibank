"""Synthetic fail-closed regression fixtures; never counted as source or admission evidence."""
import importlib.util
from pathlib import Path
from decimal import Decimal
import unittest
from lxml import etree

PATH=Path(__file__).resolve().parents[1]/"scripts"/"prepare_us_fundamental_retained_original_context_scope52.py"
spec=importlib.util.spec_from_file_location("scope52",PATH)
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
CIK="0000720858"
A="0000720858-26-000036"
XHTML='''<html xmlns="http://www.w3.org/1999/xhtml" xmlns:ix="http://www.xbrl.org/2013/inlineXBRL"
 xmlns:xbrli="http://www.xbrl.org/2003/instance" xmlns:iso4217="http://www.xbrl.org/2003/iso4217"
 xmlns:us-gaap="http://fasb.org/us-gaap/2026" xmlns:ixt="http://www.xbrl.org/inlineXBRL/transformation/2020-02-12"
 xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" xmlns:fake="http://example.org/gaap">
 <body>{contexts}{units}{facts}</body></html>'''
def context(id="c",cik=CIK,start="2026-01-01",end="2026-09-30",extra=""):
    return f'<xbrli:context id="{id}"><xbrli:entity><xbrli:identifier scheme="http://www.sec.gov/CIK">{cik}</xbrli:identifier>{extra}</xbrli:entity><xbrli:period><xbrli:startDate>{start}</xbrli:startDate><xbrli:endDate>{end}</xbrli:endDate></xbrli:period></xbrli:context>'
def unit(id="u",currency="USD"):
    return f'<xbrli:unit id="{id}"><xbrli:measure>iso4217:{currency}</xbrli:measure></xbrli:unit>'
def fact(id="f",ctx="c",un="u",lex="1,234",other="",name="us-gaap:RevenueFromContractWithCustomerExcludingAssessedTax",fmt='format="ixt:num-dot-decimal"'):
    return f'<ix:nonFraction id="{id}" name="{name}" contextRef="{ctx}" unitRef="{un}" scale="3" decimals="-3" {fmt} {other}>{lex}</ix:nonFraction>'
def document(facts="",contexts=None,units=None):
    return XHTML.format(contexts=context() if contexts is None else contexts,units=unit() if units is None else units,facts=facts).encode()
def result(facts="",contexts=None,units=None,value=1234000):
    root=etree.fromstring(document(facts,contexts,units))
    return m.fact_matches(root,dict(taxonomy="us-gaap",unit="USD",tag="RevenueFromContractWithCustomerExcludingAssessedTax",cik=CIK,start_date="2026-01-01",end_date="2026-09-30",value=value))
def raw_submission(doc):
    return (f"""<SEC-DOCUMENT>
<SEC-HEADER>
<ACCEPTANCE-DATETIME>20261109172210
ACCESSION NUMBER: {A}
CONFORMED SUBMISSION TYPE: 10-Q
PUBLIC DOCUMENT COUNT: 1
CONFORMED PERIOD OF REPORT: 20260930
FILED AS OF DATE: 20261110
CENTRAL INDEX KEY: {CIK}
</SEC-HEADER>
<DOCUMENT>
<TYPE>10-Q
<SEQUENCE>1
<FILENAME>itic-20260930.htm
<TEXT>
<XBRL>
""".encode()+doc+b"\n</XBRL>\n</TEXT>\n</DOCUMENT>\n</SEC-DOCUMENT>")
def ledger(raw,**changes):
    return dict(dict(accession=A,cik=CIK,form="10-Q",filing_date="2026-11-10",sha256=m.digest(raw),raw_bytes=len(raw)),**changes)
class TestScope52(unittest.TestCase):
    def test_scale_decimal_sign_and_hash(self):
        r=result(fact(other='sign="-"'),value=-1234000)
        self.assertEqual(r["status"],"retained_original_exact_fact_tuple_match")
        o=r["occurrences"][0]
        self.assertEqual(Decimal(o["numeric_value"]),Decimal(-1234000))
        self.assertEqual(len(o["context_element_serialized_sha256"]),64)
        self.assertFalse(r["canonical_eligible"])
    def test_repeat_identical_occurrences_preserved(self):
        r=result(fact()+fact(id="f2"))
        self.assertEqual(r["status"],"retained_original_exact_fact_tuple_match")
        self.assertEqual(len(r["occurrences"]),2)
    def test_conflicting_exact_key_hold(self):
        self.assertEqual(result(fact()+fact(id="f2",lex="1,235"))["status"],"held_original_exact_context_value_conflict")
    def test_duplicate_xml_id_hold(self):
        self.assertEqual(result(fact()+fact())["status"],"held_duplicate_fact_xml_id")
    def test_dimensions_wrong_period_cik_and_currency_excluded(self):
        contexts=context()+context("dim",extra="<xbrli:segment/>")+context("period",start="2026-04-01")+context("entity",cik="0000000001")
        facts=fact()+fact("b","dim",lex="999")+fact("c2","period",lex="999")+fact("d","entity",lex="999")+fact("e",un="v",lex="999")+fact("g",name="fake:RevenueFromContractWithCustomerExcludingAssessedTax")
        r=result(facts,contexts,unit()+unit("v","EUR"))
        self.assertEqual(r["status"],"retained_original_exact_fact_tuple_match")
        self.assertEqual(r["excluded_context_counts"],{"dimensional_or_non_duration_context":1,"different_cik_or_period":2,"other_simple_unit":1})
    def test_unsupported_same_key_holds_even_with_valid_occurrence(self):
        examples=[fact("b",lex="1.234,50"),fact("b",other='xsi:nil="true"'),fact("b",lex="<span>1,234</span>"),fact("b",fmt='format="ixt:foobar"'),fact("b",un="absent")]
        for bad in examples:
            with self.subTest(bad=bad):
                self.assertEqual(result(fact()+bad)["status"],"held_same_key_unsupported_occurrence")
    def test_missing_and_wrong_taxonomy_no_match(self):
        self.assertEqual(result(fact(name="fake:RevenueFromContractWithCustomerExcludingAssessedTax"))["status"],"held_original_exact_context_unit_fact_missing")
    def test_invalid_duplicate_context_fails(self):
        with self.assertRaisesRegex(ValueError,"missing_or_duplicate_xml_id"):
            result(fact(),context()+context())
    def test_original_dates_separate_and_exact(self):
        doc=document(fact());raw=raw_submission(doc)
        _,p=m.parse_archive(raw,ledger(raw))
        self.assertEqual(p["official_filing_date"],"2026-11-10")
        self.assertEqual(p["acceptance_local_sec"],"2026-11-09T17:22:10")
        self.assertEqual(p["filing_report_period"],"2026-09-30")
        self.assertEqual(p["primary_document_sha256"],m.digest(doc))
    def test_original_mismatched_accession_or_bytes_hold(self):
        raw=raw_submission(document())
        for bad in (ledger(raw,accession="0000000001-26-000001"),ledger(raw,sha256="0"*64)):
            with self.assertRaises(ValueError):m.parse_archive(raw,bad)
    def test_original_doctype_rejected(self):
        raw=raw_submission(b"<!DOCTYPE html>"+document())
        with self.assertRaisesRegex(ValueError,"primary_doctype_unsupported"):m.parse_archive(raw,ledger(raw))
    def test_original_document_denominator(self):
        raw=raw_submission(document()).replace(b"COUNT: 1",b"COUNT: 2")
        with self.assertRaisesRegex(ValueError,"submission_document_denominator"):m.parse_archive(raw,ledger(raw))
if __name__=="__main__":unittest.main()
