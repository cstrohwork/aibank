// Node 22+ private replay. From CapitalSignal, run
// node tests/test_us_cash_strip_scope121.mjs ROOT NEW_OUTPUT (ROOT is the repository root).
export const revision="1803c07a55d2af8677180499da671ac7a24c43ff";
const files=[
  "0000701347-fdc2dc32dee0bd9dc881aa711815081b36be656c4414a3f0d125b8dd53cd4a2c.json",
  "0000702165-4ab35a1ef7e790fa144c3f4f503e2cc1b0031c238032f5477bd51366dd8644aa.json",
  "0000703351-678d4a2446073544cdf7c5e7d4ed7c027d9652d9ad5e69ad9c7f2967527b920f.json",
  "0000707179-3aecd3b89498526a7a3262f44dd49932734a111f187116b6a2fca71a2f7cc44d.json",
  "0000708821-4e5ff062be8bf4811197129051acbf1410074b7f43dba77f6de63dccf34c3bb7.json",
  "0000708955-730e31890a46192485475a092547f8d37f2abedd0b7402f3d705b27da0014d45.json",
  "0000712034-0a5d6a15c11f770426ed040bb5728ac0d7aea21da7d9d515681e6ecb1d0ff86c.json",
  "0000714395-7f174af0a88a267a3033c9a60ccd79b037d6649bbfefed799a29cbd47b77c6b5.json",
  "0000715579-1cde3eebe0fbdd8212d92b82a6eb18dc9c7ac1b6c5844efa6eb0afe564394729.json",
  "0000717538-16180f17d357bfca62778a7a10cd5537849ab18ba961457c46fe5e2bcd1d3a4f.json",
  "0000717605-4e3da8767f401a5087e4c7bf3f4d4e0c5311e6b69e33459c1123b631c90473a2.json",
  "0000718937-834610a645a33ee5de2f005e58fec1220de70877336fc5b400babeb4103f810c.json",
  "0000719220-9cc2bc74686538c30a5dd49900e19f6e8ee76ea09276ed6530044270d8b90092.json",
  "0000720672-ec8f28eec15d9ad11aa4b39133f755e1ccdaf0f4d68a748026470e4d70506e1f.json",
  "0000724004-57fb6ad6cc73b9b405be1bc2019a37d1ec282596cb22bb72b325e40f00f3122a.json",
  "0000726854-9781d7eafc3b449eefa7c19eed7347a6bf5c31d782d92fcf35862fe78246ce47.json",
  "0000726958-db3f4d7323d261761b8938e1e14a4da57d8a08aca48e074fb056235712e0faa1.json",
  "0000730708-c10f9c64faf7db2dcd9315cf907461eaf0af07a28097d43a43c4bb185baf7719.json",
  "0000731766-bacc0add4f5a53a185d184a2e2a50f52b8bf308809704991d518bc5686df0484.json",
  "0000731802-87ef7469fc7d44192852bd8743ecccee47d0e9a5c1ec84b7aa5882a6d677bd40.json",
  "0000736772-a505929df1eb12573f813ff34bc36b3506c3fdf9f0264811e811447bf7f987f8.json",
  "0000737468-718633b2fdd39473a62816a994e55069ffcb3df487fe99bba4c744a6e5e889f0.json",
  "0000739421-db81548aa941823561aa6274280705fd220b791a0db64b6dad9557f423c6352b.json",
  "0000743367-b9c3f6d6d47448e53898ec8a3c0c6c991cb0092da707f7d8e4fdf18caba887ae.json",
  "0000744187-2047544582c1f813b435ccfc9027702366a4dc8d55f75c0695f71155bfe32b7d.json",
  "0000744218-b7f4884dacc3a4bd0d3f782910e3d19aed4f2c4a5a43bd2f6159e4ae30315d13.json",
  "0000746515-37947e9adb0d0c10e2152f9f56f7dc6c306d9e232655a835c7cfac4d9bcc8929.json",
  "0000746598-39293fdb0836f799f9f28dd4299091cfd1c992fc914b05f5ef996e709f2e7749.json",
  "0000750686-9fd2c221a64ce6aaeeec3a8d7c003ea3a51608a50863fdc56b849034594f0705.json",
  "0000752714-470cb97a6a8ccc719bea026d978bce0ba42f3a676bc1e34fd4d0264e51a19751.json",
  "0000753308-065dedca8685d67559d1c8dc9f15eb5c8650fae1818a373aaef4a39a20a6a734.json",
  "0000760498-fd48384f141901c59f0cbd85c43fd738aa6aee003108b4aba54c6ee6b8ab1c1e.json",
  "0001045810-a0909502623adea5db2d81db9c7d7b744b59c21f87538ccf4f980d4e209ca740.json",
  "0000320193-826d95cbf5dc54a363c759e2fb889d432560d6c9a17170ae1859b073e2b9ddeb.json",
  "0001418135-4cfbf244e7ce617c491c2876b58fe27a117bf6d8bc21e64b9824d66737f39a97.json",
  "0000064040-3c32c49d30e85d3337b974815cb5a6c8b27fb386a8b7dbfed12141a60adecdf5.json"
];

