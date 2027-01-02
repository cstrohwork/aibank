// Firm 13F only. Private normalized comparison, never an admission manifest.
import {createHash} from "node:crypto";
import {catalogue,screen} from "./firm_catalogue_scope136.mjs";
import {classify} from "./firm_chains_scope138.mjs";
import {partition} from "./firm_residual_scope139.mjs";

const revision="f49df45ea0f3b185ffc9fd8b2da00d6789a374a1";
const period="2026-09-30";
const membership="0390d7194520ad0cb135bee8b54690b219eae307f5c830168b50202d79a56a52";
const receipt="09f52b49dea667964b788dbef38198f68618f4b7ac7999e0960c227b7c10b854";
const requireThat=(v,m)=>{if(!v)throw Error(m);};
export const sha=b=>createHash("sha256").update(b).digest("hex");
const blob=b=>createHash("sha1").update("blob "+b.length+"\0").update(b).digest("hex");
const root="CapitalSignal/data/history/";
const recovery="https://github.com/cstrohwork/aibank/issues/75#issuecomment-8304198277";
const evidence="67a7209e98ecebc336588a42fb98e373a12601dbab374efc3d27c8fbbb29ec6f";

// Parse only this retained comment. Source owner has verified the filing-detail
// pages. We have no original acceptance headers and must not repair the feed.
export function observations(body){
  requireThat(sha(body)===evidence,"changed Recovery evidence");
  const clocks=new Map();
  for(const [,a,url,et,utc,cik] of body.split("Other four report Sep30.")[0].matchAll(
    /\[\w+ (\d{10}-\d{2}-\d{6})\]\(([^)]+)\) (08:\d\d:\d\d) \/(13:\d\d:\d\d)Z, CIK(\d+)/g)){
    const accepted_et="2026-11-13T"+et+"-05:00",accepted_utc="2026-11-13T"+utc+"Z";
    requireThat(!clocks.has(cik) && Date.parse(accepted_et)===Date.parse(accepted_utc) &&
      url==="https://www.sec.gov/Archives/edgar/data/"+cik+"/"+a.replaceAll("-","")+"/"+a+"-index.htm","clock");
    clocks.set(cik.padStart(10,"0"),{accession:a,url,filing_date:"2026-11-12",
      portfolio:cik==="2008738"?"2025-12-31":period,accepted_et,accepted_utc,raw_header_verified:false});
  }
  requireThat(clocks.size===5,"clock denominator");
  return clocks;
}

function read(io,x,clock){
  const bytes=io.read(root+"normalized/13f/"+x.accession+".json.gz");
  const json=io.unpack(bytes),d=JSON.parse(json);
  requireThat(d.cik===x.cik && d.manager_cik===x.cik && d.accession===x.accession &&
    d.form===x.form && d.form==="13F-HR" && d.amendment_type==="" && d.source===x.source &&
    d.value_unit==="USD" && !d.accepted_at && d.holdings.length>0 &&
    d.report_date<=x.filing_date && x.filing_date<="2026-11-20","source");
  const observed=d.feed_observed_at??null;
  if(clock) requireThat(clock.accession===x.accession && clock.portfolio===d.report_date &&
    clock.filing_date===x.filing_date && d.filing_date===clock.accepted_et.slice(0,10) &&
    observed?.startsWith("2026-11-13T13:26:05.") && Date.parse(observed)>Date.parse(clock.accepted_utc),"clock mismatch");
  const {signature,excluded}=screen(io,d);
  const count=d.holdings.length,ids=d.holdings.map(h=>h.cusip?.trim().toUpperCase());
  requireThat(count===signature[0]+excluded.length,"line partition");
  const file={...x,reporter_id:"cik:"+x.cik,portfolio:d.report_date,normalized_filed:d.filing_date,
    observed,index_evidence:clock??null,sec_accepted_at:null,amendment:d.amendment_type,
    blob:blob(bytes),packed:sha(bytes),decoded:sha(json),count,signature,excluded,
    repeated_ids:count-new Set(ids).size,missing_class:d.holdings.filter(h=>!h.class?.trim()).length};
  return {file,holdings:d.holdings};
}

