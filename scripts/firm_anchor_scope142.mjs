// Private comparison only. Supplied raw and physical evidence is attributed
// to #75. No host, approval, inferred trade dates or disclosure privileges.
import {createHash} from "node:crypto";
import {catalogue,screen} from "./firm_catalogue_scope136.mjs";
import {partition} from "./firm_residual_scope139.mjs";
import {role,collisions,sha,routes} from "./firm_identity_scope141.mjs";
export {sha,routes};
const revision="a04130c9c257e53f7e7fbf83d47bdc06dd0153a7";
const ok=(x,m)=>{if(!x)throw Error(m);};
const line=x=>JSON.stringify(x)+"\n";
const ascii=x=>JSON.stringify(x).replace(/[\x7f-\uffff]/g,c=>"\\u"+c.charCodeAt(0).toString(16).padStart(4,"0"));
const blob=b=>createHash("sha1").update("blob "+b.length+"\0").update(b).digest("hex");
const path=a=>"CapitalSignal/data/history/normalized/13f/"+a+".json.gz";
const period="2026-09-30",accession="0001172661-26-004864";
const columns="security_id reported_issuer reporter_id reporter_name quantity value_usd accession source_row filing_date source_url report_date native_currency position_first_public_filed_on position_latest_public_update_on sec_accepted_at".split(" ");
const exportPin="a28d37e7facbfdee57b256fe0e50a47cf0ae6e60e5fb690545ed74b75ec7ca04";
function decimal(x){
  const m=/^(\d+)(?:\.(\d{1,12}))?$/.exec(String(x));
  ok(m && (typeof x==="string" || Number.isSafeInteger(x)),"precision");
  return m[1]+"."+(m[2]??"").padEnd(12,"0");
}
function cell(x){
  let s=String(x??"");
  if(/^[=+@-]/.test(s.trimStart()))s="'"+s;
  return /[",\r\n]/.test(s)?'"'+s.replaceAll('"','""')+'"':s;
}
export function csv(rows){
  return [columns,...rows].map(r=>r.map(cell).join(",")+"\r\n").join("");
}
export function anchor(io,control,receipt){
  ok(sha(control)==="5197a8c43865da13a5213a23d22666a8ffba4638721618f3a7c1b0e99679da3c","control");
  ok(sha(receipt)==="3edaf2cd9afe700ea6977334042f7d517d8d31ada5fe6e2fee423c65e6c4ba4d","receipt");
  const raw=io.read("CapitalSignal/data/ownership_market/manifest.json");
  ok(blob(raw)==="591bc34d6d77e028f8f53551ae858cc09ebc0658","manifest");
  const manifest=JSON.parse(io.text(raw)),parquet=manifest.assets["ownership-firm.parquet"];
  const prior=JSON.parse(io.text(control)),f=prior.file,b=io.read(path(accession));
  const parent="fc7f8a29e7899437696274e2b7cb56582037c9dc5e992b535d3f6230ac253acb";
  const raw_sha256="598d3f34dd44ab51ba2694ed2573eacd968e00f63180779995b067bb0596cb7f";
  const shard="aab42f2b705f737bdedcf07f0eef3df2a76ba766328966ffe7645dc3081cb26f";
  ok([parquet.sha256,parent,shard,raw_sha256,exportPin,accession,f.blob,f.cik,"18:01:35 UTC"]
    .every(x=>io.text(receipt).includes(x)) && manifest.report_period===period &&
    manifest.as_of==="2027-01-01" && f.accession===accession && f.filing_date==="2026-11-05" &&
    sha(b)===f.packed && blob(b)===f.blob && !f.reasons.length,"source");
  const d=JSON.parse(io.unpack(b));
  const positions=prior.rows.map((r,j)=>{
    const h=d.holdings[j];
    ok(sha(JSON.stringify(h))===r.normalized_row_sha256 && r.source_row===j+1 &&
      r.reporter_id==="cik:"+d.manager_cik && r.security_id==="cusip:"+h.cusip &&
      r.accession===accession && d.report_date===period,"ordinal");
    const tuple=[r.security_id,h.issuer,r.reporter_id,d.manager_name,decimal(h.shares),
      decimal(h.value_usd),accession,j+1,d.filing_date,d.source,period];
    return {tuple,row_sha256:sha(ascii(tuple)),share_class:h.class,source_row_sha256:r.normalized_row_sha256};
  });
  positions.sort((a,b)=>a.tuple[0]<b.tuple[0]?-1:a.tuple[0]>b.tuple[0]?1:0);
  const rows=positions.map(r=>[...r.tuple,null,null,null,null]);
  ok(positions.length===249 && sha(csv(rows))===exportPin,"physical export");
  return {revision,domain:"firm",period,as_of:manifest.as_of,tag:manifest.tag,parquet,parent,
    source:"https://github.com/cstrohwork/aibank/issues/75#issuecomment-8306269698",
    receipt_sha256:sha(receipt),accession,normalized_sha256:f.packed,normalized_git:f.blob,
    reported_by_75:{shard,raw_sha256,accepted_utc:"2026-11-05T18:01:35Z",
      direct_filer:d.manager_cik,investment_discretion:"SOLE",other_manager:false},
    positions,columns,exportPin,authoritative_amendment_absence:false,raw_replayed_here:false,
    position_lineage_verified:false,trade_date:null,effective_date:null,approved:false,admitted:0};
}

const packetPin="19bab2d655e81b9d6cdce44d56bb49623728032cccf43466defc1c2a14884fa3";
const members="5b10435a2ae2678112c343472b969b3f31ceb56658a853810df358494eb00403";
const ledgerPin="9a3cecfcc2f6e82e8b0f7a8240b12e85c0450f220ff101aa0a6af8fc7576a693";
export function ledger(io){
  const {single}=partition(io,catalogue(io,4));
  const files=single.slice(480,736).map(([x],i)=>{
    const bytes=io.read(path(x.accession)),plain=io.unpack(bytes),d=JSON.parse(plain);
    ok(d.source===x.source && d.accession===x.accession && d.form===x.form && x.form==="13F-HR" &&
      d.value_unit==="USD" && d.holdings.length && !d.accepted_at,"source");
    const {signature,excluded}=screen(io,d),repeated=collisions(d.holdings,excluded),identity=role(x,d);
    const reasons=[];
    if(identity!=="literal")reasons.push("name_or_role_review");
    if(d.report_date!==period)reasons.push("wrong_portfolio");
    if(d.filing_date!==x.filing_date || d.report_date>d.filing_date)reasons.push("filing_clock");
    if(d.amendment_type!=="")reasons.push("amendment");
    if(repeated.length)reasons.push("repeated_id");
    if(excluded.length)reasons.push("line_exclusions");
    if(d.holdings.some(h=>!h.class?.trim() || !h.issuer?.trim()))reasons.push("label");
    ok(signature[0]+excluded.length===d.holdings.length,"partition");
    return {...x,rank:i+481,reporter_id:"cik:"+x.cik,manager_name:d.manager_name,observed_name:d.name,
      identity,portfolio:d.report_date,normalized_filed:d.filing_date,observed:d.feed_observed_at??null,
      sec_accepted_at:null,amendment:d.amendment_type,packed:sha(bytes),decoded:sha(plain),blob:blob(bytes),
      pre_exclusion:sha(d.holdings.map(line).join("")),count:d.holdings.length,signature,excluded,repeated,reasons};
  });
  ok(sha(JSON.stringify(files.map(f=>[f.accession,f.blob])))===members,"membership");
  const result={revision,period,domain:"firm",through:"2026-11-20",members,files,
    remaining:single.length-736,next:single[736][0].cik,approved:false,admitted:0};
  ok(sha(line(result))===ledgerPin,"ledger");
  return result;
}
export function checkPacket(p,l){
  ok(sha(line(p))===packetPin && sha(line(l))===ledgerPin,"pin");
  const excluded=new Set(l.files.filter(x=>x.reasons.length).map(x=>x.accession));
  const wanted=new Set(p.positions.map(r=>ascii([...r.tuple,null,null,null,null])));
  ok(wanted.size===249,"duplicate");
  return (route,rows)=>{
    ok(routes.includes(route) && Array.isArray(rows) && rows.length===wanted.size,"count");
    const seen=new Set();
    for(const r of rows){
      ok(Array.isArray(r) && !excluded.has(r[6]),"whole accession");
      ok(r[6]===accession,"outside scope");
      ok(r.length===15 && r.slice(11).every(x=>x===null),"unverified date or currency");
      const s=ascii(r);
      ok(wanted.has(s) && !seen.has(s),"mismatch");
      seen.add(s);
    }
    if(route==="export")ok(sha(csv(rows))===exportPin,"order");
  };
}