const facts=[
 [
  "0000701347",
  "4ae44e107cd72f30fdb750a1e8ec2d4dc89d97f1",
  "6a8d37b074f017e4d4da8dd30fe6fc5f35a1980f0a480c727abb1af10fffde6b",
  "c5e201274c944a3fb9b75b01789085bf94f3c5b2f4b21778b7a70f60b9e18c89"
 ],
 [
  "0000702165",
  "cabcafc0732e229c2a4d6a98387efdc0faf15ee1",
  "993db34ac672583e573aea899f25a6c9949d4e8bb4b501706bb22aff2fa5f1d0",
  "1b466ae3e9daf566c1b493b684b9b2bec17304f2893140082e3d13c2c35f9457"
 ],
 [
  "0000703351",
  "0c96f16a984f9a4ad76e2f66d468320f88b8a2d7",
  "81160de37adad0f65260376e1fdd86198237dc439fa35f23b53f7b682855e812",
  "ca94cfc1701eae2d183bc9606133c30e6a8d7362e7bc741d07ba168231e7ea88"
 ],
 [
  "0000707179",
  "5498509a3073811cae1453a6083e78288fbc2733",
  "87c3b13182111aee87d1dd176851fac57637a27adff1080b66579dd2d0a2d8fc",
  "48dfd368f1c52107156763139014d9bb6c7b5bfc861b551a294f470d38bfff94"
 ],
 [
  "0000708821",
  "ddd3b47e8bf699b8406a84abcf7a4244736ad13b",
  "6efb241093a36902cf88f2a680b7c0930510f6bdf41f092e6568ea73325d60cb",
  "6237e4cff841f0ff6e2840c43529f59707380433f4efec032a6297ebbba94076"
 ],
 [
  "0000708955",
  "ce23abf4e9aecf06bd012c9602e78bfc1fb851fc",
  "33692b806e6ffb604e927bba1fbc7e8f54100aa96dc281e4cbf8942e9b3e0436",
  "89891435fc96fc356818771050470e30c132bb9fc2ee4d9e07ae445ab92ba858"
 ],
 [
  "0000712034",
  "9df70549bf1d38ef92cead83089af642cfc04a72",
  "3b1917eb3360a2578621374bbf5ef1b6bb01fb1d218a91b7a0b83b0a35a9bf2b",
  "2cceb3fd5586366c08d56a5d9517e960720700aeae280f4f7da4d0d2aebc9455"
 ],
 [
  "0000714395",
  "3d68844d23177aef00239ff605374ff9f04889a2",
  "a997596a762476bd37e15209441bc14f201d9f34bc5b154a30301f1794ceff49",
  "5d4af4f87f6838c325cb354fc933c76e57e269b1a6dbf6775aa18041444a7e3f"
 ],
 [
  "0000715579",
  "8d45db4e34295cf81fa15aaf37ff3ad13b67dd8d",
  "0080a2aaed61143fd1d1205e10022573addb491f67ca16c7a3779dee0e453c04",
  "8b1ba0d6cbe73d51c5db4eaae3f893d92ed3d5a5425c360d5a9b86d17cff82bb"
 ],
 [
  "0000717538",
  "8d523f788b14c500a2f696f141763bd2c4fb034d",
  "6f04565d8736ed0c1faaa6ad007df6124837e145c1a23d1dfb307deb9f040d86",
  "7c1a7fe6146d3ce31e297c8b0b2671567c17308c0da7da3e2b8f6d8b96341900"
 ],
 [
  "0000717605",
  "b18600b0a24c5a8489435be8c9ae058057dea619",
  "33de3f0c8617604542e5b57065dedebb2d77926f080fbd8e7b2d3fa7319d82c5",
  "60b6ff1e664addadc897699c05ad40826c86ae26b1dd112f3b97fc3a7d3ef088"
 ],
 [
  "0000718937",
  "4a3f84cc534b07915750641035326ccbe5fdee7a",
  "9ce9e6c7ffbc0f59cfd1e7da3f48ca49a663ab8e4f72c3b8a113aab934aa4391",
  "08fd28da79a966f4e363a636c833a3e02499c8d7f8997fee50e13d1abb5e9b9c"
 ],
 [
  "0000719220",
  "2ee4c50ce493afebd919e4954ba55b3fa08af1c8",
  "1a9622cb7c3acfbf55bfeceb8c80f2a78cc43539a87c5730e3e94b0973a1ea04",
  "f40f143c6f831b70b46ac9c490bd573a1405ecfc69b5b6ad0d4e90d28a627489"
 ],
 [
  "0000720672",
  "fcb76f6ceece5541ef18c5f7f8c6becfd2ab32b2",
  "e47e862fbb37bfe9766434eb101d80a7e3b7d18198e1c350e368344c2ad74574",
  "b457ecf07264c95b2e3f29bab617bf5bc04430cdf4d36ce2dc180a51a1737083"
 ],
 [
  "0000724004",
  "11e74b5720f50c3a8b966209c1951c653df4fc75",
  "d9149f3dc70cb5dcc93adba31116a974276112527ff4f5b70bbe39a3b64eafca",
  "e552aa4c37008306cb29d9b8d2cb31706be46955ad9c510d3e58e03820b1ce5c"
 ],
 [
  "0000726854",
  "847997c34a0f7dedcd33978036cebdbc518df03c",
  "5c0a86a030d3306edcdc9f69f62daaaa0994746ca7b6e695484058d0a5ea14a6",
  "73001ac178235edb203b515477cd1c40fe438320a8704f29e12622f03b196c5c"
 ],
 [
  "0000726958",
  "7c9e52af9d0b4b363b0bb01151143eb38e4e33c1",
  "2a916548d24b2ad141d40b0099f237e1740912a29ba77f6f80236174c6ab3201",
  "55198a706190c81849d4bfd6fd37bf3dd8c0a4eb3c912ef3e37d7078c32f997f"
 ],
 [
  "0000730708",
  "6e4e35a42a4a2f74825cbf840deaf98a60a39d82",
  "0c14c952aac90c8d2720ac9ad72904ea861179aa50eec85f4be22c8eeedf7ae8",
  "e37de80a486584268df1175a90f001f031098982ff91d6c2bccce3e519cb81be"
 ],
 [
  "0000731766",
  "1a96f74f986af51200190c508fdcb20ae1d20f8c",
  "476ceb8f509c9b02e55459c6a2df0000f6d3c8d35fbe3e17d37d6a22b7e8b909",
  "79be91713e68bf93cd844a6f803550e35a3d066bc5bbd4c3703072053eb8ded1"
 ],
 [
  "0000731802",
  "bace4bfc99f0db6fdabaa7e14c4b5341b9493c4d",
  "3fea9343bdd25ed6c32263714fad91dedbc7beee9fd3763e6e6dc12b7e9fd12e",
  "96ff3a0a4d310da51e59c17b203f2eeb44d8b144a292b6be670d45c9ede6303e"
 ],
 [
  "0000736772",
  "ca67b0d1dd5063bde325b0d1a9f9954bf451583b",
  "359ac847bb1b0b0ec8d73f41623817bddb9b49a41d855b95395aba8f9fe11ec8",
  "733a2e65789c5c1abf7e72c15b07036a431f498bf29e99d9b1abe75465c9acf6"
 ],
 [
  "0000737468",
  "a0512d28775baf1684ef59b7f93b861b50f09ad4",
  "128d5cd92563db3c71aeaf33751e1889f86169ff462b0eea7ca798e3b291e116",
  "0dac3667bc7e38c7225f35489fffad927c8b5784c7ef76675ead8ba63988a07b"
 ],
 [
  "0000739421",
  "0beaecd8cb59379b0e22353dcddcd8fe94e556fd",
  "c499c2895e0e782b958b0d06f67ac9318af2095a6ccbb7af8e4d7e2e7befa1a2",
  "ac628ea0dc53d053f3640ca6938b57b14aeea1a616878c7638c046ce5d936a67"
 ],
 [
  "0000743367",
  "91f4d375685db8a51e77f54ac003337546edf022",
  "f751ce0d4205586513ccfd31e3e92bacda25d4804ff395f1927139019296b448",
  "b8af045cab3eb81bbd732e2f3a49258ffaa36e1bc84b8f6cc6f6b089ac34e9ce"
 ],
 [
  "0000744187",
  "41055fa47005ae9ea51ba5b43ed079dedbc01034",
  "1baba2d48a39107ff2baebe831232971b8188c3421344e52452747d9e3998a8a",
  "2bd3438ecd3b6ded874cfc8b8cb3bd0efe67cd0995c085d5474135cf7c308feb"
 ],
 [
  "0000744218",
  "1cb5f39d5480bbe772f21e5b4c30088e6bbb7a2e",
  "0bf0d76e4f68052c433412f47f92a41635843dcb5cc9fe3ea2a9448552be9346",
  "2af487c18c589e8055b2748db9bf7e4d771c7ad7d2fa2e6d5ae4415ac4d618aa"
 ],
 [
  "0000746515",
  "b33f83eaa24a6cebc7f4d4cbb034215ec4a516d6",
  "2a08fd5c7729e5c5695477483b0dfe8169ccb059598f95449a3748ef2f3f3114",
  "4a834ef99c46a34127d97083195f226f1325042915ce5f824579137763a95ae7"
 ],
 [
  "0000746598",
  "e18cae987b767672f8344509e1e044dcd9be7f24",
  "c64c9a63389b7f4572f8be8f962ef960d4aabcc77f7aa407f7d6985cb798af64",
  "d93d5a95e9924f109863016636b904892c892d4dd4149eec593bfee86b3ee51d"
 ],
 [
  "0000750686",
  "3986b8c83577574871ec7456511afacf322318ac",
  "2783c4c379a142558a967d135e5897c9d96987a736a908e4fd131df5bf277b65",
  "0709c0d368563470998ea4389b395124d7be53034862a2ee7fec56d416cf3a7e"
 ],
 [
  "0000752714",
  "c227a4ece9414a4a693c6311cdcaa37a483b3d6e",
  "88c418af2cc03e2670d4c590f593db5b73bcebe794d24c4e32999a444f5a15a9",
  "29b2ac3c6e7ebfe6b193c67e859b84b908f310c50637c31f7b01f9710c960a94"
 ],
 [
  "0000753308",
  "fe41f8d259e88e9c6d2149a9362008352c54bd12",
  "5a35e8c8377b4fc3cddbca3c38a743037d5a0321ceda4dbb67f69be71607394e",
  "ef1e51e3cde0b34478335f649f10647612088624e05ba1f241cdaafaac6dafd5"
 ],
 [
  "0000760498",
  "2b5695f9658be02dd377091bda753417e3e86c33",
  "c77195041f50f26d8c58103d3ce2ae85bcd8fa3c892fbc44aafe24eb35f8e5ed",
  "9e04de6fdaaf4b063aa3ab6c1abd385bbe90c22828d23fd5aa548be9c009969b"
 ],
 [
  "0001045810",
  "e954ef167c51c0aaf5047d912932e4ac980d21c2",
  "651673df8e957c6a9aa09a9fb4c19ef12b2fb6dcb20c1c5d4f15b2eb309bfa87",
  "377ad0dfb8bb8ea1332bfe40de2c42e44a38b6c9974fde62ad4cddcdf6bcdeea"
 ],
 [
  "0000320193",
  "bd1bb9bffedda26360cccd25383b930d409c689a",
  "ade6f81949e0f6ba938573c51b6864fb5043e397d5b1953f858e6ca600b444ce",
  "56eebdfdd91dc0685f7e56481071f0829f91cb56a44d62c4fdeed5a24504a158"
 ],
 [
  "0001418135",
  "b5bf98d2d62d93c789a1ce08d3f4a25112cf79b9",
  "b21a708790ce763050272cb4f97c35480ea215631fab023c4084679aecd3e35b",
  "b8e8baf152013c67706ed076d47e5eab5b956c1a5c7e494aa871f6ff7e0c778b"
 ],
 [
  "0000064040",
  "f83f8ca2f0eba2fdc97e59280e29a2d5119fedab",
  "548878618c57ce64c696e5842d65d19ffa8b0d8f71dfde5f0cabc523fb130440",
  "e91af4301cd4e99c791048e8f94b6d63d0c6794c91a77f681e9346201a993aa4"
 ]
];
const vintage="2026-12-23", version="cs227.us.cash.121.1";
const oc="operating_cash_flow", cap="capital_expenditure", fcf="free_cash_flow", margin="fcf_margin";
const tags={[oc]:"NetCashProvidedByUsedInOperatingActivities",[cap]:"PaymentsToAcquirePropertyPlantAndEquipment",
  revenue:"RevenueFromContractWithCustomerExcludingAssessedTax"};
