"""R49 immutable same-raw scope corrections for six exact batch36 records."""
import argparse,hashlib,json
from pathlib import Path
from unittest.mock import patch
import fetch_amf_dila_threshold as f
from stage_amf_dila_batch36 import NAMES,paths,digest,dump,check,replay
from stage_amf_dila_batch27 import copy_top
NAMES=NAMES+['thirtyfourth']
GUARD='5f53bf2e7965f6bde0f8b1b661b43414d4501912d1253f029be8f045dd4e14f1'
EXPECTED={
 '642558_20260817':('226C1206','BlackRock Inc.','FR0013176526','2026-08-03','245607624','276898916',[('2026-07-31','12330134','5.02','4.45')]),
 '642552_20260817':('226C1193','BlackRock Inc.','FR0013176526','2026-07-31','245607624','276898916',[('2026-07-30','12210783','4.97','4.41')]),
 '642554_20260817':('226C1194','The Goldman Sachs Group, Inc','FR0013176526','2026-07-31','245607624','276898916',[('2026-07-27','13923097','5.67','5.03')]),
 '642556_20260817':('226C1204','RA Capital Healthcare Fund L.P.','FR0010417345','2026-08-03','314375382','314375382',[('2026-08-03','18288220','5.82','5.82')]),
 '642557_20260817':('226C1205','The Goldman Sachs Group, Inc.','FR0000120693','2026-07-30','252269195','303015860',[('2026-07-29','12099520','4.80','3.99')]),
 '642551_20260817':('226C1192','The Goldman Sachs Group, Inc.','FR0000120693','2026-07-30','252269195','303015860',[('2026-07-24','12584998','4.99','4.15'),('2026-07-27','12787949','5.07','4.22'),('2026-07-28','15628167','6.20','5.16')]),
}
EXCLUSIONS={'642558_20260817','642552_20260817'}
HOLDS={'642549_20260817','642548_20260817','642547_20260817','642545_20260817'}
PARTIAL='642551_20260817'
def main(p,q):
    for n,h in PINS.items():assert digest(p/n)==h,n
    old=json.loads((p/'receipt.json').read_text());check(p,old)
    pages=[f.validate_index(x.read_bytes(),12)['results'] for x in paths(p,NAMES)+[p/'prior-index.json',p/'index.json']]
    key=lambda r:(r['uin_idt_uin'],r['uin_dat_amf'],f.source_url(r))
    assert all(key(a[-1])==key(b[0]) for a,b in zip(pages,pages[1:]))
    ids=[r['uin_idt_uin'] for i,page in enumerate(pages) for r in (page[1:] if i else page)]
    assert len(ids)==len(set(ids))==390 and hashlib.sha256(('\n'.join(sorted(ids))+'\n').encode()).hexdigest()==GUARD
    copy_top(p,q)
    with patch.object(f,'get',side_effect=AssertionError('no source GET')):
        r=f.batch(q,offset=378,limit=12,prior_index=q/'prior-index.json',earlier_indexes=paths(q,NAMES))
    assert {k:v for k,v in old.items() if k!='results'}=={k:v for k,v in r.items() if k!='results'}
    check(q,r);changes={}
    for a,b in zip(old['results'],r['results']):
        id=a['source_record_id']
        assert all(a[k]==b[k] for k in ('source_record_id','sha256','retrieved_at','source_url'))
        d=q/'staged/amf_dila_threshold_notice'/b['sha256']
        if id in EXPECTED:
            number,name,isin,received,den,vden,expected=EXPECTED[id]
            rows=list(map(json.loads,(d/'positions.jsonl').read_text().splitlines()))
            assert b['notice_number']==number and len(rows)==len(expected)
            for row,(cross,n,cp,vp) in zip(rows,expected):
                assert row['reported_holder_name']==name and row['reported_isin']==isin
                assert row['reported_threshold_share_equivalent_count']==n==row['reported_threshold_voting_rights_total']
                assert row['reported_capital_interest_pct']==cp and row['reported_voting_rights_pct']==vp
                assert row['reported_threshold_position_date']==cross and row['declaration_received_date']==received
                assert row['reported_capital_denominator']==den and row['voting_rights_denominator']==vden
                if id in EXCLUSIONS:
                    original=json.loads((p/'staged/amf_dila_threshold_notice'/a['sha256']/'positions.jsonl').read_text())
                    assert row['reported_excluded_client_share_equivalent_count']=='310304' and row['reported_excluded_client_amount_footnote']==2
                    assert {k:v for k,v in row.items() if not k.startswith('reported_excluded_client_')}==original
                if id=='642556_20260817':assert row['reported_fund_declaration_manager_name']=='RA Capital Management, L.P.' and row['reported_notice_fund_scope_name']==name
                if name.startswith('The Goldman'):assert 'reported_indirect_control_scope_basis' in row
                if isin=='FR0000120693':assert row['reported_position_specific_denominator_footnote']==row['source_declaration_ordinal']
            if id==PARTIAL:
                hold=json.loads((d/'quarantine.jsonl').read_text())
                assert hold['reason']=='overlapping_individual_crossing_no_separate_dated_scope' and hold['declaration_ordinal']==3
            assert a['counts']['positions']==int(id in EXCLUSIONS) and b['counts']['positions']==len(expected) and b['counts']['quarantined']==int(id==PARTIAL)
            if id not in EXCLUSIONS:assert a['counts']['quarantined']==(3 if id==PARTIAL else 1)
            changes[id]={'old_counts':a['counts'],'new_counts':b['counts'],'same_raw_sha256':a['sha256'],'old_manifest_sha256':a['manifest_sha256'],'new_manifest_sha256':b['manifest_sha256'],'reported_holder_name':name,'source_quantities_and_dates':expected}
        else:
            assert a==b
            assert (b['counts']['quarantined']>0)==(id in HOLDS)
    assert len(changes)==6 and sum(x['counts']['positions'] for x in r['results'])==9 and sum(x['counts']['quarantined'] for x in r['results'])==5
    replay(q,r,378,NAMES)
    dump(q/'recovery-status.json',{'source':'DILA/AMF public threshold notices','original_artifact_id':17903316377,'original_run_id':51924925320,
      'original_receipt_sha256':digest(p/'receipt.json'),'restated_receipt_sha256':digest(q/'receipt.json'),'retained_original_source_documents':11,
      'changed_documents':changes,'remaining_held_sources':sorted(HOLDS|{PARTIAL}),'new_positions':6,'resolved_whole_holds':4,'remaining_whole_holds':4,'remaining_partial_holds':1,
      'quarantine_rows':5,'logical_source_requests':0,'canonical_eligible':0,'canonical_merge_performed':False,'offline_replayed_manifests':11,
      'source_scope_policy':'BlackRock VALEO distinct dated totals, expressly excluded separate retained-vote client scope (not added); named RA Capital Healthcare Fund only; Goldman nonadditive group; overlapping GSI separately held, no inferred date; CDC/Bpifrance overlap, private concert, inconsistent ALSTOM held.',
      'license':'DILA Open Licence; attribution, correction and privacy duties','results':r['results']})

