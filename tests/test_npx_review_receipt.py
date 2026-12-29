import copy
import pathlib
import sys
import unittest
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/'scripts'))
from npx_review_receipt import bind_archive_provenance, top, validate_receipt

def ledger():
    return dict(archive_git='a'*40, archive_sha256='b'*64,main_commit='c'*40,
                archive_bytes=100,archive_total=10,shared_calendar_count=6,
                isolated_count=1,known=7,loaded=5,held=2,annual_gated=11,as_filed=15,
                ledger_sha256='d'*64,root_sha256='e'*64,dir_sha256='f'*64,pack_sha256='0'*64)
def fixture():
    old=ledger()
    prior={**top(old),'ledger_readback':old,'archive_git':'1'*40,'archive_sha256':'2'*64,'archive_bytes':99,'all_archive_records':9}
    current={**old,'archive_git':'3'*40,'archive_sha256':'4'*64,'main_commit':'5'*40,'archive_bytes':105,'archive_total':12,
             'prior_archive_git':old['archive_git'],'prior_archive_sha256':old['archive_sha256'],
             'prior_archive_bytes':100,'prior_archive_total':10,
             'shared_calendar_additions':0,'shared_calendar_removals':0,'shared_calendar_changed_records':0}
    return old,prior,current

class ReceiptTest(unittest.TestCase):
    def test_recover_stale_metadata_without_mutating_priors(self):
        old,prior,current=fixture()
        saved=copy.deepcopy(prior)
        with self.assertRaisesRegex(ValueError,'top-level archive_git'):
            validate_receipt(prior,old)
        corrected=bind_archive_provenance(prior,current,prior,old,'a'*64)
        self.assertEqual(prior,saved)
        self.assertEqual(corrected['archive_provenance_recovery']['rejected_prior_metadata_mismatches']['archive_bytes'],{'recorded':99,'verified':100})
        self.assertEqual(corrected['all_archive_records'],12)
        validate_receipt(corrected,current)
        corrected['archive_sha256']='e'*64
        with self.assertRaisesRegex(ValueError,'top-level archive_sha256'):
            validate_receipt(corrected,current)
    def test_reject_relation_or_ledger_mismatch(self):
        for key,value in [('prior_archive_bytes',99),('shared_calendar_changed_records',1),('ledger_sha256','1'*64),('held',3)]:
            old,prior,current=fixture()
            current[key]=value
            with self.assertRaises(ValueError):
                bind_archive_provenance(prior,current,prior,old,'a'*64)
    def test_reject_unexpected_prior_count_difference(self):
        old,prior,current=fixture()
        prior['holds']=0
        with self.assertRaisesRegex(ValueError,'unexpected non-archive'):
            bind_archive_provenance(prior,current,prior,old,'a'*64)

if __name__=='__main__':
    unittest.main()