const catalog={
  quarter:"Reported or current cumulative minus same-start immediately preceding cumulative, exact tag",
  annual:"Reported fiscal year, 364 to 366 days. No annualization of stubs or 53 weeks",
  ttm:"Four contiguous quarters with reconciled 10-K anchor and matching YTD boundaries",
  free_cash_flow:"OCF less nonnegative PP&E spend in USD",
  fcf_margin:"Same-accession FCF over positive ex-tax contract revenue. Change in percentage points",
  growth:"Current over base minus one. CAGR uses positive endpoints and all intervening fiscal windows"
};
const day=s=>Date.parse(s)/86400000;
const ok=(v,label)=>{if(!v) throw Error(label);};
const length=x=>day(x.end)-day(x.start)+1;
const fail=(reason,ids=[])=>({reason,ids,value:null});
export function growth(a,b,years=1,cagr=false) {
  if(!b) return fail("zero_base");
  if(a*b<0) return fail("sign_change");
  if(a<0 || b<0) return fail("negative_basis");
  if(cagr && !a) return fail("zero_cagr_endpoint");
  return {value:(a/b)**(1/years)-1};
}
// The original two-argument call is restricted to the immutable Scope121 pins.
function issuer(d,cache,visible=null,formula=version) {
  const byConcept=new Map();
  for(const [metric,list] of Object.entries(cache.fields)) for(const [i,r] of list.entries()) {
    if(visible && !visible(r)) continue;
    const k=JSON.stringify([r.taxonomy,r.tag,r.unit,r.start,r.end]);
    if(!byConcept.has(k)) byConcept.set(k,[]);
    byConcept.get(k).push({...r,metric,ordinal:i+1});
  }
  const cik=d.issuer.cik, evidence={}, windows={}, metrics=[];
  const a=d.views.annual.statement_history, q=d.views.quarterly.statement_history;
  for(const h of [a,q]) ok(h.periods.length===8 && h.periods.every((s,i)=>Number.isFinite(day(s))
    && (!i || s<h.periods[i-1])),"period order");
  function read(kind,i,name) {
    const fy=kind==="fy", h=fy?a:q, end=h.periods[i];
    const cell=h.statements[name==="revenue"?"income_statement":"cash_flow"][name][i];
    if(!cell) return fail("missing_"+name);
    const [value,unit,start,method,index]=cell, ids=index.map(j=>kind+"/"+j);
    const refs=index.map((j,k)=>{
      const s=h.sources[j];
      ok(s?.length===10,"source index");
      const [accession,filed,form,taxonomy,tag,start_date,end_date,amount,u,frame]=s;
      const matches=byConcept.get(JSON.stringify([taxonomy,tag,u,start_date,end_date]))||[];
      const exact=matches.filter(r=>r.accn===accession && r.form===form && r.filed===filed && r.val===amount);
      const fact=exact.length===1?exact[0]:null;
      const rivals=matches.filter(r=>r.filed>=filed && r.val!==amount && /^(10-Q|10-K)(\/A)?$/.test(r.form));
      const conflict=!!rivals.length;
      const revenueRivals=[];
      if(name==="revenue") for(const [j,r] of (cache.fields.revenue||[]).entries()) {
        if(visible && !visible(r)) continue;
        if(r.start===start_date && r.end===end_date && r.unit===u && r.val!==amount && r.tag!==tag)
          revenueRivals.push({...r,metric:"revenue",ordinal:j+1});
      }
      evidence[ids[k]]={cik,cache_metric:fact?.metric??null,cache_ordinal:fact?.ordinal??null,
        cache_frame:fact?.frame??null,conflict,rivals,revenueRivals,accession,filed,form,taxonomy,tag,start_date,end_date,value:amount,unit:u,frame,
        source_url:d.issuer.companyfacts_url};
      return s;
    });
    const veto=why=>fail(why,ids);
    if(unit!=="USD" || refs.some(s=>s[8]!==unit || s[3]!=="us-gaap" || s[4]!==tags[name])) return veto("scope_or_unit");
    if(visible && refs.some(s=>!["10-Q","10-K","10-K/A","10-Q/A"].includes(s[2]))) return veto("non_statement_form");
    if(ids.some(id=>evidence[id].cache_metric!==name)) return veto("source_unmatched");
    if(ids.some(id=>evidence[id].conflict)) return veto("comparative_vintage_conflict");
    if(ids.some(id=>evidence[id].revenueRivals.length)) return veto("revenue_scope_conflict");
    if(!Number.isSafeInteger(value) || refs.some(s=>!Number.isSafeInteger(s[7]))) return veto("precision_review");
    if(refs.some(s=>!/^\d{10}-\d\d-\d{6}$/.test(s[0]) || !(day(s[5])<=day(s[6]) &&
       day(s[6])<=day(s[1]) && day(s[1])<=day(vintage)))) return veto("chronology");
    const [top,prior]=refs, diff=method==="cumulative_difference";
    if((fy && method!=="reported") || (!fy && !diff && !["reported_discrete","reported"].includes(method))
       || refs.length!==(diff?2:1)) return veto("method");
    const annual=top[2]==="10-K";
    if((!annual && top[2]!=="10-Q") || fy && !annual || !fy && annual && !diff) return veto("filing_form");
    if(top[6]!==end || (diff ? prior[2]!=="10-Q" || prior[5]!==top[5] || prior[1]>top[1]
       || day(start)!==day(prior[6])+1 : top[5]!==start)) return veto("boundary");
    if(value!==top[7]-(diff?prior[7]:0)) return veto("arithmetic");
    const days=day(end)-day(start)+1, span=day(end)-day(top[5])+1;
    if(annual && (span<364||span>366)) return veto(span===371?"53_week_base":"irregular_fy");
    if(!fy && (days<84 || days>98 || !annual && diff && !(span>=174 && span<=190 || span>=264 && span<=281)))
      return veto("irregular_quarter");
    if(name===cap && (value<0 || refs.some(s=>s[7]<0))) return veto("negative_capex");
    if(!fy && annual) {
      const j=a.periods.indexOf(end);
      if(j<0) return veto("missing_fy_anchor");
      const anchor=read("fy",j,name);
      ids.push(...anchor.ids);
      if(anchor.reason || anchor.value!==top[7] || anchor.start!==top[5] || anchor.top[0]!==top[0])
        return veto("fy_anchor_conflict");
    }
    return {value,start,end,ids,top,prior};
  }
  function strip(i,name) {
    const pts=Array.from({length:4},(_,j)=>read("q",i+j,name));
    const ids=pts.flatMap(x=>x.ids), veto=r=>fail(r,ids);
    const bad=pts.find(p=>p.reason);
    if(bad) return veto(bad.reason);
    if(pts.filter(p=>p.top[2]==="10-K").length!==1) return veto("fy_count");
    for(let j=0;j<3;j++) {
      const x=pts[j],y=pts[j+1];
      if(day(x.start)!==day(y.end)+1) return veto("noncontiguous");
      if(!x.prior && y.top[2]!=="10-K" && y.prior) return veto("mixed_quarter_methods");
      if(x.prior && [0,1,2,3,4,5,6,7,8].some(k=>x.prior[k]!==y.top[k])) {
        // Some filings report three stand-alone quarters and a separate nine-month total.
        const three=pts.slice(j+1);
        if(x.top[2]!=="10-K" || three.length!==3 || three.some(p=>p.prior)
          || three[2].start!==x.prior[5] || y.end!==x.prior[6] || y.top[0]!==x.prior[0]
          || three.reduce((n,p)=>n+p.value,0)!==x.prior[7]) return veto("vintage_conflict");
      }
    }
    const point={start:pts[3].start,end:pts[0].end,ids,value:pts.reduce((n,p)=>n+p.value,0)};
    if(!Number.isSafeInteger(point.value)) return veto("precision_review");
    if(length(point)<364 || length(point)>366) return veto("irregular_ttm");
    return point;
  }
  function level(k,name) {
    const [kind,num]=k.split("/"),i=Number(num);
    if(name===oc || name===cap) return kind==="ttm"?strip(i,name):read(kind,i,name);
    const parts=[level(k,oc),level(k,cap)];
    if(name===margin) parts.push(read(kind,i,"revenue"));
    const ids=parts.flatMap(x=>x.ids), veto=r=>fail(r,ids), bad=parts.find(p=>p.reason);
    if(bad) return veto(bad.reason);
    const [cash,spend,sales]=parts;
    if(parts.some(p=>p.start!==cash.start || p.end!==cash.end)) return veto("unaligned");
    const access=p=>[...new Set(p.ids.map(id=>evidence[id].accession))].sort().join();
    if(access(cash)!==access(spend) || sales && sales.top[0]!==cash.top[0]) return veto("filing_mismatch");
    const free=cash.value-spend.value;
    if(!Number.isSafeInteger(free)) return veto("precision_review");
    if(sales && sales.value<=0) return veto("nonpositive_revenue");
    return {value:sales?free/sales.value:free,ids,start:cash.start,end:cash.end};
  }
  function emit(name,kind,calc,n=0) {
    const annual=kind==="annual",trail=kind==="ttm",h=annual?a:q;
    const indices=annual?Array.from({length:n+1},(_,i)=>i):n?[0,n]:[0];
    const keys=indices.map(i=>(annual?"fy":trail?"ttm":"q")+"/"+i);
    const points=keys.map(k=>level(k,name)), x=points[0], y=points.at(-1);
    let reason=points.find(p=>p.reason)?.reason||null, value=x.value;
    if(n && !reason) {
      if(annual && points.slice(1).some((z,i)=>day(z.end)+1!==day(points[i].start))) reason="missing_intervening_fy";
      if(!annual && Math.abs(length(x)-length(y))>3) reason="duration_mismatch";
      if(n===4 && (day(x.end)-day(y.end)<364 || day(x.end)-day(y.end)>366)) reason="fiscal_shift";
      if((trail || n===1) && day(x.start)!==day(y.end)+1) reason="gap";
      if(!reason) {
        const r=name===margin?{value:100*(x.value-y.value)}:growth(x.value,y.value,annual?n:1,calc.startsWith("cagr"));
        reason=r.reason||null; value=r.value;
      }
    }
    const end=h.periods[0],unit=name===margin?(n?"percentage_points":"ratio"):n?"ratio":"USD";
    for(const [j,k] of keys.entries()) windows[name+"/"+k]=[points[j].start??null,h.periods[indices[j]]];
    metrics.push({key:[cik,kind,end,name,calc,vintage,formula],cik,period_type:kind,start_date:x.start??null,
      period_end:end,end_date:end,metric:name,calculation:calc,as_of:vintage,formula_version:formula,
      input_ids:[...new Set(points.flatMap(p=>p.ids))],windows:keys.map(k=>name+"/"+k),currency:"USD",unit,
      status:reason?"held":"source_review",review_value:reason?null:Number(value.toFixed(12)),reason,
      value:null,exportable:false});
  }
  for(const name of [oc,cap,fcf,margin]) {
    emit(name,"annual","actual");emit(name,"annual","yoy",1);
    emit(name,"quarterly","actual");emit(name,"quarterly","qoq",1);emit(name,"quarterly","yoy",4);
    if(name!==margin) {
      emit(name,"ttm","actual");emit(name,"ttm","yoy",4);
      for(const n of [1,3,5]) emit(name,"annual","cagr_"+n+"y",n);
    }
  }
  return {cik,metrics,evidence,windows};
}
export function prepare(io) {
  const issuers=[],pilots=[];
  for(const [i,file] of files.entries()){
    const raw=io.read("CapitalSignal/data/fundamentals/read_projection/"+file);
    ok(io.sha(raw)===file.slice(11,-5),"projection digest");
    const d=JSON.parse(io.text(raw));
    ok(d.issuer.cik===file.slice(0,10) && d.as_of===vintage && d.generation.normalization_version==="3.0"
      && d.generation.source_revision==="a2b617cdfd686b9ca6730324fb89acb01d715962","generation");
    const [cik,,packed,decoded]=facts[i];
    const gzip=io.read("CapitalSignal/data/fundamentals/companyfacts/"+cik+".json.gz");
    ok(io.sha(gzip)===packed,"cache digest");
    const json=io.unpack(gzip);
    ok(io.sha(json)===decoded,"cache bytes");
    const cache=JSON.parse(json);
    ok(cache.cik===cik && cik===d.issuer.cik && cache.source_url===d.issuer.companyfacts_url,"source");
    const b=issuer(d,cache);
    (i<32?issuers:pilots).push(b);
  }
  return {revision,version,files,facts,catalog,issuers,pilots,admitted:0,approved:false,exportable:false};
}

export function cashWithVintage(d,cache,visible,formula) {
  ok(typeof visible==="function" && formula && formula!==version && d.as_of===vintage,"policy");
  return issuer(d,cache,visible,formula);
}

export {catalog};
