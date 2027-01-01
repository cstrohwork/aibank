// Offline firm-only review. Scope124 pins both generations and the exception.
// A successful delta comparison is neither a raw role grant nor admission.
import {prepare as rebase} from "./firm_rebase_scope124.mjs";
import {prepare as controls} from "./firm_controls_scope119.mjs";
const main="9c40bcb6ffd736e12055588d165630b2cc83d05d";
const review={url:"https://github.com/cstrohwork/aibank/issues/75#issuecomment-8288490004",
  body_sha256:"3ca5e99f72d5fcdba4432d22317f73cdc2006bc30e9b600fc64fabe16cfd195b"};
const june="ceb44319ec1690f38536bd00fa248469325231e8b48dc514c0c6203e91255767";
const line=x=>JSON.stringify(x)+"\n";
const ok=(v,s)=>{if(!v)throw Error(s);};
const reporter="cik:0001848237",added="0001848237-26-000014";
const old="0001848237-26-000013",period="2026-09-30";
const key=t=>t[6]+"/"+t[7];
export const columns="lane security_id issuer_name reporter_id reporter_name shares value_usd accession source_row filing_date source_url report_period".split(" ");

// Constrained to two specific SEC witnesses. A timestamp from the lead's
// review is never substituted for a missing normalized position clock.
export function control(accession,cutoff){
  const [portfolio,accepted,filed]=accession===old?
    ["2026-06-30","2026-09-14T19:58:31-04:00","2026-09-15"]:
    [period,"2026-12-31T08:59:52-05:00","2026-12-31"];
  ok([old,added].includes(accession) && /^\d{4}-\d\d-\d\d$/.test(cutoff) &&
    Number.isFinite(Date.parse(cutoff)) && new Date(cutoff).toISOString().slice(0,10)===cutoff,"cutoff");
  const day=[filed,accepted.slice(0,10)].sort()[1];
  return {accession,portfolio,accepted,filed,day,in_day_scope:cutoff>=day,
    first_public:null,latest_position_update:null,trade_date:null,effective_date:null};
}
export function prepare(io){
  const p=rebase(io);
  ok(io.sha(line(p))==="c764018de36aa7913c7e875ca8dbfe89cb2ec218984c0dc0ad61cc0d3d202869","scope124");
  const prior=controls({...io,read:s=>s.endsWith("/manifest.json")?io.previous():io.read(s)});
  const rows=prior.ledger.slice(2).flatMap(f=>f.rows);
  ok(io.sha(rows.map(r=>line([...r,null,null,null,null])).join(""))===p.control_digest,"controls");
  const bytes=io.read("CapitalSignal/data/13f/0001848237-2026-06-30.json");
  ok(io.sha(bytes)===june,"June source");
  const d=JSON.parse(io.text(bytes)),j=control(old,"2026-12-31"),s=control(added,"2026-12-31");
  ok(d.accession===old && d.form==="13F-HR" && !d.amendment_type &&
    "cik:"+d.manager_cik===reporter && d.report_date===j.portfolio &&
    d.filing_date===j.filed && d.value_unit==="USD" && d.holdings.length===278 &&
    d.source_filings.length===1 && d.source_filings[0]===d.source,"June original");
  const exceptions=p.exception.rows.map(t=>t.slice(0,11));
  const match=new Map(exceptions.map(t=>[t[0],t]));
  const overlap=[],previous=d.holdings.map((h,i)=>{
    ok(h.share_type==="SH" && !h.put_call && /^\d+$/.test(h.shares) && Number.isSafeInteger(h.value_usd)
      && h.value_usd>=0 && h.class && h.issuer,"literal");
    const id="cusip:"+h.cusip,t=match.get(id);
    if(t)overlap.push([id,i+1,t[7],h.class,p.exception.classes[t[7]-1]]);
    return [id,i+1,h.issuer,h.class,h.shares,h.value_usd];
  });
  return {version:125,main,review,before:p.before,after:p.after,controls:rows,exceptions,
    june:{sha256:june,source:d.source,clock:j,rows:previous,role:"four_otr_unbound"},
    september:{clock:s,role:"sole_cited",hold:"literal_unit_and_lineage"},overlap,
    membership_verified:false,admitted:0,approved:false,host_checked:false};
}

function ordered(a,b){
  for(const i of [0,2,6,7])if(a[i]!==b[i])return a[i]<b[i];
  return false;
}
// Stream in the exact build_ownership_market.py Parquet order. Compare all
// common rows, including non-control securities. One bit per source ordinal.
export function scan(io,p,next){
  const wanted=new Map(p.controls.map(t=>[key(t),line(t)]));
  const special=new Map(p.exceptions.map(t=>[key(t),line(t)]));
  const managers=new Set(p.controls.map(t=>t[2])),filings=new Set(p.controls.map(t=>t[6]));
  const reporters=new Set(),ledger=new Map(),common=io.hasher();
  let last=null,rows=0,securities=0;
  function push(t){
    ok(Array.isArray(t) && t.length===11 && t[10]===period &&
      /^cusip:[A-Z0-9*@#]{9}$/.test(t[0]) && /^cik:\d{10}$/.test(t[2]) &&
      /^\d{10}-\d{2}-\d{6}$/.test(t[6]) && Number.isSafeInteger(t[7]) && t[7]>0 &&
      t[7]<=1000000 && t.every((v,i)=>i===7 || typeof v==="string" && v.length),"firm tuple");
    ok(!last || ordered(last,t),"order");
    if(!last || t[0]!==last[0])securities++;
    last=t;rows++;reporters.add(t[2]);
    const id=key(t),bytes=line(t);
    if(t[6]===added || t[2]===reporter){
      ok(next && special.get(id)===bytes,"exception identity");special.delete(id);
    }else{
      if(managers.has(t[2]) || filings.has(t[6])){
        ok(wanted.get(id)===bytes,"control identity");wanted.delete(id);
      }
      common.update(bytes);
    }
    const [a,n]=[t[6],t[7]];
    if(!ledger.has(a))ledger.set(a,{reporter:t[2],filed:t[8],source:t[9],seen:[],hash:io.hasher(),count:0});
    const entry=ledger.get(a),block=n>>>5,bit=1<<(n&31);
    ok(entry.reporter===t[2] && entry.filed===t[8] && entry.source===t[9],"accession drift");
    ok(!(entry.seen[block]&bit),"duplicate ordinal");
    entry.seen[block]|=bit;entry.count++;entry.hash.update(bytes);
  }
  function finish(){
    ok(!wanted.size && (!next || !special.size),"incomplete");
    const entries=[...ledger].map(([accession,e])=>[accession,e.reporter,e.filed,e.source,e.count,e.hash.digest("hex")]);
    return {rows,securities,reporters:reporters.size,common:common.digest("hex"),entries};
  }
  return {push,finish};
}
export function compare(p,a,b){
  for(const [x,m] of [[a,p.before],[b,p.after]]){
    ok(x.rows===m.position_rows && x.securities===m.security_count &&
      x.reporters===m.reporter_count && x.entries.length===m.filing_count,"physical count");
  }
  ok(a.common===b.common && b.rows-a.rows===32 && b.entries.length-a.entries.length===1 &&
    line(b.entries.filter(x=>x[0]!==added))===line(a.entries),"common population");
  return {pre_exclusion:b.entries,common:a.common,quarantine:added,admitted:0,approved:false,host_checked:false};
}
