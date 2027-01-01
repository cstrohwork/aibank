// Node 22+ private offline replay. No archive mutation, no SEC or native reads.
// Normalized pin order: accession, Git blob, compressed SHA256, plain SHA256.
const main="e067de5281f094c74c9e72b628dcc16900a7a3b7",cik="0001822480";
const pins=[
  [
    "0001420506-26-000459",
    "6639cc2ad99a8171370d0c521007f3eaf852ae56",
    "506d2ead439493eed21678d42a70c64ebfa77b3e7bdce19fa9888ba4e91d3ce1",
    "060484398db26df6fe8b4938d666f04d58425712fe4b990f6dc900994c59572b"
  ],
  [
    "0001420506-26-001020",
    "11f928912cffd61ee810882cbad4c21e33de7ab0",
    "a20637fa06c564f8c758d960038a8d6096fca4ccf653b1474f90ee6288b7ed56",
    "7e6e9bf32300aa929b52ed729513ee4894bf73bcd33c4755e7f3dfd82994bf94"
  ],
  [
    "0001420506-26-001063",
    "ccde944fb64e5d92acd00d4dc30011efdfce5ed1",
    "d0630515eb8339e8a63ac01e7b3f0ef73d9bb6249f529c0afe0cecc84a23831e",
    "91fddd6386544769439a075d3640bf89109dda396e1c678b9904cb0707d1d60c"
  ],
  [
    "0001420506-26-001655",
    "ae2704b748b15d65d6b1ded381e3a9c3b3349b80",
    "720c071cb9ddf99bc3f27081d01cabcfafc062720d305522dcfb9ab307ac4caa",
    "0838bac2f3e5b8d2f07e02bc330ac5cf9b9fd84cc7f969a2e84f721982553ceb"
  ],
  [
    "0001420506-26-002731",
    "1b8d24813b648a099248da6fcb985a6c623ad3cc",
    "75b40816837f9cdbd2cb2f923c831748f19094038a42c973b52a422c45076123",
    "e72fcccb4124ebdf6d40a03816564d7329505299229f37864d7550bc2635d114"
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
// GitHub retained asset ID, size, shard digest, expected submission digest and bytes.
const assets=[
  [
    780802094,
    18104320,
    "450029b7f0cd30896e1e4744d65c94be7af18b7ad619f624ff8918e2eff90597",
    "de6edad6ef9f9a30f6b3eb93084bf3db7bda3265916ac195908f61c092d13538",
    6287
  ],
  [
    983200363,
    4321280,
    "667d307f3eb264135ef42235fbd328b148e3f6f16f658fc9910c6367b3e22734",
    "70784b3b201b01f1465a8507faf30cd0f1fbdffd9de98e06280ab266aa0eb632",
    6300
  ],
  [
    983200363,
    4321280,
    "667d307f3eb264135ef42235fbd328b148e3f6f16f658fc9910c6367b3e22734",
    "390158da967bb46b2bdfb78ab80c3e26741f7e0ca3934d87c6e58e81f0d8a025",
    6478
  ],
  [
    743482786,
    11714560,
    "1163099b981cfd197d9937aff79ac99431c21d8fbc168929da3a363337ca86ae",
    "1c6d348644b21541d8433f04846af2fad516aa44dc89f917553280ab02bd4cce",
    6264
  ],
  [
    754931403,
    29009920,
    "d91991d043595e2d736476f90047219a2e2b27e805d93c84a722f29fe91fc5ae",
    "db34ea73881b907b92bbf7c18d21180c000d62650ff7299ea8567aa20fa754f9",
    7096
  ]
];
// SEC SGML observations in #75, corroborated separately. Never treat the filing agent as manager.
const witnesses=[8280431424,8280702748];
const headers={
  "0001420506-26-001020":["20260515080623","2026-05-15T12:06:23Z"],
  "0001420506-26-001063":["20260515102803","2026-05-15T14:28:03Z"]
};
const requireThat=(ok,reason)=>{if(!ok)throw Error(reason);};
const line=x=>JSON.stringify(x)+"\n";
function valid(s) {
  if (!/^[0-9A-Z*@#]{8}[0-9]$/.test(s) || s==="000000000") return false;
  let sum=0;
  for (let i=0;i<8;i++) {
    const n="0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ*@#".indexOf(s[i])*(1+i%2);
    sum+=Math.floor(n/10)+n%10;
  }
  return (sum+Number(s[8]))%10===0;
}

function project(d,h,n) {
  const s=(h.cusip||"").trim().toUpperCase();
  requireThat(/^\d+$/.test(h.shares) && Number.isSafeInteger(h.value_usd),"amount");
  const reason=!valid(s)?"unresolved_security_identifier":
    h.share_type!=="SH" || h.put_call?"ineligible_instrument":
    BigInt(h.shares)===0n || h.value_usd<0?"ineligible_quantity_or_value":null;
  const key="cusip:"+s;
  const tuple=[key,h.issuer,"cik:"+d.manager_cik,d.manager_name,
    BigInt(h.shares).toString()+".000000000000",h.value_usd+".000000000000",
    d.accession,n,d.filing_date,d.source,d.report_date];
  return {reason,key,tuple,title:h.class,issuer:h.issuer};
}


export function clock(header,utc){
  const parts=new Intl.DateTimeFormat("en-US",{timeZone:"America/New_York",year:"numeric",month:"2-digit",
    day:"2-digit",hourCycle:"h23",hour:"2-digit",minute:"2-digit",second:"2-digit"});
  function local(ms){
    const p=Object.fromEntries(parts.formatToParts(ms).map(z=>[z.type,z.value]));
    return [p.year,p.month,p.day,p.hour,p.minute,p.second].join("");
  }
  const ms=Date.parse(utc);
  requireThat(/^\d{14}$/.test(header) && Number.isFinite(ms) && local(ms)===header &&
    local(ms-3600000)!==header && local(ms+3600000)!==header,"clock");
  return {header,utc,epoch_us:String(BigInt(ms)*1000n),witnesses};
}
function read(io,path,digest){
  const b=io.read("CapitalSignal/data/history/"+path);
  requireThat(io.sha(b)===digest,"compressed pin");
  return io.unpack(b);
}
function version(io,i,cat,record){
  const [a,,packed,plain]=pins[i], [id,size,hash,member,count]=assets[i];
  const path="normalized/13f/"+a+".json.gz";
  const raw=read(io,path,packed);
  requireThat(io.sha(raw)===plain,"normalized pin");
  const d=JSON.parse(raw),day=d.filing_date,period=d.report_date;
  const source="https://www.sec.gov/Archives/edgar/data/1822480/"+a+".txt";
  for(const x of [cat,record,d])
    requireThat(x && x.accession===a && x.cik===cik && x.form===d.form &&
      x.filing_date===day && x.source===source,"filing binding");
  requireThat(d.manager_cik===cik && d.manager_name==="Anabranch Capital Management, LP" && !d.accepted_at &&
    day>period && day<="2026-12-31" && d.value_unit==="USD" && d.legacy_value_thousands_field_contains==="USD","identity");
  requireThat(record.raw_file==="history/raw/2026/"+cik+"/"+a+".txt.gz" && record.sha256===member &&
    record.raw_bytes===count && record.release_asset_sha256===hash && record.normalizer_version===2 &&
    record.release_asset_url.endsWith("/sec-"+hash.slice(0,24)+".tar") && record.status==="archived" &&
    record.normalized_files.join()==="history/"+path,"asset binding");
  const original=d.form==="13F-HR" && !d.amendment_type;
  requireThat(original || d.form==="13F-HR/A" && d.amendment_type==="RESTATEMENT","revision");
  const rows=[],reject=[],reverse={},classes=[];
  for(const [j,h] of d.holdings.entries()){
    const n=j+1,x=project(d,h,n);
    requireThat(h.value_usd===h.value_thousands && h.class && h.issuer,"amount or title");
    if(x.reason){reject.push([n,x.reason]);continue;}
    rows.push(x.tuple);
    (reverse[x.key]??=[]).push(n);
    classes.push([n,h.class,h.share_type,h.put_call]);
  }
  const accepted=headers[a]?clock(...headers[a]):null;
  if(accepted)requireThat(day==="2026-05-15" && period==="2026-03-31" && rows.length===5 &&
    d.holdings.reduce((s,h)=>s+h.value_usd,0)===114881942,"cover");
  return {accession:a,portfolio_date:period,official_filed_on:day,form:d.form,revision:original?"original":"replace",
    accepted,feed_observed_at:d.feed_observed_at??null,source,source_rows:d.holdings.length,rows,classes,reject,reverse,
    archive:{record,id,size,member_verified:false},fingerprint:io.sha(line([rows,classes,reject])),
    holds:["raw_member","manager_scope","native_membership",...(accepted?["same_day_lineage"]:["missing_acceptance"])]};
}
// Optional #137 handoff gate on the plain retained submission only. No raw bytes are emitted.
export function checkMember(r,bytes,io){
  const pin=assets[pins.findIndex(p=>p[0]===r.accession)];
  requireThat(pin && bytes.length===pin[4] && io.sha(bytes)===pin[3],"member digest");
  const header=io.text(bytes).split(/<DOCUMENT>/i,1)[0];
  function one(re){
    const matches=[...header.matchAll(re)];
    requireThat(matches.length===1,"header cardinality");
    return matches[0][1];
  }
  requireThat(one(/^ACCESSION NUMBER:[ \t]*(\S+)/gm)===r.accession &&
    one(/^CONFORMED SUBMISSION TYPE:[ \t]*(\S+)/gm)===r.form &&
    one(/^CONFORMED PERIOD OF REPORT:[ \t]*(\S+)/gm)===r.portfolio_date.replaceAll("-","") &&
    one(/^FILED AS OF DATE:[ \t]*(\S+)/gm)===r.official_filed_on.replaceAll("-",""),"member header");
  const stamp=one(/<ACCEPTANCE-DATETIME>[ \t]*(\d{14})(?=[\r\n<])/g);
  requireThat(!r.accepted || stamp===r.accepted.header,"witness mismatch");
  return {accession:r.accession,header:stamp,member_sha256:pin[3],admitted:0};
}
// Acceptance-based day selection, not a public dissemination or transaction timestamp.
export function known(reports,period,cutoff){
  requireThat(/^\d{4}-\d\d-\d\d$/.test(cutoff) && Number.isFinite(Date.parse(cutoff)) &&
    new Date(cutoff).toISOString().slice(0,10)===cutoff,"invalid cutoff");
  const group=reports.filter(r=>r.portfolio_date===period && r.official_filed_on<=cutoff);
  if(!group.length)return null;
  requireThat(group.every(r=>r.accepted),"missing acceptance");
  for(const r of group)requireThat(clock(r.accepted.header,r.accepted.utc).epoch_us===r.accepted.epoch_us,"instant");
  const visible=group.filter(r=>r.accepted.header.slice(0,8)<=cutoff.replaceAll("-",""))
    .sort((a,b)=>Date.parse(a.accepted.utc)-Date.parse(b.accepted.utc));
  if(!visible.length)return null;
  requireThat(visible.every((r,i)=>i? r.revision==="replace" &&
    Date.parse(r.accepted.utc)>Date.parse(visible[i-1].accepted.utc):r.revision==="original"),"ambiguous order");
  return visible.at(-1).accession;
}
export function events(original,replacement){
  requireThat(original.portfolio_date===replacement.portfolio_date && original.revision==="original" &&
    replacement.revision==="replace" && original.official_filed_on===replacement.official_filed_on &&
    known([original,replacement],original.portfolio_date,replacement.official_filed_on)===replacement.accession &&
    !original.reject.length && !replacement.reject.length,"pair");
  function index(r){
    const m=new Map();
    for(const row of r.rows){
      const n=row[7],title=r.classes.find(x=>x[0]===n);
      requireThat(title && !m.has(row[0]),"ambiguous security");
      m.set(row[0],{ref:[r.accession,n],basis:[row[1],row[2],...title.slice(1)],amount:[row[4],row[5]]});
    }
    return m;
  }
  const left=index(original),right=index(replacement);
  return [...new Set([...left.keys(),...right.keys()])].sort().map(id=>{
    const x=left.get(id),y=right.get(id);
    const state=!x?"new":!y?"removed":line(x.basis)!==line(y.basis)?"identity_hold":
      line(x.amount)===line(y.amount)?"unchanged":"amended";
    return {id,state,prior:x?.ref??null,current:y?.ref??null,hold:"same_day_lineage",
      initial_public_filing_date:null,first_public_filing_date:null,last_position_update_filing_date:null,
      position_effective_date:null,trade_date:null};
  });
}
export function prepare(io){
  const filings=[],counts=[];
  for(const [i,[,sha]] of catalogues.entries()){
    const cat=JSON.parse(read(io,"catalogue/2026Q"+(i+1)+".json.gz",sha));
    const hits=cat.filter(x=>x.cik===cik && x.form.startsWith("13F"));
    counts.push([cat.length,hits.length]);
    filings.push(...hits);
  }
  requireThat(filings.map(x=>x.accession).sort().join()===pins.map(x=>x[0]).join(),"census");
  const ledger=read(io,"archive_state.json.gz",archive[1]);
  const reports=pins.map(([a],i)=>{
    // These five exact flat state entries have no nested objects.
    const key='"'+a+'":',pos=ledger.indexOf(key);
    requireThat(pos>=0 && ledger.lastIndexOf(key)===pos,"ledger key");
    const start=pos+key.length,record=JSON.parse(ledger.slice(start,ledger.indexOf("}",start)+1));
    return version(io,i,filings.find(x=>x.accession===a),record);
  });
  requireThat(reports.map(r=>r.portfolio_date).join()==="2025-12-31,2026-03-31,2026-03-31,2026-06-30,2026-09-30"
    && reports.map(r=>r.revision).join()==="original,original,replace,original,original","portfolio census");
  const changes=events(reports[1],reports[2]);
  return {main,pins,catalogues,archive,counts,domain:"firm",version:"117.1",reporter:"cik:"+cik,reports,changes,
    as_of_may15:known(reports,"2026-03-31","2026-05-15"),admitted:0,exportable:false};
}
