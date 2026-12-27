"""r42 exact same-raw corrections; independent source IDs, no source GET."""
import argparse,json,subprocess,hashlib
from pathlib import Path
from unittest.mock import patch
import fetch_amf_dila_threshold as f
from stage_amf_dila_batch30 import NAMES,paths,digest,dump,check,replay,OFFSET
from stage_amf_dila_batch27 import copy_top
NAMES=NAMES+['twentyeighth']
GUARD='d376e382f23ae3ee44ca5547503c07fb23caf4e49680970f9ff65fbbb315ac5e'
EXPECTED={
 '643365_20260825':('226C1358','Morgan Stanley','2934605','2934605','2026-08-17','2026-08-20','4.90','4.77','FR0000051807'),
 '643363_20260825':('226C1357','UBS Group AG - Investment Bank & Global Wealth Management','1752399','1752399','2026-08-19','2026-08-21','4.90','3.92','FR0013227113')
}
RETAIN={
 '643354_20260825':('holder_legal_entity_not_explicit',('le 13 août 2026','au 13 juin 2026','3 088 692','3 036 510'),'Compound dated crossings with conflicting explicit first related component date (June 13 vs August 13); no reallocation or corrected date inferred.')
}
def main(p,q):
    for n,h in PINS.items():assert digest(p/n)==h,n
    old=json.loads((p/'receipt.json').read_text());check(p,old)
    pages=[f.validate_index(x.read_bytes(),12)['results'] for x in paths(p,NAMES)+[p/'prior-index.json',p/'index.json']]
    key=lambda r:(r['uin_idt_uin'],r['uin_dat_amf'],f.source_url(r))
    assert all(key(a[-1])==key(b[0]) for a,b in zip(pages,pages[1:]))
    ids=[r['uin_idt_uin'] for i,page in enumerate(pages) for r in (page[1:] if i else page)]
    assert len(ids)==len(set(ids))==324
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
                assert len(row['reported_reviewed_swiss_scope_components_nonadditive'])==4 and row['ultimate_parent_id'] is None
                text=subprocess.run(['pdftotext','-layout',str(p/(id+'-'+a['sha256']+'.pdf')),'-'],capture_output=True,check=True,timeout=30).stdout.decode('utf-8')
                assert all(w in ' '.join(text.split()) for w in ('1 251 394','30 938','1 209 545','10 911'))
                assert 30938+1209545+10911==1251394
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
    assert len(changes)==2 and len(remaining)==1
    assert sum(x['counts']['positions'] for x in r['results'])==10 and sum(x['counts']['quarantined'] for x in r['results'])==1
    replay(q,r,OFFSET,NAMES)
    dump(q/'recovery-status.json',{'source':'DILA/AMF public threshold notices','original_artifact_id':17888298310,'original_run_id':51887653472,
      'original_receipt_sha256':digest(p/'receipt.json'),'restated_receipt_sha256':digest(q/'receipt.json'),'retained_original_source_documents':11,
      'changed_documents':changes,'remaining_held_sources':remaining,'new_positions':2,'resolved_whole_holds':2,'remaining_whole_holds':1,'remaining_partial_holds':0,
      'quarantine_rows':1,'logical_source_requests':0,'canonical_eligible':0,'canonical_merge_performed':False,'offline_replayed_manifests':11,
      'license':'DILA Open Licence; attribution, correction and privacy duties','results':r['results']})
