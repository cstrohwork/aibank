// US-only supplementary cache cohort. Frozen equals baseline for these paths.
// Rank by signed compressed size delta descending, then by CIK ascending.
import {calculate as prior,visible,bridge,availability,alignment,annualPath} from "./us_cash_scope136.mjs";
import {catalog} from "./us_cash_strip_scope121.mjs";
export {visible,bridge,availability,alignment,annualPath};
const revision="b8000120eb9495b92ea145f54408b43a7cc585df",version="cs227.us.delta.144.1",vintage="2026-12-23";
const scope={"start":625,"end":656,"denominator":862,"baseline":"b5457adbec3a48f4549bc3f2c39a6ebd20a67135","current":"d3045f58fb8f51751f544a5e166103bcbab8e00c","frozen":"fc12aa5c610192395cdedbc364d8cda94f6427a1","projection":"901e669be19f11fae4cf697639ca95f5a80cb7d5","current_denominator":2734,"prior_denominator":1872,"byte_deltas":[-2,-2,-2,-2,-2,-2,-2,-2,-2,-2,-2,-2,-2,-2,-2,-2,-2,-2,-2,-2,-2,-2,-2,-2,-2,-2,-2,-2,-2,-2,-2,-2]};
const files=[
  "0001690820-e7f6d778fcf197004e0928841e3479ff20381188737ebac42626a964d26d2d4b.json",
  "0001692115-83abb5eb186679bce27ff349299840a0e46ec6da90349d9b6fad927d944cc369.json",
  "0001694028-8c79710726f6fcf8e232eff6ce8d6593abaed72878aed932df3ec7a265f702b8.json",
  "0001694426-6719279ef3d626bc41c085c525535f2d25eb7a216ba1febfc6b19c5d338f6592.json",
  "0001697500-0aaee9e59bd60482f72c7609c3fc1820cf2484695745ec345323a5d658ee1d9a.json",
  "0001697862-f29a7087afb878a3f2c9d9beb6b6071e6c009730297f77faafce9292c1f42c78.json",
  "0001698990-4ad74eef3bea5d36a23e2fec54407bbe31270a4b9eb022e2efbd4593cb8c10a6.json",
  "0001701605-5c7dab745bcdccc3c059223c42b8aabf658be7b015126a39112ae751ac51a5d0.json",
  "0001703399-32b528faf284c4228819f7297ae593e0ef407579324ae1c2ea430fa53a978e66.json",
  "0001704715-faf064bfe908a7608ff7d4ba88d2ae4d8c959fb5488160feae9a5354a4ca4745.json",
  "0001713445-bd61a06822606b06ead6aa5aa23403a3f27a7dd1fd2ed67d5d251141f1622201.json",
  "0001720635-d1541a5f9b7afd11529616de1d7a69a0c1b77dfc8be06cfbc966c24ce12d5c18.json",
  "0001722684-44f8aa2a5907f0278847e24950f0831506e86238275b87a2f458cffffb06a313.json",
  "0001724965-7b81d47d04ef0de8141d352a94868f9a6213e08ce6d67b0679a60124f499a3d1.json",
  "0001725255-43c84984d834e100cc06163e21e48864b773bbe48d9673650ef4108dddbc3c24.json",
  "0001728951-95b9ba46d03ea1c4941683738eda182d3e9df049d2fde0b375be7b7332265b9b.json",
  "0001730168-325ede0b044b51309ebc6b77f8f1f218d82ea4e675cc31c947f8382c1e6c33bd.json",
  "0001737806-49eaec8931ef0a3ad51b819743a371a0c3892a812b0f9905421522effc84ae42.json",
  "0001739940-de0923b0f3649334701dff41dab7ff86daf0d4065c9df9507d32890df57940a7.json",
  "0001740332-ac9b86e890acb8a377aa2872173100c483a7885f8301db8937c85a50efe44a21.json",
  "0001743759-44c654d218343ab627436dfc150441d51303bc6bed017c551f1cf0d0ece12f79.json",
  "0001751008-d89c9e14137655cbf829b7e009038e32e794f789dfc35960ac8245d99dbb01f0.json",
  "0001751788-77c9b03e6dedbb306955d91ccf657525490ea2d6afb73e99506adaeb2a17c073.json",
  "0001754581-d817caa3ac54426d141e30db67b711ddc052163c65ee20498c35ea5622930068.json",
  "0001757073-0700fa65ea7569c45408523926e86d65626da055f51a14162dc9fac4bcc42658.json",
  "0001759655-1c291d50802982f8b0acd2489771edebd47c2030dae43686f6d0d91a8138ca2d.json",
  "0001767258-8a435ff33ff3c070ad541a8dc2e1ac12b4e757d0938a38bbfbd27812b2770be9.json",
  "0001781335-60656ab6b7f4d341e55690869d54645d3d1c9f3906045e240aa0e1d45cfb38bc.json",
  "0001783180-2ab8251abfe9742a3816d9754cbbbc7f445eb3c15af77be9da89d346a85847c9.json",
  "0001786431-73e800239e0ab51676265f73c81d2e26562f6fdbb91c21e7a84a7c5a14c4de4c.json",
  "0001786842-21cc2e226dbb93d78dd0f3e6169f6b8969dcc500949387bf8ee5c9eff06716d1.json",
  "0001787306-50cd3a68412f91dd004b4446ddde019edf98989ece40db7e308b05c816da8024.json"
];
const facts=[
  [
    "0001690820",
    "49f553ee1a6c64a2a69b15928c36e5a455117c73",
    "f138f3b04aa8302fb5f730647a97cdafc9b4e19107f84675b5d9054dde6ac7de",
    "19ea4269d402c71d8248a5dc5b782a84cd3f24ea5992e2f5c64bbcec23590c6a",
    625,
    "a328b68c59301022a32895f0cf9a5c3bb101f567"
  ],
  [
    "0001692115",
    "b41cd5df033e59e8ec319631c8648c0bdc18fd48",
    "fef0bfb36530f5e5cf8db6ed3163a7a71c075bc928ac24e798e18ed0cf263a55",
    "ad6a00b18f4c2f77e5a85807b15f6a1749630cb2ddfdbce1a1a8a994ea203f49",
    626,
    "97bdd3b9d1b048bc909b948c2c266ae5d6ca4a46"
  ],
  [
    "0001694028",
    "b83276589d2cdf60b842bb73af0591fefe659b6d",
    "0965bb50e8e94746ffb23a39ea9733e916e8ff5faae5e49ccd58d16cf7a0660b",
    "59088ea79084faaab569258ad40323fcfe145acc1a0913818cec1ab6117ac67c",
    627,
    "657c115d8867c1dd2c4e0b7db7009ebb28c2ef04"
  ],
  [
    "0001694426",
    "7cfc2c4a04b57a0e66dab1c506a3541a77dddbd2",
    "a7bf3e06cb7020da34da770e9c42b40f65a525b27567e41ad8bd4c1933b58069",
    "478dd1a64d9b3b9bcc59b455a650a33d30d78eaf58e26f56258beed2157baa21",
    628,
    "9b55ee4b3ea3c4558bb31c238105127f59e8135d"
  ],
  [
    "0001697500",
    "b597246b4e40092f0ca1154c7b4bbfd86d87a8fa",
    "5f84fde7c4c5a58c3ca4b79449cbf639421f877de76fc631be5d7e035bbb626d",
    "96a41093394a5e253a9ca3ab49f97c78bd19fcaca713d38f2620760cf1e20b2a",
    629,
    "0978fb514e010a678a94c0204bb069874cb7d142"
  ],
  [
    "0001697862",
    "8f1a7aa06220db22bc0adab26b7459ad22c28909",
    "ec43f46cee7ad8efa768b27a9e9f567b3d9c34e44f88e3dfdd83de94a2b9df50",
    "d309ea6f7f3e6cfea1452c00b05de7d650e843a7cf0af76490c37d93e74c2d33",
    630,
    "435d80d83a28cfe3efc3c76bd66f4e765cfd8512"
  ],
  [
    "0001698990",
    "687933dd348d8e9931e4ba1451755b6789e627eb",
    "dc81dd0679ab7108f2f0097233e996dfec7cd55e4d11d5a933a6e61636b4cbcb",
    "8a9172bf4c06bb51c5447a8d5a90f00e351a9dd15df9411a15ca5353794e02c1",
    631,
    "162d7289933977fdbef5c84c7599adb52772add5"
  ],
  [
    "0001701605",
    "cc4b369d7d492a1d1e539ecbc17e13f43409d26c",
    "d734f4de079480d99affd4f939fc97cfa86a6e8c82908ac07cc95045108b13d6",
    "da58fd872b4c590732b45520e3573449efa84cd38fc05cdaf086b0c1e5f99850",
    632,
    "d4f5b8cb506140acb4c424563da97f7dc73ff785"
  ],
  [
    "0001703399",
    "5de897d8167af5d889fa84a2a2574662317a6ed4",
    "241e3470eb7ec0cd2e6479032b651efd684f0259f39ace8082dab04703184e49",
    "148f9b619f9f7663a25b1ddaef062769b9d47ee58144f72f887009d3a8173764",
    633,
    "da1882b58580e52c8435fa0157939393280e2e57"
  ],
  [
    "0001704715",
    "bbca8cf07ec06cf9652053315f838d8f20874ca2",
    "b2c1e791f5a2b948394aa8dc47300df2ef2d890fc8ab67b87b573a731bf4f2ce",
    "286a5f6bcafbff56ec6f1a76b5576aeebba8dfd6d8fe7f475f2928f29f80e971",
    634,
    "aa2239daab07403a342e513683da1922ab97f0eb"
  ],
  [
    "0001713445",
    "9e76edcd72365f278c3851ed8844b0c9b554e84e",
    "d0af1ca3cf36deb4054e61e97e5bfa67ddb2ae838245fbfb3f63f195d492345e",
    "b7c3fe18e96e69d62203013a33c32bccf8f3f5f08b3e2ebc183eb5ed5ab9929c",
    635,
    "167c45b0edd3c5cb2a27f2bf295b0e760a6767ce"
  ],
  [
    "0001720635",
    "f84bdc2b345334368a5621ff6b5c62a822c9bcb0",
    "cc9a00efd30b769fac5e458af1f9d5235901040182377ab6afdd6c2f0a6b044b",
    "69289ecaee12c83aec1d80f5bca64f91d676746cfb101178dc06d129f46b53fc",
    636,
    "da89051dac7c903b519a8b0d3abdcc774b46bf1d"
  ],
  [
    "0001722684",
    "a7a3e3fc354aaafe9bfc265361b0f938e081284e",
    "0c99694c48f82e3ab39f0b0bd412e1527083329ee74a41eaf912cbbe0f8d0a4c",
    "cabe4ab7870abb50a608f3354599cec3512e37613d734f8acd45a2d70991dc54",
    637,
    "6b0dec77f577eb5c1fb69e5b149299767d576799"
  ],
  [
    "0001724965",
    "842fe4611f82b9b49713e690b585c8bf0bda14dc",
    "f5942fa5747efded42876f5e3cab59b3e2f74b38b42f2265f68bf56b81c61a93",
    "f024928f15b933177b3b7b6e7e04830fdddd990194e44f0a67611ddce7c92804",
    638,
    "fdc792d64624b993d6d0ad1fe79aa4eb1758a5b0"
  ],
  [
    "0001725255",
    "339df76d1ba9656c5054e980b671b3d0e132b026",
    "5852d9b0dd394893ae12fa5d32aded0f96bc295c20d236dd16d5d5ceb2317a6d",
    "e42eaa915cf592c84b9bf60f33514366def6f8844c80fc8926b679586860fa20",
    639,
    "170abc144cd3270ddaf81616d535add9769fa777"
  ],
  [
    "0001728951",
    "7443ca775ced80dfb45786dc3e91c6c0113b0d5b",
    "e816652c1a0f7ac7a786ea9d07049c055c58d0e295d791e76bd1ab5bd78ed223",
    "43bc67a0f88f861049bccea5d80fe56ca2e98d2dc642126c733e3b6fc62afe60",
    640,
    "3ebdc96f05dc8b774b3ad6d5f03aee94d0d0677b"
  ],
  [
    "0001730168",
    "d3b2cfee7c38223089d71441811f946e8fcd8deb",
    "0ad701dc87b79e746c02045ff9d8b46f8fc3a6e162a4080847b8f6869b76c2a6",
    "a72d7e3b71d0391ee16ba7cbb05648e700282e906155a5d9e59d6a065bef5ba0",
    641,
    "78457a63c57a7d38e69d074015e3beaf2eaf7393"
  ],
  [
    "0001737806",
    "6dc37eaf8d79f8843b66afb8da7c402e5a842fda",
    "ecdaa84e4e71e6e1360cb35c270094a4596eecd2c75a7aeb0539a7a9a095d66f",
    "e6a4e625820db4967d3cf32597ca471ab66b9d9a5e2b304366573a0cd59b5c9a",
    642,
    "382cd4993e2916cff64c6a515c4b2d83cd29e592"
  ],
  [
    "0001739940",
    "0b3d7104b071e633a36852385cd6aab62d73bcee",
    "e7bb38e08ee96aa9b8506520f46bab073a4d8a25ad5081e9b0e9bcd435c7a637",
    "0042eb9a6a429fea64c0f28639e804c0a21e88c838f0bad5e3bdd05910b09881",
    643,
    "990f53353d58a42a1ec7516b5d0fe4c58c3c1ac8"
  ],
  [
    "0001740332",
    "fd7124ae9e4f2c2178413f7b134341ddca7baf42",
    "7afdff4447ba5a21f83a86c7a14e8992efcfc40f9c6236aaecd3c14656a7cb0a",
    "ba823feb29602d1fbcd89e86e6eba22efab775326707b21e02ead27066362953",
    644,
    "219af47080874a2457c46b7d6b6586860c4cbd89"
  ],
  [
    "0001743759",
    "cec0bb796bc82c65e6a732d2907f1d606714bc92",
    "e1dd6921c5d5cac9d541bb05d653fe8a88b376f7c40fbbada3fe219f02d26e10",
    "75a3cf794dd05784bb66c50f398b193d0f879ea8e33b4b68aa93ab60796091e5",
    645,
    "be2f3d483103ee79ed3729974dee3dcfde081872"
  ],
  [
    "0001751008",
    "9594b2cb59237be0478ceb3780145ebc101e8429",
    "ffd154a637bbf4aa6295c98e02d582ba28dcdd157a99d2e43115a69199c871f9",
    "63d7e2b09a1d025795146433f5f2c860777ccaa9dbc588b416696cf119fd7774",
    646,
    "84b0414bcbdec83620451356b81f3ef355167b80"
  ],
  [
    "0001751788",
    "0e457551d44d3a40656d729c5d847eb0af367e90",
    "dcc3fca6a2dbd32fffdf042e18a76d1664a119688cad1a14e36c1553efcd3412",
    "d8cb905f8152d066c0e88f91940f8e04225654d2dbf5aa2de63ef58b2d4bd349",
    647,
    "1d458ffc4becc0f41453dca7a0533b4c36844b2a"
  ],
  [
    "0001754581",
    "26178e99e9261d210ce7062fea5ee3b424b6928b",
    "2d6793b4b38bf96858e2db55968e3c1b79430b2b14d24939b7fc39be58c30716",
    "4a3ef549672478649321b79dcc15b4d5d6f6c18d151669dcb69a251d0f23ae66",
    648,
    "e2fdfb81a77698d76befae77beb7e7cbc3f9a80c"
  ],
  [
    "0001757073",
    "b59179c8d6ca2037da96069fded78bc2046a67cc",
    "60f7150e38c89ee72d4632dbaf6702c18c44997b53bce8f1c78bbdbdf9b75792",
    "6ef6bc9da56c85d98efa9ba65e0cc33d8dde8e9f5a3dc96408dcf48c0910a5eb",
    649,
    "d9da0bfd6504b7931f212d8bc17e4701955f77c0"
  ],
  [
    "0001759655",
    "53943be947681b03a194629d1dbec68ffbd8720c",
    "f15f2704b02f916f1b78098ceb785e868b76ee2ea28d227b47a3114f5084f4e9",
    "d92253eeecc0de7fe230e53372d4c76cfb8ead9a1ee810328f9b24f3025df2ea",
    650,
    "9acbdf1c0171b352790b0a218ab9e4c56c50b13c"
  ],
  [
    "0001767258",
    "012e37a6894723ceed8333c3b7aadc1c2f57ad5d",
    "8a497b8e97592863563076f6c2a4e5f5c25dccbe4fa304d7b583ae8cd1e9aa82",
    "4a6a258beb8e0cfdb6ee261307236108e4f353e67aca6e48ba7d7d04390ba7a6",
    651,
    "5a82d50e5e9e0479300e4e40ba2b9c32e0420e39"
  ],
  [
    "0001781335",
    "d061a0809f70896ce5d93acdfefec7859cbb0a48",
    "b4eb69be4d3cbf60d3d06df834f57bfc906812adfb78abb0cd3fecd508b7fe97",
    "f766edccc91d2c39405c57fb03a970c005f5b94a0714fbe0ab4539febe5339b5",
    652,
    "49be7f447a09b6dd806928fbceb0f7f16faf473a"
  ],
  [
    "0001783180",
    "d861eed22e411f3b670d339b6505341f14a741a7",
    "bd197fe672da776cdccc54574a177687b46d72ed8f4f7f6888addcf11f791f6b",
    "f75036fd2a9aead0805866b89d409e03a2781f9bbe254d4b9a093b7961d63e26",
    653,
    "a7083a3b486d1cfe5c4f60b584aae6fb91a267d1"
  ],
  [
    "0001786431",
    "721b2282f52957e0ecc4abc3dd80b2a757c30af9",
    "98ef90da8d1e9881a7ff227fb9e47c613b2872c09e4ce571496b45e15cbc772a",
    "100cb0cb9efeabeb8bf34db1b8e6363ecdfa9b564ad1dc8c81005e450e6e2864",
    654,
    "d4486a8390d150a60f51cd5cd246dddb89af97f9"
  ],
  [
    "0001786842",
    "28fd53035fee8a245fe2a908179b246681145be8",
    "f6dfa9d36871725ae960c8f2997e1990912452ee3a1d1a1fd876fd03dbbe0fa2",
    "1ed1abcd8c59b2e59749d5fd556016dc588bc473a843ffe979a1f341654c6a4e",
    655,
    "61be9f6ac85fd72307dd865a838c07e4057275c3"
  ],
  [
    "0001787306",
    "3c87ec2f305b71f7507e7f9b1b0d3919d9dedd95",
    "50f5bc7afbed09559749c8be406b88efb9c6ff04bc5e0e70de2d8616e5c3eb49",
    "6f1872e003dd6696ae4e199e33a45ca13155d86185474190aeeec28ff180142e",
    656,
    "1564567a34f7f6fb2be7f9b24b2fa7bcd190f974"
  ]
];
const ok=(x,why)=>{if(!x) throw Error(why);};
function date(s) {
  if(typeof s!=="string" || !/^\d{4}-\d\d-\d\d$/.test(s)) return false;
  const t=Date.parse(s);
  return Number.isFinite(t) && new Date(t).toISOString().slice(0,10)===s;
}


