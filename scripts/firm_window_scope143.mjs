// Private, firm-only input for #75. No approval generation or database.
import {createHash} from "node:crypto";
import {catalogue,screen} from "./firm_catalogue_scope136.mjs";
import {partition} from "./firm_residual_scope139.mjs";
import {role,collisions} from "./firm_identity_scope141.mjs";
import {sha,checkPacket,routes} from "./firm_anchor_scope142.mjs";
export {sha,routes};
const revision="231941831ce224e607bc0b91dc59d4bd23f008b3",period="2026-09-30",horizon="2027-01-01";
const legal="0000813933",target="0001172661-26-004864",wrong="0002085853-26-001226";
const source="https://github.com/cstrohwork/aibank/issues/75#issuecomment-8307352771";
const receipt="fc3d3eabeac4e6b2a2011e345ddbd87ccbf3c32994d80656c362b0b61f0b34b8";
const official="3a14156979f712be1976240e91248c5bb251009111361057acdcf82dba1b5028";
const windowPin="cd9c9c1ceb81563f8d43ea7faa537818cd7a18b791719aaf39a6340fe099422d";
const privatePin="4e117a43fc0ec3b28e46ff3223d4aa7e402aa99cc30d4cb6e664fb88dc0ad562";
const membership="643a7b901613805d922cd807d7d88e9c22b303e46950f29a1268678033b499c8",ledgerPin="ddc73224159b52867720b75ee73ca8f6a4fa09acc489bec1f3e6a24cec91622a";
const requireThat=(x,m)=>{if(!x)throw Error(m);};
const line=x=>JSON.stringify(x)+"\n";
const blob=b=>createHash("sha1").update("blob "+b.length+"\0").update(b).digest("hex");
const path=a=>"CapitalSignal/data/history/normalized/13f/"+a+".json.gz";

// The archive owner supplies both files out of band. A digest match is
// not a reviewer decision. Do not treat an omitted file as an empty index.
export function retained(index,packet){
  if(index==null && packet==null)return {status:"awaiting_exact_bytes",approved:false};
  requireThat(index?.length===25336 && sha(index)===official,"official bytes");
  requireThat(packet?.length===72292 && sha(packet)===privatePin,"private bytes");
  const doc=JSON.parse(index.toString("utf8")),r=doc.filings.recent;
  requireThat(String(doc.cik).padStart(10,"0")===legal && doc.filings.files.length===0 &&
    ["filingDate","reportDate","accessionNumber","acceptanceDateTime"].every(k=>r[k].length===r.form.length) &&
    r.filingDate.every(d=>/^\d{4}-\d\d-\d\d$/.test(d)) && r.filingDate.some(d=>d<period),"index coverage");
  const indices=r.form.flatMap((form,j)=>form.startsWith("13F-") &&
    r.filingDate[j]>=period && r.filingDate[j]<=horizon?[j]:[]);
  const [i]=indices;
  requireThat(indices.length===1 && r.form[i]==="13F-HR" && r.accessionNumber[i]===target &&
    r.filingDate[i]==="2026-11-05" && r.reportDate[i]===period &&
    Date.parse(r.acceptanceDateTime[i])===Date.parse("2026-11-05T18:01:35Z"),"revision scope");
  return {status:"pinned_index_and_packet_digest_only",index_ordinal:i+1,approved:false};
}

function normalized(io,a){
  const bytes=io.read(path(a)),plain=io.unpack(bytes),doc=JSON.parse(plain);
  requireThat(doc.accession===a && doc.value_unit==="USD" && doc.form==="13F-HR" &&
    doc.holdings.length>0 && !doc.accepted_at,"normalized filing");
  return {doc,pins:{blob:blob(bytes),packed:sha(bytes),decoded:sha(plain)}};
}

