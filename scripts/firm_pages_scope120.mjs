// Firm only. Offline adapter for #735 at 8847cadee87140ff12f94fad92dd1a3b7e6da30f.
// No HTTP, credentials, SQL, or release path. Read private captures only.
// Each pair has {request, json, csv}. Responses contain {status,headers,body}
// with lowercase response header names and unmodified UTF-8 text. Do not
// include request headers, authorization information, or cookies.
import {prepare as previous,bindClocks} from "./firm_controls_scope119.mjs";
const main="9195483e0a1868791cd845f9487589acbc6e644d",period="2026-09-30";
const pin="d234238c8b79af84b40751ca0727bd1e9586f0441e8edf6727e502b81c949c59";
export const columns=["security_id","reported_issuer","reporter_id","reporter_name","quantity","value_usd","accession","source_row","filing_date","source_url","report_date","native_currency","position_first_public_filed_on","position_latest_public_update_on","sec_accepted_at"];
const demand=(ok,why)=>{if(!ok)throw Error(why);};
const line=x=>JSON.stringify(x)+"\n";
const key=t=>t[6]+"/"+t[7];
const same=(a,b)=>line(a)===line(b);
const shape=(o,names)=>o && same(Object.keys(o).sort(),names.slice().sort());
const sha=x=>typeof x==="string" && /^[a-f0-9]{64}$/.test(x);
const order=(a,b)=>a===b?0:a<b?-1:1;
const digest=(io,rows)=>io.sha(rows.map(line).join(""));
function scopeKey(s){
  demand(typeof s==="string" && s!=="cusip:000000000","firm identifier");
  if(/^cusip:[A-Z0-9]{9}$/.test(s))return 0;
  demand(/^cik:[0-9]{10}$/.test(s),"firm scope");
  return 2;
}
// Exact unpadded urlsafe encoding of the reader's compact ASCII boundary.
export function continuation(s,t,db){
  const i=scopeKey(s);
  const raw=JSON.stringify(["firm",db,columns[i],s,period,t[2-i],t[6],t[7]]);
  const alphabet="ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_";
  let bits=0,b=0,result="";
  for(const c of raw){
    demand(c.charCodeAt(0)<128,"cursor character");
    b=(b<<8)|c.charCodeAt(0);bits+=8;
    while(bits>=6){bits-=6;result+=alphabet[(b>>>bits)&63];}
  }
  return bits?result+alphabet[(b<<(6-bits))&63]:result;
}
// Compare the exact CSV bytes rendered from the full JSON tuple. Never
// reverse a spreadsheet safety prefix or coerce a decimal through Number.
export function csv(rows){
  function cell(v,i){
    if(v===null)return "";
    let s=String(v);
    if(/^[=+@-]/.test(s.trimStart()) && !([4,5].includes(i) && /^-?[0-9]+(?:\.[0-9]+)?$/.test(s)))s="'"+s;
    return /[",\r\n]/.test(s)?'"'+s.replaceAll('"','""')+'"':s;
  }
  return columns.join(",")+"\r\n"+rows.map(r=>r.map(cell).join(",")+"\r\n").join("");
}
function header(response,type){
  const h=response.headers;
  demand(response.status===200 && h["content-type"]===type && h["cache-control"]==="no-store" &&
    typeof response.body==="string" && String(unescape(encodeURIComponent(response.body)).length)===h["content-length"],"response");
  return h;
}
function tuple(o){
  demand(shape(o,columns),"15 columns");
  const t=columns.map(k=>o[k]);
  demand(scopeKey(t[0])===0 && scopeKey(t[2])===2 && /^\d{10}-\d{2}-\d{6}$/.test(t[6]) &&
    Number.isSafeInteger(t[7]) && t[7]>0 && t[10]===period && t[11]===null &&
    [1,3,4,5,8,9].every(i=>typeof t[i]==="string" && t[i].length) &&
    t.slice(12).every(v=>v===null || typeof v==="string" && v.length>0),"firm row");
  return t;
}
export function pages(s,batch,ready){
  const i=scopeKey(s),db=ready.database_sha256,rows=[];
  demand(Array.isArray(batch) && batch.length>0,"missing scope");
  let cursor=null,last=null;
  const seen=new Set();
  for(const [n,p] of batch.entries()){
    const {request:r,json:j,csv:c}=p;
    const selector=i?"reporter":"cusip";
    demand(shape(r,["lane","period","database_sha256","limit",selector,...(n?["cursor"]:[])]) &&
      r[selector]===(i?s:s.slice(6)) && r.lane==="firm" && r.period===period && r.database_sha256===db &&
      (!n || r.cursor===cursor) && Number.isInteger(r.limit) && r.limit>=1 && r.limit<=250,"request");
    header(j,"application/json");
    const h=header(c,"text/csv; charset=utf-8"),body=JSON.parse(j.body);
    demand(shape(body,["lane","report_date","generation","database_sha256","positions","next"]) &&
      body.generation===ready.generation && body.report_date===period && body.lane==="firm" &&
      body.database_sha256===db && h["x-ownership-database-sha256"]===db,"generation");
    const part=body.positions.map(tuple);
    demand(part.length<=r.limit && (!n || part.length>0),"page size");
    for(const t of part){
      demand(t[i]===s,"out of scope");
      if(last)demand((order(last[2-i],t[2-i]) || order(last[6],t[6]) || order(last[7],t[7]))<0,"page order");
      demand(!seen.has(key(t)),"duplicate ordinal");
      seen.add(key(t));last=t;rows.push(t);
    }
    demand(csv(part)===c.body,"CSV body");
    if(n+1<batch.length)demand(part.length===r.limit,"short nonterminal page");
    cursor=n+1===batch.length?null:continuation(s,last,db);
    demand((!cursor || part.length===r.limit) && body.next===cursor &&
      (cursor?h["x-ownership-next-cursor"]===cursor:!("x-ownership-next-cursor" in h)),"continuation");
  }
  return rows;
}
export function prepare(io){
  const p=previous(io);
  demand(io.sha(line(p))===pin,"scope119");
  const rows=p.ledger.flatMap(x=>x.rows);
  const scopes=[...new Set(rows.flatMap(t=>[t[0],t[2]]))].sort();
  scopes.forEach(scopeKey);
  return {version:120,main,reader:"8847cadee87140ff12f94fad92dd1a3b7e6da30f",scope119:pin,market:p.manifest,
    columns,scopes,ledger:p.ledger,blocked:p.blocked,clock_dependency:p.transition,
    approved:false,host_checked:false,admitted:0};
}

// The physical source index is a separate proof. Read all rows for any of
// the four reporters OR accessions, with native currency and clocks, in
// source-key order. Compare each axis to that same source population.
export function compare(p,phase,source,byReporter,bySecurity,clocks){
  demand(["before","filtered","inverse"].includes(phase),"phase");
  const active=phase==="filtered",expected=new Map(),issuers=new Set();
  for(const f of p.ledger){
    issuers.add(f.reporter);
    if(active && p.blocked.includes(f.accession))continue;
    for(const t of f.rows){
      const ext=p.blocked.includes(t[6])?[null,null,null,null]:clocks.get(key(t));
      demand(ext?.length===4 && ext[0]===null && ext[2]===null,"clock binding");
      expected.set(key(t),[...t,...ext]);
    }
  }
  const accessions=new Set(p.ledger.map(f=>f.accession));
  demand(source.length===expected.size && expected.size===(active?98:4227),"source count");
  for(const [i,rows] of [source,byReporter,bySecurity].entries()){
    const seen=new Set();
    let last;
    for(const t of rows){
      if(active)demand(!p.blocked.includes(t[6]),"denied accession");
      if(i===2 && !accessions.has(t[6]) && !issuers.has(t[2]))continue;
      const k=key(t);
      demand(!seen.has(k) && same(expected.get(k),t),"native tuple");
      if(!i && last)demand((order(last[6],t[6]) || order(last[7],t[7]))<0,"source order");
      seen.add(k);last=t;
    }
    demand(seen.size===expected.size,"axis coverage");
  }
  return expected.size;
}
// Offline integration entry. An independent reviewer supplies the manifest
// pin separately from the capture set. No self-approval or provider access.
// read(phase,"ready") => {destination,phase,ready,source}.
// read(phase,scope) => {destination,phase,scope,pairs}.
// The manifest binds each raw envelope plus the complete ordered 15-column
// rows for every scope from an independently measured physical checkpoint.
export function verify(io,read,trustBytes,trustedDigest,transition){
  demand(sha(trustedDigest) && io.sha(trustBytes)===trustedDigest,"trust pin");
  const trust=JSON.parse(io.text(trustBytes)),p=prepare(io);
  const bound=bindClocks(io,previous(io),transition);
  const clocks=new Map(bound.map(({row:r})=>[key(r),[null,r[12],r[13],r[14]]]));
  const receipts=[];
  for(const phase of ["before","filtered","inverse"]){
    const a=trust[phase];
    function capture(s,pin){
      const raw=read(phase,s);
      demand(sha(pin) && io.sha(raw)===pin,"capture hash");
      const doc=JSON.parse(io.text(raw));
      demand(doc.phase===phase && doc.destination===trust.destination && sha(trust.destination),"destination");
      return doc;
    }
    const {ready,source}=capture("ready",a.capture);
    header(ready,"application/json");
    const r=JSON.parse(ready.body);
    demand(r.status==="ready" && r.lane==="firm" && r.report_date===period && typeof r.generation==="string" && r.generation.trim() &&
      r.generation===a.generation && r.database_sha256===a.database_sha256 && sha(r.database_sha256) &&
      Number.isSafeInteger(r.position_rows) && r.position_rows===a.position_rows && r.position_rows>=source.length &&
      digest(io,source)===a.source_sha256 && a.market===p.market,"physical checkpoint");
    demand(shape(a.scopes,p.scopes),"scope set");
    const reporter=[],security=[],ids=new Set(p.ledger.map(f=>f.reporter));
    const filings=new Set(p.ledger.map(f=>f.accession)),securityKeys=new Set();
    for(const s of p.scopes){
      const m=a.scopes[s],doc=capture(s,m.capture);
      demand(doc.scope===s,"scope binding");
      const rows=pages(s,doc.pairs,r);
      demand(m.count===rows.length && rows.length<=r.position_rows &&
        m.sha256===digest(io,rows),"physical scope");
      if(phase==="inverse"){
        const first=trust.before.scopes[s];
        demand(m.count===first.count && m.sha256===first.sha256,"scope inverse");
      }
      for(const t of rows){
        if(scopeKey(s)===2)reporter.push(t);
        else {
          demand(!securityKeys.has(key(t)),"multiple securities for one source row");
          securityKeys.add(key(t));
          if(ids.has(t[2]) || filings.has(t[6]))security.push(t);
        }
      }
    }
    demand(securityKeys.size<=r.position_rows,"issuer population");
    const matched=compare(p,phase,source,reporter,security,clocks);
    receipts.push({phase,matched,scope_count:p.scopes.length,source_sha256:a.source_sha256,
      database_sha256:r.database_sha256,generation:r.generation,position_rows:r.position_rows});
  }
  for(const k of ["database_sha256","generation","position_rows","source_sha256"]){
    demand(trust.before[k]===trust.inverse[k],"inverse");
    if(k==="database_sha256" || k==="generation")demand(trust.before[k]!==trust.filtered[k],"unchanged");
  }
  return {receipts,trust_sha256:trustedDigest,approved:false,admitted:0,host_checked:false};
}