const directoryPin={blob:"2c652a3b5df8ce7f042d78b854cd3ad1f004e081",sha256:"0033713e7ea05deac80c2714142749f5b7d67a71e887a2e1eb5d84c0d4b7c2fa",
  retrieved:"2026-12-30T02:40:09.959241+00:00",associations:7596,issuers:6019};
function directory(io){
  const raw=io.read("CapitalSignal/data/fundamentals/sec_listed_universe.json");
  ok(io.sha(raw)===directoryPin.sha256,"directory pin");
  const d=JSON.parse(io.text(raw)),ids=new Set(d.securities.map(x=>x.cik));
  ok(d.retrieved_at===directoryPin.retrieved && d.securities.length===directoryPin.associations &&
    ids.size===directoryPin.issuers,"directory denominator");
  return ids;
}
export function calculate(d,cache){
  const b=prior(d,cache);
  for(const row of b.metrics)row.key[6]=row.formula_version=version;
  return b;
}
// Keep rank continuity even when a cache refresh changes the sorting order.
// Reopened issuers supersede the earlier review for this definition only.
// Directory membership is a coverage test, never an as-of data source.
export function select(io,census,issuers,quarantined){
  const byId=new Map(issuers.map(x=>[x.cik,x]));
  const rejected=new Set(quarantined.map(x=>x.cik));
  const selected=[],index=[];
  ok(census.length===facts.length && byId.size===issuers.length && rejected.size===quarantined.length &&
    byId.size+rejected.size===census.length,"review population");
  for(const [i,c] of census.entries()){
    const b=byId.get(c.cik),[id,git,,,rank,old]=facts[i];
    ok(id===c.cik && rank===c.rank && c.changed===(git!==old) && !!b!==rejected.has(id),"review identity");
    if(!b){index.push({cik:id,rank,status:"quarantined",numeric:0});continue;}
    const numeric=b.metrics.filter(r=>r.review_value!==null);
    ok(b.metrics.length===35 && new Set(b.metrics.map(r=>JSON.stringify(r.key))).size===35 &&
      b.metrics.every((r,j)=>r.cik===id && !r.exportable && r.value===null && r.formula_version===version &&
        (r.reason?r.review_value===null && !b.dependencies[j].availability:
        Number.isFinite(r.review_value) && b.dependencies[j].availability?.last_input_filed_on<=vintage)),
      "review slots");
    const ready=numeric.length===35;
    const bytes=JSON.stringify(b)+"\n";
    if(ready)selected.push(bytes);
    index.push({cik:id,rank,status:ready?"full_cash_review":"partial_cash_review",
      numeric:numeric.length,sha256:io.sha(bytes)});
  }
  return {index,full_issuers:selected.length,full_sha256:io.sha(selected.join("")),approved:false};
}
function build(io,selected) {
  const listed=directory(io);
  const issuers=[],quarantined=[],census=[];
  ok(files.length===32 && facts.length===32 && new Set(facts.map(x=>x[0])).size===32,"denominator");
  for(const [i,file] of files.entries()){
    if(selected && !selected.has(facts[i][0]))continue;
    const raw=io.read("CapitalSignal/data/fundamentals/read_projection/"+file);
    ok(io.sha(raw)===file.slice(11,-5),"projection digest");
    const d=JSON.parse(io.text(raw));
    ok(d.issuer.cik===file.slice(0,10) && d.as_of===vintage && d.generation.normalization_version==="3.0"
      && d.generation.source_revision==="a2b617cdfd686b9ca6730324fb89acb01d715962","generation");
    const [cik,current,packed,decoded,rank,old]=facts[i];
    ok(rank===scope.start+i && current!==old && (i===0 || scope.byte_deltas[i-1]>scope.byte_deltas[i] ||
      scope.byte_deltas[i-1]===scope.byte_deltas[i] && facts[i-1][0]<cik),"delta rank");
    const gzip=io.read("CapitalSignal/data/fundamentals/companyfacts/"+cik+".json.gz");
    ok(io.sha(gzip)===packed,"cache digest");
    const json=io.unpack(gzip);
    ok(io.sha(json)===decoded,"cache bytes");
    const cache=JSON.parse(json);
    ok(cache.cik===cik && cik===d.issuer.cik && cache.source_url===d.issuer.companyfacts_url,"source");
    const errors=[];
    const periods=[d.views.annual.statement_history.periods,d.views.quarterly.statement_history.periods];
    const fact_count=Object.values(cache.fields).reduce((n,list)=>n+list.length,0);
    census.push({rank,reopened:rank<scope.start,changed:current!==old,cik,fact_count,listed_as_of_directory:listed.has(cik),period_counts:periods.map(x=>x.length)});

    for(const [metric,series] of Object.entries(cache.fields)) for(const [j,r] of series.entries()){
      if(!date(r.filed) || r.filed<=vintage && (!date(r.end) || r.end>r.filed || (r.start && (!date(r.start)||r.start>r.end))))
        errors.push({metric,ordinal:j+1,accession:r.accn,end:r.end,filed:r.filed});
    }
    if(errors.length){
      quarantined.push({cik,errors,reason:"invalid_period_chronology",admitted:0,exportable:false});
      continue;
    }
    if(periods.some(xs=>!xs.length || xs.length>8 || xs.some((s,i)=>!date(s) || s>vintage || i && s>=xs[i-1]))){
      quarantined.push({cik,periods,reason:"incomplete_or_invalid_period_axis",admitted:0,exportable:false});
      continue;
    }
    // A stale 20-F-only axis can look like a quarterly series of year ends.
    if(periods[1][0]<"2026-01-01" || !d.views.quarterly.statement_history.sources.some(t=>t[2]==="10-Q")){
      quarantined.push({cik,periods,reason:"no_current_us_quarter",admitted:0,exportable:false});
      continue;
    }
    if(!listed.has(cik)){
      quarantined.push({cik,periods,reason:"outside_current_directory",admitted:0,exportable:false});
      continue;
    }
    const b=calculate(d,cache);
    for(const row of b.metrics) {
      ok(row.value===null && !row.exportable && (row.review_value===null)===!!row.reason,"leak");
      if(!row.reason) for(const id of row.input_ids){
        const s=b.evidence[id],r=cache.fields[s.cache_metric][s.cache_ordinal-1];
        ok(visible(r) && !s.conflict && !s.revenueRivals.length,"unsafe source");
      }
    }
    issuers.push(b);
  }
  if(selected){
    ok(!quarantined.length && issuers.length===selected.size,"partial cohort");
    return issuers;
  }
  return {revision,version,vintage,scope,review:select(io,census,issuers,quarantined),directoryPin,census,files,facts,catalog:{...catalog,
    cagr_path:"Require all fiscal points positive. Hold crossing and zero paths separately even if both endpoints are positive. No interpolation.",
    comparison:"Quarterly YoY needs four successive fiscal steps of 84 to 98 days without gaps, one annual boundary and matched cash and capex windows. The later directory is only a coverage filter.",
    availability:"Latest official filing day of exact selected inputs. No inference of time of day, historical availability of this cache, or consensus.",
    history:"Evaluate only real available periods. CAGR needs n + 1 annual anchors, TTM needs four quarters and TTM YoY eight. Missing windows stay null.",
    source:"Index 9 overrides issuer URL. No non-Companyfacts exact mappings. Frame only from cache.",
    bridge:"Prior FY plus current YTD less corresponding prior YTD or full FY. Require strip equality, period alignment and matched cash/capex accessions.",
    vintage:"10-K/Q or amendment filed no later than the pinned cutoff, valid duration, us-gaap USD and accession. Hold other forms, conflicting revenue definitions or later available inconsistent comparatives."},
    issuers,quarantined,admitted:0,approved:false,exportable:false};
}