export function bridge(io,p,l,body){
  const check=checkPacket(p,l);
  const paragraph=body.split(/\r?\n/).filter(s=>s.startsWith("**Separate firm.**"));
  requireThat(paragraph.length===1 && sha(paragraph[0])===receipt &&
    [official,privatePin,windowPin,p.parent,target,legal].every(s=>paragraph[0].includes(s)),"receipt");
  const a=normalized(io,target),d=normalized(io,wrong),f=l.files.find(x=>x.accession===wrong);
  requireThat(a.pins.packed===p.normalized_sha256 && a.pins.blob===p.normalized_git &&
    a.doc.manager_cik===legal && a.doc.report_date===period && p.as_of===horizon &&
    d.pins.packed===f.packed && d.pins.blob===f.blob && f.reasons.includes("wrong_portfolio") &&
    d.doc.report_date==="2025-09-30" && d.doc.filing_date==="2026-10-19","basis");
  const rows=p.positions.map(r=>[...r.tuple,null,null,null,null]);
  for(const route of routes)check(route,rows);
  const keys=p.positions.map(({tuple:t,row_sha256,source_row_sha256})=>{
    requireThat(sha(JSON.stringify(a.doc.holdings[t[7]-1]))===source_row_sha256 &&
      t[2]==="cik:"+legal && t[8]==="2026-11-05" && t[10]===period,"source key");
    return {accession:target,source_row:t[7],row_sha256,source_row_sha256,
      reporter_id:t[2],security_id:t[0],revision:"original",portfolio:t[10],filing_date:t[8],
      reported_by_75:{first_public_filed_on:t[8],latest_public_update_on:t[8],
        accepted_utc:p.reported_by_75.accepted_utc,through:horizon},
      effective_date:null,trade_date:null};
  });
  const negative=d.doc.holdings.map((h,i)=>({accession:wrong,source_row:i+1,
    reporter_id:f.reporter_id,security_id:"cusip:"+h.cusip,portfolio:f.portfolio,
    filing_date:f.filing_date,reported:h,source_row_sha256:sha(JSON.stringify(h))}));
  return {revision,domain:"firm",period,horizon,source,receipt,official,windowPin,privatePin,
    parent:p.parent,normalized:a.pins,raw_sha256:p.reported_by_75.raw_sha256,keys,denied:d.pins,negative,
    position_lineage_verified:false,approved:false,admitted:0,exportable:false};
}

// Add new singleton ranks without redispatching or reading fund records.
export function ledger(io){
  const {single}=partition(io,catalogue(io,4));
  const files=single.slice(736,992).map(([x],j)=>{
    const {doc:d,pins}=normalized(io,x.accession);
    requireThat(d.source===x.source && x.form===d.form,"locator");
    const {signature,excluded}=screen(io,d),identity=role(x,d);
    const repeated=collisions(d.holdings,excluded),reasons=[];
    if(identity!=="literal")reasons.push("name_or_role_review");
    if(d.report_date!==period)reasons.push("wrong_portfolio");
    if(d.filing_date!==x.filing_date || d.report_date>d.filing_date)reasons.push("filing_clock");
    if(d.amendment_type!=="")reasons.push("amendment");
    if(repeated.length)reasons.push("repeated_id");
    if(excluded.length)reasons.push("line_exclusions");
    if(d.holdings.some(h=>!h.class?.trim() || !h.issuer?.trim()))reasons.push("label");
    requireThat(signature[0]+excluded.length===d.holdings.length,"lines");
    return {...x,...pins,rank:j+737,reporter_id:"cik:"+x.cik,manager_name:d.manager_name,
      observed_name:d.name,identity,portfolio:d.report_date,normalized_filed:d.filing_date,
      observed:d.feed_observed_at??null,sec_accepted_at:null,amendment:d.amendment_type,
      pre_exclusion:sha(d.holdings.map(line).join("")),count:d.holdings.length,signature,excluded,repeated,reasons};
  });
  requireThat(sha(JSON.stringify(files.map(x=>[x.accession,x.blob])))===membership,"membership");
  const result={revision,period,domain:"firm",through:"2026-11-20",membership,files,
    remaining:single.length-992,next:single[992][0].cik,approved:false,admitted:0};
  requireThat(sha(line(result))===ledgerPin,"ledger");
  return result;
}

// Apply pre-exclusion holds before checking the fixed Anchor allowlist.
// Unseen ordinals and rows with otherwise valid identities are also denied.
export function checker(p,l,current){
  const check=checkPacket(p,l);
  requireThat(sha(line(current))===ledgerPin,"ledger");
  const held=new Set(current.files.filter(x=>x.reasons.length).map(x=>x.accession));
  return (route,rows)=>{
    for(const row of rows)requireThat(!held.has(row[6]),"whole accession");
    check(route,rows);
  };
}
