"""r43 exact same-raw corrections; independent source IDs, no source GET."""
import argparse,json,subprocess,hashlib
from pathlib import Path
from unittest.mock import patch
import fetch_amf_dila_threshold as f
from stage_amf_dila_batch31 import NAMES,paths,digest,dump,check,replay,OFFSET
from stage_amf_dila_batch27 import copy_top
NAMES=NAMES+['twentyninth']
GUARD='bb810a1c52e3eb6ad7d815a7feba76cae1bd0c8324e8ebdb6fe81e9649762e15'
EXPECTED={
 '643311_20260824':('226C1324','Morgan Stanley','3016367','3016367','2026-08-12','2026-08-17','5.04','4.90','FR0000051807')
}
RETAIN={
 '643312_20260824':('joint_concert_or_unrecognized_holder',('directement et indirectement','25 932 042','bons de souscription'),'Mixed natural-person and controlled-entity/concert with warrants; no personal holder distribution.'),
 '643319_20260824':('holder_legal_entity_not_explicit',('3 677 453','5 962 713','5 963 295','8 248 555','aucun seuil'),'Paired Bpifrance Participations individual crossing and non-crossing CDC aggregate, overlapping EPIC reporting scope; no allocation or addition.'),
 '643320_20260824':('joint_concert_or_unrecognized_holder',('3 677 453','5 962 713','EPIC Bpifrance','Bpifrance Participations'),'Paired EPIC indirect crossing is same underlying Bpifrance Participations block; separate non-crossing CDC aggregate; no addition or attribution.')
}
def main(p,q):
    for n,h in PINS.items():assert digest(p/n)==h,n
    old=json.loads((p/'receipt.json').read_text());check(p,old)
    pages=[f.validate_index(x.read_bytes(),12)['results'] for x in paths(p,NAMES)+[p/'prior-index.json',p/'index.json']]
    key=lambda r:(r['uin_idt_uin'],r['uin_dat_amf'],f.source_url(r))
    assert all(key(a[-1])==key(b[0]) for a,b in zip(pages,pages[1:]))
    ids=[r['uin_idt_uin'] for i,page in enumerate(pages) for r in (page[1:] if i else page)]
    assert len(ids)==len(set(ids))==335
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
            assert 'reported_indirect_control_scope_basis' in row and row['ultimate_parent_id'] is None and row['shares'] is None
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
    assert len(changes)==1 and len(remaining)==3
    assert sum(x['counts']['positions'] for x in r['results'])==8 and sum(x['counts']['quarantined'] for x in r['results'])==3
    replay(q,r,OFFSET,NAMES)
    dump(q/'recovery-status.json',{'source':'DILA/AMF public threshold notices','original_artifact_id':17889788517,'original_run_id':51893110134,
      'original_receipt_sha256':digest(p/'receipt.json'),'restated_receipt_sha256':digest(q/'receipt.json'),'retained_original_source_documents':11,
      'changed_documents':changes,'remaining_held_sources':remaining,'new_positions':1,'resolved_whole_holds':1,'remaining_whole_holds':3,'remaining_partial_holds':0,
      'quarantine_rows':3,'logical_source_requests':0,'canonical_eligible':0,'canonical_merge_performed':False,'offline_replayed_manifests':11,
      'license':'DILA Open Licence; attribution, correction and privacy duties','results':r['results']})
