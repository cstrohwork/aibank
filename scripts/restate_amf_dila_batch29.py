"""r41 exact same-raw corrections; independent source IDs, no source GET."""
import argparse,json,subprocess,hashlib
from pathlib import Path
from unittest.mock import patch
import fetch_amf_dila_threshold as f
from stage_amf_dila_batch29 import NAMES,paths,digest,dump,check,replay,OFFSET
from stage_amf_dila_batch27 import copy_top
NAMES=NAMES+['twentyseventh']
GUARD='d83838ed3bc67a0557259983ee397130257bad6d08b367a73227c8b34b9164fa'
EXPECTED={
 '644789_20260904':('226C1396','Morgan Stanley','3048258','3048258','2026-08-20','2026-08-25','5.09','4.96','FR0000051807'),
 '644787_20260904':('226C1395','Artisan Partners Limited Partnership','14739821','15796964','2026-08-21','2026-08-27','9.99','7.24','FR0000121220'),
 '643644_20260827':('226C1381','Morgan Stanley','2977746','2977746','2026-08-19','2026-08-25','4.97','4.84','FR0000051807'),
 '643373_20260825':('226C1370','Morgan Stanley','3005564','3005564','2026-08-18','2026-08-21','5.02','4.89','FR0000051807')
}
RETAIN={
 '646564_20260921':('invalid_declaration_chronology',('reçu le 5 juin 2026','le 24 août 2026','4 182 454'),'explicit printed receipt before threshold crossing, no corrected date inferred'),
 '644786_20260904':('denominator_percentage_mismatch',('2 855 579','50 833 462','5,60%'),'literal 5.60% capital versus 5.617518% derived from printed numerator/denominator exceeds existing tolerance; no corrected amount or subsidiary scope inferred')
}
def main(p,q):
    for n,h in PINS.items():assert digest(p/n)==h,n
    old=json.loads((p/'receipt.json').read_text());check(p,old)
    pages=[f.validate_index(x.read_bytes(),12)['results'] for x in paths(p,NAMES)+[p/'prior-index.json',p/'index.json']]
    key=lambda r:(r['uin_idt_uin'],r['uin_dat_amf'],f.source_url(r))
    assert all(key(a[-1])==key(b[0]) for a,b in zip(pages,pages[1:]))
    ids=[r['uin_idt_uin'] for i,page in enumerate(pages) for r in (page[1:] if i else page)]
    assert len(ids)==len(set(ids))==313
    assert hashlib.sha256(('\n'.join(sorted(ids))+'\n').encode()).hexdigest()==GUARD
    copy_top(p,q)
    with patch.object(f,'get',side_effect=AssertionError('no source GET')):
        r=f.batch(q,offset=OFFSET,limit=12,prior_index=q/'prior-index.json',earlier_indexes=paths(q,NAMES))
    assert {k:v for k,v in r.items() if k!='results'}=={k:v for k,v in old.items() if k!='results'}
    check(q,r)
    changes={};remaining=[]
    for a,b in zip(old['results'],r['results']):
        id=a['source_record_id']
        assert all(a[k]==b[k] for k in ('source_record_id','sha256','retrieved_at','source_url'))
        d=q/'staged/amf_dila_threshold_notice'/b['sha256']
        if id in EXPECTED:
            number,name,shares,votes,cross,received,cp,vp,isin=EXPECTED[id]
            row=json.loads((d/'positions.jsonl').read_text())
            assert b['notice_number']==number and row['reported_holder_name']==name and row['reported_isin']==isin
            assert row['reported_threshold_share_equivalent_count']==shares and row['reported_threshold_voting_rights_total']==votes
            assert row['reported_threshold_position_date']==cross and row['declaration_received_date']==received
            assert row['reported_capital_interest_pct']==cp and row['reported_voting_rights_pct']==vp
            if name=='Morgan Stanley':
                assert 'reported_indirect_control_scope_basis' in row
            else:
                assert row['reported_holder_legal_form']=='Limited Partnership' and 'reported_notice_client_fund_scope_basis' in row
            assert a['counts']['positions']==0 and a['counts']['quarantined']==1 and b['counts']['positions']==1 and b['counts']['quarantined']==0
            changes[id]={'source_record_id':id,'old_source_raw_sha256':a['sha256'],'old_counts':a['counts'],'new_counts':b['counts'],'old_manifest_sha256':a['manifest_sha256'],'new_manifest_sha256':b['manifest_sha256'],'reported_holder_name':name,'explicit_position_date':cross,'explicit_declaration_received_date':received,'reported_nonadditive_share_equivalents':shares,'reported_nonadditive_vote_equivalents':votes}
        else:
            assert a==b
            if id in RETAIN:
                reason,markers,basis=RETAIN[id]
                t=subprocess.run(['pdftotext','-layout',str(p/(id+'-'+a['sha256']+'.pdf')),'-'],capture_output=True,check=True,timeout=30).stdout.decode('utf-8')
                assert all(m in ' '.join(t.split()) for m in markers),id
                assert json.loads((d/'quarantine.jsonl').read_text())['reason']==reason
                remaining.append({'source_record_id':id,'manifest_sha256':a['manifest_sha256'],'raw_pdf_sha256':a['sha256'],'decision':'retain hold','reason':reason,'basis':basis})
    assert len(changes)==4 and len(remaining)==2
    assert sum(x['counts']['positions'] for x in r['results'])==10 and sum(x['counts']['quarantined'] for x in r['results'])==2
    replay(q,r,OFFSET,NAMES)
    dump(q/'recovery-status.json',{'source':'DILA/AMF public threshold notices','original_artifact_id':17885613307,'original_run_id':51880902123,
      'original_receipt_sha256':digest(p/'receipt.json'),'restated_receipt_sha256':digest(q/'receipt.json'),'retained_original_source_documents':11,
      'changed_documents':changes,'remaining_held_sources':remaining,'new_positions':4,'resolved_whole_holds':4,'remaining_whole_holds':2,'remaining_partial_holds':0,
      'quarantine_rows':2,'logical_source_requests':0,'canonical_eligible':0,'canonical_merge_performed':False,'offline_replayed_manifests':11,
      'license':'DILA Open Licence; attribution, correction and privacy duties','results':r['results']})
