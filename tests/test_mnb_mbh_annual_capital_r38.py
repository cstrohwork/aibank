import unittest, tempfile, pathlib, json
import stage_mnb_mbh_annual_capital_r38 as a
def grouping(n):return f'{n:,}'.replace(',',' ')
named=[80123046,48397682,36706059,34503690,20030762,20030761,16126481]
def annual():
    rows=[*zip(a.NAMES,named),('Közkézhányad mértéke**',66611144),('Összesen',322529625)]
    s='MBH Bank Nyrt. 2025. december 31. '+a.HEADING+' Tulajdonos Részvények darabszáma Részvények össznévértéke (Ft) Tulajdoni hányad (%) Szavazati jog (%) '
    for name,n in rows:s+=f'{name} {grouping(n)} {grouping(n*1000)} {a.ratio(n,322529625)}% {a.ratio(n,322529625)}%\n'
    return s+' *A leányvállalat'
def indirect():
    return 'Közvetett befolyással rendelkező személyek 2025. december 31-én1: Magyar Állam 15,01% Corvinus BHG Zrt. PLSC Ingatlankezelő Zrt.3 5,35% CEE Paramount Equity Zrt. PRIVATE_PLACEHOLDER PERSON 6.21%'
def cap(hu=True):
    d='2026. március 31-én' if hu else '30 June 2026'
    cl='„A” sorozatú törzsrészvény' if hu else 'Series „A” ordinary shares'
    name='MBH Bank Nyrt.' if hu else 'MBH Bank Plc.'
    corp='(Társasági szinten)' if hu else '(Company)'
    subs='(Leányvállalatok)' if hu else '(Subsidiaries)'
    total='ÖSSZESEN:' if hu else 'TOTAL'
    return f'{name} {d} {cl} HU0000139761 1.000 322.529.625 322.529.625.000 {d} {cl} 322.529.625 322.529.625 1 322.529.625 {corp} 176.919 {subs} 3.793 {total} 322.529.625 322.529.625 322.529.625 180.712'
class Test(unittest.TestCase):
    def test_annual_exact(self):
        x=a.rows_annual(annual(),indirect());self.assertEqual(len(x['reported_rows']),7); self.assertEqual(x['reported_total']['reported_shares'],322529625); self.assertEqual(sum(r['reported_shares'] for r in x['reported_rows'])+x['free_float_aggregate']['reported_shares'],322529625);self.assertEqual(len(x['indirect_entity_context']),2);self.assertNotIn('PRIVATE_PLACEHOLDER',json.dumps(x))
    def test_annual_bad_heading(self):
        with self.assertRaises(ValueError):a.rows_annual(annual().replace('2025. december 31-én','2024. december 31-én'),indirect())
    def test_annual_bad_nominal(self):
        with self.assertRaises(ValueError):a.rows_annual(annual().replace('80 123 046 000','80 123 047 000'),indirect())
    def test_annual_bad_addition(self):
        with self.assertRaises(ValueError):a.rows_annual(annual().replace('*A leányvállalat','Unknown 100 100000 0.01% 0.01% *A leányvállalat'),indirect())
    def test_annual_bad_relation(self):
        with self.assertRaises(ValueError):a.rows_annual(annual(),indirect().replace('Magyar Állam','Unknown'))
    def test_annual_no_duplicate(self):
        with self.assertRaises(ValueError):a.rows_annual(annual().replace('Zenith Asset Management Zrt.','Corvinus BHG Zrt.'),indirect())
    def test_cap_hu(self):
        x=a.capital('K176952/2026',cap());self.assertEqual(x['reported_total_treasury_shares'],180712);self.assertIsNone(x['net_voting_denominator_verified'])
    def test_cap_en(self):
        x=a.capital('K330407/2026',cap(False));self.assertEqual(x['reported_isin'],'HU0000139761')
    def test_cap_wrong_date(self):
        with self.assertRaises(ValueError):a.capital('K330407/2026',cap())
    def test_cap_wrong_sum(self):
        with self.assertRaises(ValueError):a.capital('K176952/2026',cap().replace('180.712','180.713'))
    def test_cap_wrong_class(self):
        with self.assertRaises(ValueError):a.capital('K176952/2026',cap().replace('HU0000139761','HU0000139760'))
    def test_stage_same_vintage(self):
        k='K180315/2026';aid,asof,pub,ori,rel,lang=a.SAMPLES[k]
        f=dict(record_id=k,attachment_id=aid,source_url=a.urls(k)[0],attachment_url=a.urls(k)[1],source_document_publication_date=pub,publication_display_local='2026.04.02. 14:32:44',publication_display_timezone=None,origin=ori,related_document_id=rel,attachment_language=lang,reported_issuer_registry_id=a.REG,reported_issuer_name=a.ISSUER,actual_as_of_date=asof,original_report_publication_date=pub,original_public_filing_date=None,latest_position_specific_amendment_date=None,trade_date=None,raw_metadata_sha256='a'*64,raw_metadata_bytes=100,raw_pdf_sha256='b'*64,raw_pdf_bytes=1000,retrieved_at='2026-12-25T22:00:00+00:00',source_vintage_available_from='2026-12-25T22:00:00+00:00',source_payload_kind='transformed_redacted_factual_extract',facts=a.rows_annual(annual(),indirect()))
        with tempfile.TemporaryDirectory() as d:
            d=pathlib.Path(d);x=a.stage(f,d/'staged');self.assertEqual(x,a.stage(f,d/'staged'));self.assertEqual(x['counts']['positions'],7);self.assertEqual(x['counts']['quarantined'],10);a.replay(d,{'staged':[x]})
            rows=[json.loads(l) for l in (d/'staged'/x['bundle']/'positions.jsonl').read_text().splitlines()]
            self.assertTrue(all(r['trade_date'] is None and r['market_value'] is None and r['native_currency'] is None and r['ultimate_parent_id'] is None for r in rows))
if __name__=='__main__':unittest.main()