PINS={'twentythird-index.json': '267ef03b865a780be50c91ed71e13e510579252c49618cc639da1afd238ce4c6', 'twentysixth-index.json': 'dbe0532f7cf2df42cebe3a40ea7d88d3e21265549547520660d7b08e8309ba17', 'twentyseventh-index.json': '8e1d8d65a56d7f84e274e09804d9667407b0e44acdd9f262b852edd208047d20', 'twentysecond-index.json': 'ffb9d479cb9c1c9a61031080349b79c53089bc36476adf654d67a5edaabea08f', 'twentyninth-index.json': '7147ce3cb790ed496161c911c424e27c3a37e51e576114295d08917c9e2677d0', 'twentyfourth-index.json': 'd9cb1d2c3a93a81af6ef4844821c597e55bcab2229c8340987f5ea0a3f1b906a', 'twentyfirst-index.json': 'd95d717ffea94df7b9088d4dd6213f03aee9c33bdb474be783e8f31b0fc87df8', 'twentyfifth-index.json': 'ca9917bc7c85bd412f8ac4a778cdc19c026a27229c93406932b48cc4d83e5108', 'twentyeighth-index.json': 'c9136052eb792d43f203e462b3798dc65909d8b67a3f293c162de92f9e7fbfcd', 'twentieth-index.json': '0b126ea97a8c858e440abc471b379e8abbc8b46755df663ae13f867a611bcaeb', 'thirtythird-index.json': '9c07a2a4118bf06a0e311dd7f1240cd56cd2d22de05595f313770bd82386b9f2', 'twelfth-index.json': '2aa8252594b38dccb5be3af51a347607a2023ba82a8e3f414c6548da7f5cd07e', 'thirtysecond-index.json': '9b4d27413d786f9b72451ac17f7a95a05a865e00a1b5d51f143ba03bf0b77dea', 'thirtyfourth-index.json': '7b67e036a38211fc8b097d56dbbddf263670466efe9adf01ccea691088f0048e', 'thirtyfirst-index.json': '82a0d3a6c58e315302b6ad280e55c11777cb9706a142b9495847a6cd1fe57b1e', 'thirtieth-index.json': 'eb4bef792e819f5d8076e186d5d37a51e89f1e7118037cf67f459fc188bc0ad6', 'thirteenth-index.json': '99e64b860fe118861732e837554bfb92fa51c113543ad2336d6b2989dde7cca9', 'third-index.json': 'a2862abf907010825e7c07c8f147574a0a0b1922e30e1b61a9457d64083826ab', 'tenth-index.json': 'd433821813faede17e1683d6ee16317f7e3e4d3f601e9f0110ee00817db24b4a', 'sixth-index.json': '565f3cf3b7f73d9bf1d2a638eef86163f6a42eaf981c6cf77c3d5000ac77a681', 'sixteenth-index.json': '2adceb71404995029855452168365a363973aa220516fa35dde42c3c3c4e2142', 'seventh-index.json': 'a16bb9836a0afffe4846971efdd4ae8f090933abe0fa1f9cc5a61b7b781acc9b', 'seventeenth-index.json': '58bf537f6f409c02b09292f5f54be921796137928eb390af06ad27fe2ec7bca8', 'second-index.json': '8bac0de7c95de8696f019ee6de4e241d2b2aa14264786bb7545fdfe6fe189145', 'receipt.json': 'e44db00498c3fcaa52054055af03bf35fae5a4c8520f0fb539338e4a2f53414b', 'prior-review.json': '96b753202c65ab805b1342bb671b2faf76098e6e57c70a8d7a8be7ef432813b1', 'prior-index.json': 'd2697b5e0df216104f6f678dad19c3b3b6f57540428b39303ccefab9b06a6580', 'ninth-index.json': 'ddd9720dfde50de32007d9b04e7469062f2e28069f9fde8c9df9a1e6e074ad79', 'nineteenth-index.json': '77d6712d122e7f67d345ad90e39ffafab8fe2d92e790536d5cbbf3f56f124d3a', 'index.json': '0139388104c2bab3c3af01e7b0ea0339e564604aa99ba4071b32b684a17ddf73', 'index-checkpoint.json': '6c3565f585028ab29bbc29883422fb6e629c221652041d0d8515ed8143c680f8', 'fourth-index.json': '896bddbf0bb570c1e94371072fcd0b2854c51b1a5799b2687dec5bb980652266', 'fourteenth-index.json': 'e74108b253000636c8ebe2b9be4f97b5ce9872757f2d00dafd50dca4a26b1ffd', 'first-index.json': '7d2f5981b45d2f8cf2c520b97f93ba455816c6435119c5962cabd685a6c5868f', 'fifth-index.json': 'fa5743dee7e1b419bad0b5ac0aa2fc92906b3cde7fdfbf6407a57812654f8241', 'fifteenth-index.json': '720ef28008620472611ee7842d0e3ec29f6dcd95ab6bb360ccc196b739d7ea94', 'eleventh-index.json': 'cdddf15a743a42a3bacd4b51be1cb310983ba00633e83926836e4940e11b81f1', 'eighth-index.json': '3522dc4aa715d460429f3be32af3ca554b45803da4e1cdac60ce09c64e723c18', 'eighteenth-index.json': '5b3adf458cd4abdd4705aa5a792a8d9737f5871515442fd6bb1605a3daf65d28', 'budget.json': 'e2a5b23bfcecf2ae19d87277732e82f7e2522a4d6d84510deeaec0ad0c457a56', 'amf-batch36-status.json': '8b454366d750185f21993aa6582822867e3c53c0f897f727cd0422490691a345', '642558_20260817.json': 'eee0d0542bcf2ae66305c96820af44807549dfd437052b1fc3f7d32a52103557', '642557_20260817.json': 'd3ef0541ede905535ead4dfd7dc2d9ebbeb25ac7f4a2d8ae32b673221a82414a', '642556_20260817.json': 'a618de2ead7fa5187f5c19e7db89cb6d80c6e05e542d08c64260d443698d1766', '642555_20260817.json': 'b2a7b008fef7c30951414d0e7c668626cb37f992c9648c591fa1cc9abcf1e06f', '642554_20260817.json': 'a5bf059e343074c4a35cd0f66d897f63d40b36e9683d1141c747ee44101a65e6', '642552_20260817.json': '6062d90f7eea078f36eaf09cd77fe23299d9e7ec28de91b93eede8b184968028', '642551_20260817.json': '90c9f722f72f7d82e48aa57b831c05edc246941ef768cc7a87c8e37ea39e3822', '642549_20260817.json': '093851b8570346c9d225e63e6aa46cb88fb9d85787aec62428356782d3ae84ee', '642548_20260817.json': '53bd3a7fc379aa716b40bf39ebf006ddfbeffdc67fc3478217e19635f7177f36', '642547_20260817.json': '244ab99fc6177b6d6489540da590f3ff3e2bd62e77b3d508e138ac0d5fc69b9a', '642545_20260817.json': '8381d66539a551137753324797e385bc18ef6340bfbaf9484095789350aa2cd0'}

if __name__=="__main__":
    a=argparse.ArgumentParser();a.add_argument("prior",type=Path);a.add_argument("output",type=Path);n=a.parse_args();main(n.prior,n.output)
