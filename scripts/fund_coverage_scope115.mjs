// Node 22+. Tests take the pinned checkout root and an exclusive private output path.
// Only retained normalized evidence. No completeness, trade or admission inference.
import {identity,decimal} from "./fund_series_scope113.mjs";
const main="ce9fa5a5673132a9163598b4c596c6399cac1b17";
// dated key, accession, normalized and dated Git blobs, packed/decoded/dated SHA256
const pins=[
 [
  "S000061889-2025-12-31.json",
  "0001193125-26-050253",
  "6b232b519ecbc62b2a86f3df7c22ed12ecd3500a",
  "f3cb848966cddf5f54798a04f9a2dfdb72f4a19f",
  "cdad1cb0e3fff09e7acc7c3560aa81426d80e22734a5e59587533bcc0957fd67",
  "dcf53286affbac34a8d3cb088beee14ac8a3e406eace2d1865145e7954742845",
  "d69c91f56ee4865470406a29565c4861bd7ec870d3c52c9fda0d3128ac4b8f3c"
 ],
 [
  "S000061889-2026-03-31.json",
  "0001193125-26-232031",
  "ff312b612b53b60f2e626b3deb7711641d2b8a8e",
  null,
  "0b3bb4b1d418071a2827e4afe3d2ac4d13b379789d00c1344ec2c998fb25b1b1",
  "d9c4fd1753c5804770c78d3c0a8128ee1bf131d2fea834bad9e28f75aad16af4",
  null
 ],
 [
  "S000061889-2026-03-31.json",
  "0001193125-26-370391",
  "1e021a72551dc868dbfd5fcdf6638596179c8728",
  "2463009c5fc852abcd50644e7361a430bcf496ba",
  "0fe95ca425dbc54427f6e6999570022782a6cfaa90e6e7f0e29bc7fb2fde7e66",
  "c4a7d8f7b93cdb9417d25f84c18da9905621d4bd5fc9d04b82fe848760f80ccf",
  "c4a7d8f7b93cdb9417d25f84c18da9905621d4bd5fc9d04b82fe848760f80ccf"
 ],
 [
  "S000061889-2026-06-30.json",
  "0001193125-26-358663",
  "f12f7d4359a0cfde0a609b7e26b652d766b23c3c",
  "dac18a0b29614be590823bffef80dca3aaa2d8b2",
  "7fd349a80b636f87fc319dcc2f2e57c854237611734c5877553a9ec523823aa6",
  "962966658334eb3b811e016a60bbd4af38d32a8a48c5aa9417ecf2eed0407831",
  "962966658334eb3b811e016a60bbd4af38d32a8a48c5aa9417ecf2eed0407831"
 ],
 [
  "S000061889-2026-09-30.json",
  "0001193125-26-466427",
  "d7f9bd95fc85730c2cdfb4cb188242044e83c582",
  "5c125ad8388b0b48ab3819280cf806353504f676",
  "2d8f14319be292df3b494bf3a7606b59ef274a58ee0e67eb884cf2d06c45350e",
  "f64a903deb15cec988b4099432012fbd9a00eb7a9b8065093771692e816e836a",
  "f64a903deb15cec988b4099432012fbd9a00eb7a9b8065093771692e816e836a"
 ],
 [
  "S000023758-2025-12-31.json",
  "0001193125-26-050261",
  "64c21a59bf3e03b26eb0ac965f7d3e731fbda65f",
  "f86c443258af35e02f9aa7f3e856699792fea384",
  "8e085f7a63617f027262c394ce5394506d251be70771a241b431b208e9f10864",
  "3baf378c8f61d005a5ddcc078bd6e3c83bc2d880f038e85d063f2cec00731ca3",
  "0c4f04335b68b86294342c92281f97792694bf4d3e0b419af72e4bec4507eca5"
 ],
 [
  "S000023758-2026-03-31.json",
  "0001193125-26-232045",
  "1f9c207422ebaaf8273acd3ee8d44012e9ff7a96",
  null,
  "5eb2786efd7a57a42e0c73267fd9b735f57523aeec039ef25b8726bc758f23e6",
  "2cf756baf760d5c3f92b277a479ba3c72360de4bad03e57b698abec4dbc9b710",
  null
 ],
 [
  "S000023758-2026-03-31.json",
  "0001193125-26-370392",
  "0de48268ebc5d1c0d02148ef70f2f2445a84adeb",
  "dd70d4ed6c77c4f0f6859c92a5f5e890fe6ba307",
  "404c235d2b34c4c21b815087d73871efbbbec4ed74dd073bcbed558049fbfbcd",
  "79fc4c9d622914df0c778dac3e8890c7a5e1b6abc07cc875b745884d6300e189",
  "79fc4c9d622914df0c778dac3e8890c7a5e1b6abc07cc875b745884d6300e189"
 ],
 [
  "S000023758-2026-06-30.json",
  "0001193125-26-358660",
  "b34b9873d617d5e77863f0073941698304deb698",
  "753d8ee29b9f7d6912fb32344db539473ed84683",
  "50bf3edcdc2f51a06e538f1ab3442800ca069c4e5e80c56de9b914f6aa431841",
  "52e5130347a42d6639aefebcd5e7442ce6fb8779ce15dd3815eccc738c71ca9d",
  "52e5130347a42d6639aefebcd5e7442ce6fb8779ce15dd3815eccc738c71ca9d"
 ],
 [
  "S000023758-2026-09-30.json",
  "0001193125-26-466442",
  "e07ddfb201e08a4bef48fc63a318a2e25f832757",
  "16a6d1533886d75f54836225c024faf686498ef4",
  "0f7eb48d711ea8ea54bc8e63ba35aa95fbe6b11e7c91f6084bb7d86294a1952c",
  "4fa996cd4ad3ba7bf4903c0872e5f5c1fcf4e7bbf3875ca1468ad72bc18c69f8",
  "4fa996cd4ad3ba7bf4903c0872e5f5c1fcf4e7bbf3875ca1468ad72bc18c69f8"
 ]
];
const check=(ok,reason)=>{if(!ok)throw Error(reason);};
const line=x=>JSON.stringify(x)+"\n";
function literal(k,v,ctx){
  if(typeof v!=="number" || !["balance","reported_value_usd","reported_percentage"].includes(k)) return v;
  check(ctx?.source,"exact numeric token required");
  return ctx.source;
}

