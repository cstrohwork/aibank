import copy, json, pathlib, sys, tempfile, unittest, zipfile
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/"scripts"))
from stage_fi_ucits import parse,run,verified_manifest,StageError,SOURCE
from international_ownership_stage import sha256_bytes

ROW="""<FinansielltInstrument>
<Tillgångsslag_enligt_LVF_5_kap>ÖverlåtbartVärdepapper</Tillgångsslag_enligt_LVF_5_kap>
<Instrumentnamn>APPLE</Instrumentnamn><ISIN-kod_instrument>US0378331005</ISIN-kod_instrument>
<Landkod_Emittent>US</Landkod_Emittent><Valuta>USD</Valuta><Antal>2</Antal><Nominellt_belopp/>
<Kurs_som_använts_vid_värdering_av_instrumentet>220</Kurs_som_använts_vid_värdering_av_instrumentet>
<Valutakurs_instrument>10</Valutakurs_instrument><Marknadsvärde_instrument>4400</Marknadsvärde_instrument>
<Andel_av_fondförmögenhet_instrument>40</Andel_av_fondförmögenhet_instrument></FinansielltInstrument>"""
def report(fund,lei,rows):
    return f"""<VärdepappersfondInnehav xmlns="http://schemas.fi.se/publika/vardepappersfonder/20200331">
<Rapportinformation><Kvartalsslut>2026-09-30</Kvartalsslut></Rapportinformation>
<Bolagsinformation><Fondbolag_namn>Company AB</Fondbolag_namn><Fondbolag_institutnummer>100</Fondbolag_institutnummer>
<Fondbolag_LEI-kod>{lei}</Fondbolag_LEI-kod></Bolagsinformation><Fondinformation>
<Fond_institutnummer>{fund}</Fond_institutnummer><Fond_ISIN-kod>SE0003299999</Fond_ISIN-kod><Fond_namn>Fund {fund}</Fond_namn>
<Fondförmögenhet>11000</Fondförmögenhet><Likvida_medel>1000</Likvida_medel><Övriga_tillgångar_och_skulder>0</Övriga_tillgångar_och_skulder>
<FinansiellaInstrument>{rows}</FinansiellaInstrument></Fondinformation></VärdepappersfondInnehav>"""
class FIStageTest(unittest.TestCase):
    def fixture(self,root):
        p=root/"sample.zip"
        with zipfile.ZipFile(p,"w",compression=zipfile.ZIP_DEFLATED) as z:
            for fund,lei,rows in [("11","LEI1",ROW*2),("12","LEI2",ROW.replace("US0378331005",""))]:
                z.writestr(f"Company AB_100_2026-10-06 09.22\\Fund {fund}_{fund}_VPFO_2026Q3_2026-10-06 09.12.xml",report(fund,lei,rows))
        return p,{"source_bytes":p.stat().st_size,"source_sha256":sha256_bytes(p.read_bytes()),
                  "source_url":"https://www.fi.se/FondInnehavLista/download?filnamn=Fondinnehav_2026Q3.zip",
                  "source_index_sha256":"a"*64,"quarter":"2026Q3","portfolio_as_of_date":"2026-09-30",
                  "retrieved_at":"2026-12-23T12:00:00+00:00","archive_latest_report_timestamp_text":"2026-12-03 13.39",
                  "expected_fund_files":2,"expected_instrument_rows":3}
    def test_preserves_units_dates_manager_conflict_and_repeated_isin(self):
        with tempfile.TemporaryDirectory() as td:
            root=pathlib.Path(td);p,d=self.fixture(root)
            raw,doc,rows,entities,secs,q,receipt=parse(p,d)
            self.assertEqual(len(rows),3); self.assertEqual(len(q),3)
            self.assertEqual(rows[0]["native_currency"],"USD");self.assertEqual(rows[0]["market_value_currency"],"SEK")
            self.assertEqual(rows[0]["reported_quantity"],"2");self.assertIsNone(rows[0]["shares"])
            self.assertIsNone(rows[0]["original_public_filing_date"]);self.assertIsNone(rows[0]["latest_position_specific_amendment_date"])
            self.assertIsNone(rows[0]["trade_date"]);self.assertEqual(rows[0]["portfolio_as_of_date"],"2026-09-30")
            self.assertEqual(receipt["counts"]["same_fund_repeated_isin_rows"],2)
            self.assertEqual(receipt["counts"]["conflicting_manager_numbers"],1)
            self.assertEqual(rows[0]["parent_rollup_status"],"conflicting_manager_metadata_hold")
            self.assertEqual(len({r["position_id"] for r in rows}),3)
            self.assertIn("repeated_isin_same_fund_do_not_sum",q[0]["reasons"])
    def test_immutable_replay_and_corruption_detection(self):
        with tempfile.TemporaryDirectory() as td:
            root=pathlib.Path(td);p,d=self.fixture(root)
            first=run(p,d,root/"stage")
            self.assertEqual(first,run(p,d,root/"stage"))
            b=root/"stage"/SOURCE/d["source_sha256"]
            (b/"positions.jsonl").write_text("corrupted")
            with self.assertRaises(StageError):run(p,d,root/"stage")
    def test_pin_and_denominator_fail_closed(self):
        with tempfile.TemporaryDirectory() as td:
            root=pathlib.Path(td);p,d=self.fixture(root)
            dd=copy.deepcopy(d);dd["source_sha256"]="0"*64
            with self.assertRaises(StageError):parse(p,dd)
            dd=copy.deepcopy(d);dd["expected_instrument_rows"]=4
            with self.assertRaises(StageError):parse(p,dd)
    def test_reviewed_mixed_archive_does_not_relax_other_vintages(self):
        import stage_fi_ucits as st
        self.assertEqual(st.member_timestamp("Manager_12_2025-07-01 13.33/Fund_10_VPFO_2025Q2_2025-07-01 13.33.xml"),("10","2025Q2","2025-07-01 13.33"))
        with tempfile.TemporaryDirectory() as td:
            p=pathlib.Path(td)/"bad.zip"
            with zipfile.ZipFile(p,"w") as z:
                z.writestr("folder/",b"")
                z.writestr("folder/../Fund_10_VPFO_2025Q2_2025-07-01 13.33.xml",b"not XML")
            with zipfile.ZipFile(p) as z:
                for review in (st.reviewed_mixed_members,st.reviewed_mixed_members_2025q1,st.reviewed_mixed_members_2024q4,st.reviewed_mixed_members_2024q3,st.reviewed_mixed_members_2024q2,st.reviewed_mixed_members_2024q1):
                    with self.assertRaises(StageError):review(z)

    def test_2024q1_exact_empty_fund_census_not_generic_rounding_exception(self):
        import stage_fi_ucits as st
        self.assertTrue(st.reviewed_empty_2024q1("51934","7249055","7288587","-39532"))
        self.assertTrue(st.reviewed_empty_2024q1("60962","802155","833799","-31645"))
        self.assertTrue(st.reviewed_empty_2024q1("51066","0","0","0"))
        self.assertFalse(st.reviewed_empty_2024q1("60962","802154","833799","-31645"))
        self.assertFalse(st.reviewed_empty_2024q1("60963","802155","833799","-31645"))
        self.assertFalse(st.reviewed_empty_2024q1("51066",None,"0","0"))

if __name__=="__main__":unittest.main()
