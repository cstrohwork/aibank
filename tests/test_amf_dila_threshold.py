import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from stage_amf_dila_threshold import parser,source_url,StageError,numeric_sas_footnotes
from fetch_amf_dila_threshold import index_url,validate_index,anchored_selection
import json

ROW={"uin_idt_uin":"123456_20261217","fichierdecontenu_inf_fic_nom":"307/8888/01/FC307123456_20261217.pdf",
"url_de_recuperation":"https://fr.ftp.opendatasoft.com/datadila/INFOFI/307/8888/01/FC307123456_20261217.pdf",
"informationdeposee_inf_stp_pri":"023000","identificationsociete_iso_nom_soc":"EXAMPLE",
"identificationsociete_iso_cd_isi":"FR0000130452","informationdeposee_inf_upg_inf_inf_upg_sts":"NEW",
"uin_dat_amf":"2026-12-17T08:58:09+00:00","informationdeposee_inf_dat_emt":"2026-12-17T08:58:09+00:00",
"uin_dat_mar":"8887-12-31T23:00:00+00:00"}
TEXT="""226C2371
FR0000130452-FS1072
15 décembre 2026

Déclaration de franchissement de seuil
Par courrier reçu le 15 décembre 2026, la société BlackRock, Inc. (New York), agissant pour le compte de clients et de fonds dont elle assure la gestion 1, a déclaré avoir franchi en hausse,
le 14 décembre 2026, le seuil de 5% des droits de vote de la société EXAMPLE et détenir, pour le compte desdits clients
et fonds, 6 000 000 actions EXAMPLE 2 représentant autant de droits de vote, soit 6,00% du capital et 5,00% des droits
de vote de cette société 3.
Ce franchissement de seuil résulte d’une acquisition.
2 Dont 1 000 000 actions assimilées.
3 Sur la base d'un capital composé de 100 000 000 actions représentant 120 000 000 droits de vote.
"""
class TestAMFDILA(unittest.TestCase):
    def parse(self,t=TEXT,row=ROW): return parser(t,row,"src")
    def test_dates_and_nonadditive(self):
        p,e,s,q,m=self.parse()
        self.assertEqual(len(p),1);self.assertEqual(q,[])
        self.assertEqual(p[0]['reported_holder_name'],'BlackRock, Inc.')
        self.assertEqual(p[0]['reported_threshold_share_equivalent_count'],'6000000')
        self.assertEqual(p[0]['reported_threshold_position_date'],'2026-12-14')
        self.assertEqual(p[0]['declaration_received_date'],'2026-12-15')
        self.assertIsNone(m['market_dissemination_at'])
        self.assertIsNone(p[0]['shares']);self.assertIsNone(p[0]['voting_rights'])
        self.assertIsNone(p[0]['portfolio_as_of_date']);self.assertIsNone(p[0]['original_public_filing_date'])
        self.assertIsNone(p[0]['trade_date']);self.assertIsNone(p[0]['ultimate_parent_id'])
        self.assertIsNone(p[0]['latest_position_specific_amendment_date'])
    def test_explicit_client_and_fund_combined_scope(self):
        p,_,_,q,_=self.parse()
        self.assertEqual(q,[])
        self.assertIn("not manager beneficial ownership",p[0]["reported_notice_client_fund_scope_basis"])
        self.assertIsNone(p[0]["shares"])
        self.assertIsNone(p[0]["ultimate_parent_id"])
        for z in (TEXT.replace("agissant pour le compte de clients et de fonds dont elle assure la gestion","agissant pour son propre compte"),
                  TEXT.replace("pour le compte desdits clients\net fonds","pour son propre compte")):
            p,_,_,q,_=self.parse(z)
            self.assertEqual(q,[])
            self.assertNotIn("reported_notice_client_fund_scope_basis",p[0])
    def test_literal_whole_cash_swap_matches_aggregate_only(self):
        z=TEXT+"\nLe déclarant a précisé détenir 6 000 000 actions EXAMPLE (prises en compte dans la détention visée au 1er alinéa) au titre de contrats « equity swap » à dénouement en espèces."
        p,_,_,q,_=self.parse(z)
        self.assertEqual(q,[])
        self.assertEqual(len(p),1)
        self.assertEqual(p[0]["reported_cash_settled_swap_share_equivalent_count"],"6000000")
        self.assertIsNone(p[0]["shares"])
        self.assertIsNone(p[0]["native_currency"])
        self.assertTrue(p[0]["aggregation_eligibility"].startswith("withheld_nonadditive"))
        for bad in (z.replace("a précisé détenir 6 000 000","a précisé détenir 5 000 000"),
                    z.replace("à dénouement en espèces","à dénouement physique"),
                    z.replace("prises en compte dans la détention visée au 1er alinéa","non prises en compte")):
            p,_,_,q,_=self.parse(bad)
            self.assertEqual(q,[])
            self.assertNotIn("reported_cash_settled_swap_share_equivalent_count",p[0])
    def test_first_day_ordinal_crossing_and_receipt(self):
        z=TEXT.replace("14 décembre 2026","1er décembre 2026")
        p,_,_,q,_=self.parse(z)
        self.assertEqual(q,[])
        self.assertEqual(p[0]["reported_threshold_position_date"],"2026-12-01")
        z=TEXT.replace("15 décembre 2026","1er décembre 2026").replace("14 décembre 2026","30 novembre 2026")
        p,_,_,q,m=self.parse(z)
        self.assertEqual(q,[])
        self.assertEqual(p[0]["reported_threshold_position_date"],"2026-11-30")
        self.assertEqual(p[0]["declaration_received_date"],"2026-12-01")
        self.assertEqual(m["amf_notice_document_date"],"2026-12-01")
        self.assertIsNone(p[0]["portfolio_as_of_date"])
        self.assertIsNone(p[0]["original_public_filing_date"])
        self.assertIsNone(p[0]["trade_date"])
        self.assertIsNone(p[0]["latest_position_specific_amendment_date"])
        p,_,_,q,_=self.parse(z.replace("30 novembre 2026","2 décembre 2026"))
        self.assertEqual(p,[])
        self.assertEqual(q[0]["reason"],"invalid_declaration_chronology")
        p,_,_,q,_=self.parse(TEXT.replace("14 décembre 2026","2er décembre 2026"))
        self.assertEqual(p,[])
        self.assertEqual(q[0]["reason"],"ambiguous_position_or_crossing")
    def test_explicit_source_legal_form_without_inference(self):
        for reported,expected,form in (("anonyme EXAMPLE BANK","EXAMPLE BANK","société anonyme"),("Example Partners, LLLP","Example Partners, LLLP","LLLP"),("Example Partners LLP","Example Partners LLP","LLP"),("Example Corporation","Example Corporation","Corporation")):
            with self.subTest(reported=reported):
                p,e,_,q,_=self.parse(TEXT.replace("BlackRock, Inc.",reported))
                self.assertEqual(q,[])
                self.assertEqual(p[0]["reported_holder_name"],expected)
                self.assertEqual(p[0]["reported_holder_legal_form"],form)
                self.assertEqual(e[0]["reported_legal_form"],form)
                self.assertIsNone(p[0]["ultimate_parent_id"])
                self.assertIsNone(e[0]["canonical_entity_id"])
        p,_,_,q,_=self.parse(TEXT.replace("BlackRock, Inc.","Example Partners"))
        self.assertEqual(p,[])
        self.assertEqual(q[0]["reason"],"holder_legal_entity_not_explicit")
    def test_sas_form_and_literal_fund_scope(self):
        z=TEXT.replace("BlackRock, Inc.","par actions simplifiée Example Partners").replace(
            "agissant pour le compte de clients et de fonds dont elle assure la gestion",
            "agissant pour le compte du fonds Example Crossover I SLP dont elle assure la gestion")
        p,e,_,q,_=self.parse(z)
        self.assertEqual(q,[])
        self.assertEqual(p[0]["reported_holder_name"],"Example Partners")
        self.assertEqual(p[0]["reported_holder_legal_form"],"société par actions simplifiée")
        self.assertEqual(e[0]["entity_type"],"reported_legal_entity_declarant")
        self.assertEqual(p[0]["reported_notice_fund_scope_name"],"Example Crossover I SLP")
        self.assertIsNone(e[0]["canonical_entity_id"])
        self.assertIsNone(p[0]["ultimate_parent_id"])
        self.assertIsNone(p[0]["shares"])
        self.assertTrue(p[0]["aggregation_eligibility"].startswith("withheld_nonadditive"))
        p,_,_,q,_=self.parse(z.replace("par actions simplifiée ",""))
        self.assertEqual(p,[])
        self.assertEqual(q[0]["reason"],"holder_legal_entity_not_explicit")
    def test_numeric_sas_name_requires_geometric_attached_footnote(self):
        z=TEXT.replace("BlackRock, Inc.", "par actions simplifiée Example Vision 20301")
        z += "\n1 Société contrôlée par [not staged]."
        geometry="""<doc><line>
          <word>la</word><word>société</word><word>par</word><word>actions</word><word>simplifiée</word>
          <word>Example</word><word>Vision</word>
          <word xMin="410" xMax="430.45" yMin="356.61" yMax="365.57">2030</word>
          <word xMin="430.39" xMax="433.63" yMin="355.50" yMax="361.34">1</word>
          <word>(New</word><word>York)</word></line></doc>"""
        proof=numeric_sas_footnotes(geometry,z)
        self.assertEqual(proof,{"Example Vision 20301":"Example Vision 2030"})
        p,e,_,q,_=parser(z,ROW,"src",proof)
        self.assertFalse(q)
        self.assertEqual(p[0]["reported_holder_name"],"Example Vision 2030")
        self.assertEqual(e[0]["reported_name"],"Example Vision 2030")
        self.assertEqual(p[0]["reported_holder_legal_form"],"société par actions simplifiée")
        self.assertIn("raised footnote",p[0]["reported_holder_legal_qualifier"])
        self.assertIsNone(p[0]["ultimate_parent_id"])
        self.assertNotIn("[not staged]",str(p)+str(e))
        for bad in (numeric_sas_footnotes(geometry.replace('355.50','356.61'),z),numeric_sas_footnotes(geometry.replace('430.39','440.39'),z),numeric_sas_footnotes(geometry,z.replace("1 Société contrôlée","1 Non identifié")),{}):
            p,_,_,q,_=parser(z,ROW,"src",bad)
            self.assertFalse(p);self.assertEqual(q[0]["reason"],"numeric_declarant_name_footnote_unresolved")
    def test_bare_individual_company_combined_table_and_corporate_scope(self):
        z=TEXT.replace(
            "la société BlackRock, Inc. (New York), agissant pour le compte de clients et de fonds dont elle assure la gestion 1, a déclaré avoir franchi en hausse",
            "Example International (London) a déclaré avoir franchi individuellement en hausse").replace(
            "et détenir, pour le compte desdits clients\net fonds,", "et détenir, individuellement,").replace(
            "6,00% du capital et 5,00% des droits","6,00% du capital et des droits").replace(
            "120 000 000 droits de vote","autant de droits de vote")
        z=z.replace("Ce franchissement de seuil résulte d’une acquisition.",
            "Ce franchissement de seuil résulte d’une acquisition. À cette occasion, Example Parent Inc. (London) n’a franchi aucun seuil et détient, au 14 décembre 2026, indirectement par l’intermédiaire des sociétés qu’il contrôle, 8 000 000 actions EXAMPLE représentant autant de droits de vote, soit 8,00% du capital et des droits de vote.\n"
            "                  Actions et droits de vote      % capital et droits de vote\n"
            "Example International      6 000 000      6,00\n")
        p,e,_,q,_=self.parse(z)
        self.assertFalse(q);self.assertEqual(len(p),1);self.assertEqual(len(e),1)
        self.assertEqual(p[0]["reported_holder_name"],"Example International")
        self.assertNotIn("reported_holder_legal_form",p[0]);self.assertIsNone(p[0]["ultimate_parent_id"])
        self.assertEqual(p[0]["reported_threshold_share_equivalent_count"],"6000000")
        self.assertNotIn("Example Parent",str(p)+str(e))
        for bad in (z.replace("individuellement en hausse","en hausse"),
                    z.replace("n’a franchi aucun seuil","a franchi un seuil"),
                    z.replace("des sociétés qu’il contrôle","des personnes"),
                    z.replace("Actions et droits de vote      %","Actions seulement      %"),
                    z.replace("Example International      6 000 000","Other Name      6 000 000"),
                    z.replace("6 000 000      6,00","6 000 001      6,00"),
                    z.replace("autant de droits de vote.\n","120 000 000 droits de vote.\n")):
            p,_,_,q,_=self.parse(bad)
            self.assertFalse(p);self.assertTrue(q)
    def test_exact_unnamed_funds_mandate_not_inferred_managed_scope(self):
        z=TEXT.replace("clients et de fonds dont elle assure la gestion 1","fonds").replace("desdits clients\net fonds","desdits fonds")
        p,_,_,q,_=self.parse(z)
        self.assertFalse(q);self.assertEqual(len(p),1)
        self.assertIn("management, beneficial ownership",p[0]["reported_notice_unnamed_fund_mandate_scope_basis"])
        self.assertNotIn("reported_notice_managed_fund_scope_basis",p[0]);self.assertNotIn("reported_notice_fund_scope_name",p[0])
        for v in (z.replace("agissant pour le compte de fonds","agissant pour son compte"), z.replace("pour le compte desdits fonds","pour son compte")):
            p,_,_,q,_=self.parse(v);self.assertFalse(q);self.assertNotIn("reported_notice_unnamed_fund_mandate_scope_basis",p[0])
    def test_addressed_suffixless_company_individual_threshold_table(self):
        z=TEXT.replace(
            "la société BlackRock, Inc. (New York), agissant pour le compte de clients et de fonds dont elle assure la gestion 1, a déclaré avoir franchi en hausse",
            "la société Example International (New York) a déclaré avoir franchi individuellement en hausse").replace(
            "et détenir, pour le compte desdits clients\net fonds,", "et détenir, individuellement,")
        z=z.replace("Ce franchissement de seuil résulte d’une acquisition.",
            "Ce franchissement de seuil résulte d’une acquisition. À cette occasion, la société Example Parent Inc. (London) n’a franchi aucun seuil et détient 8 000 000 actions EXAMPLE représentant autant de droits de vote, soit 8,00% du capital et 6,67% des droits de vote.\n"
            "Example International      6 000 000      6,00      6 000 000      5,00\n")
        p,e,_,q,_=self.parse(z)
        self.assertFalse(q);self.assertEqual(len(p),1)
        self.assertEqual(p[0]["reported_holder_name"],"Example International")
        self.assertNotIn("reported_holder_legal_form",p[0])
        self.assertIn("source table",p[0]["reported_holder_legal_qualifier"])
        self.assertIn("non-crossing aggregate not staged",p[0]["reported_individual_threshold_scope_basis"])
        self.assertEqual(p[0]["reported_threshold_share_equivalent_count"],"6000000")
        self.assertEqual(len(e),1)
        self.assertNotIn("Example Parent",str(p)+str(e))
        self.assertIsNone(p[0]["shares"]);self.assertIsNone(p[0]["ultimate_parent_id"])
        for bad in (z.replace("individuellement en hausse","en hausse"),z.replace("détenir, individuellement,","détenir,"),z.replace("n’a franchi aucun seuil","a franchi un seuil"),z.replace("Example International      6 000 000","Other International      6 000 000"),z.replace("6 000 000      5,00","6 000 001      5,00")):
            p,_,_,q,_=self.parse(bad)
            self.assertFalse(p);self.assertTrue(q)
    def test_transposed_literal_vote_percentage(self):
        z=TEXT.replace("5,00% des droits","des 5,00% droits")
        p,_,_,q,_=self.parse(z)
        self.assertEqual(q,[])
        self.assertEqual(p[0]["reported_voting_rights_pct"],"5.00")
        self.assertIsNone(p[0]["voting_rights"])
        p,_,_,q,_=self.parse(z.replace("des 5,00% droits","des 7,00% droits"))
        self.assertEqual(p,[])
        self.assertEqual(q[0]["reason"],"denominator_percentage_mismatch")
        p,_,_,q,_=self.parse(z.replace("des 5,00% droits","5,00% droits"))
        self.assertEqual(p,[])
        self.assertEqual(q[0]["reason"],"ambiguous_position_or_crossing")
    def test_indirect_literal_control_clause_only(self):
        z=TEXT.replace("franchi en hausse,", "franchi en hausse, indirectement par l’intermédiaire des sociétés qu’elle contrôle,")
        p,_,_,q,_=self.parse(z)
        self.assertEqual(q,[])
        self.assertEqual(p[0]["reported_threshold_position_date"],"2026-12-14")
        self.assertIsNone(p[0]["ultimate_parent_id"])
        self.assertTrue(p[0]["aggregation_eligibility"].startswith("withheld_nonadditive"))
        p,_,_,q,_=self.parse(z.replace("des sociétés qu’elle contrôle","des personnes de concert"))
        self.assertEqual(p,[])
        self.assertEqual(q[0]["reason"],"ambiguous_position_or_crossing")
    def test_exact_pdf_header_legal_suffix_only(self):
        z=TEXT.replace("Déclaration de franchissement de seuil","EXAMPLE SA\n\nDéclaration de franchissement de seuil").replace("6 000 000 actions EXAMPLE 2","6 000 000 actions EXAMPLE SA 2")
        p,_,_,q,_=self.parse(z)
        self.assertEqual(q,[])
        self.assertEqual(p[0]["reported_issuer_name"],"EXAMPLE")
        self.assertEqual(p[0]["reported_threshold_amount_issuer_name"],"EXAMPLE SA")
        for altered in (z.replace("EXAMPLE SA\n\n","EXAMPLE AG\n\n"), z.replace("actions EXAMPLE SA 2","actions EXAMPLE AG 2")):
            p,_,_,q,_=self.parse(altered)
            self.assertEqual(p,[])
            self.assertEqual(q[0]["reason"],"ambiguous_position_or_crossing")
        p,_,_,q,_=self.parse(z,row=dict(ROW,identificationsociete_iso_cd_isi="FR001400AJ45"))
        self.assertEqual(p,[])
        self.assertEqual(q[0]["reason"],"index_pdf_isin_mismatch_or_invalid")
    def test_index_isin_conflict(self):
        p,_,_,q,_=self.parse(row=dict(ROW,identificationsociete_iso_cd_isi="FR001400AJ45"))
        self.assertEqual(p,[]);self.assertEqual(q[0]['reason'],'index_pdf_isin_mismatch_or_invalid')
    def test_no_amendment_inference(self):
        p,_,_,q,_=self.parse(row=dict(ROW,informationdeposee_inf_upg_inf_inf_upg_sts="REC"))
        self.assertEqual(p,[]);self.assertEqual(q[0]['reason'],'notice_amendment_lineage_requires_reconciliation')
    def test_concert_hold(self):
        p,_,_,q,_=self.parse(TEXT.replace("la société BlackRock, Inc. (New York)","le concert composé d'un groupe familial et d'une société"))
        self.assertEqual(p,[]);self.assertEqual(q[0]['reason'],'joint_concert_or_unrecognized_holder')
    def test_pct_mismatch_hold(self):
        p,_,_,q,_=self.parse(TEXT.replace("6,00% du capital","7,00% du capital"))
        self.assertEqual(p,[]);self.assertEqual(q[0]['reason'],'denominator_percentage_mismatch')
    def test_allowlist_and_budget(self):
        self.assertEqual(source_url(ROW),ROW['url_de_recuperation'])
        with self.assertRaises(StageError):source_url(dict(ROW,url_de_recuperation="https://example.com/a.pdf"))
        with self.assertRaises(ValueError):index_url(13)
        with self.assertRaises(ValueError):validate_index(json.dumps({"total_count":2,"results":[ROW,ROW]}).encode(),2)
    def test_same_vote_denominator_and_combined_percentage(self):
        z=TEXT.replace("120 000 000 droits de vote","autant de droits de vote").replace(
            "6,00% du capital et 5,00% des droits\nde vote","6,00% du capital et des droits de vote").replace(
            "6 000 000 actions EXAMPLE 2","6 000 000actions EXAMPLE2").replace(
            "franchi en hausse","franchi indirectement en hausse")
        p,_,_,q,_=self.parse(z)
        self.assertEqual(q,[])
        self.assertEqual(p[0]["reported_capital_denominator"],"100000000")
        self.assertEqual(p[0]["voting_rights_denominator"],"100000000")
        self.assertEqual(p[0]["reported_capital_interest_pct"],p[0]["reported_voting_rights_pct"])
        self.assertIsNone(p[0]["shares"])
        p,_,_,q,_=self.parse(z.replace("100 000 000 actions représentant autant de droits de vote",
                                      "100 000 000 actions représentant 120 000 000 droits de vote"))
        self.assertEqual(p,[])
        self.assertEqual(q[0]["reason"],"combined_percentage_without_explicit_equal_vote_and_capital_denominators")
    def test_compound_exemption_notice_is_whole_document_hold(self):
        p,_,_,q,m=self.parse(TEXT.replace("-FS1072","-FS1072-DER13-DER14-EX05"))
        self.assertEqual(p,[])
        self.assertEqual(q[0]["reason"],"compound_threshold_exemption_or_concert_notice_requires_reconciliation")
        self.assertEqual(m["amf_notice_series"],"FS1072-DER13-DER14-EX05")
    def test_exact_plc_header_abbreviation_only(self):
        row=dict(ROW,identificationsociete_iso_nom_soc="EXAMPLE PUBLIC LIMITED COMPANY")
        z=TEXT.replace("Déclaration de franchissement de seuil","EXAMPLE PLC\n\nDéclaration de franchissement de seuil").replace("6 000 000 actions EXAMPLE 2","6 000 000 actions EXAMPLE PLC 2")
        p,_,_,q,_=self.parse(z,row=row)
        self.assertEqual(q,[])
        self.assertEqual(p[0]["reported_issuer_name"],"EXAMPLE PUBLIC LIMITED COMPANY")
        self.assertEqual(p[0]["reported_threshold_amount_issuer_name"],"EXAMPLE PLC")
        for altered in (z.replace("EXAMPLE PLC\n\n","OTHER PLC\n\n"),z.replace("actions EXAMPLE PLC 2","actions OTHER PLC 2")):
            p,_,_,q,_=self.parse(altered,row=row)
            self.assertFalse(p)
            self.assertTrue(q)
    def test_swiss_no_address_individual_only_parent_not_added(self):
        z=TEXT.replace(
            "la société BlackRock, Inc. (New York), agissant pour le compte de clients et de fonds dont elle assure la gestion 1, a déclaré avoir franchi en hausse",
            "la société de droit suisse Example AG a déclaré avoir franchi individuellement en hausse").replace(
            "Ce franchissement de seuil résulte d’une acquisition.",
            "Ce franchissement de seuil résulte d’une acquisition. À cette occasion, Example Group AG n’a franchi aucun seuil et déclare 8 000 000 actions EXAMPLE représentant 9 600 000 droits de vote, soit 8,00% du capital et 8,00% des droits de vote.")
        p,e,_,q,_=self.parse(z)
        self.assertEqual(q,[])
        self.assertEqual(len(p),1)
        self.assertEqual(p[0]["reported_holder_name"],"Example AG")
        self.assertEqual(p[0]["reported_holder_legal_form"],"AG")
        self.assertEqual(p[0]["reported_threshold_share_equivalent_count"],"6000000")
        self.assertEqual(len(e),1)
        self.assertIsNone(p[0]["ultimate_parent_id"])
        self.assertIsNone(p[0]["shares"])
        self.assertTrue(p[0]["aggregation_eligibility"].startswith("withheld_nonadditive"))
        for bad in (z.replace("de droit suisse Example AG","de droit suisse Example"),z.replace("individuellement en hausse","de concert en hausse"),z.replace("Ce franchissement de seuil résulte d’une acquisition.","")):
            p,_,_,q,_=self.parse(bad)
            self.assertFalse(p)
            self.assertTrue(q)
    def test_explicit_lp_source_definition_and_client_mandate(self):
        z=TEXT.replace("BlackRock, Inc.", "Example Partners, LP 1").replace(
            "agissant pour le compte de clients et de fonds dont elle assure la gestion 1",
            "agissant pour le compte de clients dans le cadre d’un mandat de gestion").replace(
            "pour le compte desdits clients\net fonds","pour le compte desdits clients")
        z += '\n1 Example Partners, LP est une « limited partnership » de droit du Delaware.'
        p,e,_,q,_=self.parse(z)
        self.assertEqual(q,[])
        self.assertEqual(p[0]["reported_holder_name"],"Example Partners, LP")
        self.assertEqual(p[0]["reported_holder_legal_form"],"LP")
        self.assertEqual(e[0]["reported_legal_form"],"LP")
        self.assertIn("not named beneficial holdings",p[0]["reported_notice_client_scope_basis"])
        self.assertIsNone(p[0]["ultimate_parent_id"])
        self.assertIsNone(p[0]["shares"])
        self.assertIsNone(e[0]["canonical_entity_id"])
        for bad in (z.replace("est une « limited partnership »","est un client"), z.replace("1 Example Partners, LP est","1 Other Partners, LP est")):
            p,_,_,q,_=self.parse(bad)
            self.assertFalse(p)
            self.assertEqual(q[0]["reason"],"holder_legal_entity_not_explicit")
        p,_,_,q,_=self.parse(z.replace("pour le compte desdits clients",""))
        self.assertEqual(q,[])
        self.assertNotIn("reported_notice_client_scope_basis",p[0])
    def test_explicit_lp_numbered_general_partner_and_notamment_supplement(self):
        z=TEXT.replace(
            "15 décembre 2026, la société BlackRock, Inc. (New York), agissant pour le compte de clients et de fonds dont elle assure la gestion 1, a déclaré",
            "14 décembre 2026, complété notamment par un courrier reçu le 15 décembre, la société Example Group LP 8 (New York), agissant pour le compte de fonds dont elle assure la gestion, a déclaré").replace(
            "desdits clients\net fonds","desdits fonds")
        z += "\n8 Contrôlée par son « general partner » [not staged]."
        a,e,_,q,_=self.parse(z)
        self.assertEqual(q,[])
        self.assertEqual(a[0]["reported_holder_name"],"Example Group LP")
        self.assertEqual(a[0]["reported_holder_legal_form"],"LP")
        self.assertIn("linked general-partner footnote",a[0]["reported_holder_legal_qualifier"])
        self.assertIn("not manager beneficial ownership",a[0]["reported_notice_managed_fund_scope_basis"])
        self.assertEqual(a[0]["declaration_received_date"],"2026-12-14")
        self.assertEqual(a[0]["declaration_supplement_received_date"],"2026-12-15")
        self.assertEqual(a[0]["declaration_supplement_received_date_raw"],"15 décembre")
        self.assertIsNone(e[0]["canonical_entity_id"])
        self.assertNotIn("[not staged]",str(e)+str(a))
        for k in ("original_public_filing_date","latest_position_specific_amendment_date","trade_date","shares","ultimate_parent_id"):
            self.assertIsNone(a[0][k])
        for bad in (z.replace("LP 8 (","LP 7 ("), z.replace("Contrôlée par son « general partner »","Client de son « general partner »"), z.replace("le 15 décembre,","le 15 novembre,"), z.replace("le 15 décembre,","le 16 décembre,")):
            a,_,_,q,_=self.parse(bad)
            self.assertFalse(a);self.assertTrue(q)
    def test_numbered_second_received_letter_is_separate_observation(self):
        z=TEXT.replace("Par courrier reçu","1. Par courrier reçu")
        second="2. Par un second courrier reçu le 15 décembre 2026, la société BlackRock, Inc. (New York) a déclaré avoir franchi en baisse, le 15 décembre 2026, le seuil de 5% du capital de la société EXAMPLE et détenir 4 000 000 actions EXAMPLE représentant autant de droits de vote, soit 4,00% du capital et 3,33% des droits de vote. Ce franchissement de seuil résulte d’une cession."
        p,_,_,q,_=self.parse(z+"\n"+second+"\n3. Par le même courrier, la déclaration d’intention suivante a été effectuée : le déclarant vise des acquisitions.")
        self.assertEqual(q,[]);self.assertEqual(len(p),2)
        self.assertEqual([x["reported_threshold_position_date"] for x in p],["2026-12-14","2026-12-15"])
        self.assertEqual([x["declaration_received_date"] for x in p],["2026-12-15","2026-12-15"])
        self.assertNotEqual(p[0]["position_id"],p[1]["position_id"])
        self.assertIn("not a public filing/amendment",p[1]["reported_distinct_second_received_letter_basis"])
        self.assertIsNone(p[1]["latest_position_specific_amendment_date"]);self.assertIsNone(p[1]["trade_date"])
        for bad in (second.replace("2.","3."),second.replace("BlackRock, Inc.","Another Corp."),second.replace("franchi en baisse, le 15","franchi en baisse, le 13")):
            p,_,_,q,_=self.parse(z+"\n"+bad)
            self.assertEqual(len(p),1);self.assertEqual(q[0]["reason"],"second_received_letter_identity_ordinal_or_dates_unresolved")
    def test_bare_indirect_group_keeps_two_explicit_nonadditive_crossings(self):
        z=TEXT.replace("la société BlackRock, Inc. (New York), agissant pour le compte de clients et de fonds dont elle assure la gestion 1, a déclaré","The Goldman Sachs Group, Inc. (New York City) a déclaré").replace("le 14 décembre 2026, le seuil","le 14 décembre 2026, indirectement par l’intermédiaire des sociétés qu’elle contrôle, le seuil").replace("pour le compte desdits clients\net fonds,","indirectement,")
        second="Par courrier reçu le 15 décembre 2026, The Goldman Sachs Group, Inc. (New York City) a déclaré avoir franchi en baisse, le 15 décembre 2026, indirectement par l’intermédiaire des sociétés qu’elle contrôle, le seuil de 5% du capital de la société EXAMPLE et détenir, indirectement, 4 000 000 actions EXAMPLE représentant autant de droits de vote, soit 4,00% du capital et 3,33% des droits de vote. Ce franchissement de seuil résulte d’une cession."
        p,e,_,q,_=self.parse(z+"\n"+second)
        self.assertFalse(q);self.assertEqual(len(p),2);self.assertEqual(len(e),2)
        self.assertEqual([x["reported_threshold_share_equivalent_count"] for x in p],["6000000","4000000"])
        for x in p:
            self.assertIn("no ultimate parent",x["reported_indirect_control_scope_basis"])
            self.assertIsNone(x["shares"]);self.assertIsNone(x["trade_date"])
        for bad in (z.replace("détenir, indirectement,","détenir, directement,"),z.replace("The Goldman Sachs Group, Inc.","Another Group, Inc."),z.replace("indirectement par l’intermédiaire des sociétés qu’elle contrôle,","")):
            p,_,_,q,_=self.parse(bad);self.assertFalse(p);self.assertTrue(q)
    def test_attached_actions_marker_requires_independent_explicit_exclusion_note(self):
        z=TEXT.replace("actions EXAMPLE 2 représentant","actions2 EXAMPLE représentant").replace("2 Dont 1 000 000 actions assimilées.","2 Le déclarant a précisé détenir par ailleurs 2 000 000 actions EXAMPLE pour le compte de clients (non prises en compte dans la\ndétention visée au 1er alinéa) pour lesquelles ceux-ci ont conservé l’exercice des droits de vote.")
        p,_,_,q,_=self.parse(z)
        self.assertFalse(q);self.assertEqual(len(p),1)
        self.assertEqual(p[0]["reported_threshold_share_equivalent_count"],"6000000")
        self.assertEqual(p[0]["reported_excluded_client_share_equivalent_count"],"2000000")
        self.assertEqual(p[0]["reported_excluded_client_amount_footnote"],2)
        self.assertIsNone(p[0]["shares"]);self.assertIsNone(p[0]["ultimate_parent_id"])
        for bad in (z.replace("actions2 EXAMPLE","actions4 EXAMPLE"), z.replace("non prises en compte","prises en compte"),z.replace("pour le compte desdits clients\net fonds","pour son propre compte")):
            p,_,_,q,_=self.parse(bad);self.assertFalse(p);self.assertTrue(q)
    def test_bare_corporation_requires_explicit_singular_declaration(self):
        z=TEXT.replace(
            "la société BlackRock, Inc. (New York), agissant pour le compte de clients et de fonds dont elle assure la gestion 1, a déclaré",
            "Example Corporation (New York City) a déclaré")
        p,e,_,q,_=self.parse(z)
        self.assertEqual(q,[])
        self.assertEqual(p[0]["reported_holder_name"],"Example Corporation")
        self.assertEqual(p[0]["reported_holder_legal_form"],"Corporation")
        self.assertIsNone(e[0]["canonical_entity_id"])
        self.assertIsNone(p[0]["ultimate_parent_id"])
        self.assertTrue(p[0]["aggregation_eligibility"].startswith("withheld_nonadditive"))
        for bad in (z.replace("Example Corporation","Example"),z.replace("a déclaré","et un autre a déclaré"),z.replace("a déclaré","ont déclaré"),z.replace("Example Corporation","le concert Example Corporation")):
            p,_,_,q,_=self.parse(bad)
            self.assertFalse(p)
            self.assertTrue(q)
    def test_plural_same_letters_without_address_strict_holder_and_receipt(self):
        z=TEXT.replace("Par courrier reçu", "Par courriers reçus").replace("la société BlackRock, Inc. (New York), agissant pour le compte de clients et de fonds dont elle assure la gestion 1, a déclaré", "la société Example Corporation (New York) a déclaré")
        second="Par les mêmes courriers, la société Example Corporation a déclaré avoir franchi en baisse, le 13 décembre 2026, le seuil de 5% des droits de vote de la société EXAMPLE et détenir 5 000 000 actions EXAMPLE représentant autant de droits de vote, soit 5,00% du capital et 4,17% des droits de vote. Ce franchissement de seuil résulte d’une cession."
        intent="Par les mêmes courriers, la déclaration d’intention suivante a été effectuée : le déclarant vise des acquisitions."
        p,_,_,q,_=self.parse(z+"\n"+intent+"\n"+second)
        self.assertEqual(q,[])
        self.assertEqual([a["reported_threshold_share_equivalent_count"] for a in p],["6000000","5000000"])
        self.assertEqual([a["declaration_received_date"] for a in p],["2026-12-15","2026-12-15"])
        self.assertEqual([a["reported_threshold_position_date"] for a in p],["2026-12-14","2026-12-13"])
        self.assertNotEqual(p[0]["position_id"],p[1]["position_id"])
        self.assertIn("same-letters",p[1]["declaration_received_date_basis"])
        self.assertIsNone(p[1]["latest_position_specific_amendment_date"])
        self.assertIsNone(p[1]["trade_date"])
        for bad in (z.replace("Par courriers reçus","Par courrier reçu")+"\n"+second, z+"\n"+second.replace("Example Corporation","Another Corporation")):
            p,_,_,q,_=self.parse(bad)
            self.assertEqual(len(p),1)
            self.assertEqual(q[0]["reason"],"same_letter_declaration_without_matching_prior_declarant")
    def test_same_letter_explicit_declaration_and_narrative_intent(self):
        z=TEXT.replace("la société BlackRock, Inc. (New York), agissant pour le compte de clients et de fonds dont elle assure la gestion 1, a déclaré", "la société Example Corporation (New York) a déclaré")
        second="Par le même courrier, la société Example Corporation (New York) a déclaré avoir franchi en baisse, le 13 décembre 2026, le seuil de 5% des droits de vote de la société EXAMPLE et détenir 5 000 000 actions EXAMPLE représentant autant de droits de vote, soit 5,00% du capital et 4,17% des droits de vote. Ce franchissement de seuil résulte d’une cession."
        p,e,_,q,_=self.parse(z+"\n"+second)
        self.assertEqual(q,[])
        self.assertEqual([a["reported_threshold_share_equivalent_count"] for a in p],["6000000","5000000"])
        self.assertEqual([a["declaration_received_date"] for a in p],["2026-12-15","2026-12-15"])
        self.assertEqual([a["reported_threshold_position_date"] for a in p],["2026-12-14","2026-12-13"])
        self.assertNotEqual(p[0]["position_id"],p[1]["position_id"])
        self.assertIn("same-letter",p[1]["declaration_received_date_basis"])
        self.assertTrue(all(a["latest_position_specific_amendment_date"] is None for a in p))
        p,_,_,q,_=self.parse(z+"\n"+second.replace("Example Corporation","Other Corporation"))
        self.assertEqual(len(p),1);self.assertEqual(q[0]["reason"],"same_letter_declaration_without_matching_prior_declarant")
        p,_,_,q,_=self.parse(z+"\nPar le même courrier, la déclaration d’intention suivante a été effectuée.")
        self.assertEqual(len(p),1);self.assertEqual(q,[])
    def test_explicit_european_legal_form_and_capital_wording(self):
        z=TEXT.replace("BlackRock, Inc.","européenne Example Industries").replace("capital composé de","capital de")
        p,e,_,q,_=self.parse(z)
        self.assertEqual(q,[]);self.assertEqual(p[0]["reported_holder_name"],"Example Industries")
        self.assertEqual(p[0]["reported_holder_legal_form"],"société européenne")
        self.assertEqual(p[0]["reported_capital_denominator"],"100000000")
        p,_,_,q,_=self.parse(z.replace("européenne Example","Example"))
        self.assertEqual(p,[]);self.assertTrue(q)
    def test_addressed_swiss_qualifier_and_us_company_note(self):
        z=TEXT.replace("BlackRock, Inc.","de droit suisse Example AG")
        p,e,_,q,_=self.parse(z)
        self.assertEqual(q,[]);self.assertEqual(p[0]["reported_holder_name"],"Example AG")
        self.assertEqual(p[0]["reported_holder_legal_form"],"AG")
        self.assertEqual(p[0]["reported_holder_legal_qualifier"],"de droit suisse")
        z=TEXT.replace("BlackRock, Inc.","de droit américain Example Company")+"\nLa société Example Company déclare agir indépendamment."
        p,e,_,q,_=self.parse(z)
        self.assertEqual(q,[]);self.assertEqual(p[0]["reported_holder_name"],"Example Company")
        self.assertEqual(p[0]["reported_holder_legal_qualifier"],"de droit américain")
        self.assertIsNone(p[0]["ultimate_parent_id"])
        p,_,_,q,_=self.parse(z.replace("La société Example Company déclare agir indépendamment","La société Other Company déclare agir indépendamment"))
        self.assertEqual(p,[]);self.assertTrue(q)
    def test_explicit_supplemented_letter_and_linked_fund_adviser_footnote(self):
        z=TEXT.replace("15 décembre 2026, la société BlackRock, Inc. (New York), agissant pour le compte de clients et de fonds dont elle assure la gestion 1, a déclaré",
                       "14 décembre 2026, complété par un courrier reçu le 15 décembre, la société Example Adviser, Inc.1 (New York) a déclaré").replace("pour le compte desdits clients\net fonds, ","")
        z += "\n1 Agissant en qualité d’« investment adviser » pour le compte de fonds. Example Adviser, Inc. agrège notamment les\n positions détenues par Example Fund Manager."
        a,_,_,q,_=self.parse(z)
        self.assertEqual(q,[])
        self.assertEqual(a[0]["declaration_received_date"],"2026-12-14")
        self.assertEqual(a[0]["declaration_supplement_received_date"],"2026-12-15")
        self.assertEqual(a[0]["declaration_supplement_received_date_raw"],"15 décembre")
        self.assertIn("not beneficial owner",a[0]["reported_fund_adviser_scope_basis"])
        for k in ("portfolio_as_of_date","latest_position_specific_amendment_date","original_public_filing_date","trade_date","ultimate_parent_id","shares"):
            self.assertIsNone(a[0][k])
        for bad in (z.replace("le 15 décembre,","le 15 novembre,"),z.replace("le 15 décembre,","le 16 décembre,"),z.replace("le 15 décembre,","le 13 décembre,")):
            a,_,_,q,_=self.parse(bad)
            self.assertFalse(a);self.assertTrue(q)
        for bad in (z.replace("Inc.1 (New York)","Inc.2 (New York)"),z.replace("Example Adviser, Inc. agrège","Other Adviser Inc. agrège")):
            a,_,_,q,_=self.parse(bad)
            self.assertEqual(q,[]);self.assertNotIn("reported_fund_adviser_scope_basis",a[0])
    def test_indirect_control_scope_requires_both_literal_clauses(self):
        z=TEXT.replace("le 14 décembre 2026, le seuil","le 14 décembre 2026, indirectement par l’intermédiaire des sociétés qu’elle contrôle, le seuil").replace("détenir, pour le compte desdits clients\net fonds,","détenir, indirectement,")
        a,_,_,q,_=self.parse(z)
        self.assertEqual(q,[])
        self.assertIn("no ultimate parent",a[0]["reported_indirect_control_scope_basis"])
        self.assertIsNone(a[0]["ultimate_parent_id"])
        for t in (z.replace("détenir, indirectement,","détenir"),z.replace("indirectement par l’intermédiaire des sociétés qu’elle contrôle, ","")):
            a,_,_,q,_=self.parse(t)
            self.assertEqual(q,[]);self.assertNotIn("reported_indirect_control_scope_basis",a[0])
    def test_explicit_swiss_anonymous_holder_legal_qualifier(self):
        z=TEXT.replace("BlackRock, Inc.","anonyme de droit suisse Example Finance")
        a,e,_,q,_=self.parse(z)
        self.assertEqual(q,[])
        self.assertEqual(a[0]["reported_holder_name"],"Example Finance")
        self.assertEqual(a[0]["reported_holder_legal_form"],"société anonyme")
        self.assertEqual(a[0]["reported_holder_legal_qualifier"],"de droit suisse")
        self.assertEqual(e[0]["reported_name"],"Example Finance")
        self.assertIsNone(e[0]["canonical_entity_id"])
        self.assertIsNone(a[0]["ultimate_parent_id"])
    def test_explicit_combined_managed_funds_scope_only(self):
        z=TEXT.replace("clients et de fonds","fonds").replace("desdits clients\net fonds","desdits fonds")
        a,_,_,q,_=self.parse(z)
        self.assertEqual(q,[])
        self.assertIn("not manager beneficial ownership",a[0]["reported_notice_managed_fund_scope_basis"])
        self.assertNotIn("reported_notice_client_fund_scope_basis",a[0])
        self.assertNotIn("reported_notice_fund_scope_name",a[0])
        self.assertEqual(a[0]["reported_threshold_share_equivalent_count"],"6000000")
        for k in ("shares","ultimate_parent_id","portfolio_as_of_date","trade_date"):
            self.assertIsNone(a[0][k])
        for bad in (z.replace("agissant pour le compte de fonds dont elle assure la gestion","agissant pour son propre compte"),z.replace("pour le compte desdits fonds","pour son propre compte")):
            a,_,_,q,_=self.parse(bad)
            self.assertEqual(q,[]);self.assertNotIn("reported_notice_managed_fund_scope_basis",a[0])
    def test_indirect_scope_comma_and_explicit_same_date(self):
        z=TEXT.replace("le 14 décembre 2026, le seuil","le 14 décembre 2026, indirectement, par l’intermédiaire des sociétés qu’elle contrôle, le seuil").replace("détenir, pour le compte desdits clients\net fonds,","détenir, à cette date, indirectement,")
        a,_,_,q,_=self.parse(z)
        self.assertEqual(q,[])
        self.assertIn("no ultimate parent",a[0]["reported_indirect_control_scope_basis"])
        self.assertIsNone(a[0]["ultimate_parent_id"])
        for bad in (z.replace("indirectement, par l’intermédiaire des sociétés qu’elle contrôle, ",""),z.replace("détenir, à cette date, indirectement,","détenir, directement,")):
            a,_,_,q,_=self.parse(bad)
            self.assertEqual(q,[]);self.assertNotIn("reported_indirect_control_scope_basis",a[0])
    def test_conflicting_declaration_page_footer_is_held(self):
        z=TEXT+"\n226C2371-FR0000130452-FS1072\n\f"+"Par courrier reçu le 15 décembre 2026, la société BlackRock, Inc. (New York) a déclaré avoir franchi en hausse, le 14 décembre 2026, le seuil de 5% de EXAMPLE et détenir 6 100 000 actions EXAMPLE représentant autant de droits de vote, soit 6,10% du capital et 5,08% des droits de vote. Ce franchissement de seuil résulte d’une acquisition.\n226C2371-FR0013183985-FS1072"
        p,_,_,q,_=self.parse(z)
        self.assertEqual(len(p),1);self.assertEqual(len(q),1)
        self.assertEqual(q[0]["reason"],"declaration_page_footer_isin_conflicts_with_notice_header")
        self.assertEqual(q[0]["source_pdf_page"],2)
        self.assertEqual(q[0]["reported_page_footer_isins"],["FR0013183985"])
        p,_,_,q,_=self.parse(z.replace("FR0013183985-FS1072","FR0000130452-FS1072"))
        self.assertEqual(len(p),2);self.assertEqual(q,[])
    def test_separate_same_named_fund_requires_previous_address_and_holding(self):
        z=TEXT.replace("BlackRock, Inc.","Example Investments Limited").replace("agissant pour le compte de clients et de fonds dont elle assure la gestion 1","agissant pour le compte du fonds Example Master ICAV dont elle assure la gestion").replace("pour le compte desdits clients\net fonds,","à cette date, pour le compte dudit fonds,")
        extra=" Par courrier reçu le 15 décembre 2026, la société Example Investments Limited, agissant pour le compte du fonds Example Master ICAV dont elle assure la gestion, a déclaré, à titre de régularisation, avoir franchi en hausse, le 15 décembre 2026, le seuil de 5% de EXAMPLE et détenir, à cette date, pour le compte dudit fonds, 6 100 000 actions EXAMPLE représentant autant de droits de vote, soit 6,10% du capital et 5,08% des droits de vote. Ce franchissement de seuil résulte d’une acquisition. Le déclarant a précisé détenir, au 15 décembre 2026, 100 000 actions EXAMPLE (prises en compte au premier alinéa). Le déclarant, a précisé détenir, au 15 décembre 2026, 6 200 000 actions EXAMPLE représentant autant de droits de vote, soit 6,20% du capital et 5,17% des droits de vote."
        p,_,_,q,_=self.parse(z+extra)
        self.assertEqual(len(p),2)
        self.assertTrue(all(x["reported_notice_fund_scope_name"]=="Example Master ICAV" and x["shares"] is None and x["ultimate_parent_id"] is None for x in p))
        self.assertEqual(q[0]["reason"],"additional_dated_non_crossing_holding_outside_threshold_adapter")
        self.assertEqual(q[0]["reported_additional_position_dates"],["2026-12-15"])
        for invalid in (extra.replace("Example Master ICAV","Other Master ICAV"),extra.replace("Example Investments Limited","Other Investments Limited"),extra.replace("pour le compte dudit fonds,","pour son propre compte,")):
            p,_,_,q,_=self.parse(z+invalid)
            self.assertEqual(len(p),1);self.assertEqual(q[0]["reason"],"joint_concert_or_unrecognized_holder")
    def test_separate_addressless_client_fund_repeat_exact_scope(self):
        z=TEXT.replace("BlackRock, Inc.","Example Inc.")
        second="Par courrier reçu le 15 décembre 2026, la société Example Inc., agissant pour le compte de clients et de fonds dont elle assure la gestion1, a déclaré avoir franchi en baisse, le 15 décembre 2026, le seuil de 5% du capital de la société EXAMPLE et détenir, pour le compte desdits clients et fonds, 4 900 000 actions EXAMPLE représentant autant de droits de vote, soit 4,90% du capital et 4,08% des droits de vote. Ce franchissement de seuil résulte d’une cession."
        p,_,_,q,_=self.parse(z+second)
        self.assertEqual(q,[])
        self.assertEqual([a["reported_threshold_share_equivalent_count"] for a in p],["6000000","4900000"])
        self.assertEqual([a["reported_threshold_position_date"] for a in p],["2026-12-14","2026-12-15"])
        self.assertIn("separate explicit receipt",p[1]["reported_repeated_client_fund_declarant_basis"])
        self.assertIn("not manager beneficial ownership",p[1]["reported_notice_client_fund_scope_basis"])
        self.assertNotEqual(p[0]["position_id"],p[1]["position_id"])
        for bad in (second.replace("Example Inc.","Other Inc."),second.replace("pour le compte desdits clients et fonds,","pour son propre compte,"),second.replace("Par courrier reçu le 15 décembre 2026","Par courrier reçu le 14 décembre 2026")):
            p,_,_,q,_=self.parse(z+bad)
            self.assertEqual(len(p),1);self.assertTrue(q)
        p,_,_,q,_=self.parse(z.replace("agissant pour le compte de clients et de fonds dont elle assure la gestion 1","agissant pour son propre compte")+second)
        self.assertEqual(len(p),1);self.assertTrue(q)

    def test_numbered_same_letter_addressless_crossing_not_intention(self):
        z=TEXT.replace("la société BlackRock, Inc. (New York), agissant pour le compte de clients et de fonds dont elle assure la gestion 1, a déclaré",
                       "la société Example Co. (New York) a déclaré").replace("Par courrier reçu","1. Par courrier reçu")
        intent="2. Par le même courrier, la déclaration d’intention suivante a été effectuée : le déclarant envisage un investissement."
        second="3. Par le même courrier, la société Example Co. a déclaré avoir franchi en baisse, le 15 décembre 2026, le seuil de 5% de EXAMPLE et détenir 4 900 000 actions EXAMPLE représentant autant de droits de vote, soit 4,90% du capital et 4,08% des droits de vote. Ce franchissement de seuil résulte d’une cession."
        p,_,_,q,_=self.parse(z+"\n"+intent+"\n"+second)
        self.assertEqual(q,[]);self.assertEqual(len(p),2)
        self.assertEqual(p[1]["source_declaration_ordinal"],2)
        self.assertEqual(p[1]["reported_notice_printed_declaration_ordinal"],3)
        self.assertEqual(p[1]["declaration_received_date"],"2026-12-15")
        self.assertIn("narrative intention not a holding",p[1]["reported_same_letter_declarant_basis"])
        self.assertIsNone(p[1]["latest_position_specific_amendment_date"])
        self.assertIsNone(p[1]["trade_date"])
        for bad in (second.replace("Example Co.","Other Co."),second.replace("3. ",""),second.replace("3. ","1. ")):
            p,_,_,q,_=self.parse(z+"\n"+intent+"\n"+bad)
            self.assertEqual(len(p),1);self.assertTrue(q)

    def test_numeric_denominator_de_rights_with_optional_comma(self):
        t=TEXT.replace("120 000 000 droits de vote.","120 000 000 de droits de vote, en application du règlement.")
        p,_,_,q,_=self.parse(t)
        self.assertEqual(q,[]);self.assertEqual(p[0]["voting_rights_denominator"],"120000000")
        p,_,_,q,_=self.parse(t+"\nSur la base d'un capital composé de 100 000 000 actions représentant 130 000 000 de droits de vote.")
        self.assertEqual(p,[]);self.assertEqual(q[0]["reason"],"missing_or_ambiguous_denominator")

    def test_fund_then_client_literal_repeated_article_and_control_pronoun(self):
        z=TEXT.replace("clients et de fonds","fonds et de clients").replace("desdits clients\net fonds","des desdits fonds et clients")
        p,_,_,q,_=self.parse(z)
        self.assertEqual(q,[]);self.assertIn("not manager beneficial",p[0]["reported_notice_client_fund_scope_basis"])
        for bad in (z.replace("agissant pour le compte de fonds et de clients dont elle assure la gestion","agissant pour son propre compte"),z.replace("des desdits fonds et clients","son propre compte")):
            p,_,_,q,_=self.parse(bad);self.assertEqual(q,[]);self.assertNotIn("reported_notice_client_fund_scope_basis",p[0])
        z=TEXT.replace("le 14 décembre 2026, le seuil","le 14 décembre 2026, indirectement par l’intermédiaire des sociétés qu’il contrôle, le seuil").replace("détenir, pour le compte desdits clients\net fonds,","détenir, indirectement,")
        p,_,_,q,_=self.parse(z)
        self.assertEqual(q,[]);self.assertIn("no ultimate parent",p[0]["reported_indirect_control_scope_basis"])
        self.assertIsNone(p[0]["ultimate_parent_id"])
        p,_,_,q,_=self.parse(z.replace("détenir, indirectement,","détenir, directement,"))
        self.assertEqual(q,[]);self.assertNotIn("reported_indirect_control_scope_basis",p[0])

    def test_prior_quantity_mismatch_keeps_identity_only_for_literal_third_crossing(self):
        z=TEXT.replace("la société BlackRock, Inc. (New York), agissant pour le compte de clients et de fonds dont elle assure la gestion 1, a déclaré", "la société Example Co. (New York) a déclaré").replace("Par courrier reçu","1. Par courrier reçu").replace("6,00% du capital","7,00% du capital")
        intent="2. Par le même courrier, la déclaration d’intention suivante a été effectuée : le déclarant envisage un investissement."
        second="3. Par le même courrier, la société Example Co. a déclaré avoir franchi en baisse, le 15 décembre 2026, le seuil de 5% de EXAMPLE et détenir 4 900 000 actions EXAMPLE représentant autant de droits de vote, soit 4,90% du capital et 4,08% des droits de vote. Ce franchissement de seuil résulte d’une cession."
        p,_,_,q,_=self.parse(z+"\n"+intent+"\n"+second)
        self.assertEqual(len(p),1)
        self.assertEqual(p[0]["reported_threshold_share_equivalent_count"],"4900000")
        self.assertEqual(p[0]["reported_notice_printed_declaration_ordinal"],3)
        self.assertIn("identity only",p[0]["reported_previous_addressed_quantity_held_basis"])
        self.assertEqual(len(q),1)
        self.assertEqual(q[0]["reason"],"denominator_percentage_mismatch")
        self.assertEqual(q[0]["reported_capital_interest_pct"],"7.00")
        self.assertEqual(q[0]["reported_threshold_share_equivalent_count"],"6000000")
        for bad in (second.replace("Example Co.","Other Co."),second.replace("3. ",""),second.replace("3. ","2. "),second.replace("4,90%","4,00%"),second.replace("Example Co.","Example Co. (New York)")):
            p,_,_,q,_=self.parse(z+"\n"+intent+"\n"+bad)
            self.assertFalse(p);self.assertTrue(q)
        p,_,_,q,_=self.parse(z+"\n"+second)
        self.assertFalse(p);self.assertTrue(q)

    def test_numbered_dated_denominators_sas_repeat_and_later_non_crossing_hold(self):
        z="""226C2371
FR0000130452-FS1072
15 décembre 2026
1. Par courrier reçu le 13 décembre 2026, complété notamment par un courrier reçu le 15 décembre, la société par actions simplifiée Example Capital1 (Paris) a déclaré, à titre de régularisation, avoir franchi en baisse, le 4 mai 2022, le seuil de 5% du capital et détenir, à cette date, 5 000 000 actions EXAMPLE représentant autant de droits de vote, soit 5,00% du capital et 4,00% des droits de vote de cette société2.
Ce franchissement de seuil résulte d'une augmentation du capital.
2. Par le même courrier, la société par actions simplifiée Example Capital1 a déclaré, à titre de régularisation, avoir franchi en hausse, le 28 juillet 2022, le seuil de 5% des droits de vote et détenir, à cette date, 5 000 000 actions EXAMPLE représentant 10 000 000 droits de vote, soit 4,00% du capital et 8,00% des droits de vote de cette société3.
Ce franchissement de seuil résulte de droits de vote double.
Le déclarant a précisé détenir, au 12 décembre 2026, 5 000 000 actions EXAMPLE représentant 10 000 000 droits de vote, soit 3,33% du capital et 6,67% des droits de vote de cette société4.
1 Mention légale.
2 Sur la base d’un capital composé, à cette date, de 100 000 000 actions représentant 125 000 000 droits de vote.
3 Sur la base d’un capital composé, à cette date, de 125 000 000 actions représentant 125 000 000 droits de vote.
4 Sur la base d’un capital composé de 150 000 000 actions représentant 150 000 000 droits de vote.
"""
        p,_,_,q,_=self.parse(z)
        self.assertEqual([x["reported_threshold_position_date"] for x in p],["2022-05-04","2022-07-28"])
        self.assertEqual([x["reported_position_specific_denominator_footnote"] for x in p],[2,3])
        self.assertEqual([x["reported_capital_denominator"] for x in p],["100000000","125000000"])
        self.assertEqual([x["reported_threshold_voting_rights_total"] for x in p],["5000000","10000000"])
        self.assertTrue(all(x["reported_holder_name"]=="Example Capital" and x["declaration_received_date"]=="2026-12-13" and x["declaration_supplement_received_date"]=="2026-12-15" and x["latest_position_specific_amendment_date"] is None and x["trade_date"] is None and x["shares"] is None for x in p))
        self.assertEqual(len(q),1)
        self.assertEqual(q[0]["reason"],"additional_dated_non_crossing_holding_outside_threshold_adapter")
        self.assertEqual(q[0]["reported_additional_position_dates"],["2026-12-12"])
        self.assertEqual(q[0]["reported_additional_voting_rights_denominator"],"150000000")
        for bad in (z.replace("cette société3.", "cette société2."),z.replace("cette société3.", "cette société4."),z.replace("cette société3.", "cette société."),z.replace("Capital1 a déclaré","Other1 a déclaré"),z.replace("Capital1 a déclaré","Capital2 a déclaré"),z.replace("1 Mention légale.","8 Mention légale.")):
            p,_,_,q,_=self.parse(bad)
            self.assertLess(len(p),2);self.assertTrue(q)
        p,_,_,q,_=self.parse(z.replace("3 Sur la base","2 Sur la base"))
        self.assertFalse(p);self.assertEqual(q[0]["reason"],"missing_or_ambiguous_denominator")

    def test_printed_rectificatif_compound_div_header_staged_as_lineage_hold(self):
        z=TEXT.replace("FR0000130452-FS1072","FR0000130452-FS1072-DIV19").replace("Déclaration de franchissement de seuil","Déclaration de franchissement de seuil\nRectificatif à D&I 226C2369 du 14 décembre 2026")
        p,e,sec,q,m=self.parse(z)
        self.assertFalse(p);self.assertFalse(e);self.assertFalse(sec)
        self.assertEqual(q[0]["reason"],"notice_amendment_lineage_requires_reconciliation")
        self.assertEqual(q[0]["reported_notice_correction_reference_number"],"226C2369")
        self.assertEqual(q[0]["reported_notice_correction_reference_document_date"],"2026-12-14")
        self.assertEqual(m["metadata_status"],"NEW")
        self.assertIsNone(m["metadata_linked_information_unit_id"])
        p,_,_,q,m=self.parse(z.replace("Rectificatif à D&I 226C2369 du 14 décembre 2026",""))
        self.assertFalse(p);self.assertEqual(q[0]["reason"],"compound_threshold_exemption_or_concert_notice_requires_reconciliation")


    def test_public_statutory_cdc_scope_exact_table_only(self):
        z="""226C2371
FR0000130452-FS1072
15 décembre 2026
Par courrier reçu le 15 décembre 2026, la Caisse des dépôts et consignations (CDC) (Paris) a déclaré avoir franchi en baisse, le 14 décembre 2026, indirectement par l’intermédiaire des sociétés CDC Croissance1 et CDC Tech Premium2 qu’elle contrôle, le seuil de 5% du capital de la société EXAMPLE et détenir, indirectement, 4 500 000 actions EXAMPLE représentant autant de droits de vote, soit 4,50% du capital et 3,75% des droits de vote.
                    Actions   % capital   Droits de vote   % droits de vote
 CDC (en direct)    0         0           0               0
 CDC Croissance1    1 500 000  1,50       1 500 000       1,25
 CDC Tech Premium2  3 000 000  3,00       3 000 000       2,50
 Total CDC          4 500 000  4,50       4 500 000       3,75
Ce franchissement de seuil résulte d’une cession.
1 Contrôlée à 100% par la CDC.
2 SICAV gérée par la société de gestion CDC Croissance, elle-même détenue par la CDC.
3 Sur la base d'un capital composé de 100 000 000 actions représentant 120 000 000 droits de vote.
"""
        p,e,sec,q,_=self.parse(z)
        self.assertEqual(q,[]);self.assertEqual(len(p),1);self.assertEqual(len(e),1)
        self.assertEqual(p[0]["reported_holder_name"],"Caisse des dépôts et consignations")
        self.assertEqual(p[0]["reported_threshold_share_equivalent_count"],"4500000")
        self.assertEqual([x["reported_threshold_share_equivalent_count"] for x in p[0]["reported_control_scope_components_nonadditive"]],["0","1500000","3000000"])
        self.assertIn("no ultimate parent",p[0]["reported_indirect_control_scope_basis"])
        self.assertIn("LEGIARTI000019300481",p[0]["reported_public_institution_identity_evidence_url"])
        self.assertTrue(all(p[0][k] is None for k in ("shares","ultimate_parent_id","trade_date","portfolio_as_of_date","latest_position_specific_amendment_date")))
        for bad in (z.replace("Caisse des dépôts et consignations", "Caisse inconnue"), z.replace("CDC (en direct)","Other"),
                    z.replace("1 500 000  1,50","1 600 000  1,50"),z.replace("CDC Croissance1 et CDC Tech Premium2","autres sociétés"),
                    z.replace("détenir, indirectement,","détenir, directement,"),z.replace("Contrôlée à 100%","Contrôlée à 99%"),
                    z.replace("3 000 000       2,50","3 100 000       2,50"),z.replace("Total CDC          4 500 000","Total CDC          4 600 000")):
            p,_,_,q,_=self.parse(bad);self.assertFalse(p);self.assertTrue(q)

    def test_client_funds_sous_gestion_literal_pair(self):
        z=TEXT.replace("dont elle assure la gestion 1","sous gestion")
        p,_,_,q,_=self.parse(z)
        self.assertEqual(q,[]);self.assertEqual(len(p),1)
        self.assertIn("not manager beneficial ownership",p[0]["reported_notice_client_fund_scope_basis"])
        self.assertEqual(p[0]["reported_threshold_share_equivalent_count"],"6000000")
        for bad in (z.replace("pour le compte desdits clients\net fonds","pour son propre compte"),
                    z.replace("clients et de fonds sous gestion","clients et de fonds non gérés")):
            p,_,_,q,_=self.parse(bad);self.assertEqual(q,[]);self.assertNotIn("reported_notice_client_fund_scope_basis",p[0])


    def test_vega_exact_manager_named_fcpe_scope(self):
        z=TEXT.replace("BlackRock, Inc. (New York), agissant pour le compte de clients et de fonds dont elle assure la gestion 1","Vega Investment Solutions1 (43 avenue Pierre Mendès France, 75013 Paris), agissant pour le compte du FCPE Example Plus dont elle assure la gestion").replace("pour le compte desdits clients\net fonds","pour le compte dudit FCPE")
        z+="\n1 Contrôlée par Groupe BPCE. La société Vega Investment Solutions déclare agir indépendamment de la société qui la contrôle.\n"
        p,_,_,q,_=self.parse(z);self.assertEqual(q,[]);self.assertEqual(len(p),1)
        self.assertEqual(p[0]["reported_notice_fund_scope_name"],"Example Plus")
        self.assertEqual(p[0]["reported_fund_type_as_printed"],"FCPE")
        self.assertIsNone(p[0]["ultimate_parent_id"])
        for bad in (z.replace("Vega Investment Solutions1","Other Manager1"),z.replace("pour le compte dudit FCPE","pour son propre compte"),z.replace("déclare agir indépendamment","ne déclare pas agir indépendamment")):
            p,_,_,q,_=self.parse(bad);self.assertFalse(p);self.assertTrue(q)

    def test_german_manager_repeated_fund_crossing_and_number_conflict(self):
        z="""226C1573
FR0004163111-FS0818
18 septembre 2026
1. Par courriers reçus le 17 septembre 2026, la société de droit allemand DWS Investment GmbH1 (Berlin), agissant pour le compte de fonds dont elle assure la gestion, a déclaré avoir franchi en hausse, le 11 septembre 2026, le seuil de 5% du capital de la société GENFIT et détenir, à cette date, pour le compte desdits fonds, 6 000 000 actions GENFIT2 représentant autant de droits de vote, soit 6,00% du capital et 5,00% des droits de vote.
Ce franchissement de seuil résulte d’une réception.
2. Par courrier reçu le 18 septembre 2026, la société de droit allemand DWS Investment GmbH1, agissant pour le compte de fonds dont elle assure la gestion, a déclaré avoir franchi en baisse, le 15 septembre 2026, le seuil de 5% du capital de la société GENFIT et détenir, pour le compte desdits fonds, 4 800 000 actions GENFIT4 représentant autant de droits de vote, soit 4,80% du capital et 4,00% des droits de vote.
Ce franchissement de seuil résulte d’une restitution.
1 DWS Investment GmbH agit en qualité d’« investment firm ».
3 Sur la base d'un capital composé de 100 000 000 actions représentant 120 000 000 droits de vote.
226C1673-FR0004163111-FS0818
"""
        row=dict(ROW,identificationsociete_iso_nom_soc="GENFIT",identificationsociete_iso_cd_isi="FR0004163111",uin_dat_amf="2026-09-21T09:01:00+00:00")
        p,_,_,q,m=self.parse(z,row)
        self.assertEqual([a["reported_threshold_share_equivalent_count"] for a in p],["6000000","4800000"])
        self.assertTrue(all(a["reported_holder_name"]=="DWS Investment GmbH" and a["reported_holder_legal_qualifier"]=="de droit allemand" and a["reported_notice_footer_numbers"]==["226C1673"] and a["shares"] is None for a in p))
        self.assertEqual(q[0]["reason"],"notice_header_footer_number_conflict_requires_lineage_review")
        self.assertIn("226C1573",m["notice_header_identity_metadata_evidence_url"])
        for bad in (z.replace("GmbH1, agissant","GmbH2, agissant"),z.replace("18 septembre 2026, la société","17 septembre 2026, la société"),z.replace("15 septembre 2026, le seuil","10 septembre 2026, le seuil"),z.replace("détenir, pour le compte desdits fonds","détenir, pour son propre compte")):
            p,_,_,q,_=self.parse(bad,row);self.assertEqual(len(p),1);self.assertTrue(q)
        p,_,_,q,_=self.parse(z.replace("226C1673-FR","226C1663-FR"),row)
        self.assertFalse(p);self.assertEqual(q[0]["reason"],"notice_header_footer_number_conflict_requires_lineage_review")

    def test_reviewed_morgan_address_and_indirect_scope(self):
        z="""226C1530
FR0000051807-FS805
14 septembre 2026
Par un courrier reçu le 14 septembre 2026, la société Morgan Stanley (c/o The Corporation Trust Company (DE), Corporation Trust Centre, 1209 Orange Street, Wilmington, Delaware DE 19801, Etats-Unis) a déclaré avoir franchi en baisse, le 8 septembre 2026, indirectement par l’intermédiaire des sociétés qu’elle contrôle, le seuil de 5% du capital de la société TELEPERFORMANCE et détenir, indirectement, 2 919 420 actions TELEPERFORMANCE représentant autant de droits de vote, soit 4,88% du capital et 4,75% des droits de vote de cette société1.
Ce franchissement de seuil résulte d’une cession.
1 Sur la base d'un capital composé de 59 874 365 actions représentant 61 482 791 droits de vote.
"""
        row=dict(ROW,identificationsociete_iso_nom_soc="TELEPERFORMANCE",identificationsociete_iso_cd_isi="FR0000051807",uin_dat_amf="2026-09-21T09:01:00+00:00")
        p,e,s,q,_=self.parse(z,row)
        self.assertEqual(q,[]);self.assertEqual(len(p),1);self.assertEqual(p[0]["reported_holder_name"],"Morgan Stanley")
        self.assertEqual(p[0]["reported_threshold_share_equivalent_count"],"2919420")
        self.assertIn("reported_indirect_control_scope_basis",p[0]);self.assertIsNone(p[0]["ultimate_parent_id"])
        for number in ("226C1396","226C1381","226C1370","226C1358","226C1324","226C1271"):
            p,_,_,q,_=self.parse(z.replace("226C1530",number),row)
            self.assertEqual(q,[]);self.assertEqual(len(p),1)
        for bad in (z.replace("Morgan Stanley","Other Company"),z.replace("1209 Orange","1208 Orange"),z.replace("détenir, indirectement,","détenir, directement,"),z.replace("2 919 420","2 019 420"),z.replace("226C1530","226C1531")):
            p,_,_,q,_=self.parse(bad,row);self.assertFalse(p);self.assertTrue(q)

    def test_r41_exact_artisan_delaware_partnership_and_scope(self):
        z="""226C1395
FR0000121220-FS0770
27 août 2026
Par courrier reçu le 27 août 2026, la société de droit de l’Etat du Delaware Artisan Partners Limited Partnership 1 (1209 Orange Street, Corporate Trust Center, c/o The Corporation Trust Company, Wilmington, Delaware 19801, Etats-Unis), agissant pour le compte de fonds et de clients dont elle assure la gestion, a déclaré avoir franchi en baisse, le 21 août 2026, le seuil de 10% du capital de la société SODEXO et détenir, pour le compte desdits fonds et clients, 14 739 821 actions SODEXO représentant 15 796 964 droits de vote, soit 9,99% du capital et 7,24% des droits de vote de cette société2.
Ce franchissement de seuil résulte d’une cession.
1 Contrôlée par la société Artisan Investments GP LLC (agissant en qualité de « general partner »).
2 Sur la base d’un capital composé de 147 454 887 actions représentant 218 113 229 droits de vote.
"""
        row=dict(ROW,identificationsociete_iso_nom_soc="SODEXO",identificationsociete_iso_cd_isi="FR0000121220",uin_dat_amf="2026-09-04T09:01:00+00:00")
        p,_,_,q,_=self.parse(z,row)
        self.assertEqual(q,[]);self.assertEqual(len(p),1)
        self.assertEqual(p[0]['reported_holder_name'],'Artisan Partners Limited Partnership')
        self.assertEqual(p[0]['reported_holder_legal_form'],'Limited Partnership')
        self.assertEqual(p[0]['reported_threshold_share_equivalent_count'],'14739821')
        self.assertEqual(p[0]['reported_threshold_voting_rights_total'],'15796964')
        self.assertIn('reported_notice_client_fund_scope_basis',p[0])
        self.assertIsNone(p[0]['shares']);self.assertIsNone(p[0]['ultimate_parent_id'])
        for bad in (z.replace('226C1395','226C1398'),z.replace('Artisan Investments GP LLC','Other GP LLC'),
                    z.replace('desdits fonds et clients','son propre compte'),z.replace('Limited Partnership','Investment Company'),
                    z.replace('14 739 821','11 739 821'),z.replace('21 août 2026','28 août 2026')):
            p,_,_,q,_=self.parse(bad,row);self.assertFalse(p);self.assertTrue(q)

    def test_reviewed_swiss_named_business_scope_nonadditive_exact_table(self):
        z="""226C1502
FR0013227113-FS0797
10 septembre 2026
Par courrier reçu le 8 septembre 2026, la société de droit suisse UBS Group AG - Investment Bank & Global Wealth Management (Bahnhofstrasse 45, CH-8001 Zurich, Suisse) a déclaré avoir franchi en baisse, le 4 septembre 2026, indirectement par l’intermédiaire des sociétés qu’elle contrôle, le seuil de 5% du capital de la société SOITEC et détenir, indirectement, 1 766 988 actions SOITEC représentant autant de droits de vote, soit 4,93% du capital et 3,95% des droits de vote de cette société1, répartis comme suit :
                          Actions       % capital        Droits de vote       % droits de vote
 UBS AG                   1 450 483      4,05          1 450 483      3,24
 UBS Europe SE            272 242        0,76          272 242        0,61
 UBS Securities LLC       10 499         0,03          10 499         0,02
 UBS Switzerland AG       33 764         0,09          33 764         0,08
 Total UBS Group AG       1 766 988      4,93          1 766 988      3,95
Ce franchissement de seuil résulte d’une cession.
1 Sur la base d’un capital composé de 35 814 320 actions représentant 44 783 317 droits de vote.
"""
        row=dict(ROW,identificationsociete_iso_nom_soc="SOITEC",identificationsociete_iso_cd_isi="FR0013227113",uin_dat_amf="2026-09-21T09:01:00+00:00")
        p,e,s,q,_=self.parse(z,row);self.assertEqual(q,[]);self.assertEqual(len(p),1);self.assertEqual(len(e),1)
        self.assertEqual(p[0]["reported_holder_name"],"UBS Group AG - Investment Bank & Global Wealth Management")
        self.assertEqual(len(p[0]["reported_reviewed_swiss_scope_components_nonadditive"]),4);self.assertIsNone(p[0]["shares"])
        p,_,_,q,_=self.parse(z.replace("226C1502","226C1357"),row)
        self.assertEqual(q,[]);self.assertEqual(len(p),1)
        p,_,_,q,_=self.parse(z.replace("226C1502","226C1357").replace("272 242","272 241",1),row)
        self.assertFalse(p);self.assertTrue(q)
        for bad in (z.replace("272 242","272 241",1),z.replace("Total UBS Group AG","Total"),z.replace("détenir, indirectement,","détenir, directement,"),z.replace("Investment Bank & Global Wealth Management","Investment Bank")):
            p,_,_,q,_=self.parse(bad,row);self.assertFalse(p);self.assertTrue(q)

    def test_reviewed_individual_fdj_sections_and_parent_conflict(self):
        z="""226C1501
FR0013451333-FS0796
10 septembre 2026
1. Par courrier reçu le 9 septembre 2026, la société Goldman Sachs International (Plumtree Court, 25 Shoe Lane, London, EC4A 4AU, Royaume-Uni) a déclaré avoir franchi individuellement en baisse, le 3 septembre 2026, le seuil de 5% des droits de vote de la société FDJ UNITED et détenir, à cette date, individuellement, 13 352 864 actions FDJ UNITED représentant autant de droits de vote, soit 7,21% du capital et 4,99% des droits de vote de cette société1.
Ce franchissement de seuil résulte d’une cession.
A cette occasion, la société The Goldman Sachs Group, Inc. (Example) a précisé n’avoir franchi aucun seuil et détient, au 3 septembre 2026, indirectement par l’intermédiaire des sociétés qu’elle contrôle, 13 807 653 actions FDJ UNITED représentant autant de droits de vote, soit 7,45% du capital et 5,16% des droits de vote.
 Goldman Sachs International     13 352 864     7,21    13 352 864    4,99
 Total Goldman Sachs Group, Inc.  13 807 653     7,45    13 807 653    5,16
Au titre de l’article L. 233-9 I, 6° du code de commerce.
1 Sur la base d'un capital composé de 185 270 000 actions représentant 267 389 703 droits de vote.
2. Par un courrier reçu le 10 septembre 2026, la société Goldman Sachs International (Plumtree Court, 25 Shoe Lane, London, EC4A 4AU, Royaume-Uni) a déclaré avoir franchi individuellement en hausse, le 4 septembre 2026, le seuil de 5% des droits de vote de la société FDJ UNITED et détenir, individuellement, 14 586 264 actions FDJ UNITED représentant autant de droits de vote, soit 7,87% du capital et 5,46% des droits de vote de cette société1.
Ce franchissement de seuil résulte d’une acquisition.
A cette occasion, la société The Goldman Sachs Group, Inc. (Example) a précisé n’avoir franchi aucun seuil et détient, au 4 septembre 2026, indirectement par l’intermédiaire des sociétés qu’elle contrôle, 15 057 253 actions FDJ UNITED représentant autant de droits de vote, soit 8,13% du capital et 5,63% des droits de vote.
 Goldman Sachs International      14 586 264      7,87     14 586 264      5,46
 Total Goldman Sachs Group, Inc.   15 057 252      8,13     15 057 253      5,63
Au titre de l’article L. 233-9 I, 6° du code de commerce.
"""
        row=dict(ROW,identificationsociete_iso_nom_soc="FDJ UNITED",identificationsociete_iso_cd_isi="FR0013451333",uin_dat_amf="2026-09-21T09:01:00+00:00")
        p,e,s,q,_=self.parse(z,row);self.assertEqual(len(p),2);self.assertEqual(len(q),1)
        self.assertEqual([x["reported_threshold_share_equivalent_count"] for x in p],["13352864","14586264"])
        self.assertEqual([x["reported_threshold_position_date"] for x in p],["2026-09-03","2026-09-04"])
        self.assertEqual(q[0]["reason"],"non_crossing_scope_narrative_table_amount_conflict");self.assertEqual(q[0]["reported_table_equivalent_count"],"15057252")
        self.assertTrue(all(x["reported_holder_name"]=="Goldman Sachs International" and x["ultimate_parent_id"] is None and x["shares"] is None for x in p))
        for bad in (z.replace("13 352 864     7,21","13 352 863     7,21"),z.replace("4 septembre 2026, le seuil","3 septembre 2026, le seuil"),z.replace("2. Par un courrier","3. Par un courrier")):
            p,_,_,q,_=self.parse(bad,row);self.assertLess(len(p),2);self.assertTrue(q)

    def test_reviewed_parvus_self_declaring_fund_source_table_only(self):
        z="""226C1485
FR0013258662-FS0791
8 septembre 2026
Par courrier reçu le 8 septembre 2026, la société Parvus European Opportunities Master Fund (P.O. Box 309 Ugland House, South Church Street, George Town, Grand Cayman KY1-1104, Iles Caïmans) a déclaré avoir franchi individuellement en hausse, le 2 septembre 2026, le seuil de 5% du capital de la société AYVENS et détenir, individuellement, 39 204 392 actions AYVENS représentant autant de droits de vote, soit 5,001% du capital et 3,23% des droits de vote de cette société1.
Ce franchissement de seuil résulte d’une acquisition.
À cette occasion, la société Parvus Asset Management Jersey Limited2 n’a franchi aucun seuil et détient, au 2 septembre 2026, pour le compte de clients et fonds, 103 522 222 actions AYVENS représentant autant de droits de vote, soit 13,21% du capital et 8,53% des droits de vote de cette société2, répartis comme suit :
 Parvus European Opportunities Master Fund   39 204 392   5,001   39 204 392   3,23
 Other Fund   10 000 000   1,27   10 000 000   0,82
1 Sur la base d’un capital composé de 783 862 091 actions représentant 1 213 511 383 droits de vote.
"""
        row=dict(ROW,identificationsociete_iso_nom_soc="AYVENS",identificationsociete_iso_cd_isi="FR0013258662",uin_dat_amf="2026-09-21T09:01:00+00:00")
        p,e,s,q,_=self.parse(z,row);self.assertEqual(q,[]);self.assertEqual(len(p),1)
        self.assertEqual(p[0]["reported_holder_name"],"Parvus European Opportunities Master Fund");self.assertIn("reported_self_declaring_fund_scope_basis",p[0])
        self.assertEqual(e[0]["entity_type"],"reported_fund_declarant_unresolved");self.assertIsNone(p[0]["ultimate_parent_id"])
        for bad in (z.replace("39 204 392   5,001","39 204 391   5,001"),z.replace("n’a franchi aucun seuil","a franchi le même seuil"),z.replace("détenir, individuellement,","détenir, indirectement,")):
            p,_,_,q,_=self.parse(bad,row);self.assertFalse(p);self.assertTrue(q)

    def test_reviewed_trowe_explicit_mandate_distinct_disjunctive_control_note(self):
        z="""226C1474
FR0010112524-FS0790
7 septembre 2026
Par courrier reçu le 4 septembre 2026, la société T. Rowe Price Associates, Inc.1 (1307 Point Street, Baltimore, MD 21231, Etats-Unis) agissant pour le compte de fonds et de clients dans le cadre de mandats de gestion, a déclaré avoir franchi en baisse, le 2 septembre 2026, les seuils de 5% du capital et des droits de vote de la société NEXITY et détenir 2 781 066 actions NEXITY représentant autant de droits de vote, soit 4,95% du capital et des droits de vote de cette société2.
Ce franchissement de seuils résulte d’une cession.
1 Contrôlée par la société T. Rowe Price Group, Inc qui ne détient pas de participation ou n’intervient pas pour son compte.
2 Sur la base d’un capital composé de 56 129 724 actions représentant autant de droits de vote.
"""
        row=dict(ROW,identificationsociete_iso_nom_soc="NEXITY",identificationsociete_iso_cd_isi="FR0010112524",uin_dat_amf="2026-09-21T09:01:00+00:00")
        p,e,s,q,_=self.parse(z,row);self.assertEqual(q,[]);self.assertEqual(len(p),1);self.assertIn("reported_declarant_client_fund_mandate_basis",p[0]);self.assertIsNone(p[0]["ultimate_parent_id"])
        for bad in (z.replace("mandats de gestion","qualité de propriétaire"),z.replace("1 Contrôlée","3 Contrôlée"),z.replace("ou n’intervient pas","et intervient")):
            p,e,s,q,_=self.parse(bad,row);self.assertEqual(len(p),1);self.assertNotIn("reported_declarant_client_fund_mandate_basis",p[0])

    def test_reviewed_ubs_assimilation_subset_conflict_separate(self):
        z="""226C1454
FR0013227113-FS0787
3 septembre 2026
Par courrier reçu le 3 septembre 2026, la société de droit suisse UBS Group AG - Investment Bank & Global Wealth Management (Bahnhofstrasse 45, CH-8001 Zurich, Suisse) a déclaré avoir franchi en hausse, le 1er septembre 2026, indirectement par l’intermédiaire des sociétés qu’elle contrôle, le seuil de 5% du capital de la société SOITEC et détenir, indirectement, 1 815 087 actions SOITEC représentant autant de droits de vote, soit 5,07% du capital et 4,06% des droits de vote de cette société1, répartis comme suit :
                        Actions     % capital     Droits de vote      % droits de vote
 UBS AG                 1 486 961    4,16       1 486 961       3,32
 UBS Europe SE          272 242      0,76       272 242         0,61
 UBS Securities LLC     10 499       0,03       10 499          0,02
 UBS Switzerland AG     45 385       0,13       45 385          0,10
 Total UBS Group AG     1 815 087    5,07       1 815 087       4,06
Ce franchissement de seuil résulte d’une acquisition.
Au titre de l’article L. 233-9 I, 6° du code de commerce, la société UBS Group AG a précisé détenir, indirectement par l’intermédiaire des sociétés qu’elle contrôle, 1 251 394 actions SOITEC (prises en compte dans la détention par assimilation visée ci-dessus) dont :
- 64 758 actions SOITEC résultant d’un contrat de « right to recall of lent shares ».
- 1 349 573 actions SOITEC résultant d’un contrat de « right to substitute shares delivered as collateral ».
- 6 312 actions SOITEC résultant d’un contrat de « right of use over shares ».
1 Sur la base d'un capital composé de 35 772 015 actions représentant 44 738 692 droits de vote.
"""
        row=dict(ROW,identificationsociete_iso_nom_soc="SOITEC",identificationsociete_iso_cd_isi="FR0013227113",uin_dat_amf="2026-09-21T09:01:00+00:00")
        p,e,s,q,_=self.parse(z,row);self.assertEqual(len(p),1);self.assertEqual(len(q),1)
        self.assertEqual(q[0]["reported_assimilation_subset_equivalent_count"],"1251394");self.assertEqual(q[0]["reported_assimilation_component_sum"],"1420643")
        self.assertEqual(p[0]["reported_threshold_share_equivalent_count"],"1815087");self.assertIsNone(p[0]["shares"])
        for bad in (z.replace("45 385       0,13","45 386       0,13"),z.replace("right of use over shares","unclear rights")):
            p,e,s,q,_=self.parse(bad,row);self.assertFalse(p);self.assertTrue(q)

    def test_anchor_excludes_prior_records_and_checks_order(self):
        def row(n,t):
            id=f"{n}_20261217"
            path=f"307/8888/01/FC307{id}.pdf"
            return dict(ROW,uin_idt_uin=id,uin_dat_amf=t,fichierdecontenu_inf_fic_nom=path,
                        url_de_recuperation="https://fr.ftp.opendatasoft.com/datadila/INFOFI/"+path)
        a=row(123456,"2026-12-17T08:58:09+00:00")
        b=row(123457,"2026-12-17T08:58:08+00:00")
        c=row(123458,"2026-12-17T08:58:08+00:00")
        d=row(123459,"2026-12-17T08:58:07+00:00")
        prior=json.dumps({"total_count":8,"results":[a,b]}).encode()
        chosen,receipt=anchored_selection({"results":[b,c,d]},prior,1)
        self.assertEqual(chosen,[c,d])
        self.assertEqual(receipt["excluded_anchor_id"],b["uin_idt_uin"])
        for current in ([c,d],[b,a],[b,d,c],[b]):
            with self.subTest(current=current),self.assertRaises(ValueError):
                anchored_selection({"results":current},prior,1)
        with self.assertRaises(ValueError):
            anchored_selection({"results":[b,c]},prior,0)

    def test_r44_fmr_shared_exact_denominator_and_distinct_non_crossing_hold(self):
        z='''226C1299
FR0013153541-FS0733
14 août 2026
Par courrier reçu le 12 août 2026, la société FMR LLC1 (Example legal address) a déclaré, à titre de régularisation, avoir franchi en baisse, le 3 juin 2026, indirectement par l’intermédiaire des sociétés qu’elle contrôle, les seuils de 5% du capital et des droits de vote de la société MAISONS DU MONDE et détenir, à cette date, indirectement, 3 199 037 actions MAISONS DU MONDE représentant autant de droits de vote, soit 0,39% du capital et des droits de vote de cette société2,répartis comme suit :
 Total FMR LLC   3 199 037   0,39
Ce franchissement de seuils résulte d’une augmentation.
Le déclarant a précisé détenir, au 12 août 2026, 2 912 403 actions MAISONS DU MONDE représentant autant de droits de vote, soit 0,36% du capital et des droits de vote de cette société2, répartis comme suit :
 Total FMR LLC   2 912 403   0,36
1 FMR LLC est une société holding d’un groupe indépendant de sociétés, agissant pour le compte de fonds,
communément dénommée Fidelity Investments.
2 Sur la base d'un capital composé, à cette date et à ce jour, de 819 366 150 actions représentant autant de droits de vote, en
application du 2ème alinéa de l’article 223-11 du règlement général.
'''
        row=dict(ROW,identificationsociete_iso_nom_soc='MAISONS DU MONDE',identificationsociete_iso_cd_isi='FR0013153541',uin_dat_amf='2026-08-17T11:00:00+00:00')
        p,e,s,q,_=self.parse(z,row); self.assertEqual((len(p),len(q)),(1,1))
        self.assertEqual(p[0]['reported_threshold_share_equivalent_count'],'3199037')
        self.assertEqual(p[0]['reported_threshold_position_date'],'2026-06-03')
        self.assertEqual(p[0]['reported_capital_denominator'],'819366150')
        self.assertEqual(q[0]['reported_additional_threshold_share_equivalent_count'],'2912403')
        self.assertEqual(q[0]['reported_additional_position_dates'],['2026-08-12'])
        self.assertIsNone(p[0]['portfolio_as_of_date']); self.assertIsNone(p[0]['ultimate_parent_id'])
        for bad in (z.replace('à cette date et à ce jour','à ce jour'),z.replace('société2,répartis','société3,répartis'),z.replace('Total FMR LLC   3 199 037','Total FMR LLC   3 199 038'),z.replace('compte de fonds','son propre compte')):
            p,e,s,q,_=self.parse(bad,row); self.assertFalse(p); self.assertTrue(q)

    def test_r44_fidelity_individual_crossing_not_non_crossing_parent(self):
        z='''226C1280
FR0013506730-FS0729
13 août 2026
Par courrier reçu le 11 août 2026, la société Fidelity Management & Research Company LLC1 (Example legal address) a déclaré avoir franchi individuellement en baisse, le 6 août 2026, les seuils de 5% du capital et des droits de vote de la société VALLOUREC et détenir individuellement, 12 271 528 actions VALLOUREC représentant autant de droits de vote, soit 4,59% du capital et 4,62% des droits de vote de cette société2.
Ce franchissement de seuils résulte d’une augmentation.
À cette occasion, la société FMR LLC3 (Example legal address) n’a franchi aucun seuil et détient, au 6 août 2026, indirectement par l’intermédiaire des sociétés qu’elle contrôle, 16 849 395 actions VALLOUREC représentant autant de droits de vote, soit 6,31% du capital et 6,34% des droits de vote de cette société2.
 Fidelity Management & Research Company LLC   12 271 528   4,59   12 271 528   4,62
 Total FMR LLC   16 849 395   6,31   16 849 395   6,34
1 Contrôlée par FMR LLC.
2 Sur la base d'un capital composé de 267 165 720 actions représentant 265 886 457 droits de vote.
'''
        row=dict(ROW,identificationsociete_iso_nom_soc='VALLOUREC',identificationsociete_iso_cd_isi='FR0013506730',uin_dat_amf='2026-08-17T11:00:00+00:00')
        p,e,s,q,_=self.parse(z,row); self.assertEqual((len(p),len(q)),(1,0))
        self.assertEqual(p[0]['reported_holder_name'],'Fidelity Management & Research Company LLC')
        self.assertEqual(p[0]['reported_threshold_share_equivalent_count'],'12271528')
        self.assertIn('reported_individual_threshold_scope_basis',p[0]);self.assertIsNone(p[0]['ultimate_parent_id'])
        for bad in (z.replace('Contrôlée par FMR LLC.','Autre relation.'),z.replace('n’a franchi aucun seuil','a franchi le même seuil'),z.replace('Company LLC   12 271 528','Company LLC   12 271 529')):
            p,e,s,q,_=self.parse(bad,row);self.assertFalse(p);self.assertTrue(q)


    def test_r45_gsi_single_individual_and_separate_non_crossing_parent(self):
        cases=(
            ("226C1258","FR0000051807","TELEPERFORMANCE","baisse","3","2 984 137","4,98","4,85","3 810 060","6,36","6,19","59 874 365","61 507 515","Total The Goldman Sachs Group, Inc."),
            ("226C1255","FR0013451333","FDJ UNITED","hausse","4","13 397 450","7,23","5,01","13 767 520","7,43","5,15","185 270 000","267 384 783","Total Goldman Sachs Group, Inc."),
            ("226C1278","FR0000051807","TELEPERFORMANCE","baisse","5","2 965 426","4,95","4,82","3 748 547","6,26","6,09","59 874 365","61 507 515","Total The Goldman Sachs Group, Inc."),
            ("226C1270","FR0000051807","TELEPERFORMANCE","hausse","4","3 024 933","5,05","4,92","3 865 628","6,46","6,28","59 874 365","61 507 515","Total The Goldman Sachs Group, Inc."),
            ("226C1277","FR0013451333","FDJ UNITED","hausse","6","13 784 162","7,44","5,16","14 152 931","7,64","5,29","185 270 000","267 384 783","Total Goldman Sachs Group, Inc."),
            ("226C1269","FR0013451333","FDJ UNITED","baisse","5","13 282 697","7,17","4,97","13 693 216","7,39","5,12","185 270 000","267 384 783","Total Goldman Sachs Group, Inc."),
        )
        for notice,isin,issuer,direction,day,n,cp,vp,pn,pc,pv,den,vden,label in cases:
            t=f"""{notice}
{isin}-FS0727
13 août 2026
Par courrier reçu le 11 août 2026, la société Goldman Sachs International (Plumtree Court, 25 Shoe Lane, London, EC4A 4AU, Royaume-Uni) a déclaré avoir franchi individuellement en {direction}, le {day} août 2026, le seuil de 5% du capital de la société {issuer} et détenir, individuellement, {n} actions {issuer} représentant autant de droits de vote, soit {cp}% du capital et {vp} % des droits de vote de cette société1.
Ce franchissement de seuil résulte d’une acquisition.
A cette occasion, la société The Goldman Sachs Group, Inc. (Example corporate address) a précisé n’avoir franchi aucun seuil et détient, au {day} août 2026, indirectement par l’intermédiaire des sociétés qu’elle contrôle, {pn} actions {issuer} représentant autant de droits de vote, soit {pc}% du capital et {pv}% des droits de vote de cette société1, répartis comme suit:
 Actions   % capital   Droits de vote   % droits de vote
 Goldman Sachs International   {n}   {cp}   {n}   {vp}
 {label}   {pn}   {pc}   {pn}   {pv}
Au titre de l’article L. 233-9 I, 6° du code de commerce.
1 Sur la base d'un capital composé de {den} actions représentant {vden} droits de vote.
"""
            row=dict(ROW,identificationsociete_iso_nom_soc=issuer,identificationsociete_iso_cd_isi=isin,uin_dat_amf="2026-08-17T11:00:00+00:00")
            p,e,s,q,_=self.parse(t,row);self.assertEqual((len(p),len(q)),(1,0))
            self.assertEqual(p[0]['reported_holder_name'],"Goldman Sachs International")
            self.assertEqual(p[0]['reported_threshold_share_equivalent_count'],n.replace(" ",""))
            self.assertEqual(p[0]['reported_threshold_position_date'],f"2026-08-{int(day):02d}")
            self.assertIn('reported_individual_threshold_scope_basis',p[0])
            self.assertIsNone(p[0]['ultimate_parent_id']);self.assertIsNone(p[0]['shares'])
            for bad in (t.replace("n’avoir franchi aucun seuil","avoir franchi le même seuil"),t.replace(f"détient, au {day} août","détient, au 7 août"),t.replace(f"{label}   {pn}",f"{label}   99 999"),t.replace(f"Goldman Sachs International   {n}","Goldman Sachs International   1 999"),t.replace(notice,"226C9999")):
                p,e,s,q,_=self.parse(bad,row);self.assertFalse(p);self.assertTrue(q)


    def test_r47_named_fund_scope_not_manager(self):
        z='''226C1260
FR0000125486-FS0717
10 août 2026
Par courrier reçu le 7 août 2026, la société Amundi Asset Management1 (91-93 boulevard Pasteur, 75015 Paris) agissant pour le compte du FCPE Castor VINCI dont elle assure la gestion, a déclaré avoir franchi en baisse, le 4 août 2026, les seuils de 10% du capital et des droits de vote de la société VINCI et détenir, 58 587 494 actions VINCI représentant autant de droits de vote, soit 9,98% du capital et des droits de vote de cette société2.
Ce franchissement de seuils résulte d’une cession d’actions.
1 Amundi est une société anonyme détenue à 70% par le groupe Crédit Agricole. Amundi Asset Management est contrôlée par
Amundi et agit en toute indépendance vis-à-vis du groupe Crédit Agricole.
2 Sur la base d’un capital composé de 587 033 654 actions représentant autant de droits de vote.
'''
        row=dict(ROW,identificationsociete_iso_nom_soc='VINCI',identificationsociete_iso_cd_isi='FR0000125486',uin_dat_amf='2026-08-17T11:00:00+00:00')
        a,e,_,q,_=self.parse(z,row);self.assertEqual((len(a),len(q)),(1,0))
        self.assertEqual(a[0]['reported_holder_name'],'FCPE Castor VINCI')
        self.assertEqual(a[0]['reported_fund_declaration_manager_name'],'Amundi Asset Management')
        self.assertEqual(e[0]['reported_name'],'FCPE Castor VINCI')
        self.assertIsNone(a[0]['ultimate_parent_id']);self.assertIsNone(a[0]['shares'])
        for bad in (z.replace('FCPE Castor VINCI','FCPE Example'),z.replace('agissant pour le compte du','agissant pour son propre compte du'),z.replace('en toute indépendance','sans indépendance'),z.replace('226C1260','226C9999')):
            a,e,_,q,_=self.parse(bad,row);self.assertFalse(a);self.assertTrue(q)

    def test_r47_cooperative_exact_control_table(self):
        z='''226C1257
FR0011027135-FS0714
10 août 2026
Par courrier reçu le 7 août 2026, la société coopérative Caisse Régionale de Crédit Agricole Mutuel de Centre France (CRCAM) (1, avenue de la Libération, 63000 Clermont Ferrand) a déclaré avoir franchi en hausse, le 5 août 2026, indirectement par l’intermédiaire de la société CACF Investissements Fonciers qu’elle contrôle, le seuil de 5% des droits de vote de la société PATRIMOINE ET COMMERCE et détenir indirectement, 869 565 actions PATRIMOINE ET COMMERCE représentant 1 739 130 droits de vote, soit 5,34% du capital et 6,16% des droits de vote de cette société1, répartis comme suit :
 Actions   % capital   Droits de vote   % droits de vote
 SAS CACF
 869 565   5,34   1 739 130   6,16
 Investissements Fonciers
 Total CRCAM   869 565   5,34   1 739 130   6,16
Ce franchissement de seuil résulte d’une attribution de droits de vote double.
1 Sur la base d’un capital composé de 16 284 789 actions représentant 28 227 063 droits de vote.
'''
        row=dict(ROW,identificationsociete_iso_nom_soc='PATRIMOINE ET COMMERCE',identificationsociete_iso_cd_isi='FR0011027135',uin_dat_amf='2026-08-17T11:00:00+00:00')
        a,e,_,q,_=self.parse(z,row);self.assertEqual((len(a),len(q)),(1,0))
        self.assertEqual(a[0]['reported_holder_legal_form'],'société coopérative')
        self.assertEqual(a[0]['reported_threshold_voting_rights_total'],'1739130')
        self.assertEqual(a[0]['reported_cooperative_controlled_scope_label'],'SAS CACF Investissements Fonciers')
        self.assertIsNone(a[0]['ultimate_parent_id']);self.assertIsNone(a[0]['shares'])
        for bad in (z.replace('qu’elle contrôle','qu’elle ne contrôle pas'),z.replace('Total CRCAM   869 565','Total CRCAM   869 566'),z.replace(' SAS CACF',' SAS Example'),z.replace('226C1257','226C9999')):
            a,e,_,q,_=self.parse(bad,row);self.assertFalse(a);self.assertTrue(q)

if __name__=="__main__":unittest.main()



