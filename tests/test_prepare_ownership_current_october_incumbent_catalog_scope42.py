import pathlib,tempfile,sys,unittest
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/"scripts"))
import prepare_ownership_current_october_incumbent_catalog_scope42 as m
Q={"accession":"test-new","series_id":"S000000001","cik":"0000000001","portfolio_date":"2026-10-31"}
R={"accession":"test-new","ordinal":1,"source_reporter_id":"series:S000000001","cusip_reported_literal":"037833100","issuer":"Issuer source","position_title":"Common","isin_reported":"US0378331005"}
class CatalogTests(unittest.TestCase):
    def test_reporter_literal_present(self):
        x=m.reporter_observation(Q,{("reporter","series:S000000001"):["reporter","series:S000000001","Legacy text",0,5,None]})
        self.assertEqual(x["catalog_state"],"exact_reporter_literal_present")
        self.assertEqual(x["incumbent_catalog_fund_rows"],5)
        self.assertIsNone(x["canonical_entity_id"]);self.assertFalse(x["canonical_eligible"])
    def test_reporter_alias_is_not_joined(self):
        x=m.reporter_observation(Q,{("reporter","fund:registrant:0000000001"):["reporter","fund:registrant:0000000001","Same",0,3,None]})
        self.assertEqual(x["catalog_state"],"exact_reporter_literal_absent_from_incumbent_catalog")
        self.assertEqual(x["incumbent_catalog_fund_rows"],0);self.assertIsNone(x["catalog_reporter_literal"])
    def test_security_exact_not_issuer_alias(self):
        x=m.security_observation(R,{("security","cusip:037833100"):["security","cusip:037833100","Different label",40,5,"SAMPLE"]})
        self.assertEqual(x["catalog_state"],"exact_security_literal_present")
        self.assertEqual(x["issuer_label_observation"],"different_text_not_identity_resolution")
        self.assertIsNone(x["canonical_security_id"]);self.assertIsNone(x["position_event"]);self.assertIsNone(x["trade_date"])
    def test_security_same_name_not_match(self):
        x=m.security_observation(R,{("security","cusip:78409V104"):["security","cusip:78409V104","Issuer source",7,5,None]})
        self.assertEqual(x["catalog_state"],"exact_security_literal_absent_from_incumbent_catalog")
        self.assertEqual(x["issuer_label_observation"],"no_catalog_literal")
    def test_catalog_tamper_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            p=pathlib.Path(d)/"catalog.json.gz";p.write_bytes(b"tampered")
            mf={"build_fingerprint":m.GEN,"source_revision":m.INC,"assets":{"catalog.json.gz":{"sha256":m.CATALOG_SHA,"bytes":8}}}
            with self.assertRaisesRegex(ValueError,"catalog_manifest_pin"):m.read_catalog(p,mf)
    def test_catalog_generation_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            p=pathlib.Path(d)/"catalog.json.gz";p.write_bytes(b"tampered")
            mf={"build_fingerprint":"other","source_revision":m.INC,"assets":{"catalog.json.gz":{"sha256":m.CATALOG_SHA,"bytes":8}}}
            with self.assertRaisesRegex(ValueError,"catalog_generation"):m.read_catalog(p,mf)
    def test_context_conflict_fail_closed(self):
        lin={"registrant_cik":"X","source_lineage_screen_pass":True,"holds":[]}
        m.mark_context(lin,[{"cik":"X","reason":"unassigned"}])
        self.assertFalse(lin["source_lineage_screen_pass"]);self.assertIn("bounded_unassigned_or_unverified_context",lin["holds"])
    def test_other_context_not_false_block(self):
        lin={"registrant_cik":"X","source_lineage_screen_pass":True,"holds":[]}
        m.mark_context(lin,[{"cik":"Y","reason":"unassigned"}])
        self.assertTrue(lin["source_lineage_screen_pass"])
if __name__=="__main__":unittest.main()