export function prepare(io){return build(io,null);}

// One complete period axis per packet. Issuers may recur, metric keys may not.
const plan={
  "annual1": [
    [
      "0001720635",
      636,
      "90419afac1e2d5f2405202c607ef1f155504a8bcf521ba420be50a8da6ff8d47"
    ],
    [
      "0001743759",
      645,
      "42af64cb12b1ba53cfe4ae19831ebd3e842be61767f30794ac2ed613991a8cf5"
    ],
    [
      "0001757073",
      649,
      "37f45547fd129c02dbb29d358f8611da0353c146387fe6edaaae1012451847ec"
    ],
    [
      "0001767258",
      651,
      "5caafd7e66a2abc834a2cbdac52bf6a32cd8bbeb1787eaf0f2db33ecfcf5b9eb"
    ]
  ],
  "annual2": [
    [
      "0001786431",
      654,
      "282146fc1f64545028a4ec337aa1e562eb26085ba50e6388a72b27d922d6675a"
    ],
    [
      "0001786842",
      655,
      "4994172078d23ffb4e83dba11a2f169db72534fccb4ae94cbbe9e9aca76410cb"
    ]
  ],
  "quarterly1": [
    [
      "0001690820",
      625,
      "e81d731d396e93569a209499434c44c290c39547e70a4abf253d2f082b2c139f"
    ],
    [
      "0001713445",
      635,
      "facd8e8f195f118397689e4722ba5dae49d4a843b8f69f2772685ea6850b33f6"
    ],
    [
      "0001720635",
      636,
      "90419afac1e2d5f2405202c607ef1f155504a8bcf521ba420be50a8da6ff8d47"
    ],
    [
      "0001722684",
      637,
      "98233faacdd05dca6d18a0c10c1124d548910b0b64487c8c66dc0088db47d5bc"
    ]
  ],
  "quarterly2": [
    [
      "0001786431",
      654,
      "282146fc1f64545028a4ec337aa1e562eb26085ba50e6388a72b27d922d6675a"
    ]
  ],
  "ttm1": [
    [
      "0001690820",
      625,
      "e81d731d396e93569a209499434c44c290c39547e70a4abf253d2f082b2c139f"
    ],
    [
      "0001720635",
      636,
      "90419afac1e2d5f2405202c607ef1f155504a8bcf521ba420be50a8da6ff8d47"
    ],
    [
      "0001722684",
      637,
      "98233faacdd05dca6d18a0c10c1124d548910b0b64487c8c66dc0088db47d5bc"
    ],
    [
      "0001725255",
      639,
      "1dbf8d9497fbe1b24c80e070f73cf7780eabb015743a95e4c7c03fe6c594af44"
    ]
  ],
  "ttm2": [
    [
      "0001730168",
      641,
      "301023125227811dfc03e3bb08c113f5b65c30f1169a4539d38e473b9a04211b"
    ],
    [
      "0001743759",
      645,
      "42af64cb12b1ba53cfe4ae19831ebd3e842be61767f30794ac2ed613991a8cf5"
    ],
    [
      "0001786431",
      654,
      "282146fc1f64545028a4ec337aa1e562eb26085ba50e6388a72b27d922d6675a"
    ]
  ]
};
const sizes={annual:17,quarterly:12,ttm:6};
const pins={
  "annual1": "1d3167f389153e937b70484d4fb5ad90d9a69e0bd91bafd3ccd653070eaf29f9",
  "annual2": "0abd09c92568dcc3485e29bd3467e81f6a60544837c8568ffab0f1f41d77fc94",
  "quarterly1": "85d80fff116ec64e7c4753bba26a6d80b3b6c593d8a31637959c928babefc6de",
  "quarterly2": "13b9de2f5a8325570eefd96bd4bac58bd2ffbb7e0e045ac826afae394e72fdac",
  "ttm1": "db45da2ac0150a2216d911477e5459197395b35c214a9a58de95d67093436194",
  "ttm2": "bd721b771d58153394791f727b05f00c17c34f6cb288412535597802004d62dd"
};
function selection(group){
  ok(typeof group==="string" && Object.hasOwn(plan,group),"group");
  return plan[group];
}

