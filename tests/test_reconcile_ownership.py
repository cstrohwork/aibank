import gzip,json,pathlib,sys,tempfile,unittest
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/'scripts'))
from reconcile_ownership import aggregate, build, load_groups, group_records


class ReconciliationTests(unittest.TestCase):
    def test_units_and_options_excluded(self):
        p,excluded=aggregate([{'cusip':'123456789','shares':'5','value_usd':50}, {'cusip':'123456789','shares':'2','value_usd':20}, {'cusip':'123456789','value_usd':100,'put_call':'Put'}, {'cusip':'999999999','value_thousands':12}])
        self.assertEqual(p['123456789']['shares'],7)
        self.assertEqual(p['123456789']['value_usd'],70)
        self.assertEqual(excluded['missing_or_invalid_dollar_value'],1)
    def test_fund_balance_is_not_assumed_shares(self):
        p,_=aggregate([{'cusip':'123456789','asset_category':'EC','reported_value_usd':10,'balance':'100'}],True)
        self.assertIsNone(p['123456789']['shares'])
    def test_two_views_never_added_even_with_same_cik(self):
        with tempfile.TemporaryDirectory() as directory:
            root=pathlib.Path(directory)
            for kind,key in [('13f','managers'),('funds','funds')]:
                (root/kind).mkdir()
                row={'accession':kind,'report_date':'2025-09-30','filing_date':'2025-10-01','file':'row.json'}
                if kind=='13f': row.update(manager_cik='0000000001',manager_name='Manager',holdings=[{'cusip':'123456789','value_usd':100,'shares':'10'}])
                else: row.update(registrant_cik='0000000001',fund_id='S1',fund_name='Fund',holdings=[{'cusip':'123456789','reported_value_usd':60,'asset_category':'EC','balance':'6'}])
                (root/kind/'index.json').write_text(json.dumps({key:[row]}));(root/kind/'row.json').write_text(json.dumps(row))
            r=build(root)
            self.assertEqual(r['counts']['potential_overlap_pairs'],1)
            self.assertIsNone(r['combined_ownership_value_usd'])
            self.assertIsNone(r['potential_overlaps'][0]['verified_overlap_value_usd'])
            self.assertEqual(r['managers'][0]['reported_matched_identifier_equity_value_usd'],100)
            self.assertEqual(r['funds'][0]['reported_matched_identifier_equity_value_usd'],60)
            historical=build(root,'2025-12-01')
            self.assertEqual(historical['counts']['fund_periods'],0)
            self.assertEqual(historical['counts']['manager_periods'],1)

    def test_group_index_retains_paths_not_original_holdings(self):
        with tempfile.TemporaryDirectory() as directory:
            root=pathlib.Path(directory)
            normalized=root/'history/normalized/13f'
            normalized.mkdir(parents=True)
            (root/'13f').mkdir()
            row={'accession':'a','manager_cik':'1','report_date':'2026-03-31',
                 'filing_date':'2026-05-01','holdings':[{'cusip':'123456789','value_usd':10}]}
            original=normalized/'a.json.gz'
            original.write_bytes(gzip.compress(json.dumps(row).encode()))
            (root/'13f'/'cache.json').write_text(json.dumps(row))
            (root/'13f'/'index.json').write_text(json.dumps({'managers':[{'file':'cache.json'}]}))
            groups=load_groups(root,'13f')
            self.assertEqual(groups,{('1','2026-03-31'):[(original,None)]})
            self.assertEqual(list(group_records(groups[('1','2026-03-31')],'13f')),[row])

    def test_repeated_manager_overlap_and_unmatched_periods(self):
        with tempfile.TemporaryDirectory() as directory:
            root=pathlib.Path(directory)
            for kind in ('13f','funds'):
                (root/kind).mkdir()
                (root/kind/'index.json').write_text(json.dumps({'managers' if kind=='13f' else 'funds':[]}))
                (root/'history/normalized'/kind).mkdir(parents=True)
            def add(kind, accession, entity, registrant, period, cusips):
                row={'accession':accession,'form':'13F-HR' if kind=='13f' else 'NPORT-P',
                     'report_date':period,'filing_date':'2026-09-01'}
                if kind=='13f':
                    row.update(manager_cik=entity,manager_name=entity,holdings=[
                        {'cusip':c,'value_usd':v,'shares':1} for c,v in cusips])
                else:
                    row.update(fund_id=entity,registrant_cik=registrant,fund_name=entity,holdings=[
                        {'cusip':c,'reported_value_usd':v,'asset_category':'EC','balance':1,'balance_units':'NS'} for c,v in cusips])
                (root/'history/normalized'/kind/(accession+'.json.gz')).write_bytes(gzip.compress(json.dumps(row).encode()))
            a,b='123456789','987654321'
            add('13f','m1','1',None,'2026-03-31',[(a,1)])
            add('13f','m2','2',None,'2026-03-31',[(b,1)])
            add('funds','f1','F1','1','2026-03-31',[(a,12),(b,15)])
            add('funds','f2','F2','2','2026-03-31',[(a,12),(b,15)])
            add('funds','f3','F3','1','2026-03-31',[(a,7)])
            add('funds','f4','F4','1','2026-06-30',[(a,8)])
            result=build(root)
            self.assertEqual([(x['fund_id'],x['common_security_count'],x['fund_common_security_value_usd']) for x in result['potential_overlaps']],
                             [('F1',1,12),('F2',1,15),('F3',1,7)])
            self.assertEqual([x['fund_id'] for x in result['unresolved_fund_manager_mappings']],['F4'])
            self.assertIsNone(result['combined_ownership_value_usd'])
            second=build(root)
            result.pop('updated_at');second.pop('updated_at')
            self.assertEqual(result,second)
