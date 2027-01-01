// Firm only. Exact standalone slice. Never apply the 98-row constraint to
// a larger physical database. Scope120 is for selected views of larger stages.
import {prepare as original,bind,assertSlice} from "./firm_origin_scope121.mjs";
import {pages,csv} from "./firm_pages_scope120.mjs";

const source="71ba223e828df2a3d28e26062c561056cfed5ee6";
const receipt="7724040409e60bfc629c8365bfb2135d13c26192f0afbd7b1724683676556e4a";
const requireOK=(x,msg)=>{if(!x)throw Error(msg);};
const line=x=>JSON.stringify(x)+"\n";
const key=t=>t[6]+"/"+t[7];
const digest=(io,rows)=>io.sha(rows.map(line).join(""));
const serial=(a,b)=>a===b?0:a<b?-1:1;
function sorted(rows,indices){
  return rows.slice().sort((a,b)=>{
    for(const n of indices)if(a[n]!==b[n])return serial(a[n],b[n]);
    return 0;
  });
}

// A security collision does not imply a denied filing owns the other
// reporter's row. Preserve every literal class and source ordinal.
export function prepare(io,readPrivate){
  const p=original(io);
  requireOK(io.sha(line(p))===receipt && !p.private_bound,"original receipt");
  const extra=readPrivate?bind(io,readPrivate):null;
  const rows=extra?extra.controls:p.positions;
  const denied=extra?extra.whole_accession_review:p.holds;
  requireOK(p.holds.every(a=>denied.includes(a)) && rows.every(t=>!denied.includes(t[6])),"denial overlap");
  const classes=new Map(p.classes),groups=new Map(),byScope=new Map();
  function group(s){
    if(!groups.has(s))groups.set(s,{security:s,controls:[],exceptions:[]});
    return groups.get(s);
  }
  function add(s,t){
    if(!byScope.has(s))byScope.set(s,[]);
    if(t)byScope.get(s).push(t);
  }
  for(const t of rows){
    const title=classes.get(key(t));
    requireOK(title && t[10]===p.period,"class");
    group(t[0]).controls.push([t[6],t[7],t[2],title]);
    add(t[0],t);add(t[2],t);
  }
  const pins=[];
  let offset=0;
  for(const [a,reporter,revision,day,count,issue] of p.revision){
    const raw=io.read("CapitalSignal/data/history/normalized/13f/"+a+".json.gz");
    const doc=JSON.parse(io.unpack(raw));
    pins.push([a,io.sha(raw)]);
    requireOK(doc.accession===a && "cik:"+doc.manager_cik===reporter && doc.holdings.length===count &&
      doc.filing_date===day && doc.report_date===p.period,"population");
    if(!p.holds.includes(a))continue;
    add(reporter);
    for(const [j,h] of doc.holdings.entries()){
      const [acc,n,s,r,reason,hash]=p.probes[offset++];
      requireOK(acc===a && n===j+1 && r===reporter && issue===reason &&
        s==="cusip:"+h.cusip.trim().toUpperCase(),"probe");
      add(s);
      group(s).exceptions.push([acc,n,r,h.class,revision,issue,hash]);
    }
  }
  requireOK(offset===6882 && offset===p.probes.length,"ordinal ledger");
  const collisions=[...groups.values()].filter(x=>x.controls.length && x.exceptions.length)
    .sort((a,b)=>serial(a.security,b.security));
  const scopes=[...byScope.keys()].sort().map(s=>{
    const list=sorted(byScope.get(s),[s.startsWith("cik:")?0:2,6,7]);
    return [s,list.length,digest(io,list),io.sha(csv(list))];
  });
  const axes={source:[6,7],by_reporter:[2,0,6,7],by_security:[0,2,6,7]};
  const ordered=Object.fromEntries(Object.entries(axes).map(([axis,idx])=>{
    const a=sorted(rows,idx);
    return [axis,[digest(io,a),io.sha(csv(a))]];
  }));
  return {version:123,source,market:p.market,period:p.period,receipt,pins,revision:p.revision,
    denied,prior:extra?.denied??null,raw_xml_rechecked:false,private_bound:!!extra,
    columns:p.columns,rows,classes:p.classes,collisions,scopes,ordered,dependencies:p.private_dependencies,
    exception_probe_sha256:digest(io,p.probes),trade_date:null,position_effective_date:null,
    approved:false,host_checked:false,admitted:0};
}

// Check a complete physical extract and every scoped JSON/CSV response.
// The pinned source population must be read without a reporter filter.
// Only an independent physical witness can establish that fact.
export function compare(io,p,ready,sourceRows,read){
  requireOK(ready.status==="ready" && ready.lane==="firm" && ready.report_date===p.period &&
    typeof ready.generation==="string" && ready.generation.trim() &&
    typeof ready.database_sha256==="string" && /^[a-f0-9]{64}$/.test(ready.database_sha256) &&
    ready.position_rows===98,"standalone physical count");
  const deny=new Set(p.denied);
  const check=t=>requireOK(!deny.has(t[6]),"whole accession");
  sourceRows.forEach(check);
  assertSlice(p.rows,sourceRows);
  requireOK(digest(io,sourceRows)===p.ordered.source[0],"source order");
  const axes={by_reporter:[],by_security:[]};
  let empty=0;
  for(const [s,count,hash,exportHash] of p.scopes){
    const rows=pages(s,read(s),ready);
    rows.forEach(check);
    requireOK(rows.length===count && digest(io,rows)===hash && io.sha(csv(rows))===exportHash,"scope membership");
    if(!count)empty++;
    axes[s.startsWith("cik:")?"by_reporter":"by_security"].push(...rows);
  }
  for(const [axis,rows] of Object.entries(axes)){
    assertSlice(p.rows,rows);
    const [hash,exportHash]=p.ordered[axis];
    requireOK(digest(io,rows)===hash && io.sha(csv(rows))===exportHash,"axis");
  }
  return {scopes:p.scopes.length,empty,matched:sourceRows.length,approved:false,admitted:0};
}
