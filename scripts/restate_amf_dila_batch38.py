"""R51: immutable replay, five exact batch38 corrections; no source network."""
import argparse, hashlib, json
from pathlib import Path
from unittest.mock import patch
import fetch_amf_dila_threshold as f
from stage_amf_dila_batch38 import NAMES,paths,digest,dump,check,replay
from stage_amf_dila_batch27 import copy_top
NAMES=NAMES+['thirtysixth']
GUARD='891c5eebc2a46ff46b24bb679f8b8a0cc3bf125127b31e9a088e09396a6fd3d3'
FIELDS=['reported_holder_name','reported_isin','reported_threshold_position_date','declaration_received_date','amf_notice_document_date','reported_threshold_share_equivalent_count','reported_threshold_voting_rights_total','reported_capital_interest_pct','reported_voting_rights_pct','reported_capital_denominator','voting_rights_denominator']
EXPECTED={
 '639219_20260727':('The Goldman Sachs Group, Inc.','FR0000120693','2026-07-20','2026-07-24','2026-07-24','12464723','12464723','4.94','4.11','252269195','303015860'),
 '639061_20260724':('The Goldman Sachs Group, Inc.','FR0000120693','2026-07-15','2026-07-21','2026-07-23','12867800','12867800','5.10','4.25','252269195','303015860'),
 '639057_20260724':('Invus Public Equities, L.P.','FR0012634822','2026-05-15','2026-07-21','2026-07-23','876693','876693','4.65','4.65','18863543','18863543'),
 '639046_20260724':('Wellington Management Group LLP','FR0013176526','2026-07-17','2026-07-20','2026-07-21','14073999','14073999','5.73','5.08','245607624','276898916')}
UBS='639064_20260724'
def main(p,q):
    for n,h in PINS.items():assert digest(p/n)==h,n
    old=json.loads((p/'receipt.json').read_text());check(p,old)
    pages=[f.validate_index(x.read_bytes(),12)['results'] for x in paths(p,NAMES)+[p/'prior-index.json',p/'index.json']]
    key=lambda r:(r['uin_idt_uin'],r['uin_dat_amf'],f.source_url(r))
    assert all(key(a[-1])==key(b[0]) for a,b in zip(pages,pages[1:]))
    ids=[r['uin_idt_uin'] for i,page in enumerate(pages) for r in (page[1:] if i else page)]
    assert len(ids)==len(set(ids))==412 and hashlib.sha256(('\n'.join(sorted(ids))+'\n').encode()).hexdigest()==GUARD
    copy_top(p,q)
    with patch.object(f,'get',side_effect=AssertionError('source GET forbidden')):
        r=f.batch(q,offset=400,limit=12,prior_index=q/'prior-index.json',earlier_indexes=paths(q,NAMES))
    assert {k:v for k,v in old.items() if k!='results'}=={k:v for k,v in r.items() if k!='results'}
    check(q,r);changes={};held=[];partial=[]
    for a,b in zip(old['results'],r['results']):
        id=a['source_record_id'];assert all(a[k]==b[k] for k in ('source_record_id','sha256','retrieved_at','source_url'))
        d=q/'staged/amf_dila_threshold_notice'/b['sha256']
        if id in EXPECTED or id==UBS:
            if id==UBS:
                assert a['counts']['positions']==1 and b['counts']['positions']==0 and b['counts']['quarantined']==1
                hold=json.loads((d/'quarantine.jsonl').read_text())
                assert hold['reason']=='reviewed_ubs_mixed_scope_narrative_table_conflict'
                assert hold['reported_narrative_equivalents']=='2368636' and hold['reported_table_equivalents']=='2263636'
                assert 'directly and indirectly' in hold['reported_scope_policy']
            else:
                rows=list(map(json.loads,(d/'positions.jsonl').read_text().splitlines()));assert len(rows)==1
                row=rows[0];assert tuple(row[k] for k in FIELDS)==EXPECTED[id]
                assert a['counts']['positions']==int(id=='639046_20260724') and b['counts']['positions']==1 and b['counts']['quarantined']==0
                assert all(row[k] is None for k in ('portfolio_as_of_date','original_public_filing_date','latest_position_specific_amendment_date','trade_date','native_currency','shares','ultimate_parent_id'))
                if id=='639046_20260724':
                    original=json.loads((p/'staged/amf_dila_threshold_notice'/a['sha256']/'positions.jsonl').read_text())
                    assert row['reported_excluded_client_share_equivalent_count']=='2998729' and row['reported_excluded_client_amount_footnote']==1
                    assert 'reported_notice_client_fund_scope_basis' in row
                    assert {k:v for k,v in row.items() if not k.startswith('reported_excluded_client_') and k!='reported_notice_client_fund_scope_basis'}==original
                if id in ('639219_20260727','639061_20260724'):
                    assert row['reported_position_specific_denominator_footnote']==1 and 'reported_indirect_control_scope_basis' in row
                if id=='639057_20260724':
                    assert row['reported_holder_legal_form']=='L.P.' and row['declaration_supplement_received_date']=='2026-07-23' and 'reported_regularisation_scope_basis' in row
            changes[id]={'old_counts':a['counts'],'new_counts':b['counts'],'same_raw_sha256':a['sha256'],'old_manifest_sha256':a['manifest_sha256'],'new_manifest_sha256':b['manifest_sha256'],'source_quantities_and_dates':EXPECTED.get(id)}
        else:assert a==b
        if b['counts']['quarantined']:
            (partial if b['counts']['positions'] else held).append(id)
    assert len(changes)==5 and sum(x['counts']['positions'] for x in r['results'])==8 and sum(x['counts']['quarantined'] for x in r['results'])==5 and len(held)==3 and len(partial)==1
    replay(q,r,400,NAMES)
    dump(q/'recovery-status.json',{'source':'DILA/AMF public threshold notices','original_artifact_id':17908422850,'original_run_id':51938496983,
      'original_receipt_sha256':digest(p/'receipt.json'),'restated_receipt_sha256':digest(q/'receipt.json'),'retained_original_source_documents':11,
      'changed_documents':changes,'remaining_held_sources':sorted(held+partial),'remaining_wholly_held_sources':held,'remaining_partial_held_sources':partial,
      'new_positions':3,'withdrawn_positions':1,'net_new_positions':2,'resolved_whole_holds':3,'new_whole_holds':1,'remaining_whole_holds':3,'remaining_partial_holds':1,'quarantine_rows':5,
      'logical_source_requests':0,'canonical_eligible':0,'canonical_merge_performed':False,'offline_replayed_manifests':11,
      'source_scope_policy':'Wellington retained-vote client exclusion and client/fund mandate; UBS mixed direct/indirect scope but printed total conflicts; previous narrative observation withdrawn and quarantined. Two PERNOD parent aggregate crossings; Invus LP regularisation with separate receipt, no personal or additive data.',
      'license':'DILA Open Licence; attribution, correction and privacy duties','results':r['results']})