export function packet(io,group,issuers){
  const selected=selection(group),type=group.replace(/\d+$/,"");
  ok(selected.length===issuers.length && selected.length<=4,"count");
  const packets=issuers.map((x,i)=>{
    const [cik,rank,pin]=selected[i],j=rank-scope.start;
    ok(x.cik===cik && facts[j][0]===cik && facts[j][4]===rank &&
      io.sha(JSON.stringify(x)+"\n")===pin,"identity");
    const ids=new Set(),links=new Set(),cells=[],keys=new Set();
    for(const [n,row] of x.metrics.entries()){
      if(row.period_type!==type)continue;
      const dependency=x.dependencies[n];
      ok(row.cik===cik && row.formula_version===version && !row.reason && !row.exportable &&
        row.status==="source_review" && row.value===null && Number.isFinite(row.review_value) &&
        dependency.metric_index===n && dependency.availability?.last_input_filed_on<=vintage,"eligibility");
      keys.add(row.metric+"/"+row.calculation);
      row.input_ids.forEach(id=>ids.add(id));
      for(const k of row.bridge_ids??[]){
        const b=x.bridges[k];
        ok(!b.reason && Number.isFinite(b.amount),"bridge");
        links.add(k);
        b.ids.forEach(id=>ids.add(id));
      }
      cells.push({row,dependency});
    }
    ok(keys.size===sizes[type] && cells.length===keys.size && links.size===(type==="ttm"?4:0),"slots");
    const evidence=Object.fromEntries([...ids].map(id=>{
      const r=x.evidence[id];
      ok(r.cik===cik && r.cache_ordinal>0 && !r.mapping_hold && !r.conflict && !r.rivals.length &&
        !r.revenueRivals.length && r.filed<=vintage,"lineage");
      return [id,r];
    }));
    const windows=Object.fromEntries([...new Set(cells.flatMap(c=>c.row.windows))].map(k=>{
      ok(x.windows[k],"window");return [k,x.windows[k]];
    }));
    const annual_paths=type==="annual"?x.annual_paths:[];
    const comparisons=type==="quarterly"?x.comparisons:[];
    if(type==="annual")ok(annual_paths.length===9 && annual_paths.every(a=>!a.reason &&
      a.points.every(z=>z.usd>0 && z.ids.every(id=>evidence[id]))),"fiscal paths");
    if(type==="quarterly")ok(comparisons.length===4 && comparisons.every(c=>!c.reason &&
      c.steps.length===4),"continuity");
    return {cik,rank,pin,file:files[j],facts:facts[j],cells,evidence,windows,annual_paths,comparisons,
      bridges:Object.fromEntries([...links].map(k=>[k,x.bridges[k]]))};
  });
  return {revision,version,vintage,group,directoryPin,packets,approved:false,exportable:false,admitted:0};
}
export function replay(io,group){
  const issuers=build(io,new Set(selection(group).map(x=>x[0])));
  const data=JSON.stringify(packet(io,group,issuers))+"\n";
  ok(io.sha(data)===pins[group],"packet digest");
  return data;
}