function read(io,pin) {
  const [file,a,,,packed,decoded,dated]=pin,series=file.slice(0,10),end=file.slice(11,21);
  const bytes=io.read("CapitalSignal/data/history/normalized/funds/"+a+".json.gz");
  check(io.sha(bytes)===packed,"gzip pin");
  const raw=io.unpack(bytes);
  check(io.sha(raw)===decoded,"normalized pin");
  const d=JSON.parse(raw,literal),day=d.filing_date,form=d.form;
  const prefix="https://www.sec.gov/Archives/edgar/data/356476/";
  check(d.accession===a && d.registrant_cik==="0000356476" && d.source===prefix+a+".txt"
    && d.report_date===end && day>end && day<="2026-12-31" && !d.accepted_at
    && ["NPORT-P","NPORT-P/A"].includes(form),"filing");
  check(d.series_id===series && d.fund_id===series && d.identity_basis==="sec_series_id"
    && d.fund_name.trim() && (d.reported_position_count??d.holdings.length)===d.holdings.length,"series");
  let companion=null;
  if(dated) {
    const body=io.read("CapitalSignal/data/funds/"+file);
    check(io.sha(body)===dated,"dated pin");
    const w=JSON.parse(io.text(body),literal);
    for(const k of ["accession","report_date","filing_date","registrant_cik","fund_id","series_id","fund_name","holdings"])
      check(line(d[k])===line(w[k]),"dated "+k);
    check((!w.form||w.form===form) && [d.source,prefix+a.replaceAll("-","")+"/primary_doc.xml"].includes(w.source),"locator");
    companion={source:w.source,form:w.form??null,observed_at:w.public_observed_at??null,
      coverage:w.position_coverage??null,reported_count:w.reported_position_count??null};
  }
  const reporter="series:"+series,rows=[],reject=[],bySecurity={},axis={};
  for(const [i,h] of d.holdings.entries()){
    const id=identity(h.cusip);
    if(id) (axis[id]??=[]).push(i+1);
    let reason=!id?"unresolved_security_identifier":
      h.asset_category!=="EC" || h.balance_units!=="NS"?"ineligible_instrument":null;
    if(!reason){
      const q=decimal(h.balance),v=decimal(h.reported_value_usd);
      if(!q || !v || q.startsWith("-") || /^0\.0+$/.test(q) || v.startsWith("-"))
        reason="ineligible_quantity_or_value";
      else {
        rows.push([id,h.issuer,reporter,d.fund_name,q,v,a,i+1,day,d.source,d.report_date]);
        (bySecurity[id]??=[]).push(i+1);
      }
    }
    if(reason)reject.push([i+1,reason]);
  }

  const signs={negative:[],zero:[]};
  for (const [i,h] of d.holdings.entries()){
    const amount=decimal(h.reported_value_usd);
    if(amount?.startsWith("-")) signs.negative.push(i+1);
    if(amount==="0.000000000000000000") signs.zero.push(i+1);
  }
  return {holdings:d.holdings,axis,report:{reporter,registrant:d.registrant_cik,accession:a,
    portfolio_date:end,official_filed_on:day,form,source:d.source,name:d.fund_name,companion,
    reported_position_count:d.reported_position_count??null,position_coverage:d.position_coverage??null,
    source_rows:d.holdings.length,signs,rows,reject,bySecurity,accepted_at:null,first_public_filed_on:null,
    latest_public_update_on:null,trade_date:null,position_effective_date:null,revision:form==="NPORT-P"?"original":"replace",
    table_sha256:io.sha(line(d.holdings)),position_sha256:io.sha(rows.map(line).join("")),
    holds:["raw_coverage","acceptance","revision_census","native_membership"]}};
}
const attributes=["cusip","isin","issuer","asset_category","balance_units","balance_units_description","currency_code"];
export function compare(x,y){
  if(!x || !y) return {state:"unresolved",fields:[]};
  const fields=[...new Set([...Object.keys(x),...Object.keys(y)])].sort().filter(k=>line(x[k])!==line(y[k]));
  if(attributes.some(k=>!Object.hasOwn(x,k)||!Object.hasOwn(y,k)) || fields.some(k=>attributes.includes(k)))
    return {state:"identity_or_role_hold",fields};
  if(fields.some(k=>!["balance","reported_value_usd","reported_percentage"].includes(k)))
    return {state:"unclassified_hold",fields};
  if(["balance","reported_value_usd"].some(k=>decimal(x[k])===null || decimal(y[k])===null))
    return {state:"unresolved",fields};
  if(!fields.length) return {state:"unchanged",fields};
  if(fields.some(k=>k!=="reported_percentage" && decimal(x[k])!==decimal(y[k])))
    return {state:"amended",fields};
  return {state:"metadata_review",fields};
}
// Official-day observation boundary for these pins only. No intraday or admission claim.
export function asOf(reports,reporter,period,day){
  check(/^\d{4}-\d\d-\d\d$/.test(day) && Number.isFinite(Date.parse(day)) &&
    new Date(day).toISOString().slice(0,10)===day,"invalid observation date");
  const found=reports.filter(r=>r.reporter===reporter && r.portfolio_date===period && r.official_filed_on<=day);
  if(!found.length)return null;
  check(found[0].revision==="original" && found.every((r,i)=>!i ||
    (r.revision==="replace" && found[i-1].official_filed_on<r.official_filed_on)),"ambiguous revision");
  return found.at(-1).accession;
}
export function prepare(io){
  const hits=pins.map(p=>read(io,p)), reports=hits.map(h=>h.report);
  check(new Set(reports.map(r=>r.accession)).size===10,"accessions");
  const revisions=[],coverage=[];
  for(let i=0;i<10;i+=5){
    const group=reports.slice(i,i+5),reporter=group[0].reporter;
    check(group.every(r=>r.reporter===reporter && r.name===group[0].name)
      && group.map(r=>r.portfolio_date).join()==="2025-12-31,2026-03-31,2026-03-31,2026-06-30,2026-09-30"
      && group.map(r=>r.revision).join()==="original,original,replace,original,original","periods");
    const a=hits[i+1],b=hits[i+2],events=[],ordinalChanges=[];
    check(a.holdings.length===b.holdings.length && b.report.official_filed_on>a.report.official_filed_on,"pair");
    for(const [j,h] of a.holdings.entries()){
      const delta=compare(h,b.holdings[j]);
      if(delta.fields.length)ordinalChanges.push({ordinal:j+1,...delta,
        values:delta.fields.map(k=>[k,h[k],b.holdings[j][k]])});
    }
    for(const id of [...new Set([...Object.keys(a.report.bySecurity),...Object.keys(b.report.bySecurity)])].sort()){
      const prior=a.axis[id]||[],current=b.axis[id]||[];
      const linked=prior.length===1 && current.length===1 && a.report.bySecurity[id] && b.report.bySecurity[id];
      const delta=linked?compare(a.holdings[prior[0]-1],b.holdings[current[0]-1]):compare(null,null);
      events.push({id,prior,current,...delta,latest_public_update_on:null});
    }
    revisions.push({reporter,prior:a.report.accession,current:b.report.accession,events,ordinalChanges});
    const periods=[...new Set(group.map(r=>r.portfolio_date))];
    coverage.push({reporter,periods:periods.map(period=>({period,
      accessions:group.filter(r=>r.portfolio_date===period).map(r=>r.accession),
      observed:asOf(group,reporter,period,"2026-12-31")}))});
  }
  return {version:"115.1",main,pins,domain:"fund",reports,coverage,revisions,admitted:0,exportable:false};
}
