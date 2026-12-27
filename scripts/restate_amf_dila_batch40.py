"""R53: exact original batch40 raw replay, scope corrections, zero network."""
import argparse, hashlib, json
from pathlib import Path
from unittest.mock import patch
import fetch_amf_dila_threshold as f
from stage_amf_dila_batch40 import NAMES,paths,digest,dump,check,replay
from stage_amf_dila_batch27 import copy_top
NAMES=NAMES+['thirtyeighth']
GUARD='53bcef264e2ec8ef22d9b19a5273efc9795beede98279e0f2db38d3631c97f14'
FIELDS=['reported_holder_name','reported_isin','reported_threshold_position_date','declaration_received_date','amf_notice_document_date','reported_threshold_share_equivalent_count','reported_threshold_voting_rights_total','reported_capital_interest_pct','reported_voting_rights_pct','reported_capital_denominator','voting_rights_denominator']
EXPECTED={'639017_20260724': ('UBS Group AG', 'FR0000054470', '2026-07-14', '2026-07-16', '2026-07-17', '6828425', '6828425', '5.02', '4.64', '135945254', '147299294'), '639011_20260724': ('Massachusetts Financial Services Company', 'FR0010307819', '2026-07-13', '2026-07-16', '2026-07-17', '13108738', '13108738', '4.99', '4.99', '262245733', '262245733'), '639010_20260724': ('BlackRock Inc.', 'FR0000062671', '2026-07-15', '2026-07-16', '2026-07-17', '898325', '898325', '5.27', '3.90', '17044747', '23056746'), '639006_20260724': ('Invesco Ltd.', 'FR0012435121', '2026-07-15', '2026-07-16', '2026-07-17', '25147478', '25147478', '10.80', '9.86', '232848588', '254993187'), '638990_20260724': ('Société Générale', 'FR0013326246', '2026-07-09', '2026-07-15', '2026-07-16', '21679288', '21679288', '15.01', '15.01', '144472611', '144472611'), '638986_20260724': ('JP Morgan Chase & Co.', 'FR0000054470', '2026-07-09', '2026-07-15', '2026-07-16', '15314403', '15314403', '11.27', '10.40', '135945254', '147299294')}
NEW={"638990_20260724"}
def main(p,q):
    for n,h in PINS.items():assert digest(p/n)==h,n
    old=json.loads((p/'receipt.json').read_text());check(p,old)
    pages=[f.validate_index(x.read_bytes(),12)['results'] for x in paths(p,NAMES)+[p/'prior-index.json',p/'index.json']]
    key=lambda r:(r['uin_idt_uin'],r['uin_dat_amf'],f.source_url(r))
    assert all(key(a[-1])==key(b[0]) for a,b in zip(pages,pages[1:]))
    ids=[r['uin_idt_uin'] for i,page in enumerate(pages) for r in (page[1:] if i else page)]
    assert len(ids)==len(set(ids))==434 and hashlib.sha256(('\n'.join(sorted(ids))+'\n').encode()).hexdigest()==GUARD
    copy_top(p,q)
    with patch.object(f,'get',side_effect=AssertionError('source GET forbidden')):
        r=f.batch(q,offset=422,limit=12,prior_index=q/'prior-index.json',earlier_indexes=paths(q,NAMES))
    assert {k:v for k,v in old.items() if k!='results'}=={k:v for k,v in r.items() if k!='results'}
    check(q,r);changes={};held=[];partial=[]
    for a,b in zip(old['results'],r['results']):
        id=a['source_record_id'];assert all(a[k]==b[k] for k in ('source_record_id','sha256','retrieved_at','source_url'))
        d=q/'staged/amf_dila_threshold_notice'/b['sha256']
        if id in EXPECTED:
            rows=list(map(json.loads,(d/'positions.jsonl').read_text().splitlines()));assert len(rows)==1
            row=rows[0];assert tuple(row[k] for k in FIELDS)==EXPECTED[id]
            assert a['counts']['positions']==int(id not in NEW) and b['counts']['positions']==1 and b['counts']['quarantined']==int(id in {'639006_20260724','638986_20260724'})
            assert all(row[k] is None for k in ('portfolio_as_of_date','original_public_filing_date','latest_position_specific_amendment_date','trade_date','native_currency','shares','ultimate_parent_id'))
            if id=='639017_20260724':
                assert 'reported_mixed_direct_indirect_scope_basis' in row and len(row['reported_r52_control_scope_components_nonadditive'])==2
            if id=='639011_20260724':
                assert 'reported_notice_client_fund_scope_basis' in row and 'reported_independent_manager_scope_basis' in row
            if id=='639010_20260724':
                assert row['reported_excluded_client_share_equivalent_count']=='3021'
            if id=='639006_20260724':
                assert 'reported_notice_managed_fund_scope_basis' in row and len(row['reported_r52_control_scope_components_nonadditive'])==4
            if id in {'639006_20260724','638986_20260724'}:
                hold=json.loads((d/'quarantine.jsonl').read_text());assert hold['reason']=='overlapping_individual_crossing_held_nonadditive' and hold['reported_threshold_share_equivalent_count']==({'639006_20260724':'24272326','638986_20260724':'15220564'}[id])
            if id=='638990_20260724':
                assert row['reported_holder_legal_form']=='société anonyme' and len(row['reported_sg_effective_and_assimilated_components_nonadditive'])==2
            if id not in NEW:
                prev=json.loads((p/'staged/amf_dila_threshold_notice'/a['sha256']/'positions.jsonl').read_text())
                assert all(prev[k]==row[k] for k in FIELDS+['position_id','holder_observation_id','notification_group_id'])
            changes[id]={'old_counts':a['counts'],'new_counts':b['counts'],'same_raw_sha256':a['sha256'],'old_manifest_sha256':a['manifest_sha256'],'new_manifest_sha256':b['manifest_sha256'],'source_quantities_and_dates':EXPECTED[id]}
        else:assert a==b
        if b['counts']['quarantined']:(partial if b['counts']['positions'] else held).append(id)
    assert len(changes)==6 and sum(x['counts']['positions'] for x in r['results'])==9 and sum(x['counts']['quarantined'] for x in r['results'])==4 and len(held)==2 and len(partial)==2
    replay(q,r,422,NAMES)
    dump(q/'recovery-status.json',{'source':'DILA/AMF public threshold notices','original_artifact_id':17913780512,'original_run_id':51951173356,
      'original_receipt_sha256':digest(p/'receipt.json'),'restated_receipt_sha256':digest(q/'receipt.json'),'retained_original_source_documents':11,
      'changed_documents':changes,'remaining_held_sources':sorted(held+partial),'remaining_wholly_held_sources':held,'remaining_partial_held_sources':partial,
      'new_positions':1,'withdrawn_positions':0,'net_new_positions':1,'resolved_whole_holds':1,'new_partial_holds':2,'remaining_whole_holds':2,'remaining_partial_holds':2,'quarantine_rows':4,
      'logical_source_requests':0,'canonical_eligible':0,'canonical_merge_performed':False,'offline_replayed_manifests':11,
      'source_scope_policy':'UBS mixed scope; Massachusetts Financial independent managed client/fund mandate; BlackRock excluded 3021 retained-vote client shares; Invesco and JPM overlapping subsidiary crossings quarantined; Société Générale exact legal address and effective/assimilated table verified; missing receipt year and concert/denominator conflict remain held.',
      'license':'DILA Open Licence; attribution, correction and privacy duties','results':r['results']})

