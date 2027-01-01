// Node 22+. ROOT NEW_PRIVATE_OUTPUT [PRIVATE_RECEIPT_DIR]
// Optional private directory must contain output106.json, output107.json
// and firm112-output.json.gz exactly as pinned. Both modes are offline.
export function test(api,io){
  const assert=(ok,msg)=>{if(!ok)throw Error(msg);};
  function fail(fn,msg){
    try{fn();}catch(e){assert(e.message===msg,"unexpected: "+e.message);return;}
    throw Error("missing rejection: "+msg);
  }
  const p=api.prepare(io),data=JSON.stringify(p)+"\n";
  assert(io.sha(data)==="1d7e2ce90b3103bac6811d4447a4b843247d8fa853b92d24734204cc14c0d11f","receipt");
  assert(!p.private_bound && !p.approved && !p.admitted && !p.exportable && !p.physical_verified,"leak");
  assert(p.reports.map(r=>r.lines.length).join()==="4033,96,1785,806,69,93" &&
    p.reports.every(r=>!r.acceptance && !r.position_effective_date && !r.trade_date && !r.latest_position_update),"scope");
  const rows=p.reports.slice(0,2).flatMap(r=>r.lines.map(x=>x.tuple));
  assert(rows.length===4129 && p.negative.length===4129 && Object.keys(p.securities).length===4060 &&
    Object.keys(p.reporters).length===2 && new Set(p.negative.map(x=>x[0]+"/"+x[1])).size===4129,"denominator");
  assert(Object.values(p.probes).map(x=>x.map(y=>y[1]).join("/")).join()==="260,2343,2653,3047/75","pilot");
  for(const [i,t] of rows.entries()){
    assert(p.securities[t[0]].includes(i) && p.reporters[t[2]].includes(i),"reciprocity");
    const [a,n,k,c,reason,hash]=p.negative[i];
    assert(a===t[6] && n===t[7] && k===t[0] && c===t[2] &&
      reason===(i<4033?"sole_vote_fields_zero":"undeclared_manager_sequence") &&
      hash===io.sha(JSON.stringify(t)+"\n"),"negative tuple");
  }
  const [add,replace]=p.controls.map(c=>c.events);
  assert(add.length===2591 && add.filter(x=>x.status==="new").length===806 &&
    add.filter(x=>x.status==="baseline_only").length===1785 && add.every(x=>!x.latest_public_update_on),"add");
  assert(replace.length===119 && replace.filter(x=>x.status==="removed").length===26 &&
    replace.filter(x=>x.status==="new").length===51 && replace.filter(x=>x.status==="unresolved_identity").length===42 &&
    replace.every(x=>x.trade_date===null && x.position_effective_date===null && !x.approved),"replace");
  const ambiguous=replace.find(x=>x.id==="cusip:65290E101");
  assert(ambiguous.before.join()==="17,18" && ambiguous.after.join()==="60" &&
    !ambiguous.first_public_filed_on && !ambiguous.latest_public_update_on,"many-to-one");
  fail(()=>api.compare(p.reports[0],p.reports[3]),"chain");
  // Test scoped local vectors only. Controls do not enter proposed output.
  const controls=p.reports.slice(2).flatMap(r=>r.lines.map(x=>x.tuple));
  const all=rows.concat(controls),veto=new Set(p.blocked);
  const keep=all.filter(x=>!veto.has(x[6]));
  const views={source:keep,by_security:[...keep].sort((a,b)=>a[0].localeCompare(b[0])),
    by_reporter:[...keep].sort((a,b)=>a[2].localeCompare(b[2])),export:keep.map(x=>x.slice())};
  assert(Object.values(api.audit(p.blocked,views)).every(n=>n===2753),"controls");
  for(const route of Object.keys(views)){
    const probe=t=>api.audit(p.blocked,{...views,[route]:[t]});
    for(const t of [rows[0],rows.at(-1)]){
      fail(()=>probe(t),"whole accession leak");
      const future=t.slice();
      future[7]=999999;
      fail(()=>probe(future),"whole accession leak");
    }
    fail(()=>api.audit(p.blocked,{...views,[route]:undefined}),"missing route");
    fail(()=>api.audit(p.blocked,{...views,[route]:[keep[0],keep[0]]}),"duplicate");
    fail(()=>probe([...keep[0].slice(0,2),"series:S000000000",...keep[0].slice(3)]),"firm tuple");
  }
  const removed=all.filter(x=>veto.has(x[6]));
  assert(io.sha(removed.map(x=>JSON.stringify(x)+"\n").join(""))===p.inverse_sha256 &&
    JSON.stringify(removed.concat(keep))===JSON.stringify(all),"local inverse");
  fail(()=>api.prepare({...io,read:()=>""}),"packed");
  fail(()=>api.prepare({...io,unpack:()=>""}),"plain");
  fail(()=>api.bind(io,()=>""),"private pin");
  return data;
}

if (typeof process !== "undefined" && process.argv[1]?.endsWith("test_firm_preexclusion_scope118.mjs")) {
  const {readFileSync,writeFileSync}=await import("node:fs");
  const {join}=await import("node:path");
  const {createHash}=await import("node:crypto");
  const {gunzipSync}=await import("node:zlib");
  const api=await import("../scripts/firm_preexclusion_scope118.mjs");
  const [root,file,privateDir,...extra]=process.argv.slice(2);
  if (!root || !file || extra.length) throw Error("ROOT NEW_PRIVATE_OUTPUT");
  const io={read:p=>readFileSync(join(root,p)),text:x=>x.toString("utf8"),
    unpack:x=>gunzipSync(x).toString("utf8"),sha:x=>createHash("sha256").update(x).digest("hex")};
  const publicReplay=test(api,io);
  const result=privateDir ? JSON.stringify(api.bind(io,n=>readFileSync(join(privateDir,n))))+"\n" : publicReplay;
  writeFileSync(file,result,{flag:"wx",mode:0o600});
  console.log(io.sha(result));
}
