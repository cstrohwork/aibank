// Offline Node 22+ replay. No acquisition or serving. See test_fund_mundoval_scope116.mjs.
import {decimal,identity} from "./fund_series_scope113.mjs";
const main="1edbaf68431d974459da8277c0627fe8f55ffbef";
// Dated lookup key, optional dated SHA, accession, gzip and decoded SHA, normalized and optional dated Git blobs.
const pins=[
  [
    "S000005306-2025-12-31.json",
    "a46ecc1aa4f98366fc27fbef90ee29e4bb4ab85c10ac0b2cc29a5c0960e68f15",
    "0001413042-26-000111",
    "b639ce0cba9387b5918a450a09cce79067cd9541cd2a4dc5e1fd0f010758c417",
    "a46ecc1aa4f98366fc27fbef90ee29e4bb4ab85c10ac0b2cc29a5c0960e68f15",
    "9987cea9204ca1e3c1d6971afdfad66471f0cf0a",
    "69340ea0f17e05d1df025b86c2959ce4dcdc5404"
  ],
  [
    "S000005306-2026-03-31.json",
    null,
    "0001413042-26-000385",
    "eb3f63a6b92f92d68a85daef13983ff3544e8d1dfa8a9e552659cea1db0d5b96",
    "5e4c69e3ddc28c8aca9666f93b439ddb6f6c3b8fb09fd69682eaa9d720f2d63c",
    "6b952af73a245f53c04a9fb2f03500fd2a3c745a",
    null
  ],
  [
    "S000005306-2026-06-30.json",
    "5cd4b52939f043e5cfcdf0ee6c7e42990b7bf77cd4a140cda03f0c175cd66223",
    "0001413042-26-000661",
    "e9aef64ded787dbe3df8571c82bee789a0d252f9399665667959c87144d76ac5",
    "5cd4b52939f043e5cfcdf0ee6c7e42990b7bf77cd4a140cda03f0c175cd66223",
    "979cdf694dc9289e034eab5f1f6e96b3e82fd945",
    "844cda34448a1eb0f46b98e399b8a5a4b90a4c3a"
  ],
  [
    "S000005306-2026-09-30.json",
    "632ccb89b6143c1be8892578dc025e66ef25be47004bcac22b9eb7facf81061b",
    "0001413042-26-000917",
    "7014b6d763fd866b9c4b443f51cd4cd2561f83d275bdd34b620561221eda076c",
    "632ccb89b6143c1be8892578dc025e66ef25be47004bcac22b9eb7facf81061b",
    "524f2f2688b9cd62c916feefbb4015290c87f637",
    "40d25242eda2b898295a953c60722de1625524e3"
  ]
];
const catalogues=[
  [
    "3d2b885cad982253163974c8dad1bcbdb10dd8a9",
    "e5c2bafbca9295a5c94052081eb00a6d4215cd9ab79f763d6c128165d567d11f"
  ],
  [
    "b7d7f01de253e43b231a51bfb59b2122afd7511e",
    "648c36f8c7664530a73dce8011b9b63229dcb44dd2600346bb18651bff1978bc"
  ],
  [
    "73eacf256ae921977d798cf6f5b610474dfe0b73",
    "b35057e37e692abbe5b261dccab5ea91ae3377c8f39e03873016978e24fa685c"
  ],
  [
    "463fc3bc0d311a6560155dd570dbe34d5202092e",
    "3e6fd14b055c92ca2a5201ab6f6fe1b46a437d26c2c9223d69748d2bae1b84b4"
  ]
];
const archive=["9e9627452a2b362a76d81c87a3a3e091c3b7eb4c","6441359ca5ff5ba6aec086c6a84fb7e8b1b2911df5917d6e09237fa0c9214ece"];
// Retained release metadata at preparation: asset ID, size, asset digest, member plain digest and size.
// A matching manifest is insufficient to assert raw member verification or an acceptance time.
const assets=[
  [
    774416436,
    4065280,
    "7b1566ac6697471a9551854f0a81d783be408badb66d5a0be93277faffc63101",
    "6ac8aa421663567b3ed98bba2053dd2de7af469e63869e6f533f9b4e6c17e24e",
    40563
  ],
  [
    983200363,
    4321280,
    "667d307f3eb264135ef42235fbd328b148e3f6f16f658fc9910c6367b3e22734",
    "e3e760421c5546c683302f49f6ec1277e66896493550100e055b4a78a9914039",
    84974
  ],
  [
    743482786,
    11714560,
    "1163099b981cfd197d9937aff79ac99431c21d8fbc168929da3a363337ca86ae",
    "4c3afc2aacd238819272d69c59b987fd3a39adc354dc345a1b5447489fdcce7e",
    37094
  ],
  [
    743990341,
    1884160,
    "803a5c0965487b069e00e60dfd46808e68b4f28b9cb6769dadfc410ca42062bd",
    "a602184a94524ece74c6f53963fb75a2972cb509b4e7ced990473b4853901315",
    82234
  ]
];
const check = (ok,label) => { if (!ok) throw Error(label); };
const line = x => JSON.stringify(x)+"\n";
function literal(k,v,context) {
  if (typeof v !== "number" || !["balance","reported_value_usd"].includes(k)) return v;
  check(context?.source, "lossless JSON required");
  return context.source;
}
function readReport(pin,io) {
  const [file,dated,a,packed,decoded] = pin;
  const bytes=io.read("CapitalSignal/data/history/normalized/funds/"+a+".json.gz");
  check(io.sha(bytes)===packed,"compressed source");
  const raw=io.unpack(bytes);
  check(io.sha(raw)===decoded,"normalized source");
  const d=JSON.parse(raw,literal), series=file.slice(0,10), end=file.slice(11,21);
  check(d.series_id===series && d.fund_id===series && d.identity_basis==="sec_series_id"
    && d.report_date===end && d.fund_name.trim() && d.form==="NPORT-P" && d.accession===a
    && (!d.identity_registrant_cik || d.identity_registrant_cik===d.registrant_cik)
    && d.registrant_cik==="0001293530" && d.fund_name==="Mundoval Fund" && d.filing_date>end && !d.accepted_at,"identity or clocks");
  const prefix="https://www.sec.gov/Archives/edgar/data/"+Number(d.registrant_cik)+"/";
  check(d.source===prefix+a+".txt" && (d.reported_position_count ?? d.holdings.length)===d.holdings.length,"source");
  if (dated) {
    const witness=io.read("CapitalSignal/data/funds/"+file);
    check(io.sha(witness)===dated,"dated source");
    const x=JSON.parse(io.text(witness),literal);
    for(const k of ["report_date","filing_date","accession","series_id","registrant_cik","fund_name"])
      check(x[k]===d[k],"dated identity");
    check([d.source,prefix+a.replaceAll("-","")+"/primary_doc.xml"].includes(x.source)
      && line(x.holdings)===line(d.holdings),"dated holdings");
  }
  const rows=[],reject=[],reporter="series:"+series;
  for(const [i,h] of d.holdings.entries()) {
    const id=identity(h.cusip);
    let reason=!id?"unresolved_security_identifier":
      h.asset_category!=="EC" || h.balance_units!=="NS"?"ineligible_instrument":null;
    if(!reason) {
      const q=decimal(h.balance), v=decimal(h.reported_value_usd);
      if(!q || !v || q.startsWith("-") || q==="0.000000000000000000" || v.startsWith("-"))
        reason="ineligible_quantity_or_value";
      else rows.push([id,h.issuer,reporter,d.fund_name,q,v,a,i+1,d.filing_date,d.source,end]);
    }
    if(reason) reject.push([i+1,reason]);
  }
  const bySecurity={};
  for(const r of rows) (bySecurity[r[0]]??=[]).push(r[7]);
  return {reporter,registrant:d.registrant_cik,accession:a,portfolio_date:end,official_filed_on:d.filing_date,
    accepted_at:null,first_public_filed_on:null,latest_public_update_on:null,position_effective_date:null,trade_date:null,
    source:d.source,revision:"original",form:d.form,reported_count:d.reported_position_count??null,coverage:d.position_coverage||"unknown",dated_copy:!!dated,source_rows:d.holdings.length,
    anchor_only:end==="2026-09-30",holds:["raw_acceptance","revision_census","native_membership"],
    rows,reject,bySecurity,position_sha256:io.sha(rows.map(line).join(""))};
}
const root="CapitalSignal/data/history/";
function verified(io,path,digest){
  const body=io.read(root+path);
  check(io.sha(body)===digest,"archive pin");
  return io.unpack(body);
}
export function link(report,record,cat,asset){
  const a=report.accession,cik=report.registrant;
  for(const x of [cat,record]){
    check(x && x.cik===cik && x.accession===a && x.form===report.form &&
      x.filing_date===report.official_filed_on && x.source===report.source,"cross-source mismatch");
  }
  const [id,size,digest,member,bytes]=asset;
  check(record.status==="archived" && record.normalizer_version===2 &&
    record.normalized_files.length===1 && record.normalized_files[0]==="history/normalized/funds/"+a+".json.gz" &&
    record.raw_file==="history/raw/2026/"+cik+"/"+a+".txt.gz" &&
    record.release_asset_sha256===digest && record.sha256===member && record.raw_bytes===bytes &&
    record.release_asset_url.startsWith("https://github.com/cstrohwork/aibank/releases/download/sec-history-raw-") &&
    record.release_asset_url.endsWith("/sec-"+digest.slice(0,24)+".tar"),"archive binding");
  return {record,asset_id:id,asset_size:size,raw_verified:false,observed_feed_at:record.feed_observed_at??null};
}
// Cross-period presence is descriptive only. Never match by label, balance or position ordinal.
export function history(reports){
  const ids=[...new Set(reports.flatMap(r=>Object.keys(r.bySecurity)))].sort();
  const axis=ids.map(id=>[id,reports.map(r=>r.bySecurity[id]??[])]);
  const holds=[];
  for(let i=1;i<reports.length;i++){
    const left=reports[i-1],right=reports[i];
    for(const x of left.rows)for(const y of right.rows){
      if(x[1] && x[1]===y[1] && x[0]!==y[0] && !right.bySecurity[x[0]] && !left.bySecurity[y[0]])
        holds.push({prior:[x[6],x[7],x[0]],current:[y[6],y[7],y[0]],reason:"same_label_different_cusip"});
    }
  }
  return {axis,holds};
}
export function prepare(io){
  const reports=pins.map(p=>readReport(p,io));
  check(reports.map(r=>r.portfolio_date).join()==="2025-12-31,2026-03-31,2026-06-30,2026-09-30" &&
    reports.every(r=>r.reporter==="series:S000005306"),"periods");
  const scoped=[],counts=[];
  for(const [i,[,hash]] of catalogues.entries()){
    const catalogue=JSON.parse(verified(io,"catalogue/2026Q"+(i+1)+".json.gz",hash));
    const same=catalogue.filter(x=>x.cik===reports[0].registrant);
    const targets=same.filter(x=>x.form.startsWith("NPORT"));
    counts.push([catalogue.length,same.length,targets.length]);
    check(targets.length===1 && targets[0].accession===reports[i].accession,"revision census");
    scoped.push(targets[0]);
  }
  // Extract the four flat records from the exact pinned state without loading the entire object graph.
  const state=verified(io,"archive_state.json.gz",archive[1]);
  for(const [i,r] of reports.entries()){
    const key='"'+r.accession+'":', pos=state.indexOf(key);
    check(pos>=0 && state.lastIndexOf(key)===pos,"archive key");
    const start=pos+key.length, end=state.indexOf("}",start);
    const rec=JSON.parse(state.slice(start,end+1));
    r.archive=link(r,rec,scoped[i],assets[i]);
  }
  return {main,version:"116.1",domain:"fund",pins,catalogues,archive,counts,scoped,reports,
    ...history(reports),admitted:0,exportable:false};
}
