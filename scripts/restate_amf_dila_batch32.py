"""R44 same-raw bounded correction; no additional source GET."""
import argparse,hashlib,json,subprocess
from pathlib import Path
from unittest.mock import patch
import fetch_amf_dila_threshold as f
from stage_amf_dila_batch32 import NAMES,paths,digest,dump,check,replay,OFFSET
from stage_amf_dila_batch27 import copy_top

NAMES=NAMES+['thirtieth']
GUARD='6594cb724dbecd94e85ec9e1ffc0ed2bb69fc232a8b73d16c247537686189301'
EXPECTED={
 '642621_20260817':('226C1299','FMR LLC','3199037','3199037','2026-06-03','2026-08-12','0.39','0.39','FR0013153541',1),
 '642615_20260817':('226C1280','Fidelity Management & Research Company LLC','12271528','12271528','2026-08-06','2026-08-11','4.59','4.62','FR0013506730',0),
}
def main(p,q):
    for n,h in PINS.items():assert digest(p/n)==h,n
    old=json.loads((p/'receipt.json').read_text());check(p,old)
    pages=[f.validate_index(x.read_bytes(),12)['results'] for x in paths(p,NAMES)+[p/'prior-index.json',p/'index.json']]
    key=lambda r:(r['uin_idt_uin'],r['uin_dat_amf'],f.source_url(r))
    assert all(key(a[-1])==key(b[0]) for a,b in zip(pages,pages[1:]))
    ids=[r['uin_idt_uin'] for i,page in enumerate(pages) for r in (page[1:] if i else page)]
    assert len(ids)==len(set(ids))==346
    assert hashlib.sha256(('\n'.join(sorted(ids))+'\n').encode()).hexdigest()==GUARD
    copy_top(p,q)
    with patch.object(f,'get',side_effect=AssertionError('no source GET')):
        r=f.batch(q,offset=OFFSET,limit=12,prior_index=q/'prior-index.json',earlier_indexes=paths(q,NAMES))
    assert {k:v for k,v in r.items() if k!='results'}=={k:v for k,v in old.items() if k!='results'}
    check(q,r);changes={};remaining=[]
    for a,b in zip(old['results'],r['results']):
        id=a['source_record_id']
        assert all(a[k]==b[k] for k in ('source_record_id','sha256','retrieved_at','source_url'))
        d=q/'staged/amf_dila_threshold_notice'/b['sha256']
        if id in EXPECTED:
            number,name,shares,votes,cross,received,cp,vp,isin,nq=EXPECTED[id];row=json.loads((d/'positions.jsonl').read_text())
            assert b['notice_number']==number and row['reported_holder_name']==name and row['reported_isin']==isin
            assert row['reported_threshold_share_equivalent_count']==shares and row['reported_threshold_voting_rights_total']==votes
            assert row['reported_threshold_position_date']==cross and row['declaration_received_date']==received
            assert row['reported_capital_interest_pct']==cp and row['reported_voting_rights_pct']==vp
            assert row['ultimate_parent_id'] is None and row['shares'] is None
            assert a['counts']['positions']==0 and a['counts']['quarantined']==1 and b['counts']['positions']==1 and b['counts']['quarantined']==nq
            if nq:
                assert row['reported_capital_denominator']=='819366150' and row['reported_position_specific_denominator_footnote']==2
                h=json.loads((d/'quarantine.jsonl').read_text())
                assert h['reported_additional_threshold_share_equivalent_count']=='2912403' and h['reported_additional_position_dates']==['2026-08-12']
                remaining.append({'source_record_id':id,'manifest_sha256':b['manifest_sha256'],'raw_pdf_sha256':a['sha256'],'decision':'retain partial hold','reason':h['reason'],'basis':'later separate reported FMR aggregate, not crossing; no addition'})
            else:
                assert 'reported_individual_threshold_scope_basis' in row and row['reported_capital_denominator']=='267165720' and row['voting_rights_denominator']=='265886457'
            changes[id]={'source_record_id':id,'old_source_raw_sha256':a['sha256'],'old_counts':a['counts'],'new_counts':b['counts'],'old_manifest_sha256':a['manifest_sha256'],'new_manifest_sha256':b['manifest_sha256'],'reported_holder_name':name,'explicit_position_date':cross,'explicit_declaration_received_date':received,'reported_nonadditive_share_equivalents':shares,'reported_nonadditive_vote_equivalents':votes}
        else:
            assert a==b
            if id=='642619_20260817':
                t=subprocess.run(['pdftotext','-layout',str(p/(id+'-'+a['sha256']+'.pdf')),'-'],capture_output=True,check=True,timeout=30).stdout.decode('utf-8')
                assert all(x in ' '.join(t.split()) for x in ('4 375 111','5,61%','11 212 530','8,25%','135 945 254','147 299 294','21 juillet 2026','12 août 2026'))
                assert json.loads((d/'quarantine.jsonl').read_text())['reason']=='missing_or_ambiguous_denominator'
                remaining.append({'source_record_id':id,'manifest_sha256':a['manifest_sha256'],'raw_pdf_sha256':a['sha256'],'decision':'retain whole hold','reason':'missing_or_ambiguous_denominator','basis':'initial reported 4,375,111 / 5.61% and 5.18% do not reconcile to the printed shared capital/vote denominator; later factual aggregate is not a crossing'})
    assert len(changes)==2 and len(remaining)==2
    assert sum(x['counts']['positions'] for x in r['results'])==12 and sum(x['counts']['quarantined'] for x in r['results'])==2
    replay(q,r,OFFSET,NAMES)
    dump(q/'recovery-status.json',{'source':'DILA/AMF public threshold notices','original_artifact_id':17893012119,'original_run_id':51899259930,
      'original_receipt_sha256':digest(p/'receipt.json'),'restated_receipt_sha256':digest(q/'receipt.json'),'retained_original_source_documents':11,
      'changed_documents':changes,'remaining_held_sources':remaining,'new_positions':2,'resolved_whole_holds':2,'remaining_whole_holds':1,'remaining_partial_holds':1,
      'quarantine_rows':2,'logical_source_requests':0,'canonical_eligible':0,'canonical_merge_performed':False,'offline_replayed_manifests':11,
      'license':'DILA Open Licence; attribution, correction and privacy duties','results':r['results']})