// Full issuer groups overlap period groups. Never count both.
const full=[
  [
    "0001720635",
    636,
    "90419afac1e2d5f2405202c607ef1f155504a8bcf521ba420be50a8da6ff8d47"
  ],
  [
    "0001786431",
    654,
    "282146fc1f64545028a4ec337aa1e562eb26085ba50e6388a72b27d922d6675a"
  ]
];
const fullPins=[
  "afec427645d76529b342f969a3b1b93823a780e6b8cd5ed26da64491d72b8a8a"
];
export function complete(io,g){
  ok(typeof g==="string" && /^full1$/.test(g),"full group");
  const i=Number(g.at(-1))-1,expected=full.slice(i*4,i*4+4);
  const issuers=build(io,new Set(expected.map(x=>x[0])));
  const result=issuers.map((x,j)=>{
    const [cik,rank,pin]=expected[j];
    const bytes=JSON.stringify(x)+"\n";
    ok(cik===x.cik && facts[rank-scope.start][0]===cik && io.sha(bytes)===pin,"full identity");
    ok(x.metrics.length===35 && new Set(x.metrics.map(r=>JSON.stringify(r.key))).size===35 &&
      x.metrics.every((r,k)=>r.cik===cik && r.formula_version===version && !r.reason &&
        !r.exportable && r.value===null && r.status==="source_review" && Number.isFinite(r.review_value) &&
        x.dependencies[k].availability?.last_input_filed_on<=vintage),"full eligibility");
    return bytes;
  }).join("");
  ok(io.sha(result)===fullPins[i],"full digest");
  return result;
}