PINS={'638986_20260724.json': '60f394d5f68d4329c0aa8657348fcd8c822841a8580db0bfded979303cad95ee', '638990_20260724.json': 'dba4b2a913ba39b1a2422f11084522835c2d65e2d36dbb44c28805954b7d6e49', '638999_20260724.json': '42a6ca2c21e39aa91a09a3fc3aafcef9b173a08cd7308d14d22333a15c9de265', '639001_20260724.json': '67d8e82d6ee9e79af096a8ff978cc2813f95c864ec667518c0f0b8c1291e4811', '639006_20260724.json': '2a3f431af86ba096041f7fe7b22420aae3494c0c9e8e343e4c58a70eba537913', '639010_20260724.json': '1179d395238a58945605810a6dc220287549fb8e5c75c392de0c5dd0da66f70d', '639011_20260724.json': 'b3ce213279113be12a493819012f465ead5479efbfd5316b26bc36569593350e', '639015_20260724.json': '61c5059a150ea983828cb601d22493ce2bd4515e7730c2dcc7cc490ffd5f0af7', '639017_20260724.json': '70c89db4b578d22a52301fe0d8aa54298e150d00879345fe3aaeb9e03079c838', '639020_20260724.json': '839db94869c4aadad27703035616e0e7ce88ba267d9d7eca029d17c3a39bd43e', '639021_20260724.json': 'f34e9782f3b71b549cf5ec350e7d3572b1efd893b216b9049e4a7b02f81e2a13', 'amf-batch40-status.json': '9604200ca7e8e4106fe7d197cb167428cb1e3f695c081509f66f4964c3176911', 'budget.json': '658d2c163a18a3ce8f546d9919814436fb75e80dc88115b43e72e21905b668b7', 'eighteenth-index.json': '5b3adf458cd4abdd4705aa5a792a8d9737f5871515442fd6bb1605a3daf65d28', 'eighth-index.json': '3522dc4aa715d460429f3be32af3ca554b45803da4e1cdac60ce09c64e723c18', 'eleventh-index.json': 'cdddf15a743a42a3bacd4b51be1cb310983ba00633e83926836e4940e11b81f1', 'fifteenth-index.json': '720ef28008620472611ee7842d0e3ec29f6dcd95ab6bb360ccc196b739d7ea94', 'fifth-index.json': 'fa5743dee7e1b419bad0b5ac0aa2fc92906b3cde7fdfbf6407a57812654f8241', 'first-index.json': '7d2f5981b45d2f8cf2c520b97f93ba455816c6435119c5962cabd685a6c5868f', 'fourteenth-index.json': 'e74108b253000636c8ebe2b9be4f97b5ce9872757f2d00dafd50dca4a26b1ffd', 'fourth-index.json': '896bddbf0bb570c1e94371072fcd0b2854c51b1a5799b2687dec5bb980652266', 'index-checkpoint.json': '73a7938c17e7b9ea2ae07fd7eed04ff061e268918ac58054886dd4a55aa6bf08', 'index.json': '0561f5b876d39b7c9000b8c8c280c2caa9aec21421f55a525f177a2af1c910a6', 'nineteenth-index.json': '77d6712d122e7f67d345ad90e39ffafab8fe2d92e790536d5cbbf3f56f124d3a', 'ninth-index.json': 'ddd9720dfde50de32007d9b04e7469062f2e28069f9fde8c9df9a1e6e074ad79', 'prior-index.json': 'e378a7e8b4b22c3c8747273891472fc95118ba0f074a2119f835b16c68d2431e', 'prior-review.json': '42e87cf94ee4f4dcb684f9d0fd7b599bb9bf45c0128294f247a183c9bd9a05b2', 'receipt.json': 'c0ad5b25b438e4d35dfa017127f682ee1a802cd3462dbeda911a8fa3e06c26de', 'second-index.json': '8bac0de7c95de8696f019ee6de4e241d2b2aa14264786bb7545fdfe6fe189145', 'seventeenth-index.json': '58bf537f6f409c02b09292f5f54be921796137928eb390af06ad27fe2ec7bca8', 'seventh-index.json': 'a16bb9836a0afffe4846971efdd4ae8f090933abe0fa1f9cc5a61b7b781acc9b', 'sixteenth-index.json': '2adceb71404995029855452168365a363973aa220516fa35dde42c3c3c4e2142', 'sixth-index.json': '565f3cf3b7f73d9bf1d2a638eef86163f6a42eaf981c6cf77c3d5000ac77a681', 'tenth-index.json': 'd433821813faede17e1683d6ee16317f7e3e4d3f601e9f0110ee00817db24b4a', 'third-index.json': 'a2862abf907010825e7c07c8f147574a0a0b1922e30e1b61a9457d64083826ab', 'thirteenth-index.json': '99e64b860fe118861732e837554bfb92fa51c113543ad2336d6b2989dde7cca9', 'thirtieth-index.json': 'eb4bef792e819f5d8076e186d5d37a51e89f1e7118037cf67f459fc188bc0ad6', 'thirtyeighth-index.json': 'e6102d30f32a0c6a684882619cd3f61f955f342565263d7e162eaa2ca3f19947', 'thirtyfifth-index.json': 'd2697b5e0df216104f6f678dad19c3b3b6f57540428b39303ccefab9b06a6580', 'thirtyfirst-index.json': '82a0d3a6c58e315302b6ad280e55c11777cb9706a142b9495847a6cd1fe57b1e', 'thirtyfourth-index.json': '7b67e036a38211fc8b097d56dbbddf263670466efe9adf01ccea691088f0048e', 'thirtysecond-index.json': '9b4d27413d786f9b72451ac17f7a95a05a865e00a1b5d51f143ba03bf0b77dea', 'thirtyseventh-index.json': '8856b0db2e2e8dd2c4b8f6e2666b1c494008bb5962f219898155631d2cf42525', 'thirtysixth-index.json': '0139388104c2bab3c3af01e7b0ea0339e564604aa99ba4071b32b684a17ddf73', 'thirtythird-index.json': '9c07a2a4118bf06a0e311dd7f1240cd56cd2d22de05595f313770bd82386b9f2', 'twelfth-index.json': '2aa8252594b38dccb5be3af51a347607a2023ba82a8e3f414c6548da7f5cd07e', 'twentieth-index.json': '0b126ea97a8c858e440abc471b379e8abbc8b46755df663ae13f867a611bcaeb', 'twentyeighth-index.json': 'c9136052eb792d43f203e462b3798dc65909d8b67a3f293c162de92f9e7fbfcd', 'twentyfifth-index.json': 'ca9917bc7c85bd412f8ac4a778cdc19c026a27229c93406932b48cc4d83e5108', 'twentyfirst-index.json': 'd95d717ffea94df7b9088d4dd6213f03aee9c33bdb474be783e8f31b0fc87df8', 'twentyfourth-index.json': 'd9cb1d2c3a93a81af6ef4844821c597e55bcab2229c8340987f5ea0a3f1b906a', 'twentyninth-index.json': '7147ce3cb790ed496161c911c424e27c3a37e51e576114295d08917c9e2677d0', 'twentysecond-index.json': 'ffb9d479cb9c1c9a61031080349b79c53089bc36476adf654d67a5edaabea08f', 'twentyseventh-index.json': '8e1d8d65a56d7f84e274e09804d9667407b0e44acdd9f262b852edd208047d20', 'twentysixth-index.json': 'dbe0532f7cf2df42cebe3a40ea7d88d3e21265549547520660d7b08e8309ba17', 'twentythird-index.json': '267ef03b865a780be50c91ed71e13e510579252c49618cc639da1afd238ce4c6'}
if __name__=="__main__":
    a=argparse.ArgumentParser();a.add_argument("prior",type=Path);a.add_argument("output",type=Path);n=a.parse_args();main(n.prior,n.output)
