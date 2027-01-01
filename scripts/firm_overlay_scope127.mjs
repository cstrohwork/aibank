// Offline firm-only September 2026 acceptance inputs. No serving or grants.
import {prepare as roles,bind as checkPhysical} from "./firm_role_scope126.mjs";
import {prepare as revisions,bind as priorReview} from "./firm_preexclusion_scope118.mjs";
import {prepare as history} from "./firm_time_scope122.mjs";
import {csv} from "./firm_pages_scope120.mjs";
export {csv};
const main="7c8581d805776f29a25010ba5626b12b6292f09c";
const check=(ok,reason)=>{if(!ok)throw Error(reason);};
const line=x=>JSON.stringify(x)+"\n";
const digest=(io,rows)=>io.sha(rows.map(line).join(""));
const compare=(a,b)=>a===b?0:a<b?-1:1;
const key=t=>t[6]+"/"+t[7];
const axes={source:[6,7],security:[0,2,6,7],reporter:[2,0,6,7],export:[0,2,6,7]};
function sort(rows,axis){
  return rows.slice().sort((a,b)=>{
    for(const k of axes[axis])if(a[k]!==b[k])return compare(a[k],b[k]);
    return 0;
  });
}

// Rebuild both predecessor receipts from the same frozen normalized bytes.
// The old manifest is a separate input, never substituted for the new one.
export function prepare(io){
  const r=roles(io),a=revisions(io);
  check(io.sha(line(r))==="2313d108f02c05242b5c713da3e2df701a87a7a016e05548da43ab4d11240393","roles");
  const h=history({...io,read:p=>io.read(p.endsWith("/manifest.json")?"oldmarket":p)});
  const ledger=r.ledger.concat(a.reports.map((f,i)=>{
    const cover=h.reports[i-2];
    if(cover)check(cover.accession===f.accession && f.lines.length===cover.rows.length,"revision");
    return {accession:f.accession,reporter:f.reporter,source:f.source,revision:f.revision,
      portfolio:f.portfolio,filed:f.day,acceptance_cited:cover?.cited??null,first_public:null,
      latest_position_update:null,trade_date:null,effective_date:null,
      disposition:f.issue,source_rows:f.lines.length,screened:f.lines.length,rejected:0,
      blob:a.pins[i][1],packed:a.pins[i][2],plain:a.pins[i][3],
      ordered_sha256:digest(io,sort(f.lines.map(x=>x.tuple),"security"))};
  }));
  const blocked=ledger.filter(x=>x.disposition!=="positive_control_only").map(x=>x.accession).sort();
  const screened=r.denied.concat(a.reports.flatMap(f=>f.lines.map(l=>l.tuple)));
  const veto=new Set(blocked),ordinal=new Set(),index=new Map();
  const controls=r.controls.map(t=>[...t,null,null,null,null]);
  for(const t of [...screened,...controls]){
    check(!ordinal.has(key(t)) && veto.has(t[6])===(t.length===11),"ordinal");
    ordinal.add(key(t));
    if(veto.has(t[6])){
      if(!index.has(t[0]))index.set(t[0],[]);
      index.get(t[0]).push(key(t));
    }
  }
  for(const [acc,n] of r.rejected){
    check(veto.has(acc) && !ordinal.has(acc+"/"+n),"rejected ordinal");
    ordinal.add(acc+"/"+n);
  }
  for(const f of ledger)for(let n=1;n<=f.source_rows;n++)
    check(ordinal.has(f.accession+"/"+n),"missing ordinal");
  const overlap=controls.filter(t=>index.has(t[0])).map(t=>[t[0],key(t),index.get(t[0])]);
  const probes=Object.fromEntries(["037833100","49271V100","67066G104","78409V104"].map(c=>{
    const sid="cusip:"+c;
    return [sid,{retain:controls.filter(x=>x[0]===sid).map(key),deny:index.get(sid)||[]}];
  }));
  const routes=Object.fromEntries(Object.keys(axes).map(axis=>{
    const rows=sort(controls,axis);
    return [axis,{count:rows.length,jsonl:digest(io,rows),csv:io.sha(csv(rows))}];
  }));
  return {version:127,main,source:r.source,generation:r.generation,manifest:r.manifest,
    preview:r.preview,roleRef:r.roleRef,roleHash:r.roleHash,clock_witness:h.witness,
    ledger,chains:h.chains,blocked,screened,rejected:r.rejected,classes:r.classes.concat(
      a.reports.flatMap(f=>f.lines.map(x=>[f.accession,x.tuple[7],x.title]))),
    source_rows:ordinal.size,controls,overlap,probes,routes,private_bound:false,
    host_checked:false,admitted:0,approved:false,exportable:false};
}