export function prepare(io,body){
  const clocks=observations(body);
  const {residual,single}=partition(io,catalogue(io,4));
  const prior=residual.filter(g=>clocks.has(g[0].cik)),fresh=single.slice(96,224);
  requireThat(prior.length===5 && prior.every(g=>g.length===2) && fresh.length===128,"coverage");
  const rows=[],pins=[];
  const chains=[...prior,...fresh].map((group,i)=>{
    const cik=group[0].cik,clock=clocks.get(cik);
    const opened=group.map(x=>read(io,x,x.accession===clock?.accession?clock:null));
    const files=opened.map(t=>t.file);
    for(const f of files)pins.push([f.accession,f.blob]);
    const {reasons,review}=classify(files);
    if(clock){
      requireThat(files.filter(f=>f.index_evidence).length===1 && reasons.includes("filed_conflict"),"lost conflict");
      reasons.push("index_clocks_distinct_raw_pending");
    }
    if(files.some(f=>f.portfolio!==period))reasons.push("outside_period");
    if(files.some(f=>f.excluded.length))reasons.push("line_exclusions");
    if(files.some(f=>f.repeated_ids))reasons.push("repeated_security");
    if(files.some(f=>f.missing_class))reasons.push("class_missing");
    if(!reasons.length){
      const [{file:f,holdings}]=opened;
      requireThat(!clock && files.length===1 && review.length===1 && review[0]===f.accession,"scope");
      holdings.forEach((reported,j)=>rows.push({accession:f.accession,source_row:j+1,reporter_id:f.reporter_id,
        security_id:"cusip:"+reported.cusip.trim().toUpperCase(),reported,
        normalized_row_sha256:sha(JSON.stringify(reported)),status:"original",portfolio:period,
        filing_date:f.filing_date,sec_accepted_at:null,first_public_filed_on:null,
        latest_public_update_on:null,effective_date:null,trade_date:null}));
    }
    return {cik,singleton_rank:clock?null:i-prior.length+97,files,reasons,
      comparison_only:!reasons.length,deny:reasons.length?files.map(f=>f.accession):[]};
  });
  requireThat(sha(JSON.stringify(pins))===membership,"source membership");
  const packet={revision,domain:"firm",period,through:"2026-11-20",membership,recovery,evidence,
    prior_members:10,new_members:128,remaining:single.length-224,next:single[224][0].cik,
    chains,rows,complete_horizon:false,position_lineage_verified:false,raw_verified:false,
    approved:false,admitted:0,exportable:false};
  requireThat(sha(JSON.stringify(packet)+"\n")===receipt,"receipt");
  return packet;
}

export const routes=Object.freeze(["source","by_reporter","by_security","export"]);
export const key=r=>[r.accession,r.source_row,r.reporter_id,r.security_id,sha(JSON.stringify(r))];
// Private all-page oracle. Match full rows, including dates. Freeze the
// expected multiset before accepting any caller-supplied comparison.
export function guard(packet){
  requireThat(sha(JSON.stringify(packet)+"\n")===receipt,"receipt");
  const deny=new Set(packet.chains.flatMap(g=>g.deny));
  const want=new Set(packet.rows.map(r=>JSON.stringify(key(r))));
  requireThat(want.size===packet.rows.length && want.size>0,"expected");
  function check(route,actual){
      requireThat(routes.includes(route),"route");
      const seen=new Set();
      requireThat(Array.isArray(actual) && actual.length===want.size,"count");
      for(const tuple of actual){
        requireThat(Array.isArray(tuple) && !deny.has(tuple[0]),"whole accession");
        const s=JSON.stringify(tuple);
        requireThat(want.has(s) && !seen.has(s),"row mismatch");
        seen.add(s);
      }
  }
  function compare(views){
    for(const route of routes)check(route,views[route]);
    return {matched:want.size,admitted:0,approved:false};
  }
  return {check,compare};
}