PINS={'639044_20260724.json': '63a7a97bc1f43c6fb7be9ef5ebff469b02c8e26f217d9d53798f5d16dff37569', '639046_20260724.json': '3d99f4bbb73cbd0eef456b26e643377a48010f21e6a7affcb9e53a0321c00614', '639051_20260724.json': '023391079c56d8ea51ae7e6634bab8e4e580cbac0ac87783ec86d9000114c489', '639052_20260724.json': '53c32e8a20657ccdeab80deecf1244953df6832d825e5ef9e6c06e31e1c7b502', '639056_20260724.json': 'e46cdfd843603f8f76a5f8d9877d24afd2f183e78ff93c597c69eb868f9c50d4', '639057_20260724.json': '49ca84fd5e4b047e387680049491dc30008bef0a76da339972f298c2f719c2db', '639061_20260724.json': '1b92354a0430ed2971081170ddf3d9496177db050386e5eccdca1117f27e85b3', '639064_20260724.json': 'c312c33daa1e28fc38a252e531afad767e0723de1b3dd512f8467e269b615702', '639218_20260727.json': '88d4655666a3295fe730e7e957bc70852f3e89cb1f39c1089b37bf5a5312a0b5', '639219_20260727.json': '1358d0eac07e5333c6c8aa62acf241a99f904d5b7f981beb2826ef55f7e7d2fd', '639432_20260728.json': 'b4f48b0159a62254c41ee8db9aff4e81ef2f1c775fde7778d09bb4f8b9e96d2f', 'amf-batch38-status.json': 'e91265af738d72ee5d7d7f42d87bb8211cad39f0b5c052b228f920d0b8511513', 'budget.json': '36ee36af5cb9262edaad2a9a32b979faed3cbed21195f6e9acff9a7de08eefb6', 'eighteenth-index.json': '5b3adf458cd4abdd4705aa5a792a8d9737f5871515442fd6bb1605a3daf65d28', 'eighth-index.json': '3522dc4aa715d460429f3be32af3ca554b45803da4e1cdac60ce09c64e723c18', 'eleventh-index.json': 'cdddf15a743a42a3bacd4b51be1cb310983ba00633e83926836e4940e11b81f1', 'fifteenth-index.json': '720ef28008620472611ee7842d0e3ec29f6dcd95ab6bb360ccc196b739d7ea94', 'fifth-index.json': 'fa5743dee7e1b419bad0b5ac0aa2fc92906b3cde7fdfbf6407a57812654f8241', 'first-index.json': '7d2f5981b45d2f8cf2c520b97f93ba455816c6435119c5962cabd685a6c5868f', 'fourteenth-index.json': 'e74108b253000636c8ebe2b9be4f97b5ce9872757f2d00dafd50dca4a26b1ffd', 'fourth-index.json': '896bddbf0bb570c1e94371072fcd0b2854c51b1a5799b2687dec5bb980652266', 'index-checkpoint.json': '61203ee19c3897edc90454ee85df34dcadfcef775a0d1ff0db3602bf290809c1', 'index.json': 'e6102d30f32a0c6a684882619cd3f61f955f342565263d7e162eaa2ca3f19947', 'nineteenth-index.json': '77d6712d122e7f67d345ad90e39ffafab8fe2d92e790536d5cbbf3f56f124d3a', 'ninth-index.json': 'ddd9720dfde50de32007d9b04e7469062f2e28069f9fde8c9df9a1e6e074ad79', 'prior-index.json': '8856b0db2e2e8dd2c4b8f6e2666b1c494008bb5962f219898155631d2cf42525', 'prior-review.json': 'ad7e5136b4c023ec81b96e004fc2b6240941b208017da95459f230df302ff6c3', 'receipt.json': 'ea87452ccdaa8ed074cfd1ec27f0081e647e98b747471e4ec2ef857eb194d80c', 'second-index.json': '8bac0de7c95de8696f019ee6de4e241d2b2aa14264786bb7545fdfe6fe189145', 'seventeenth-index.json': '58bf537f6f409c02b09292f5f54be921796137928eb390af06ad27fe2ec7bca8', 'seventh-index.json': 'a16bb9836a0afffe4846971efdd4ae8f090933abe0fa1f9cc5a61b7b781acc9b', 'sixteenth-index.json': '2adceb71404995029855452168365a363973aa220516fa35dde42c3c3c4e2142', 'sixth-index.json': '565f3cf3b7f73d9bf1d2a638eef86163f6a42eaf981c6cf77c3d5000ac77a681', 'tenth-index.json': 'd433821813faede17e1683d6ee16317f7e3e4d3f601e9f0110ee00817db24b4a', 'third-index.json': 'a2862abf907010825e7c07c8f147574a0a0b1922e30e1b61a9457d64083826ab', 'thirteenth-index.json': '99e64b860fe118861732e837554bfb92fa51c113543ad2336d6b2989dde7cca9', 'thirtieth-index.json': 'eb4bef792e819f5d8076e186d5d37a51e89f1e7118037cf67f459fc188bc0ad6', 'thirtyfifth-index.json': 'd2697b5e0df216104f6f678dad19c3b3b6f57540428b39303ccefab9b06a6580', 'thirtyfirst-index.json': '82a0d3a6c58e315302b6ad280e55c11777cb9706a142b9495847a6cd1fe57b1e', 'thirtyfourth-index.json': '7b67e036a38211fc8b097d56dbbddf263670466efe9adf01ccea691088f0048e', 'thirtysecond-index.json': '9b4d27413d786f9b72451ac17f7a95a05a865e00a1b5d51f143ba03bf0b77dea', 'thirtysixth-index.json': '0139388104c2bab3c3af01e7b0ea0339e564604aa99ba4071b32b684a17ddf73', 'thirtythird-index.json': '9c07a2a4118bf06a0e311dd7f1240cd56cd2d22de05595f313770bd82386b9f2', 'twelfth-index.json': '2aa8252594b38dccb5be3af51a347607a2023ba82a8e3f414c6548da7f5cd07e', 'twentieth-index.json': '0b126ea97a8c858e440abc471b379e8abbc8b46755df663ae13f867a611bcaeb', 'twentyeighth-index.json': 'c9136052eb792d43f203e462b3798dc65909d8b67a3f293c162de92f9e7fbfcd', 'twentyfifth-index.json': 'ca9917bc7c85bd412f8ac4a778cdc19c026a27229c93406932b48cc4d83e5108', 'twentyfirst-index.json': 'd95d717ffea94df7b9088d4dd6213f03aee9c33bdb474be783e8f31b0fc87df8', 'twentyfourth-index.json': 'd9cb1d2c3a93a81af6ef4844821c597e55bcab2229c8340987f5ea0a3f1b906a', 'twentyninth-index.json': '7147ce3cb790ed496161c911c424e27c3a37e51e576114295d08917c9e2677d0', 'twentysecond-index.json': 'ffb9d479cb9c1c9a61031080349b79c53089bc36476adf654d67a5edaabea08f', 'twentyseventh-index.json': '8e1d8d65a56d7f84e274e09804d9667407b0e44acdd9f262b852edd208047d20', 'twentysixth-index.json': 'dbe0532f7cf2df42cebe3a40ea7d88d3e21265549547520660d7b08e8309ba17', 'twentythird-index.json': '267ef03b865a780be50c91ed71e13e510579252c49618cc639da1afd238ce4c6'}
if __name__=="__main__":
    a=argparse.ArgumentParser();a.add_argument("prior",type=Path);a.add_argument("output",type=Path);n=a.parse_args();main(n.prior,n.output)
