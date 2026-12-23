import copy, pathlib, sys, tempfile, unittest, zipfile
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/"scripts"))
from stage_cnmv_cis import SOURCE,ROOT_NAMES,parse,run,StageError
from international_ownership_stage import sha256_bytes

CASH="""<InversionesFinancieras><ClaseIF>EXTERIOR</ClaseIF><DescripcionIF>Renta Variable Cotizada</DescripcionIF>
<CodigoISIN>US0378331005</CodigoISIN><DescripcionValor>ACCIONES|APPLE INC</DescripcionValor><Divisa>USD</Divisa><ValorMercado>220.00</ValorMercado></InversionesFinancieras>"""
DER="""<OperativaDerivados><Descripcion>Obligaciones en renta variable</Descripcion><Subyacente>APPLE</Subyacente>
<Instrumento>FUT</Instrumento><Importe>1000.00</Importe><Objetivo>Cobertura</Objetivo></OperativaDerivados>"""
NAV="""<TotalPatrimonio>1000.00</TotalPatrimonio><CarteraInterior>0.00</CarteraInterior><CarteraExterior>440.00</CarteraExterior><InversionesDudosas>0.00</InversionesDudosas>"""
def record(t,num,body,extras=""):
    return f"<Entidad><Tipo>{t}</Tipo><NumeroRegistro>{num}</NumeroRegistro>{extras}<Compartimento><NumeroCompartimento>0</NumeroCompartimento>{body}</Compartimento></Entidad>"
def registry(t,num,nclasses):
    tag="Clase" if t=="FI" else "Serie"
    cls="".join(f"<{tag}><Numero{tag}>{i}</Numero{tag}><Denominacion{tag}>Class {i}</Denominacion{tag}><ISIN>ES0138841038</ISIN></{tag}>" for i in range(nclasses))
    return record(t,num,cls,"<Denominacion>Fund "+t+"</Denominacion><ETF>NO</ETF><Gestora><TipoGestora>SGIIC</TipoGestora><NumeroRegistroGestora>10</NumeroRegistroGestora><DenominacionGestora>Manager AB</DenominacionGestora><GrupoGestora><NumeroGrupoGestora>20</NumeroGrupoGestora><DenominacionGrupoGestora>Group AB</DenominacionGrupoGestora></GrupoGestora></Gestora><Depositario><NumeroRegistroDepositario>100</NumeroRegistroDepositario><DenominacionDepositario>Custodian</DenominacionDepositario></Depositario>")
class CNMVTest(unittest.TestCase):
    def fixture(self,root):
        p=root/"test.zip"; data={}
        for pref,t,nclasses in [("FOND","FI",2),("SOC","SICAV",1)]:
            data[pref+"REGISTRO"]=registry(t,"1",nclasses)+(registry(t,"2",1) if t=="FI" else "")
            data[pref+"CART"]=record(t,"1",CASH*2 if t=="FI" else CASH)
            data[pref+"DERI"]=record(t,"1",DER if t=="FI" else "", "<CodigoDivisaIIC>EUR</CodigoDivisaIIC>")
            data[pref+"PATRIMDISVAR"]=record(t,"1",NAV,"<CodigoDivisaIIC>EUR</CodigoDivisaIIC>")
        with zipfile.ZipFile(p,"w",compression=zipfile.ZIP_DEFLATED) as z:
            for key,body in data.items():
                rt=ROOT_NAMES[key];z.writestr(key+"_202606.xml",f"<{rt}><FechaDatos>202606</FechaDatos>{body}</{rt}>")
        d={"source_sha256":sha256_bytes(p.read_bytes()),"source_bytes":p.stat().st_size,"report_month":"202606",
           "portfolio_as_of_date":"2026-06-30","source_url":"https://www.cnmv.es/webservices/verdocumento/ver?e=fixture",
           "source_index_sha256":"f"*64,"retrieved_at":"2026-12-23T13:00:00+00:00",
           "expected_source_counts":{"FOND":{"registry_portfolios":2,"portfolio_report_keys":1,"cash_rows":2,"derivative_commitment_rows":1},
                                     "SOC":{"registry_portfolios":1,"portfolio_report_keys":1,"cash_rows":1,"derivative_commitment_rows":0}}}
        return p,d
    def test_compartment_identity_and_no_share_class_duplication(self):
        with tempfile.TemporaryDirectory() as td:
            p,d=self.fixture(pathlib.Path(td)); raw,doc,pos,ents,sec,q,r=parse(p,d)
            self.assertEqual(len(pos),4);self.assertEqual(r["counts"]["reported_multi_class_portfolios"],1)
            self.assertEqual(r["counts"]["registry_without_portfolio_report"],1)
            self.assertEqual(r["counts"]["same_portfolio_repeated_isin_rows"],2)
            self.assertEqual(len({x["position_id"] for x in pos}),4)
            self.assertEqual(pos[0]["holder_observation_id"],"cnmv-portfolio:FI:1:0")
            self.assertEqual(pos[-1]["holder_observation_id"],"cnmv-portfolio:SICAV:1:0")
            self.assertEqual(pos[0]["market_value_currency"],"EUR")
            self.assertEqual(pos[0]["native_currency"],"USD")
            self.assertIsNone(pos[0]["shares"]);self.assertIsNone(pos[0]["trade_date"])
            self.assertIsNone(pos[0]["original_public_filing_date"]);self.assertIsNone(pos[0]["latest_position_specific_amendment_date"])
            self.assertEqual(pos[2]["reported_nominal_amount"],"1000.00");self.assertIsNone(pos[2]["market_value"])
            self.assertTrue(all(x["ultimate_parent_id"] is None for x in pos))
            self.assertEqual(r["counts"]["canonical_equity_eligible_rows"],0)
            self.assertEqual(r["counts"]["listed_equity_candidate_rows"],1)
            self.assertEqual(r["counts"]["quarantined_rows"],3)
    def test_immutable_replay_and_corruption_detection(self):
        with tempfile.TemporaryDirectory() as td:
            root=pathlib.Path(td);p,d=self.fixture(root)
            a=run(p,d,root/"stage");self.assertEqual(a,run(p,d,root/"stage"))
            f=root/"stage"/SOURCE/d["source_sha256"]/"positions.jsonl";f.write_text("broken")
            with self.assertRaises(StageError):run(p,d,root/"stage")
    def test_hash_dates_and_denominators_fail_closed(self):
        with tempfile.TemporaryDirectory() as td:
            p,d=self.fixture(pathlib.Path(td))
            for k,v in [("source_sha256","0"*64),("portfolio_as_of_date","2026-06-29"),("expected_source_counts",{})]:
                e=copy.deepcopy(d);e[k]=v
                with self.assertRaises(StageError):parse(p,e)
if __name__=="__main__":unittest.main()