const priorPacked=[
  "74905650d7efe3b148b8198906bcf5029f52a28d82c7bd516332ad2b16eb805f",
  "5c0af73139b071a86ce86446238e3850452e9df5cad338a305c8f2401c630e18",
  "c2ecb7080db72b9ce64fd6584af323f8e909e548759f25d459648bfec6d5bd21",
  "a87b2c6a88edd5298a51dcde27a2c5f85e21c13afdfd7921863793958a310777",
  "d78fae96ecf92a8ec85ae54f170c266dcc65670945e384dab29f817d4404eb14",
  "d6359ca28239799954eda472eb6ccd8cce163d32e63c709aa4a524efb6cf2b9c",
  "b3e263326073283f49d89cbf3e858a6b2a6c67adadc90d840284dd6fe146fc89",
  "ce12e9d1bac72fe31eaa563e783b812cf8498fcbc336e89f6954c653536bbab1",
  "b59fa1c9931fa3887bf02cf7b411b074624db4b4e16c56f0d9dc785cebdfa501",
  "71e19d51eca4e6d97c0b24810dc301b2e7bf408f60ba461639260751d0311b55",
  "f4f3162da4a6f887fc70692e7d9c8127a0907517e410e78e128379df7287032f",
  "1cb1c18aedca3a2a7319d8680d9a255f3364cdd375759185ed2f0a938847b6c2",
  "15e584c74022b40fc449de0bc49f29ee860af7d3fc555ef78d1de3cbec88cec3",
  "6fc62d2db3633306ef1f8872a6f195bc4f7ae7979e0bd867eacc8e38b077b6e5",
  "df1160ea7eecb32aadf3e8c5583d12774d78049f9da5e26ab6e5a95fa002cc87",
  "9358d0cb63fd5e7130a62908bdc51331ec88b397fc1ccf1f145e0a3d70a578e4",
  "8a94b2391c864c4eea41e197314d1f418dc5a8ccc77df5cca63a2857e1860364",
  "5950eb86fb619af2715fd435ebd2add4b43dacab5be759f1eea57a4998eb4e8f",
  "3e258eed068e94c53aae7b8ecdd76c46b4ce6a52e3fbe29fc8737a9149b1aed5",
  "a6cf6ff883116cddd5524a319f7085ea47fb6185195382ab9c04f5434a44c20c",
  "86e6ebb21bde16fb6d7f9575d379ae0211873de0ba8413359fba2b05d5fababd",
  "17ae9179cc0be9abce4359b13f0ed4befbbdb6da4de0db592cde31b5101892f0",
  "f381eebdcef4870e8be59931a7e9f0fb468da7d618d295669663645b27299853",
  "b4834466c2441d024e92de0837ef28d10c547dc28075930c69bcd006fc35155e",
  "9dc844076b4522725bd2c9df1a59f3f310c166bcf74944519a71fccbfbac96c9",
  "b9f0a0a77ea4315d5be19b797058ad8800fde8e1f195d879bb18fb120a0a3ae1",
  "62adfa1a016577c533c9d9784528c7301aa6ac304f712494a28c39370657c06e",
  "d4f0a9f25c69b7cc36490974e20b024124ace54afd4be48e43d5f706c0a1eeb1",
  "5ce462f74bc27cb719474835e7ae2ceb623a3889d2acb29aa0ce65cc60a8cb6b",
  "105b0cff1560e5100da1ebef0ee0ae4bdf014c9c7fa463739d15aad0ee9d0ef0",
  "93a14d6e9d256d1e915e9d2c109cda97219da4a86ee2415cd818d695ab0dc634",
  "1b899fb20fd9ab1864ec21939ee91703f9d43d644249b57557aa7563acd63052"
];
export function vintages(io,readOld){
  const changes=facts.map(([cik,current,packed,decoded,rank,old],i)=>{
    const file="CapitalSignal/data/fundamentals/companyfacts/"+cik+".json.gz";
    const a=readOld(file),b=io.read(file);
    ok(io.sha(a)===priorPacked[i] && io.sha(b)===packed && old!==current &&
      b.length-a.length===scope.byte_deltas[i],"vintage bytes");
    const x=JSON.parse(io.unpack(a)),y=JSON.parse(io.unpack(b));
    ok(x.cik===cik && y.cik===cik && Date.parse(x.retrieved_at)<Date.parse(y.retrieved_at) &&
      [x,y].every(z=>/^[a-f0-9]{64}$/.test(z.source_sha256)),"vintage source");
    const changed=x.source_sha256!==y.source_sha256;
    ok(JSON.stringify({...x,retrieved_at:y.retrieved_at,source_sha256:y.source_sha256})===JSON.stringify(y),"fact drift");
    return {rank,cik,old,current,prior_packed:priorPacked[i],packed,decoded,delta:b.length-a.length,
      retrieved:[x.retrieved_at,y.retrieved_at],upstream:[x.source_sha256,y.source_sha256],
      status:changed?"upstream_digest_review":"retrieval_only",admitted:0};
  });
  return {revision,previous:"4230b703c6dd5e18a73adee7acf3ed3c94a9ca52",version,changes,approved:false,admitted:0};
}


