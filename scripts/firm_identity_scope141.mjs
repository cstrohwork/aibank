// Private firm-only comparison. Nothing here approves a release or infers
// a disclosure date, a raw filing role or a trade.
import {createHash} from "node:crypto";
import {catalogue,screen} from "./firm_catalogue_scope136.mjs";
import {classify} from "./firm_chains_scope138.mjs";
import {partition} from "./firm_residual_scope139.mjs";
import {sha,key,routes} from "./firm_clocks_scope140.mjs";
export {sha,key,routes};
const revision="073d08d5fad51316d9d4748cd7bda829df152a94",period="2026-09-30";
const membership="5b3f67a037e44dcefec5c4ea0b4293191a9abdedd8022b852b8efe24eb2bcead";
const receipt="34be3f39b5a764ac8e04e865793c1da2715263770a0e25dda6b5efcb18d060dd";
const ok=(x,m)=>{if(!x)throw Error(m);};
const path=a=>"CapitalSignal/data/history/normalized/13f/"+a+".json.gz";
const blob=b=>createHash("sha1").update("blob "+b.length+"\0").update(b).digest("hex");
const id=h=>String(h.cusip??"").trim().toUpperCase();
const line=v=>JSON.stringify(v)+"\n";
const anchor=["67066G104","49271V100","037833100","78409V104"];

// Exact wrappers are kept as evidence, never used to infer a new identity.
export function role(x,d){
  if(x.cik!==d.cik || x.cik!==d.manager_cik || d.accession!==x.accession ||
    !d.manager_name?.trim() || x.name!==d.manager_name)return "review";
  if(d.name===x.name)return "literal";
  return d.name==="13F-HR - "+x.name+" ("+x.cik+") (Filer)"?"feed_wrapper":"review";
}

// Partition before exclusions. Keep the actual ordinals, including excluded
// legs. Repeated instruments never net or disappear through filtering.
export function collisions(holdings,excluded){
  const rejected=new Map(excluded),groups=new Map();
  holdings.forEach((h,j)=>{
    const k=id(h);
    if(!groups.has(k))groups.set(k,[]);
    groups.get(k).push(j+1);
  });
  const repeats=[];
  for(const [cusip,ordinals] of groups)if(ordinals.length>1){
    const legs=ordinals.map(n=>holdings[n-1]);
    const retained=ordinals.filter(n=>!rejected.has(n));
    const changes=["issuer","class","share_type","put_call"].filter(k=>
      new Set(legs.map(h=>h[k])).size>1);
    repeats.push({cusip,ordinals,retained,changes,masked:retained.length<2,
      equal_rows:new Set(legs.map(line)).size<legs.length});
  }
  return repeats;
}

function inspect(io,x,rank){
  const b=io.read(path(x.accession)),s=io.unpack(b),d=JSON.parse(s);
  ok(x.form==="13F-HR" && x.form===d.form && x.accession===d.accession &&
    x.source===d.source && d.value_unit==="USD" && !d.accepted_at && d.holdings.length,"filing");
  const {signature,excluded}=screen(io,d),count=d.holdings.length;
  ok(signature[0]+excluded.length===count,"partition");
  const identity=role(x,d),repeated=collisions(d.holdings,excluded);
  const f={...x,rank,reporter_id:"cik:"+x.cik,manager_cik:d.manager_cik,
    observed_name:d.name,manager_name:d.manager_name,identity,portfolio:d.report_date,
    normalized_filed:d.filing_date,observed:d.feed_observed_at??null,
    amendment:d.amendment_type,sec_accepted_at:null,blob:blob(b),packed:sha(b),decoded:sha(s),
    count,pre_exclusion:sha(d.holdings.map(line).join("")),signature,excluded,repeated};
  const {reasons}=classify([f]);
  if(identity!=="literal")reasons.push("name_or_role_review");
  if(d.amendment_type!=="" || d.report_date!==period || d.report_date>d.filing_date ||
    x.filing_date>"2026-11-20")reasons.push("revision_or_period");
  if(d.holdings.some(h=>!h.class?.trim() || !h.issuer?.trim()))reasons.push("missing_label");
  if(excluded.length)reasons.push("line_exclusions");
  if(repeated.length)reasons.push("repeated_id");
  const records=reasons.length?[]:d.holdings.map((reported,j)=>({
    accession:x.accession,source_row:j+1,reporter_id:f.reporter_id,
    security_id:"cusip:"+id(reported),reported,normalized_row_sha256:sha(JSON.stringify(reported)),
    portfolio:period,status:"original",filing_date:x.filing_date,sec_accepted_at:null,
    first_public_filed_on:null,latest_public_update_on:null,effective_date:null,trade_date:null
  }));
  return {entry:{...f,reasons},records};
}

export function build(io){
  const {single}=partition(io,catalogue(io,4));
  const files=[],rows=[];
  for(const [j,[x]] of single.slice(224,480).entries()){
    const {entry,records}=inspect(io,x,j+225);
    files.push(entry);
    for(const r of records)rows.push(r);
  }
  ok(sha(JSON.stringify(files.map(f=>[f.accession,f.blob])))===membership,"membership");
  const deny=files.filter(f=>f.reasons.length).map(f=>f.accession);
  const packet={revision,membership,period,domain:"firm",through:"2026-11-20",
    remaining:single.length-480,next:single[480][0].cik,files,deny,rows,admitted:0,
    raw_verified:false,position_lineage_verified:false,complete_horizon:false,approved:false,exportable:false};
  ok(sha(line(packet))===receipt,"receipt");
  return packet;
}

// Smallest literal control carrying all four common-stock anchors. Reporter
// identity comes from the filing, never from the accession prefix.
export function slice(p){
  ok(sha(line(p))===receipt,"receipt");
  const byAccession=Object.groupBy(p.rows,r=>r.accession);
  const rows=Object.values(byAccession).filter(set=>anchor.every(c=>set.some(r=>
    r.security_id==="cusip:"+c && r.reported.class==="COM"))).sort((a,b)=>a.length-b.length)[0];
  const file=p.files.find(f=>f.accession===rows[0].accession);
  ok(!file.reasons.length && file.count===rows.length && file.signature[0]===rows.length &&
    sha(rows.map(r=>line(r.reported)).join(""))===file.pre_exclusion,"incomplete");
  return {revision,period,domain:"firm",file,rows,approved:false,admitted:0,exportable:false};
}

export function oracle(p){
  const part=slice(p),a=part.file.accession,expected=new Set(part.rows.map(r=>JSON.stringify(key(r))));
  ok(expected.size===part.rows.length,"duplicate");
  const deny=new Set(p.deny);
  function check(route,tuples){
    ok(routes.includes(route) && Array.isArray(tuples),"route");
    const seen=new Set();
    for(const t of tuples){
      ok(Array.isArray(t) && !deny.has(t[0]),"denied accession");
      ok(t[0]===a,"outside slice");
      const k=JSON.stringify(t);
      ok(expected.has(k) && !seen.has(k),"membership");
      seen.add(k);
    }
    ok(seen.size===expected.size,"omitted");
  }
  return views=>{
    for(const r of routes)check(r,views[r]);
    return {count:expected.size,admitted:0};
  };
}