PINS={'642615_20260817.json': 'd6fcbfb1f4dcda9ac0a8ce6b9a7a87a05262e29cfe208c5bfe1a3cc13166cbed', '642617_20260817.json': 'c6aa25cde13c37c9946496e4a9f05c70119f4155141d1f6010c59e870ac722fd', '642619_20260817.json': '033fd464675e86d3ee4ff5ebfc3e9cb6466c808bc341d147ca9a83047e417925', '642620_20260817.json': '193562ca1219ca30bcb1c9c9832eb5cd1f449221ea7a9ef5c3ebf2980cf49030', '642621_20260817.json': 'ae2c5668328b47869a955877e12a8ddcaf3d3ef2a10e1ba085100ca62cb06d79', '642622_20260817.json': 'ea4c6843cc30d5c49850ae342100f2df757f0fa5581eec2151cc401eb89574fd', '642623_20260817.json': '2c18d4decd60cc19e870581fbd071b19afbe36bae75b83fb926c82557c00471d', '643298_20260824.json': 'e5ecedc29fa8b79a3a0e732bbe6ede8cb7ef5e1bb286ff1f61214bf4182d488a', '643300_20260824.json': '5599ad2d793d153fb74ff3f97d502ef5ff9daf5b020142fa5895f85e8e5bf02c', '643307_20260824.json': 'e26383525f4ceee26823b1a78f74e967068324bf25fad67300948cc51f50a0e6', '643309_20260824.json': '7124b9428fd62f9547cc18a2cea20117c23ee0db023946e8668d4c537aba77d7', 'amf-batch32-status.json': '60bb2a911817b905e07a95ac4c6af82a97b671b4a6c532f416aee9b0ad9ef6e1', 'budget.json': 'bd5aea7369a8c32a4012bb9797f2b43a766acdaaa121d40a0dda58dfe05800ef', 'eighteenth-index.json': '5b3adf458cd4abdd4705aa5a792a8d9737f5871515442fd6bb1605a3daf65d28', 'eighth-index.json': '3522dc4aa715d460429f3be32af3ca554b45803da4e1cdac60ce09c64e723c18', 'eleventh-index.json': 'cdddf15a743a42a3bacd4b51be1cb310983ba00633e83926836e4940e11b81f1', 'fifteenth-index.json': '720ef28008620472611ee7842d0e3ec29f6dcd95ab6bb360ccc196b739d7ea94', 'fifth-index.json': 'fa5743dee7e1b419bad0b5ac0aa2fc92906b3cde7fdfbf6407a57812654f8241', 'first-index.json': '7d2f5981b45d2f8cf2c520b97f93ba455816c6435119c5962cabd685a6c5868f', 'fourteenth-index.json': 'e74108b253000636c8ebe2b9be4f97b5ce9872757f2d00dafd50dca4a26b1ffd', 'fourth-index.json': '896bddbf0bb570c1e94371072fcd0b2854c51b1a5799b2687dec5bb980652266', 'index-checkpoint.json': '5f0830e86bd38a3ed8c93eb5b52c0027c2ce08ecffcd6d38e5f93b22f144275b', 'index.json': '9b4d27413d786f9b72451ac17f7a95a05a865e00a1b5d51f143ba03bf0b77dea', 'nineteenth-index.json': '77d6712d122e7f67d345ad90e39ffafab8fe2d92e790536d5cbbf3f56f124d3a', 'ninth-index.json': 'ddd9720dfde50de32007d9b04e7469062f2e28069f9fde8c9df9a1e6e074ad79', 'prior-index.json': '82a0d3a6c58e315302b6ad280e55c11777cb9706a142b9495847a6cd1fe57b1e', 'prior-review.json': '44e75c1cb34a7c717f6f18beeaf1157cae20c3e000cb88600ad3c87d0ac1a271', 'receipt.json': 'd0028c0b0b4033a47b7f62471d8bbb30bd8b91c3802da4fa251367f970aff754', 'second-index.json': '8bac0de7c95de8696f019ee6de4e241d2b2aa14264786bb7545fdfe6fe189145', 'seventeenth-index.json': '58bf537f6f409c02b09292f5f54be921796137928eb390af06ad27fe2ec7bca8', 'seventh-index.json': 'a16bb9836a0afffe4846971efdd4ae8f090933abe0fa1f9cc5a61b7b781acc9b', 'sixteenth-index.json': '2adceb71404995029855452168365a363973aa220516fa35dde42c3c3c4e2142', 'sixth-index.json': '565f3cf3b7f73d9bf1d2a638eef86163f6a42eaf981c6cf77c3d5000ac77a681', 'tenth-index.json': 'd433821813faede17e1683d6ee16317f7e3e4d3f601e9f0110ee00817db24b4a', 'third-index.json': 'a2862abf907010825e7c07c8f147574a0a0b1922e30e1b61a9457d64083826ab', 'thirteenth-index.json': '99e64b860fe118861732e837554bfb92fa51c113543ad2336d6b2989dde7cca9', 'thirtieth-index.json': 'eb4bef792e819f5d8076e186d5d37a51e89f1e7118037cf67f459fc188bc0ad6', 'twelfth-index.json': '2aa8252594b38dccb5be3af51a347607a2023ba82a8e3f414c6548da7f5cd07e', 'twentieth-index.json': '0b126ea97a8c858e440abc471b379e8abbc8b46755df663ae13f867a611bcaeb', 'twentyeighth-index.json': 'c9136052eb792d43f203e462b3798dc65909d8b67a3f293c162de92f9e7fbfcd', 'twentyfifth-index.json': 'ca9917bc7c85bd412f8ac4a778cdc19c026a27229c93406932b48cc4d83e5108', 'twentyfirst-index.json': 'd95d717ffea94df7b9088d4dd6213f03aee9c33bdb474be783e8f31b0fc87df8', 'twentyfourth-index.json': 'd9cb1d2c3a93a81af6ef4844821c597e55bcab2229c8340987f5ea0a3f1b906a', 'twentyninth-index.json': '7147ce3cb790ed496161c911c424e27c3a37e51e576114295d08917c9e2677d0', 'twentysecond-index.json': 'ffb9d479cb9c1c9a61031080349b79c53089bc36476adf654d67a5edaabea08f', 'twentyseventh-index.json': '8e1d8d65a56d7f84e274e09804d9667407b0e44acdd9f262b852edd208047d20', 'twentysixth-index.json': 'dbe0532f7cf2df42cebe3a40ea7d88d3e21265549547520660d7b08e8309ba17', 'twentythird-index.json': '267ef03b865a780be50c91ed71e13e510579252c49618cc639da1afd238ce4c6'}
if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('prior',type=Path);ap.add_argument('output',type=Path);a=ap.parse_args();main(a.prior,a.output)