PINS={'643354_20260825.json': '154b06290d82274a149da4219962772320444545c65363337dd3eadae47fcc4a', '643356_20260825.json': 'f0b89106df4c503d4f23c19b91c38ab1e6627291a9e63becfce61fdb17b61fd0', '643357_20260825.json': 'e963b068a7c43a7369ee555b4a8a41ffabf98eb188f12416a71ef6d6ae7df012', '643358_20260825.json': '9544f1285b0e24b5888e46775069f4e45cd369897c873fa97527daed9a7f4737', '643360_20260825.json': 'ccccb8dea3bae914ea11b7bb5334e37164c345063c4aa0b7a203b357ffc042f6', '643362_20260825.json': '1efb57108bcb2a3e8e8f036316baac9c64641a49e1a38c02df122cb13995c8f2', '643363_20260825.json': 'd3152b489ea34275cfaa1f02c10ebd03be91c432fa86a84c6d4e29e51c9bfafc', '643365_20260825.json': '7c8ec0f2fb630f8c2c48a4d516d04a2e950953a720db885bb5619b1b53be5a4a', '643367_20260825.json': '8d3cd74225845523d0c33394b8178acd3329be7c9bb540708fba845029dd49a4', '643368_20260825.json': 'f70ba8773658d3bc3f0da5356c9f5ad211d17ea705660d62d56e2f108471980b', '643369_20260825.json': '395e1d812f7166ca51e8bd82dcd5a15cd6699fa52a1ec26a20c695187618624d', 'amf-batch30-status.json': '7a32ed4429e1554c18ce541df7403850839fe4b78d220b5b514fabffe61fe3d6', 'budget.json': '9393b3d740c630f673ceb185c08b416dc287c8dfaefc9dc187eddf72182c8eaa', 'eighteenth-index.json': '5b3adf458cd4abdd4705aa5a792a8d9737f5871515442fd6bb1605a3daf65d28', 'eighth-index.json': '3522dc4aa715d460429f3be32af3ca554b45803da4e1cdac60ce09c64e723c18', 'eleventh-index.json': 'cdddf15a743a42a3bacd4b51be1cb310983ba00633e83926836e4940e11b81f1', 'fifteenth-index.json': '720ef28008620472611ee7842d0e3ec29f6dcd95ab6bb360ccc196b739d7ea94', 'fifth-index.json': 'fa5743dee7e1b419bad0b5ac0aa2fc92906b3cde7fdfbf6407a57812654f8241', 'first-index.json': '7d2f5981b45d2f8cf2c520b97f93ba455816c6435119c5962cabd685a6c5868f', 'fourteenth-index.json': 'e74108b253000636c8ebe2b9be4f97b5ce9872757f2d00dafd50dca4a26b1ffd', 'fourth-index.json': '896bddbf0bb570c1e94371072fcd0b2854c51b1a5799b2687dec5bb980652266', 'index-checkpoint.json': '80a566114fe4d2aea6925361bc0c5e546884cd29853f1a96383825768ea109e6', 'index.json': 'eb4bef792e819f5d8076e186d5d37a51e89f1e7118037cf67f459fc188bc0ad6', 'nineteenth-index.json': '77d6712d122e7f67d345ad90e39ffafab8fe2d92e790536d5cbbf3f56f124d3a', 'ninth-index.json': 'ddd9720dfde50de32007d9b04e7469062f2e28069f9fde8c9df9a1e6e074ad79', 'prior-index.json': '7147ce3cb790ed496161c911c424e27c3a37e51e576114295d08917c9e2677d0', 'prior-review.json': '142369400a46b3a21f954fd98326aa2eda75e0cb34713a295e24aa3d5a0b296d', 'receipt.json': '54066f6bf72babb623c5e988f2de212e7b45e571f94e41ceed179861824d791c', 'second-index.json': '8bac0de7c95de8696f019ee6de4e241d2b2aa14264786bb7545fdfe6fe189145', 'seventeenth-index.json': '58bf537f6f409c02b09292f5f54be921796137928eb390af06ad27fe2ec7bca8', 'seventh-index.json': 'a16bb9836a0afffe4846971efdd4ae8f090933abe0fa1f9cc5a61b7b781acc9b', 'sixteenth-index.json': '2adceb71404995029855452168365a363973aa220516fa35dde42c3c3c4e2142', 'sixth-index.json': '565f3cf3b7f73d9bf1d2a638eef86163f6a42eaf981c6cf77c3d5000ac77a681', 'tenth-index.json': 'd433821813faede17e1683d6ee16317f7e3e4d3f601e9f0110ee00817db24b4a', 'third-index.json': 'a2862abf907010825e7c07c8f147574a0a0b1922e30e1b61a9457d64083826ab', 'thirteenth-index.json': '99e64b860fe118861732e837554bfb92fa51c113543ad2336d6b2989dde7cca9', 'twelfth-index.json': '2aa8252594b38dccb5be3af51a347607a2023ba82a8e3f414c6548da7f5cd07e', 'twentieth-index.json': '0b126ea97a8c858e440abc471b379e8abbc8b46755df663ae13f867a611bcaeb', 'twentyeighth-index.json': 'c9136052eb792d43f203e462b3798dc65909d8b67a3f293c162de92f9e7fbfcd', 'twentyfifth-index.json': 'ca9917bc7c85bd412f8ac4a778cdc19c026a27229c93406932b48cc4d83e5108', 'twentyfirst-index.json': 'd95d717ffea94df7b9088d4dd6213f03aee9c33bdb474be783e8f31b0fc87df8', 'twentyfourth-index.json': 'd9cb1d2c3a93a81af6ef4844821c597e55bcab2229c8340987f5ea0a3f1b906a', 'twentysecond-index.json': 'ffb9d479cb9c1c9a61031080349b79c53089bc36476adf654d67a5edaabea08f', 'twentyseventh-index.json': '8e1d8d65a56d7f84e274e09804d9667407b0e44acdd9f262b852edd208047d20', 'twentysixth-index.json': 'dbe0532f7cf2df42cebe3a40ea7d88d3e21265549547520660d7b08e8309ba17', 'twentythird-index.json': '267ef03b865a780be50c91ed71e13e510579252c49618cc639da1afd238ce4c6'}
if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('prior',type=Path);ap.add_argument('output',type=Path);a=ap.parse_args();main(a.prior,a.output)
