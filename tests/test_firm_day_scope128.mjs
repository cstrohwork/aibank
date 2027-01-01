// Node 22+. Private outputs only. No endpoint calls or database access.
export function test(api,io){
  const ok=(x,m)=>{if(!x)throw Error(m);};
  function reject(run,m){
    try{run();}catch(e){ok(e.message===m,e.message);return;}
    throw Error("missing veto "+m);
  }
  const src=api.prepare(io);
  ok(io.sha(JSON.stringify(src)+"\n")==="bf1e986871ddfd75781015a6b226bc6c279304ba2a2e3d16f737c25e3a1b0e5c","six filings");
  const p=api.combine(io,src,io.read("overlay")),data=JSON.stringify(p)+"\n";
  ok(io.sha(data)==="1619769e4b085fbdb750bd9e19713ed9a741ef48e95c3ef6f952ee0d0f625219" && p.controls.length===98 && p.blocked.length===29 &&
    p.earlier_portfolios.length===4 && !p.approved && !p.host_checked && !p.admitted,"packet");
  const earlier=p.ledger.filter(x=>x.portfolio!==p.target).flatMap(x=>x.rows);
  ok(earlier.length===241 && p.ledger.every(x=>x.filed==="2026-12-28" && !x.acceptance &&
    !x.latest_position_update && !x.position_effective_date && !x.trade_date && !x.first_public &&
    x.revision==="original" && x.rows.every((r,j)=>r.tuple[7]===j+1 && r.tuple[6]===x.accession &&
      r.tuple[10]===x.portfolio && r.tuple[8]===x.filed)),"ordinal provenance");
  const c=p.comparisons;
  ok(c.length===241 && c.filter(x=>x.current).length===236 &&
    new Set(c.filter(x=>x.current).map(x=>x.current)).size===94 &&
    c.filter(x=>x.same_ordinal).length===67 && c.filter(x=>x.same_quantity).length===88 &&
    !c.some(x=>x.same_usd) && c.filter(x=>x.identity==="class_hold").length===15 &&
    c.filter(x=>x.identity==="issuer_label_hold").length===7,"identity");
  const apple=p.ledger.flatMap(x=>x.rows.filter(r=>r.tuple[0]==="cusip:037833100"));
  ok(apple.length===4 && apple.every(r=>r.tuple[7]===5) &&
    apple.map(r=>r.tuple[4].split(".")[0]).join()==="49217,49218,47766,47919","AAPL");
  for(const axis of ["source","reporter","security","export"]){
    const rows=api.ordered(p.controls,axis),csv=api.csv(rows);
    const run=(t,body=csv)=>api.checkRoute(io,p,axis,t,body);
    run(rows);
    reject(()=>run(rows,csv.replace("47919.","47766.")),"CSV");
    reject(()=>run(rows.slice(1)),"tuple coverage");
    reject(()=>run(rows.slice().reverse()),"tuple coverage");
    for(const a of p.blocked){
      const leak=rows[0].slice();leak[6]=a;leak[7]=999999;
      reject(()=>run([leak,...rows.slice(1)]),"blocked accession");
    }
    for(const {tuple:t} of earlier)reject(()=>run([[...t,null,null,null,null]]),"blocked accession");
    const j=rows.findIndex(t=>t[0]==="cusip:037833100");
    const mutate=(index,value)=>rows.map((t,k)=>k===j?t.map((v,n)=>n===index?value:v):t);
    reject(()=>run(mutate(10,"2026-06-30")),"portfolio");
    reject(()=>run(mutate(4,apple[2].tuple[4])),"tuple coverage");
    reject(()=>run(mutate(14,p.day)),"tuple coverage");
  }
  reject(()=>api.combine(io,src,data),"overlay digest");
  reject(()=>api.bind(io,p,data),"disclosure digest");
  return data;
}

if(typeof process!=="undefined" && process.argv[1]?.endsWith("test_firm_day_scope128.mjs")){
  const {readFileSync,writeFileSync}=await import("node:fs");
  const {join}=await import("node:path");
  const {createHash}=await import("node:crypto");
  const {gunzipSync}=await import("node:zlib");
  const api=await import("../scripts/firm_day_scope128.mjs");
  const [root,overlay,out,clocks,...rest]=process.argv.slice(2);
  if(!out || rest.length)throw Error("MAIN SCOPE127_JSON NEW_PRIVATE_OUTPUT [DISCLOSURE_JSONL]");
  const io={read:p=>readFileSync(p==="overlay"?overlay:join(root,p)),
    sha:x=>createHash("sha256").update(x).digest("hex"),
    unpack:x=>gunzipSync(x).toString("utf8"),text:x=>x.toString("utf8")};
  const data=test(api,io);
  const result=clocks?JSON.stringify(api.bind(io,JSON.parse(data),readFileSync(clocks)))+"\n":data;
  writeFileSync(out,result,{mode:0o600,flag:"wx"});
  console.log(io.sha(result));
}
