"""R50: immutable replay, six exact batch37 corrections; no source network."""
import argparse, hashlib, json
from pathlib import Path
from unittest.mock import patch
import fetch_amf_dila_threshold as f
from stage_amf_dila_batch37 import NAMES,paths,digest,dump,check,replay
from stage_amf_dila_batch27 import copy_top
NAMES=NAMES+['thirtyfifth']
GUARD='0bfde9bfd3fd3d165188c3d8f1b3b34cd22be2362078c81edfd17b8648270929'
FIELDS=['reported_holder_name','reported_isin','reported_threshold_position_date','declaration_received_date','amf_notice_document_date','reported_threshold_share_equivalent_count','reported_threshold_voting_rights_total','reported_capital_interest_pct','reported_voting_rights_pct','reported_capital_denominator','voting_rights_denominator']
EXPECTED={
 '640507_20260731':('BlackRock Inc.','FR0013176526','2026-07-29','2026-07-30','2026-07-30','12304391','12304391','5.01','4.44','245607624','276898916'),
 '640500_20260731':('Janus Henderson Investors UK Limited','FR0000120560','2026-07-23','2026-07-28','2026-07-30','1741870','1741870','5.05','5.05','34468912','34468912'),
 '640497_20260731':('The Goldman Sachs Group, Inc.','FR0000120693','2026-07-23','2026-07-28','2026-07-30','12643094','12643094','5.01','4.17','252269195','303015860'),
 '640510_20260731':('The Goldman Sachs Group, Inc','FR0013176526','2026-07-24','2026-07-29','2026-07-30','13741059','13741059','5.59','4.96','245607624','276898916'),
 '640495_20260731':('Rock Investment','FR0010908533','2026-07-28','2026-07-30','2026-07-30','18957967','18957967','8.00','7.89','236974583','240319564'),
 '640493_20260731':('Avantage','FR0004045847','2026-07-24','2026-07-24','2026-07-28','3880015','6673827','86.44','90.52','4488700','7372949')}
EXCLUSIONS={'640507_20260731':'310304','640500_20260731':'83217'}
PARTIAL={'640510_20260731':'reviewed_indirect_group_narrative_table_conflict','640493_20260731':'noncrossing_private_concert_scope_held'}
def main(p,q):
    for n,h in PINS.items():assert digest(p/n)==h,n
    old=json.loads((p/'receipt.json').read_text());check(p,old)
    pages=[f.validate_index(x.read_bytes(),12)['results'] for x in paths(p,NAMES)+[p/'prior-index.json',p/'index.json']]
    key=lambda r:(r['uin_idt_uin'],r['uin_dat_amf'],f.source_url(r))
    assert all(key(a[-1])==key(b[0]) for a,b in zip(pages,pages[1:]))
    ids=[r['uin_idt_uin'] for i,page in enumerate(pages) for r in (page[1:] if i else page)]
    assert len(ids)==len(set(ids))==401 and hashlib.sha256(('\n'.join(sorted(ids))+'\n').encode()).hexdigest()==GUARD
    copy_top(p,q)
    with patch.object(f,'get',side_effect=AssertionError('source GET forbidden')):
        r=f.batch(q,offset=389,limit=12,prior_index=q/'prior-index.json',earlier_indexes=paths(q,NAMES))
    assert {k:v for k,v in old.items() if k!='results'}=={k:v for k,v in r.items() if k!='results'}
    check(q,r);changes={};held=[];partial=[]
    for a,b in zip(old['results'],r['results']):
        id=a['source_record_id'];assert all(a[k]==b[k] for k in ('source_record_id','sha256','retrieved_at','source_url'))
        d=q/'staged/amf_dila_threshold_notice'/b['sha256']
        if id in EXPECTED:
            rows=list(map(json.loads,(d/'positions.jsonl').read_text().splitlines()));assert len(rows)==1
            row=rows[0];assert tuple(row[k] for k in FIELDS)==EXPECTED[id]
            assert a['counts']['positions']==int(id in EXCLUSIONS) and b['counts']['positions']==1 and b['counts']['quarantined']==int(id in PARTIAL)
            if id in EXCLUSIONS:
                original=json.loads((p/'staged/amf_dila_threshold_notice'/a['sha256']/'positions.jsonl').read_text())
                assert row['reported_excluded_client_share_equivalent_count']==EXCLUSIONS[id] and row['reported_excluded_client_amount_footnote']==2
                assert {k:v for k,v in row.items() if not k.startswith('reported_excluded_client_')}==original
            if id in PARTIAL:
                hold=json.loads((d/'quarantine.jsonl').read_text());assert hold['reason']==PARTIAL[id] and hold['declaration_ordinal']==1
                if id=='640510_20260731':
                    assert hold['reported_narrative_equivalents']=='13960872' and hold['reported_table_equivalents']=='13960871' and row['source_declaration_ordinal']==2
            if id=='640495_20260731':assert row['reported_call_options_share_equivalent_components_nonadditive']==['9399936','9558031'] and 'default cash' in row['reported_optional_physical_settlement_basis']
            if id=='640497_20260731':assert row['reported_position_specific_denominator_footnote']==1 and 'reported_indirect_control_scope_basis' in row
            if id=='640493_20260731':assert row['reported_holder_legal_form']=='société anonyme' and 'reported_individual_threshold_scope_basis' in row
            changes[id]={'old_counts':a['counts'],'new_counts':b['counts'],'same_raw_sha256':a['sha256'],'old_manifest_sha256':a['manifest_sha256'],'new_manifest_sha256':b['manifest_sha256'],'source_quantities_and_dates':EXPECTED[id]}
        else:assert a==b
        if b['counts']['quarantined']:
            (partial if b['counts']['positions'] else held).append(id)
    assert len(changes)==6 and sum(x['counts']['positions'] for x in r['results'])==12 and sum(x['counts']['quarantined'] for x in r['results'])==3 and len(held)==1 and len(partial)==2
    replay(q,r,389,NAMES)
    dump(q/'recovery-status.json',{'source':'DILA/AMF public threshold notices','original_artifact_id':17906010613,'original_run_id':51931604492,
      'original_receipt_sha256':digest(p/'receipt.json'),'restated_receipt_sha256':digest(q/'receipt.json'),'retained_original_source_documents':11,
      'changed_documents':changes,'remaining_held_sources':sorted(held+partial),'remaining_wholly_held_sources':held,'remaining_partial_held_sources':partial,
      'new_positions':4,'resolved_whole_holds':4,'remaining_whole_holds':1,'remaining_partial_holds':2,'quarantine_rows':3,
      'logical_source_requests':0,'canonical_eligible':0,'canonical_merge_performed':False,'offline_replayed_manifests':11,
      'source_scope_policy':'BlackRock and Janus excluded retained-vote clients not added; separate VALEO July 23 table/narrative conflict remains held, July 24 exact total retained; Rock calls are cash-default optional physical equivalents not shares; Avantage legal individual only, separate noncrossing private concert held; no personal names staged.',
      'license':'DILA Open Licence; attribution, correction and privacy duties','results':r['results']})

