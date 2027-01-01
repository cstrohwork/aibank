// Offline firm-only change control. The previous manifest is a separate
// input. Reopen every selected normalized and mirror byte on the new tree.
import {prepare as slice} from "./firm_slice_scope123.mjs";
const source="34a97d47deabba2defe5aa3f491430592243a245",base="71ba223e828df2a3d28e26062c561056cfed5ee6";
const path="CapitalSignal/data/ownership_market/manifest.json";
const prior="69abeb4fad837fbf214fbd28db84eb92ceb90022281ce764884b7a5d8e70c51c";
const current="3edf8ece6e3f5c36029235da4cb6cce421b77328aec42d8dcb5feba0a406466c";
const cohort="f0f558ecb09b5bd9fa3945d00a6b739889246479b9caddbe3b8960696ea8ecbf";
const pins=[
 ["0001848237-26-000014","3ad179df056c79af437c73529666c3cf6f8c4a29","eee8369312323b529e8fb96aed52d7f0d4cd294fc400beaf4d0931e6e6e3e7e6","ed11a4a9eaea158b66ee782d378767cea33216ed66bda51006c0675a60ad858c"],
 ["0001193125-26-515837","22ce4a92e278683f651649b23c61203ec335bced","09b29ce76605e9bbd48c2d728d037c6fce047bcbdf5e5fe6dedd8c61d689d87a","2ff0f1750e6b58b1d1faaa1fd334e50735a9a989c1c031a58f2c0517ca0180ea"]
];
const ok=(v,msg)=>{if(!v)throw Error(msg);};
const line=x=>JSON.stringify(x)+"\n";
const period="2026-09-30",reporter="cik:0001848237";
function manifest(io,bytes,pin){
  ok(io.sha(bytes)===pin,"manifest");
  const m=JSON.parse(io.text(bytes)),a=m.assets["ownership-firm.parquet"];
  const {filing_count,position_rows,security_count,reporter_count}=m.published.firm;
  ok(m.report_period===period && m.schema_version===1 && a.rows===position_rows &&
    position_rows===m.outcomes_firm.published &&
    Object.values(m.outcomes_firm).reduce((s,v)=>s+v,0)===m.source_rows.firm,"accounting");
  return {pin,tag:m.tag,revision:m.source_revision,tree:m.source_tree,asset:a.sha256,
    filing_count,position_rows,security_count,reporter_count,selected:m.period_selected.firm,
    source_rows:m.source_rows.firm,outcomes:m.outcomes_firm,december:m.outside_period["firm:2026-12-31"]??0};
}

function valid(s) {
  if (!/^[0-9A-Z*@#]{8}[0-9]$/.test(s) || s==="000000000") return false;
  let sum=0;
  for (let i=0;i<8;i++) {
    const n="0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ*@#".indexOf(s[i])*(1+i%2);
    sum+=Math.floor(n/10)+n%10;
  }
  return (sum+Number(s[8]))%10===0;
}

export function reconcile(a,b){
  ok(a.pin===prior && b.pin===current && b.revision===base && a.asset!==b.asset,"generation");
  const delta={};
  for(const [key,n] of Object.entries({filing_count:1,position_rows:32,security_count:0,
    reporter_count:1,selected:1,source_rows:32,december:1})){
    delta[key]=b[key]-a[key];
    ok(delta[key]===n,"population drift");
  }
  for(const k of new Set([...Object.keys(a.outcomes),...Object.keys(b.outcomes)]))
    ok(b.outcomes[k]-a.outcomes[k]===(k==="published"?32:0),"outcome drift");
  return delta;
}

export function deny(rows){
  ok(Array.isArray(rows),"missing extract");
  for(const r of rows){
    ok(Array.isArray(r) && r.length===15 && Number.isSafeInteger(r[7]) && r[7]>0 &&
      /^\d{10}-\d{2}-\d{6}$/.test(r[6]) && /^cik:\d{10}$/.test(r[2]) && r[10]===period,"firm row");
    ok(r[2]!==reporter && !pins.some(x=>x[0]===r[6]),"quarantine");
  }
}

export function prepare(io){
  const old=io.previous(),before=manifest(io,old,prior),after=manifest(io,io.read(path),current);
  const delta=reconcile(before,after);
  const historical=slice({...io,read:p=>p===path?old:io.read(p)});
  ok(io.sha(line(historical))===cohort && !historical.private_bound,"previous slice");
  deny(historical.rows);
  const [d,outside]=pins.map(([accession,,packed,decoded])=>{
    const bytes=io.read("CapitalSignal/data/history/normalized/13f/"+accession+".json.gz");
    ok(io.sha(bytes)===packed,"gzip");
    const text=io.unpack(bytes);
    ok(io.sha(text)===decoded,"content");
    const doc=JSON.parse(text);
    ok(doc.accession===accession && doc.form==="13F-HR" && !doc.amendment_type &&
      doc.cik===doc.manager_cik && doc.manager_name && doc.filing_date==="2026-12-31" &&
      doc.value_unit==="USD" && !doc.accepted_at &&
      doc.source==="https://www.sec.gov/Archives/edgar/data/"+Number(doc.cik)+"/"+accession+".txt","source");
    return doc;
  });
  const none=outside.holdings[0];
  ok(outside.report_date==="2026-12-31" && outside.holdings.length===1 &&
    none.cusip==="000000000" && none.shares==="0" && none.value_usd===0,"outside");
  ok(d.report_date===period && "cik:"+d.manager_cik===reporter &&
    d.holdings.length===delta.position_rows,"candidate");
  const classes=new Map(historical.classes),overlap=[];
  const rows=d.holdings.map((h,i)=>{
    ok(valid(h.cusip) && h.class && h.issuer && h.share_type==="SH" && !h.put_call &&
      /^[1-9]\d*$/.test(h.shares) && Number.isSafeInteger(h.value_usd) && h.value_usd>0 &&
      h.value_thousands===h.value_usd,"literal");
    const id="cusip:"+h.cusip;
    for(const r of historical.rows.filter(t=>t[0]===id)){
      // Exact ratio of reported unit values. Never rescale either filing.
      const top=BigInt(r[5].split(".")[0])*BigInt(h.shares);
      const bottom=BigInt(r[4].split(".")[0])*BigInt(h.value_usd);
      ok(bottom>0n,"denominator");
      overlap.push([id,i+1,h.class,r[6],r[7],classes.get(r[6]+"/"+r[7]),String(top),String(bottom)]);
    }
    return [id,h.issuer,reporter,d.manager_name,h.shares+".000000000000",h.value_usd+".000000000000",
      d.accession,i+1,d.filing_date,d.source,period,null,null,null,null];
  });
  return {version:124,source,before,after,delta,pins,cohort,control_digest:historical.ordered.source[0],
    outside:{accession:outside.accession,report_date:outside.report_date,reason:"outside_period_placeholder"},
    exception:{accession:d.accession,rows,classes:d.holdings.map(h=>h.class),overlap,
      reason:"unit_identity_raw_role_and_clock_review",sha256:io.sha(rows.map(line).join("")),
      trade_date:null,position_effective_date:null},
    controls_carried:0,physical_membership_verified:false,private_bound:false,
    approved:false,admitted:0,host_checked:false};
}
