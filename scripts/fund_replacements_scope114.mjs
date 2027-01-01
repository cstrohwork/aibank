// Node 22+, read-only normalized N-PORT reconciliation. Root is pinned main.
// node tests/test_fund_replacements_scope114.mjs ROOT NEW_PRIVATE_OUTPUT
import {identity,decimal} from "./fund_series_scope113.mjs";
const main="f8818dc779d428e1a5ed5fbfef88380b3882a69d";
const pins=[
  [
    "0001193125-26-232031",
    "ff312b612b53b60f2e626b3deb7711641d2b8a8e",
    "0b3bb4b1d418071a2827e4afe3d2ac4d13b379789d00c1344ec2c998fb25b1b1",
    "d9c4fd1753c5804770c78d3c0a8128ee1bf131d2fea834bad9e28f75aad16af4",
    "S000061889",
    "2026-05-20",
    "NPORT-P",
    "c4a7d8f7b93cdb9417d25f84c18da9905621d4bd5fc9d04b82fe848760f80ccf"
  ],
  [
    "0001193125-26-370391",
    "1e021a72551dc868dbfd5fcdf6638596179c8728",
    "0fe95ca425dbc54427f6e6999570022782a6cfaa90e6e7f0e29bc7fb2fde7e66",
    "c4a7d8f7b93cdb9417d25f84c18da9905621d4bd5fc9d04b82fe848760f80ccf",
    "S000061889",
    "2026-08-27",
    "NPORT-P/A",
    "c4a7d8f7b93cdb9417d25f84c18da9905621d4bd5fc9d04b82fe848760f80ccf"
  ],
  [
    "0001193125-26-232045",
    "1f9c207422ebaaf8273acd3ee8d44012e9ff7a96",
    "5eb2786efd7a57a42e0c73267fd9b735f57523aeec039ef25b8726bc758f23e6",
    "2cf756baf760d5c3f92b277a479ba3c72360de4bad03e57b698abec4dbc9b710",
    "S000023758",
    "2026-05-20",
    "NPORT-P",
    "79fc4c9d622914df0c778dac3e8890c7a5e1b6abc07cc875b745884d6300e189"
  ],
  [
    "0001193125-26-370392",
    "0de48268ebc5d1c0d02148ef70f2f2445a84adeb",
    "404c235d2b34c4c21b815087d73871efbbbec4ed74dd073bcbed558049fbfbcd",
    "79fc4c9d622914df0c778dac3e8890c7a5e1b6abc07cc875b745884d6300e189",
    "S000023758",
    "2026-08-27",
    "NPORT-P/A",
    "79fc4c9d622914df0c778dac3e8890c7a5e1b6abc07cc875b745884d6300e189"
  ]
];

const check=(ok,reason)=>{if(!ok)throw Error(reason);};
const line=x=>JSON.stringify(x)+"\n";
function literal(k,v,ctx){
  if(typeof v!=="number" || !["balance","reported_value_usd"].includes(k)) return v;
  check(ctx?.source,"exact numeric token required");
  return ctx.source;
}
function read(io,pin) {
  const [a,,packed,decoded,series,day,form,dated]=pin;
  const bytes=io.read("CapitalSignal/data/history/normalized/funds/"+a+".json.gz");
  check(io.sha(bytes)===packed,"gzip pin");
  const raw=io.unpack(bytes);
  check(io.sha(raw)===decoded,"decoded pin");
  const d=JSON.parse(raw,literal);
  check(d.registrant_cik==="0000356476" && d.report_date==="2026-03-31" && d.accession===a
    && d.form===form && d.filing_date===day && day>d.report_date && !d.accepted_at
    && d.source==="https://www.sec.gov/Archives/edgar/data/356476/"+a+".txt","filing identity");
  check(d.series_id===series && d.fund_id===series && d.identity_basis==="sec_series_id"
    && d.fund_name.trim() && (d.reported_position_count??d.holdings.length)===d.holdings.length,"series");
  if(form==="NPORT-P/A") {
    const body=io.read("CapitalSignal/data/funds/"+series+"-"+d.report_date+".json");
    check(io.sha(body)===dated,"dated pin");
    const w=JSON.parse(io.text(body),literal);
    for(const k of ["accession","form","source","report_date","filing_date","registrant_cik",
      "series_id","fund_id","fund_name","holdings"]) check(line(d[k])===line(w[k]),"dated "+k);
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
  return {holdings:d.holdings,axis,report:{accession:a,series:reporter,registrant:d.registrant_cik,
    name:d.fund_name,revision:form==="NPORT-P"?"original":"replace",official_filed_on:day,
    portfolio_date:d.report_date,accepted_at:null,coverage:d.position_coverage||"unknown",
    rows,reject,bySecurity,source_rows:d.holdings.length,position_sha256:io.sha(rows.map(line).join(""))}};
}
export function compare(before,after,sha) {
  const x=before.report,y=after.report;
  check(x.series===y.series && x.registrant===y.registrant && x.portfolio_date===y.portfolio_date
    && x.revision==="original" && y.revision==="replace" && x.official_filed_on<y.official_filed_on
    && x.name===y.name && x.accession!==y.accession,"chain");
  // Ordinals compare the two serialized tables. Only unique identities can link positions.
  check(before.holdings.length===after.holdings.length,"ordinal denominator");
  const differences=[];
  for(const [i,h] of before.holdings.entries()){
    const g=after.holdings[i];
    const changes=[...new Set([...Object.keys(h),...Object.keys(g)])].filter(k=>line(h[k])!==line(g[k]));
    if(changes.length) differences.push({ordinal:i+1,changes,prior:h,current:g});
  }
  const events=[];
  for(const id of [...new Set([...Object.keys(x.bySecurity),...Object.keys(y.bySecurity)])].sort()){
    const left=before.axis[id]||[],right=after.axis[id]||[];
    const l=before.holdings[left[0]-1],r=after.holdings[right[0]-1];
    const keys=["issuer","isin","currency_code","asset_category","balance_units","balance_units_description"];
    let status="unresolved";
    if(left.length===1 && right.length===1 && x.bySecurity[id] && y.bySecurity[id] &&
       keys.every(k=>l[k]===r[k])) {
      status=decimal(l.balance)===decimal(r.balance) && decimal(l.reported_value_usd)===decimal(r.reported_value_usd)
        ?"unchanged":"amended";
    }
    events.push({security_id:id,prior:left,current:right,status,first_public_filed_on:null,
      latest_public_update_on:null,position_effective_date:null,trade_date:null});
  }
  return {original:x,replacement:y,events,differences,prior_table:sha(line(before.holdings)),
    current_table:sha(line(after.holdings)),holds:["raw_and_acceptance","revision_completeness","native_membership"]};
}
export function prepare(io){
  const [a,b,c,d]=pins.map(p=>read(io,p));
  return {version:"114.1",main,pins,domain:"fund",admitted:0,exportable:false,
    chains:[compare(a,b,io.sha),compare(c,d,io.sha)]};
}
