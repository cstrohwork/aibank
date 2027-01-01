// Node 22+ ROOT NEW_PRIVATE_OUTPUT. Only the deterministic source packet
// is returned. Local control envelopes below are regression fixtures, never
// physical readbacks, provider evidence, or a trust source for integration.
export function test(api,io){
  const ok=(x,msg)=>{if(!x)throw Error(msg);};
  function fail(fn,msg){
    try{fn();}catch(e){ok(e.message===msg,"unexpected rejection "+e.message);return;}
    throw Error("no veto "+msg);
  }
  const p=api.prepare(io),data=JSON.stringify(p)+"\n";
  ok(io.sha(data)==="d234238c8b79af84b40751ca0727bd1e9586f0441e8edf6727e502b81c949c59" &&
    !p.approved && !p.admitted && !p.physical_checked && !p.host_checked,"receipt");
  const all=p.ledger.flatMap(f=>f.rows),controls=all.filter(t=>!p.blocked.includes(t[6]));
  ok(all.length===4227 && controls.length===98 && p.ledger[2].reporter==="cik:0001670322" &&
    p.ledger[2].accession.startsWith("0001398344-") && p.ledger[2].cited_acceptance.endsWith("13:41:42-05:00") &&
    p.ledger[3].cited_acceptance.endsWith("09:43:33-05:00"),"identity or clock");
  ok(controls.filter(t=>t[0]==="cusip:464287200").map(t=>t[7]).join()==="3,29","shared identifier");
  ok(controls.filter(t=>t[0]==="cusip:037833100").map(t=>t[7]).join()==="5","positive pilot");
  ok(p.ledger.every(f=>!f.latest_position_update && !f.trade_date && !f.position_effective_date),"nulls");
  const destination=io.sha("offline fixture");
  const phases=["before","filtered","inverse"];
  const observations=[],trust=[];
  function seal(response,anchor){
    delete response.capture;
    response.capture=JSON.stringify(response)+"\n";
    anchor.captures[response.route]=io.sha(response.capture);
  }
  for(const phase of phases){
    const rows=phase==="filtered"?controls:all;
    const state={lane:"firm",report_date:"2026-09-30",database_sha256:phase==="filtered"?
      p.filtered.source.sha256:p.before.source.sha256,generation:phase==="filtered"?"local-b":"local-a",
      position_rows:rows.length};
    const anchor={phase,destination,...state,market_manifest:p.manifest,captures:{}};
    const views={};
    for(const [route,order] of Object.entries(p.axes)){
      const x={...state,phase,destination,scope:p.bindings,route,status:200,next:null,complete:true,
        rows:api.project(rows,order)};
      seal(x,anchor);
      views[route]=x;
    }
    observations.push({phase,destination,ready:{...state,status:"ready"},routes:views});
    trust.push(anchor);
  }
  function replay(){
    const raw=JSON.stringify(trust);
    return api.verifySequence(io,observations,raw,io.sha(raw));
  }
  const result=replay();
  ok(result.before.matched===4227 && result.filtered.matched===98 &&
    result.inverse.matched===4227 && !result.approved && !result.host_checked,"local phases");
  const observed=observations[1],anchor=trust[1];
  const check=()=>api.verify(io,"filtered",observed,anchor);
  function change(key,patch,reason){
    const old=observed.routes[key],pin=anchor.captures[key];
    const replacement={...old,...patch};
    seal(replacement,anchor);
    observed.routes[key]=replacement;
    fail(check,reason);
    observed.routes[key]=old;
    anchor.captures[key]=pin;
  }
  for(const key of Object.keys(p.axes)){
    const {rows}=observed.routes[key];
    change(key,{rows:[]},"route count");
    change(key,{rows:rows.slice(1)},"route count");
    change(key,{rows:[rows[1],...rows.slice(1)]},"duplicate");
    change(key,{rows:rows.slice().reverse()},"route membership or order");
    const changed=rows[0].slice();
    changed[5]="1.000000000000";
    change(key,{rows:[changed,...rows.slice(1)]},"route membership or order");
    for(const r of p.ledger.slice(0,2)){
      const leak=r.rows[0].slice();
      leak[7]=999999;
      change(key,{rows:[leak,...rows.slice(1)]},"whole accession leak");
    }
    for(const patch of [{complete:false},{next:"more"},{lane:"fund"},{status:403},{phase:"before"},
      {scope:[]},{destination:"other"},{position_rows:97},{generation:"stale"},{database_sha256:p.manifest}])
      change(key,patch,"route context");
  }
  fail(()=>api.verify(io,"filtered",{...observed,routes:{}},anchor),"route set");
  fail(()=>api.verify(io,"filtered",observed,{...anchor,position_rows:99}),"readiness");
  fail(()=>api.verify(io,"filtered",observed,{...anchor,destination:"other"}),"provenance");
  fail(()=>api.verify(io,"filtered",observed,{...anchor,captures:{...anchor.captures,source:p.manifest}}),"capture pin");
  fail(()=>api.verifySequence(io,observations,"[]",p.manifest),"trust manifest");
  fail(()=>api.bindClocks(io,p,""),"clock inputs");
  fail(()=>api.prepare({...io,read:()=>""}),"market pin");
  return data;
}

if (typeof process !== "undefined" && process.argv[1]?.endsWith("test_firm_controls_scope119.mjs")) {
  const {readFileSync,writeFileSync}=await import("node:fs");
  const {join}=await import("node:path");
  const {createHash}=await import("node:crypto");
  const {gunzipSync}=await import("node:zlib");
  const api=await import("../scripts/firm_controls_scope119.mjs");
  const [root,file,...extra]=process.argv.slice(2);
  if (!root || !file || extra.length) throw Error("ROOT NEW_PRIVATE_OUTPUT");
  const io={read:p=>readFileSync(join(root,p)),text:x=>x.toString("utf8"),
    unpack:x=>gunzipSync(x).toString("utf8"),sha:x=>createHash("sha256").update(x).digest("hex")};
  const result=test(api,io);
  writeFileSync(file,result,{flag:"wx",mode:0o600});
  console.log(io.sha(result));
}