// Exactly the isolated original controls. A held accession poisons every
// route even when a substituted reporter, security or ordinal is unknown.
export function verify(io,p,views){
  const veto=new Set(p.blocked);
  for(const axis of Object.keys(axes)){
    const v=views[axis],pin=p.routes[axis];
    check(Array.isArray(v?.rows),"missing route");
    for(const t of v.rows)check(!veto.has(t[6]),"whole accession");
    check(v.rows.length===pin.count && digest(io,v.rows)===pin.jsonl,"membership");
    check(v.csv===csv(v.rows) && io.sha(v.csv)===pin.csv,"CSV");
  }
  return true;
}

// Digest ordering differs between the physical security index and Scope107
// source ordinals. Keep both. Never equate hashes across sort orders.
export function joinRow(row,a,x){
  check(row[0]===a && row[1]===x.reporter && row[2]===x.filed && row[3]===x.source &&
    row[4]===x.market_rows && /^[a-f0-9]{64}$/.test(row[5]),"physical lineage");
  return {...x,security_order_sha256:row[5]};
}
export function bind(io,p,readPrivate,bytes,approvedDigest){
  check(/^[a-f0-9]{64}$/.test(approvedDigest) && io.sha(bytes)===approvedDigest,"physical receipt");
  const doc=JSON.parse(io.text(bytes)),{physical,...source}=doc;
  const membership_verified=source.membership_verified;
  check(membership_verified===true && io.sha(line({...source,membership_verified:false}))===
    "7754cc6bd0969b73548e6a063c1836c32e71193ec56cd66d501e1645631c2283","Scope125 source");
  const roleLedger=p.ledger.slice(0,21);
  checkPhysical({preview:p.preview,ledger:roleLedger},physical);
  const cache=new Map();
  const read=name=>{
    if(!cache.has(name))cache.set(name,readPrivate(name));
    return cache.get(name);
  };
  const prior=priorReview(io,read);
  const base=JSON.parse(io.text(read("output107.json")));
  const denial=JSON.parse(io.text(read("output106.json")));
  const covers=new Set(prior.overlay.filter(r=>r[6]).map(r=>r[0]));
  check(covers.size===6 && base.version===107 && base.approved===false,"cover ledger");
  check(prior.private_bound && prior.omissions.length===149,"prior ledger");
  const blocked=new Set([...p.blocked,...prior.probe_accessions]);
  const sky=roleLedger[18];
  const ledger={},remaining=new Set(Object.keys(base.ledger));
  for(const row of physical.pre_exclusion){
    const a=row[0],added=a===sky.accession;
    check(added || remaining.delete(a),"unknown accession");
    const old=added?{reporter:sky.reporter,filed:sky.filed,source:sky.source,market_rows:sky.screened,
      revision:sky.revision,resolver_disposition:null,raw_sha256:null,position_sha256:null,
      exclusion:sky.disposition,approved:false}:base.ledger[a];
    const joined=joinRow(row,a,old);
    const focused=p.ledger.find(f=>f.accession===a);
    if(focused){
      check(focused.revision===old.revision && focused.reporter===old.reporter &&
        focused.source===old.source && focused.filed===old.filed,"revision drift");
    }
    ledger[a]={prior:joined,whole_accession_hold:blocked.has(a),cover_hold:covers.has(a),
      scoped_disposition:focused?.disposition??null,approved:false};
  }
  check(!remaining.size && Object.keys(ledger).length===8776 &&
    prior.omissions.every(a=>blocked.has(a) && !ledger[a]),"closed census");
  for(const t of p.controls)check(!blocked.has(t[6]),"control veto");
  const omissions=prior.omissions.map(a=>[a,denial.receipts[a]]);
  check(omissions.every(([,x])=>x && x.portfolio==="2026-09-30"),"omission provenance");
  return {generation:p.generation,ledger,omissions,blocked:[...blocked].sort(),
    prior_inputs:prior.dependencies,physical_receipt:approvedDigest,admitted:0,approved:false,host_checked:false};
}
