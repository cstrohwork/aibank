"""Source review remains isolated and held; no canonical admission."""
import hashlib,json,pathlib,sqlite3,sys,tempfile,unittest,xml.etree.ElementTree as ET
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/'scripts'))
import npx_held_row_review as r

class HeldReviewTest(unittest.TestCase):
    def node(self,split='9',issuer='Issuer',direction='FOR'):
        return ET.fromstring(f'<proxyTable><issuerName>{issuer}</issuerName><cusip>67066G104</cusip><meetingDate>06/05/2026</meetingDate><voteDescription>Example</voteDescription><sharesVoted>10</sharesVoted><sharesOnLoan>4</sharesOnLoan><vote><voteRecord><howVoted>{direction}</howVoted><sharesVoted>{split}</sharesVoted><managementRecommendation>FOR</managementRecommendation></voteRecord></vote></proxyTable>')
    def test_conflict_and_pass_both_preserve_source_fields(self):
        fields,splits,gate,error,metric=r.row_review(self.node(),13)
        self.assertEqual((fields['sharesVoted'],splits[0]['sharesVoted'],gate,metric),('10','9','strict_row_rejected','numeric_mismatch'))
        self.assertIn('source row 13',error)
        self.assertEqual(r.row_review(self.node('10'),14)[2:],('strict_row_pass',None,'reconciled'))
    def test_literal_source_precision_conflict_stays_held(self):
        # SEC accession 0000053417-26-000054, rows 155 and 317.
        for ordinal,total,split in [(155,'248824.33','248824.33000000002'),(317,'98831.21','98831.20999999999')]:
            node=self.node(split)
            node.find('sharesVoted').text=total
            fields,splits,gate,error,metric=r.row_review(node,ordinal)
            self.assertEqual((fields['sharesVoted'],splits[0]['sharesVoted'],gate,metric),(total,split,'strict_row_rejected','numeric_mismatch'))
            self.assertIn(f'source row {ordinal}, reported {total}, split sum {split}',error)
    def test_invalid_required_field_and_direction_no_inference(self):
        self.assertEqual(r.row_review(self.node('10',''),2)[2],'strict_row_rejected')
        self.assertEqual(r.row_review(self.node('10',direction='NOT VOTED'),3)[2:],('strict_row_pass',None,'unresolved_direction'))
    def test_take_no_action_positive_voted_quantity_is_not_non_vote(self):
        # SEC accession 0001193125-26-373508 literal direction has positive voted amounts.
        fields,splits,gate,error,metric=r.row_review(self.node('10',direction='TAKE NO ACTION'),16)
        self.assertEqual((fields['sharesVoted'],splits[0]['howVoted'],gate,error,metric),
                         ('10','TAKE NO ACTION','strict_row_pass',None,'unresolved_direction'))
        from npx_voting import vote_metrics
        m=vote_metrics('10','0',splits)
        self.assertEqual((m['trusted_voted'],m['explicit_no_vote'],m['unresolved_direction_shares']),(None,0,'10'))
    def test_placeholder_kept_by_source_ordinal(self):
        self.assertEqual(r.row_review(ET.fromstring('<proxyTable><issuerName>NONE</issuerName><voteDescription>NONE</voteDescription></proxyTable>'),5)[2],'placeholder')
    def fixture(self):
        raw=b'<SEC-HEADER>\nACCESSION NUMBER: 0001710785-26-000005\nCONFORMED SUBMISSION TYPE: N-PX\nCONFORMED PERIOD OF REPORT: 20260630\nCENTRAL INDEX KEY: 0001710785\nFILED AS OF DATE: 20260731\n</SEC-HEADER><XML><edgarSubmission><submissionType>N-PX</submissionType><cik>0001710785</cik><periodOfReport>06/30/2026</periodOfReport><reportType>INSTITUTIONAL MANAGER VOTING REPORT</reportType></edgarSubmission></XML><XML><proxyVoteTable>'+ET.tostring(self.node())+b'</proxyVoteTable></XML>'
        return raw,{'accession':'0001710785-26-000005','form':'N-PX','filing_date':'2026-07-31','cik':'0001710785','sha256':hashlib.sha256(raw).hexdigest()}
    def test_exact_source_header_cover_hash(self):
        raw,record=self.fixture();cover,rows=r.source_rows(raw,record)
        self.assertEqual(cover,('2026-06-30','INSTITUTIONAL MANAGER VOTING REPORT',None));self.assertEqual(len(rows),1)
        with self.assertRaisesRegex(ValueError,'hash'):r.source_rows(raw+b'X',record)
        with self.assertRaisesRegex(ValueError,'header identity'):r.source_rows(raw,dict(record,filing_date='2026-08-01'))
        with self.assertRaisesRegex(ValueError,'cover identity'):r.source_rows(raw,dict(record,cik='0000000001'))
    def test_header_corroborated_leading_zero_identity(self):
        raw,rec=self.fixture()
        for raw_cik in ('001710785','1710785'):
            b=raw.replace(b'<cik>0001710785</cik>',f'<cik>{raw_cik}</cik>'.encode())
            proof={}
            r.source_rows(b,dict(rec,sha256=hashlib.sha256(b).hexdigest()),proof)
            self.assertEqual(proof,{'sec_header_cik':'0001710785','cover_cik_as_filed':raw_cik,
                                    'archive_cik':'0001710785','leading_zero_normalized':True})
        for bad in ('1710786','+1710785','00001710785','0','1.710785e6'):
            b=raw.replace(b'<cik>0001710785</cik>',f'<cik>{bad}</cik>'.encode())
            with self.assertRaisesRegex(ValueError,'cover identity'):
                r.source_rows(b,dict(rec,sha256=hashlib.sha256(b).hexdigest()))
        b=raw.replace(b'CENTRAL INDEX KEY: 0001710785',b'CENTRAL INDEX KEY: 0001710786')
        with self.assertRaisesRegex(ValueError,'cover identity'):
            r.source_rows(b,dict(rec,sha256=hashlib.sha256(b).hexdigest()))
    def test_unsafe_or_truncated_xml_fails_closed(self):
        raw,record=self.fixture()
        for bad in [raw.replace(b'<proxyVoteTable>',b'<!DOCTYPE x><proxyVoteTable>'),raw[:-6]]:
            with self.assertRaises(ValueError):r.source_rows(bad,dict(record,sha256=hashlib.sha256(bad).hexdigest()))
    def test_prior_scope_must_be_pinned_distinct_and_unadmitted(self):
        baseline={'filing_ledger_sequence_sha256':r.LEDGER_SHA,'canonical_rows_added':0,
                  'annual_rows_added':0,'selected_held_accessions':1}
        witness={'accession':'a','source_sha256':'hash','source_url':'source'}
        state={'a':{'sha256':'hash','source':'source'}}
        held={'a':{'source_raw_sha256':'hash'}}
        self.assertEqual(r.verified_prior_attempts(state,held,None,None),set())
        with tempfile.TemporaryDirectory() as d:
            p=pathlib.Path(d)/'prior.json'
            def write(x):
                p.write_text(json.dumps(x));return r.pin_file(p)
            h=write(baseline|{'records':[witness]})
            self.assertEqual(r.verified_prior_attempts(state,held,p,h),{'a'})
            with self.assertRaises(ValueError):r.verified_prior_attempts(state,held,p,None)
            with self.assertRaises(AssertionError):r.verified_prior_attempts(state,held,p,'wrong')
            for bad in (baseline|{'records':[witness,witness],'selected_held_accessions':2},
                        baseline|{'records':[witness],'annual_rows_added':1},
                        baseline|{'records':[witness|{'source_sha256':'wrong'}]},
                        baseline|{'records':[witness|{'source_url':'wrong'}]}):
                h=write(bad)
                with self.assertRaises(AssertionError):r.verified_prior_attempts(state,held,p,h)
    def test_multi_cohort_disjoint_and_pinned(self):
        base={'filing_ledger_sequence_sha256':r.LEDGER_SHA,'canonical_rows_added':0,
              'annual_rows_added':0,'selected_held_accessions':1}
        state={a:{'sha256':a+'hash','source':a+'source'} for a in ('a','b')}
        held={a:{'source_raw_sha256':a+'hash'} for a in ('a','b')}
        with tempfile.TemporaryDirectory() as d:
            paths=[pathlib.Path(d)/a for a in ('a','b')]
            for p,a in zip(paths,('a','b')):
                p.write_text(json.dumps(base|{'records':[{'accession':a,'source_sha256':a+'hash','source_url':a+'source'}]}))
            pins=[r.pin_file(p) for p in paths]
            self.assertEqual(r.verified_prior_cohorts(state,held,paths,pins),{'a','b'})
            with self.assertRaises(ValueError):r.verified_prior_cohorts(state,held,paths,pins[:1])
            with self.assertRaises(ValueError):r.verified_prior_cohorts(state,held,[paths[0],paths[0]],[pins[0],pins[0]])

    def test_q3_first_bound_and_atomic_deferral(self):
        def row(a,day,size):return ({'accession':a,'filing_date':day,'raw_bytes':size},{})
        a,b,c,d=row('a','2026-08-01',7),row('b','2026-01-01',2),row('c','2026-07-01',3),row('d','2026-10-01',1)
        selected,deferred=r.bounded_original_selection([b,a,d,c],10)
        self.assertEqual([x[0]['accession'] for x in selected],['c','a'])
        self.assertEqual([x['accession'] for x in deferred],['b','d'])
        self.assertEqual(sum(x[0]['raw_bytes'] for x in selected),10)
        with self.assertRaises(ValueError):r.bounded_original_selection([a],0)
        with self.assertRaises(ValueError):r.bounded_original_selection([row('x','2026-08-01',r.MAX_RAW+1)])
    def test_table_constraints_reject_admission(self):
        with sqlite3.connect(':memory:') as db:
            db.executescript(r.SCHEMA)
            f=('a','cik','F','N-PX','2026-07-31','source','sha','asset','2026-06-30','kind',None,'err',1,0)
            db.execute('INSERT INTO review_filings VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)',f)
            row=('a',1,'Issuer','67066G104',None,'06/05/2026','Example','10','4','{}','strict_row_pass',None,'reconciled','sha',0)
            db.execute('INSERT INTO review_rows VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',row)
            for table in ('review_rows','review_filings'):
                with self.assertRaises(sqlite3.IntegrityError):db.execute('UPDATE '+table+' SET admission=1')
            self.assertEqual(db.execute('SELECT admission FROM review_rows').fetchone(),(0,))
            self.assertEqual(db.execute("SELECT count(*) FROM sqlite_master WHERE type='view'").fetchone(),(0,))
if __name__=='__main__':unittest.main()
