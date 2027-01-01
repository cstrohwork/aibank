// Firm only. Offline #75 revision controls, never a source of clock grants.
// Source report days are explicit. The four acceptance instants are from
// the release owner's SEC cover review, not normalized or raw member fields.
import {prepare as prior,audit} from "./firm_preexclusion_scope118.mjs";
const source="6bbe81a26c3b6acbcc1dbb1bdb26c36f0ae3bda8",period="2026-09-30";
const witness={url:"https://github.com/cstrohwork/aibank/issues/75#issuecomment-8286080120",
  body_sha256:"bd26eba843cabe9a1e42bc1eb91cd6c595432a57f8b4498a42098b0ab92beaa7"};
const covers=[
 ["0001046192-26-000015","2026-11-13T13:01:18-05:00",1785,61098083],
 ["0001046192-26-000018","2026-11-27T10:10:56-05:00",806,8531520],
 ["0001728681-26-000008","2026-10-26T09:02:09-04:00",69,916962],
 ["0001728681-26-000009","2026-12-01T13:01:41-05:00",93,1729788]
];
const ok=(x,msg)=>{if(!x)throw Error(msg);};
const line=t=>JSON.stringify(t)+"\n";
const digest=(io,x)=>io.sha(x.map(line).join(""));
const pilots=["037833100","49271V100","67066G104","78409V104","65290E101"];
const day=x=>typeof x==="string" && /^\d{4}-\d\d-\d\d$/.test(x) &&
  Number.isFinite(Date.parse(x)) && new Date(x).toISOString().slice(0,10)===x;

// Same day convention as #121. A known-through day is not an intraday cutoff.
export function knowledge(filed,accepted){
  ok(day(filed),"filing day");
  if(accepted===null)return null;
  ok(/^2026-\d\d-\d\dT(?:[01]\d|2[0-3]):[0-5]\d:[0-5]\d-0[45]:00$/.test(accepted) &&
    day(accepted.slice(0,10)),"acceptance");
  // Restricted to this Sep30 review's October through December mid-day covers.
  const date=accepted.slice(0,10);
  ok(date>period && date!=="2026-11-01" &&
    accepted.endsWith(date<"2026-11-01"?"-04:00":"-05:00"),"offset");
  return filed>date?filed:date;
}
export function asOf(chain,cutoff){
  ok(day(cutoff),"cutoff");
  const [a,b]=chain;
  ok(chain.length===2 && a.reporter===b.reporter && a.portfolio===period && b.portfolio===period &&
    a.revision==="original" && ["add","replace"].includes(b.revision) &&
    a.accession!==b.accession && a.day<b.day,"chain");
  const x=knowledge(a.day,a.cited),y=knowledge(b.day,b.cited);
  ok(x && y && x<y && Date.parse(a.cited)<Date.parse(b.cited),"order unresolved");
  if(cutoff<x)return [];
  if(cutoff<y)return [a];
  return b.revision==="add"?[a,b]:[b];
}