// Additional historical sidecar for Scope143 ELF. Never insert a 90-day
// transition into an annual axis. Later comparatives are separate vintages.
const elfFile="0001600033-9e8a68a20b1df2230d8b45eb160f0b3cbfa6593dfc0c909198227a4f8eb36f9e.json";
const elfCache="977e7bc113d470e0e9f0667806eef4bb66e5f8fcacfeb79fbcc961f00d04de10";
const metrics=["revenue","operating_cash_flow","capital_expenditure"];
export function transition(io){
  const root="CapitalSignal/data/fundamentals/";
  const raw=io.read(root+"read_projection/"+elfFile);
  const gzip=io.read(root+"companyfacts/0001600033.json.gz");
  ok(io.sha(gzip)===elfCache && io.sha(raw)===elfFile.slice(11,-5),"transition generation");
  const d=JSON.parse(io.text(raw)),c=JSON.parse(io.unpack(gzip)),h=d.views.annual.statement_history;
  ok(d.issuer.cik==="0001600033" && c.cik===d.issuer.cik && c.source_url===d.issuer.companyfacts_url &&
    d.as_of===vintage && h.periods[6]==="2020-03-31" && h.periods[7]==="2018-12-31","fiscal axis");
  const start="2019-01-01",end="2019-03-31",anchors=[],groups=new Map();
  for(const metric of metrics){
    const series=h.statements[metric==="revenue"?"income_statement":"cash_flow"][metric];
    for(const i of [7,6]){
      const [amount,unit,begin,kind,refs]=series[i],s=h.sources[refs[0]];
      ok(refs.length===1 && kind==="reported" && unit==="USD" && s[8]===unit &&
        begin===s[5] && s[6]===h.periods[i] && amount===s[7] && s[1]<=vintage &&
        begin===(i===7?"2018-01-01":"2019-04-01"),"anchor");
      anchors.push({metric,period_index:i,source_index:refs[0],source:s});
    }
    for(const [i,r] of c.fields[metric].entries()){
      if(r.start!==start || r.end!==end || r.filed>vintage)continue;
      ok(date(r.filed) && r.filed>=end && r.taxonomy==="us-gaap" && r.unit==="USD" &&
        ["10-Q","10-K","10-K/A"].includes(r.form) && Number.isFinite(r.val) &&
        /^0001600033-\d\d-\d{6}$/.test(r.accn),"transition source");
      if(!groups.has(r.accn))groups.set(r.accn,{accession:r.accn,filed:r.filed,form:r.form,inputs:{}});
      const x=groups.get(r.accn);
      ok(x.filed===r.filed && x.form===r.form && !x.inputs[metric],"mixed vintage");
      x.inputs[metric]={ordinal:i+1,fact:r};
    }
  }
  const rows=[...groups.values()].sort((x,y)=>x.filed<y.filed?-1:x.filed>y.filed?1:0);
  ok(rows.length===4,"vintage count");
  for(const [i,x] of rows.entries()){
    const prev=rows[i-1];
    ok((!prev || prev.filed<x.filed) && metrics.every(k=>x.inputs[k] &&
      x.inputs[k].fact.tag===rows[0].inputs[k].fact.tag),"vintage coverage");
    const v=Object.fromEntries(metrics.map(k=>[k,x.inputs[k].fact.val]));
    v.free_cash_flow=v.operating_cash_flow-v.capital_expenditure;
    x.review_usd=v;
    x.change_from_previous_usd=prev?Object.fromEntries(Object.keys(v).map(k=>[k,v[k]-prev.review_usd[k]])):null;
    x.basis=i===0?"initial_quarter":x.form==="10-K/A"?"amended_comparative":"annual_comparative";
  }
  return {revision,version,cik:c.cik,vintage,start,end,native_currency:"USD",source_url:c.source_url,
    source_sha256:c.source_sha256,packed:elfCache,projection:elfFile,anchors,rows,
    status:"transition_nonannual",annual_growth:null,cagr:null,reason:"fiscal_transition_90_days",
    raw_acceptance_time:null,approved:false,admitted:0,exportable:false};
}

// Filing dates only. Multiple vintages are not consolidated into consensus.
export function transitionAsOf(t,day){
  ok(date(day) && day<=vintage,"cutoff");
  return t.rows.filter(x=>x.filed<=day).at(-1)??null;
}
export function annualHold(t,olderEnd,newerEnd){
  ok(date(olderEnd) && date(newerEnd) && olderEnd<newerEnd && newerEnd<=vintage,"window");
  return olderEnd<=t.end && newerEnd>=t.start?t.reason:null;
}