PINS={'amf-batch29-status.json': '32254444e85f63d110e9324521fe8d6d9bd5cb3afcf40f17b1b4a136f94701e2', 'budget.json': '51c7a556cd2214fb0bf344545913a05606163a67a5f5df5c699cc8264e169783', 'eighteenth-index.json': '5b3adf458cd4abdd4705aa5a792a8d9737f5871515442fd6bb1605a3daf65d28', 'eighth-index.json': '3522dc4aa715d460429f3be32af3ca554b45803da4e1cdac60ce09c64e723c18', 'eleventh-index.json': 'cdddf15a743a42a3bacd4b51be1cb310983ba00633e83926836e4940e11b81f1', 'fifteenth-index.json': '720ef28008620472611ee7842d0e3ec29f6dcd95ab6bb360ccc196b739d7ea94', 'fifth-index.json': 'fa5743dee7e1b419bad0b5ac0aa2fc92906b3cde7fdfbf6407a57812654f8241', 'first-index.json': '7d2f5981b45d2f8cf2c520b97f93ba455816c6435119c5962cabd685a6c5868f', 'fourteenth-index.json': 'e74108b253000636c8ebe2b9be4f97b5ce9872757f2d00dafd50dca4a26b1ffd', 'fourth-index.json': '896bddbf0bb570c1e94371072fcd0b2854c51b1a5799b2687dec5bb980652266', 'index.json': '7147ce3cb790ed496161c911c424e27c3a37e51e576114295d08917c9e2677d0', 'nineteenth-index.json': '77d6712d122e7f67d345ad90e39ffafab8fe2d92e790536d5cbbf3f56f124d3a', 'ninth-index.json': 'ddd9720dfde50de32007d9b04e7469062f2e28069f9fde8c9df9a1e6e074ad79', 'prior-index.json': 'c9136052eb792d43f203e462b3798dc65909d8b67a3f293c162de92f9e7fbfcd', 'prior-review.json': '30566aa692d2eace164ec44962de372b96fac2e1676c5581ef55ed57fa79c8d1', 'receipt.json': '4663a5cd5f9feceee6e9ab82becad8820b8f9f7bbc17af530ca1850809737d1d', 'second-index.json': '8bac0de7c95de8696f019ee6de4e241d2b2aa14264786bb7545fdfe6fe189145', 'seventeenth-index.json': '58bf537f6f409c02b09292f5f54be921796137928eb390af06ad27fe2ec7bca8', 'seventh-index.json': 'a16bb9836a0afffe4846971efdd4ae8f090933abe0fa1f9cc5a61b7b781acc9b', 'sixteenth-index.json': '2adceb71404995029855452168365a363973aa220516fa35dde42c3c3c4e2142', 'sixth-index.json': '565f3cf3b7f73d9bf1d2a638eef86163f6a42eaf981c6cf77c3d5000ac77a681', 'tenth-index.json': 'd433821813faede17e1683d6ee16317f7e3e4d3f601e9f0110ee00817db24b4a', 'third-index.json': 'a2862abf907010825e7c07c8f147574a0a0b1922e30e1b61a9457d64083826ab', 'thirteenth-index.json': '99e64b860fe118861732e837554bfb92fa51c113543ad2336d6b2989dde7cca9', 'twelfth-index.json': '2aa8252594b38dccb5be3af51a347607a2023ba82a8e3f414c6548da7f5cd07e', 'twentieth-index.json': '0b126ea97a8c858e440abc471b379e8abbc8b46755df663ae13f867a611bcaeb', 'twentyfifth-index.json': 'ca9917bc7c85bd412f8ac4a778cdc19c026a27229c93406932b48cc4d83e5108', 'twentyfirst-index.json': 'd95d717ffea94df7b9088d4dd6213f03aee9c33bdb474be783e8f31b0fc87df8', 'twentyfourth-index.json': 'd9cb1d2c3a93a81af6ef4844821c597e55bcab2229c8340987f5ea0a3f1b906a', 'twentysecond-index.json': 'ffb9d479cb9c1c9a61031080349b79c53089bc36476adf654d67a5edaabea08f', 'twentyseventh-index.json': '8e1d8d65a56d7f84e274e09804d9667407b0e44acdd9f262b852edd208047d20', 'twentysixth-index.json': 'dbe0532f7cf2df42cebe3a40ea7d88d3e21265549547520660d7b08e8309ba17', 'twentythird-index.json': '267ef03b865a780be50c91ed71e13e510579252c49618cc639da1afd238ce4c6'}
if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('prior',type=Path);ap.add_argument('output',type=Path);a=ap.parse_args();main(a.prior,a.output)
