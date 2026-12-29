import sys
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'scripts'))
import prepare_ownership_firm_class_scope56 as m


class ClassWitness(unittest.TestCase):
    def setUp(self):
        self.fields = dict(titleOfClass='Common Stock', cusip='123456789', nameOfIssuer='test',
                           sshPrnamt='10', value='99', sshPrnamtType='SH', investmentDiscretion='SOLE')
        self.x = dict(ordinal=1, accession=m.ORIGINAL, family='firm', reporter_id_candidate=m.REPORTER,
                      security_id_candidate='cusip:123456789', quantity='10', value_usd='99',
                      currency='USD', issuer='test', quantity_unit='SH', investment_discretion='SOLE',
                      other_managers=[], pair_holds=[], holds=m.MULTI.copy(), put_call='',
                      put_call_reported='', review_event='hold_identity',
                      voting_authority_reported=[{'Sole':['10'],'Shared':['0'],'None':['0']}])
        self.x['class'] = 'Common Stock'
        self.y = dict(self.x, holds=[], accession=m.REPLACEMENT)

    def test_absent_side(self):
        for side in ('', 'Call', 'Put'):
            self.assertEqual(m.bucket('OPTIONS', side), 'quarantine')

    def test_unrecognized(self):
        for k,s in [('OPTION',''),('',''),('ADR','Call'),('OPTIONS','put'),('Common Stock','Put')]:
            with self.assertRaises(ValueError):
                m.bucket(k,s)

    def test_preserve_hold(self):
        m.compare((self.x,self.fields),(self.y,self.fields),True)
        self.assertEqual(self.x['holds'], ['multiple_same_source_instrument_lines'])

    def test_conflicting_hold(self):
        for holds in ([], ['other'], m.MULTI+['other']):
            with self.assertRaises(ValueError):
                m.compare((dict(self.x,holds=holds),self.fields),(self.y,self.fields),True)

    def test_native_change(self):
        for field in ('value','figi','sshPrnamt','nameOfIssuer','titleOfClass','Sole'):
            with self.assertRaises(ValueError):
                m.compare((self.x,self.fields),(self.y,dict(self.fields,**{field:'new'})),True)

    def test_shared_identifier(self):
        opt = dict(self.x,ordinal=2,**{'class':'OPTIONS'})
        plain, options = m.separate([opt,self.x],[self.fields,dict(self.fields,titleOfClass='OPTIONS')],m.ORIGINAL)
        self.assertEqual(set(plain),set(options))
        self.assertEqual(len(plain),1)

    def test_duplicate(self):
        with self.assertRaisesRegex(ValueError,'duplicate_within_class'):
            m.separate([self.x,dict(self.x,ordinal=2)],[self.fields]*2,m.ORIGINAL)

    def test_source_drift(self):
        for k,v in dict(ordinal=0, family='fund',quantity='9',accession=m.REPLACEMENT,
                        reporter_id_candidate='other',issuer='wrong',put_call='PUT',
                        other_managers=['0'],security_id_candidate=None).items():
            with self.assertRaises(ValueError):
                m.separate([dict(self.x,**{k:v})],[self.fields],m.ORIGINAL)

    def test_option_coverage(self):
        old = {str(i):({'ordinal':i+1},{}) for i in range(13)}
        new = {k:(r,{'putCall':'Call' if int(k)<10 else 'Put'}) for k,(r,_) in old.items()}
        old['cusip:571903202'] = ({'ordinal':14},{})
        observations = m.match_options(old,new)
        self.assertTrue(all(r['contract_match'] is None for r in observations))
        self.assertIsNone(observations[-1]['replacement_ordinal'])
        del new['1']
        with self.assertRaises(ValueError):
            m.match_options(old,new)