function filing(f,i){
  const [accession,cited,count,total]=covers[i];
  ok(f.accession===accession && f.lines.length===count &&
    f.lines.reduce((n,r)=>n+BigInt(r.tuple[5].split(".")[0]),0n)===BigInt(total) &&
    f.day===cited.slice(0,10) && f.acceptance===null,"cover");
  const rows=f.lines.map(({tuple:t,title,tuple_sha256},j)=>{
    ok(t[6]===accession && t[7]===j+1 && t[2]===f.reporter && t[8]===f.day && t[10]===period,"ordinal");
    // Scope118 already required SH and empty put_call. A title can still
    // contradict the structured instrument fields. Never infer a correction.
    const conflict=/\b(?:CALL|PUT)\b/i.test(title+" "+t[1]);
    return {tuple:t,title,tuple_sha256,issue:conflict?"option_text_on_plain_share":
      i<2?"combination_attribution":"class_and_value_review",
      accepted_at:null,first_public_filed_on:null,latest_public_update_on:null,
      trade_date:null,position_effective_date:null};
  });
  return {accession,reporter:f.reporter,revision:f.revision,portfolio:f.portfolio,day:f.day,
    source:f.source,cited,knowledge_day:knowledge(f.day,cited),rows};
}
function snapshot(io,chain,cutoff){
  const active=asOf(chain,cutoff);
  const rows=active.flatMap(f=>f.rows.map(x=>x.tuple));
  const bySecurity=rows.slice().sort((a,b)=>a[0]===b[0]?a[6]===b[6]?a[7]-b[7]:a[6]<b[6]?-1:1:a[0]<b[0]?-1:1);
  const pilot=pilots.map(id=>[id,bySecurity.filter(t=>t[0]==="cusip:"+id).map(t=>t.slice(6,8))]);
  return {cutoff,active:active.map(x=>x.accession),absent:chain.filter(x=>!active.includes(x)).map(x=>x.accession),
    count:rows.length,source_sha256:digest(io,rows),security_sha256:digest(io,bySecurity),pilot};
}
export function prepare(io){
  const market=io.read("CapitalSignal/data/ownership_market/manifest.json");
  ok(io.sha(market)==="69abeb4fad837fbf214fbd28db84eb92ceb90022281ce764884b7a5d8e70c51c","market");
  const p=prior(io);
  ok(io.sha(line(p))==="1d7e2ce90b3103bac6811d4447a4b843247d8fa853b92d24734204cc14c0d11f","scope118");
  const reports=p.reports.slice(2).map(filing),chains=[];
  for(const i of [0,2]){
    const pair=reports.slice(i,i+2),[a,b]=pair;
    const pre=d=>new Date(Date.parse(d)-86400000).toISOString().slice(0,10);
    const cuts=[pre(a.day),a.day,pre(b.day),b.day,"2026-12-31"].map(day=>snapshot(io,pair,day));
    const events=p.controls[i/2].events.map(e=>{
      const rows=[...e.before.map(j=>a.rows[j-1]),...e.after.map(j=>b.rows[j-1])];
      ok(rows.every(x=>x.tuple[0]===e.id),"event membership");
      const ambiguous=rows.some(x=>x.issue==="option_text_on_plain_share");
      return {id:e.id,before:e.before,after:e.after,identifier_status:e.status,
        identity_hold:ambiguous?"instrument_conflict":e.status==="unresolved_identity"?"unresolved_class":null,
        position_clock_granted:false};
    });
    chains.push({reporter:a.reporter,cuts,events});
  }
  const deny=reports.map(f=>f.accession);
  const probes=reports.flatMap(f=>f.rows.map(r=>[f.accession,r.tuple[7],r.tuple[0],f.reporter,r.issue,r.tuple_sha256]));
  return {version:122,source,period,witness,market:p.target,normalized:p.pins.slice(2),reports,chains,
    deny,probes,probe_sha256:digest(io,probes),raw_bound:false,host_checked:false,approved:false,admitted:0};
}

// Apply to complete pre-scoped observations from one independently pinned
// stage. Restrict to reporter OR accession at extraction. No empty-axis pass
// in a nonempty phase. The separate quarantine view must contain no rows.
export function compare(p,i,cutoff,views,quarantine=false){
  ok((i===0 || i===1) && typeof quarantine==="boolean","selection");
  const pair=p.reports.slice(2*i,2*i+2);
  const active=asOf(pair,cutoff);
  const omitted=quarantine?p.deny:pair.filter(f=>!active.includes(f)).map(f=>f.accession);
  const expected=new Map();
  if(!quarantine)for(const f of active)for(const r of f.rows)expected.set(r.tuple[6]+"/"+r.tuple[7],line(r.tuple));
  // audit requires nonempty vetoes. In additive phase use the opposite
  // reporter's two accessions as additional cross-reporter negatives.
  const veto=[...new Set([...omitted,...p.deny.filter(a=>!pair.some(f=>f.accession===a))])];
  const counts=audit(veto,views);
  for(const k of Object.keys(counts)){
    const rows=views[k];
    ok(rows.length===expected.size && rows.every(t=>expected.get(t[6]+"/"+t[7])===line(t)),"route membership");
  }
  return counts;
}