PINS={"643311_20260824.json":"513342de62159f71d5de19d5b75c860e10b4220424de702c8b39d6ebd8648093","643312_20260824.json":"6b9ac1a5da79618ee4e9b98fb015b1be9901cd585f059ee10fbbcd8fc7a6d2e9","643313_20260824.json":"439b852ec4afdd2676ca3398562c7924244963fcba45afa17854788ab5b01b5b","643314_20260824.json":"bb2bf98cd22082c2c17428e50556bdd46348a5d7fba1918faa0a35875af7f5ce","643315_20260824.json":"6e2de292f65667168f2526c6dac70ba0a31c6b8b1f5a6e4838507875865ee2be","643316_20260824.json":"ec19bccd44ba380b04be9e01254f9a41ff19f1177f7132fddef6bf679c1b83e0","643317_20260824.json":"644f7e83406c4cded7ded771693614dbacdf29117561ef7ae0a37cb447d46860","643319_20260824.json":"6b030778df27e1a483c87b12408cc2a8981202cdb140abb0a10663a3948936a6","643320_20260824.json":"1a427b957d306b0508bff58f6ab860c9d8344f6fe2f2dea3669322d90d16cbac","643322_20260824.json":"77a26fa3ad06ee4df2f1677cf464a1adbe69307cb45423be0e7168d00d0c6e68","643323_20260824.json":"05cd4cbaaa1adef31fcdeedd5bb0bbaf18cb8b004a2f46bc0198c01e2bca215a","amf-batch31-status.json":"613ae70285919bd35b87358af2e48acd9a54a5c47b86b1d05d7361d794b9245b","budget.json":"e067b40d74fac6ef83b85ba81821f9e4a94122fc14e39d9b1ccf0ed09e68e862","eighteenth-index.json":"5b3adf458cd4abdd4705aa5a792a8d9737f5871515442fd6bb1605a3daf65d28","eighth-index.json":"3522dc4aa715d460429f3be32af3ca554b45803da4e1cdac60ce09c64e723c18","eleventh-index.json":"cdddf15a743a42a3bacd4b51be1cb310983ba00633e83926836e4940e11b81f1","fifteenth-index.json":"720ef28008620472611ee7842d0e3ec29f6dcd95ab6bb360ccc196b739d7ea94","fifth-index.json":"fa5743dee7e1b419bad0b5ac0aa2fc92906b3cde7fdfbf6407a57812654f8241","first-index.json":"7d2f5981b45d2f8cf2c520b97f93ba455816c6435119c5962cabd685a6c5868f","fourteenth-index.json":"e74108b253000636c8ebe2b9be4f97b5ce9872757f2d00dafd50dca4a26b1ffd","fourth-index.json":"896bddbf0bb570c1e94371072fcd0b2854c51b1a5799b2687dec5bb980652266","index-checkpoint.json":"e4303f18831880f54a0e75bdb470503af9973097106e6732ef059893a6fa2c2b","index.json":"82a0d3a6c58e315302b6ad280e55c11777cb9706a142b9495847a6cd1fe57b1e","nineteenth-index.json":"77d6712d122e7f67d345ad90e39ffafab8fe2d92e790536d5cbbf3f56f124d3a","ninth-index.json":"ddd9720dfde50de32007d9b04e7469062f2e28069f9fde8c9df9a1e6e074ad79","prior-index.json":"eb4bef792e819f5d8076e186d5d37a51e89f1e7118037cf67f459fc188bc0ad6","prior-review.json":"aedce31425b088f2601fae1253a6f774c2e7171cd4e99dbbcaeb20fd04f92779","receipt.json":"1f4ddfafeafc6791ce5920b1dbd199229dfda49c3cfd15e154dcc90570856f20","second-index.json":"8bac0de7c95de8696f019ee6de4e241d2b2aa14264786bb7545fdfe6fe189145","seventeenth-index.json":"58bf537f6f409c02b09292f5f54be921796137928eb390af06ad27fe2ec7bca8","seventh-index.json":"a16bb9836a0afffe4846971efdd4ae8f090933abe0fa1f9cc5a61b7b781acc9b","sixteenth-index.json":"2adceb71404995029855452168365a363973aa220516fa35dde42c3c3c4e2142","sixth-index.json":"565f3cf3b7f73d9bf1d2a638eef86163f6a42eaf981c6cf77c3d5000ac77a681","tenth-index.json":"d433821813faede17e1683d6ee16317f7e3e4d3f601e9f0110ee00817db24b4a","third-index.json":"a2862abf907010825e7c07c8f147574a0a0b1922e30e1b61a9457d64083826ab","thirteenth-index.json":"99e64b860fe118861732e837554bfb92fa51c113543ad2336d6b2989dde7cca9","twelfth-index.json":"2aa8252594b38dccb5be3af51a347607a2023ba82a8e3f414c6548da7f5cd07e","twentieth-index.json":"0b126ea97a8c858e440abc471b379e8abbc8b46755df663ae13f867a611bcaeb","twentyeighth-index.json":"c9136052eb792d43f203e462b3798dc65909d8b67a3f293c162de92f9e7fbfcd","twentyfifth-index.json":"ca9917bc7c85bd412f8ac4a778cdc19c026a27229c93406932b48cc4d83e5108","twentyfirst-index.json":"d95d717ffea94df7b9088d4dd6213f03aee9c33bdb474be783e8f31b0fc87df8","twentyfourth-index.json":"d9cb1d2c3a93a81af6ef4844821c597e55bcab2229c8340987f5ea0a3f1b906a","twentyninth-index.json":"7147ce3cb790ed496161c911c424e27c3a37e51e576114295d08917c9e2677d0","twentysecond-index.json":"ffb9d479cb9c1c9a61031080349b79c53089bc36476adf654d67a5edaabea08f","twentyseventh-index.json":"8e1d8d65a56d7f84e274e09804d9667407b0e44acdd9f262b852edd208047d20","twentysixth-index.json":"dbe0532f7cf2df42cebe3a40ea7d88d3e21265549547520660d7b08e8309ba17","twentythird-index.json":"267ef03b865a780be50c91ed71e13e510579252c49618cc639da1afd238ce4c6"}
if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('prior',type=Path);ap.add_argument('output',type=Path);a=ap.parse_args();main(a.prior,a.output)