PINS={'twentythird-index.json': '267ef03b865a780be50c91ed71e13e510579252c49618cc639da1afd238ce4c6', 'twentysixth-index.json': 'dbe0532f7cf2df42cebe3a40ea7d88d3e21265549547520660d7b08e8309ba17', 'twentyseventh-index.json': '8e1d8d65a56d7f84e274e09804d9667407b0e44acdd9f262b852edd208047d20', 'twentysecond-index.json': 'ffb9d479cb9c1c9a61031080349b79c53089bc36476adf654d67a5edaabea08f', 'twentyfourth-index.json': 'd9cb1d2c3a93a81af6ef4844821c597e55bcab2229c8340987f5ea0a3f1b906a', 'twentyninth-index.json': '7147ce3cb790ed496161c911c424e27c3a37e51e576114295d08917c9e2677d0', 'twentyfirst-index.json': 'd95d717ffea94df7b9088d4dd6213f03aee9c33bdb474be783e8f31b0fc87df8', 'twentyfifth-index.json': 'ca9917bc7c85bd412f8ac4a778cdc19c026a27229c93406932b48cc4d83e5108', 'twentyeighth-index.json': 'c9136052eb792d43f203e462b3798dc65909d8b67a3f293c162de92f9e7fbfcd', 'twentieth-index.json': '0b126ea97a8c858e440abc471b379e8abbc8b46755df663ae13f867a611bcaeb', 'twelfth-index.json': '2aa8252594b38dccb5be3af51a347607a2023ba82a8e3f414c6548da7f5cd07e', 'thirtythird-index.json': '9c07a2a4118bf06a0e311dd7f1240cd56cd2d22de05595f313770bd82386b9f2', 'thirtysecond-index.json': '9b4d27413d786f9b72451ac17f7a95a05a865e00a1b5d51f143ba03bf0b77dea', 'thirtyfirst-index.json': '82a0d3a6c58e315302b6ad280e55c11777cb9706a142b9495847a6cd1fe57b1e', 'thirtyfourth-index.json': '7b67e036a38211fc8b097d56dbbddf263670466efe9adf01ccea691088f0048e', 'thirtyfifth-index.json': 'd2697b5e0df216104f6f678dad19c3b3b6f57540428b39303ccefab9b06a6580', 'thirteenth-index.json': '99e64b860fe118861732e837554bfb92fa51c113543ad2336d6b2989dde7cca9', 'thirtieth-index.json': 'eb4bef792e819f5d8076e186d5d37a51e89f1e7118037cf67f459fc188bc0ad6', 'third-index.json': 'a2862abf907010825e7c07c8f147574a0a0b1922e30e1b61a9457d64083826ab', 'tenth-index.json': 'd433821813faede17e1683d6ee16317f7e3e4d3f601e9f0110ee00817db24b4a', 'sixteenth-index.json': '2adceb71404995029855452168365a363973aa220516fa35dde42c3c3c4e2142', 'sixth-index.json': '565f3cf3b7f73d9bf1d2a638eef86163f6a42eaf981c6cf77c3d5000ac77a681', 'seventh-index.json': 'a16bb9836a0afffe4846971efdd4ae8f090933abe0fa1f9cc5a61b7b781acc9b', 'seventeenth-index.json': '58bf537f6f409c02b09292f5f54be921796137928eb390af06ad27fe2ec7bca8', 'second-index.json': '8bac0de7c95de8696f019ee6de4e241d2b2aa14264786bb7545fdfe6fe189145', 'receipt.json': '05a28a32dacc2e8eafc962c95d0eb29bdb586e451c1b0c09c602eade2bc554c3', 'prior-review.json': 'd3630a6e939a340873af84e56a4938d5bb7c1e5c1e54da6a96d7879d96adbb0d', 'prior-index.json': '0139388104c2bab3c3af01e7b0ea0339e564604aa99ba4071b32b684a17ddf73', 'ninth-index.json': 'ddd9720dfde50de32007d9b04e7469062f2e28069f9fde8c9df9a1e6e074ad79', 'nineteenth-index.json': '77d6712d122e7f67d345ad90e39ffafab8fe2d92e790536d5cbbf3f56f124d3a', 'index-checkpoint.json': '1f8a549a4ad14d08d8f34053bbea0d6307fbe9ceb33950ec46c574b43815619e', 'index.json': '8856b0db2e2e8dd2c4b8f6e2666b1c494008bb5962f219898155631d2cf42525', 'fourteenth-index.json': 'e74108b253000636c8ebe2b9be4f97b5ce9872757f2d00dafd50dca4a26b1ffd', 'fourth-index.json': '896bddbf0bb570c1e94371072fcd0b2854c51b1a5799b2687dec5bb980652266', 'fifth-index.json': 'fa5743dee7e1b419bad0b5ac0aa2fc92906b3cde7fdfbf6407a57812654f8241', 'first-index.json': '7d2f5981b45d2f8cf2c520b97f93ba455816c6435119c5962cabd685a6c5868f', 'fifteenth-index.json': '720ef28008620472611ee7842d0e3ec29f6dcd95ab6bb360ccc196b739d7ea94', 'eleventh-index.json': 'cdddf15a743a42a3bacd4b51be1cb310983ba00633e83926836e4940e11b81f1', 'eighth-index.json': '3522dc4aa715d460429f3be32af3ca554b45803da4e1cdac60ce09c64e723c18', 'eighteenth-index.json': '5b3adf458cd4abdd4705aa5a792a8d9737f5871515442fd6bb1605a3daf65d28', 'budget.json': 'a9a15ee173f653d06322cb148ba291d4e83c65dfd402f6307edf67287d44fe27', 'amf-batch37-status.json': 'ca619a53a7c2c9dd4839cb26ea900d058578f719e721ba1798f6f8404c8a659a', '640510_20260731.json': '32a5fbd08d6f73990a182af4b57126a14dde3ff5238c8d08767547880e67fc2d', '640507_20260731.json': '9621cac05d68a0db110890a2fe53a46dbd9a1066bd94ca6bd3f67fba5ec33958', '640505_20260731.json': '881968041c0fce73313b11013264899ae15c5674efc743dd9609dd17888e4c4d', '640502_20260731.json': '8f14d970a5a94c31a8feae382a1ec8fc82e5217587a4af61f480765689f03e15', '640500_20260731.json': 'd530f12c28999891a5196703c6ed081f1805b700e03df0e90ec38e034d122c41', '640497_20260731.json': '4ebb1a7145b2f6fab6ac436e47aadecfacafa524ea9d38e1072f2c52cb9c0709', '640495_20260731.json': '8cb6b69a8bb8e6dda237b2200477c3583f6b02d8f45fa7f456cdfc8775c99b8f', '640493_20260731.json': 'a359580263955d444d6b1b4dacd932e44836973bfc92bf9810a21e62e0d82f15', '640491_20260731.json': '9593b9881981274ccbb20d24fb44f030c08d48d39e70fdeb722dd2db4e637ea7', '639433_20260728.json': '786418c9c9b98c8db4a9d650abd61215ca62b961992cae2154e6ccb63d8de26e', '640489_20260731.json': '95ae87ad75f2076a32b3ae9749cecf44086ed066e1bcbd341fcfcd0adb0f72db'}
if __name__=="__main__":
    a=argparse.ArgumentParser();a.add_argument("prior",type=Path);a.add_argument("output",type=Path);n=a.parse_args();main(n.prior,n.output)
