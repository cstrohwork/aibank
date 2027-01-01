// Use retained inputs. Local fixtures are not hosted response evidence.
export function test(api,io){
  const ok=(x,m)=>{if(!x)throw Error(m);};
  function rejects(run,m){
    try{run();}catch(e){ok(e.message===m,e.message);return;}
    throw Error("missing rejection "+m);
  }
  const p=api.prepare(io),data=JSON.stringify(p)+"\n";
  ok(io.sha(data)==="2bc0423947c5165d3baa17353efe35a735760c590c5b091ce36ead2670f144f2" && !p.private_bound &&
    !p.host_checked && !p.approved && !p.admitted && !p.exportable,"receipt");
  ok(p.source_rows===14611 && p.ledger.length===27 && new Set(p.blocked).size===25 &&
    p.screened.length===14410 && p.rejected.length===103 && p.controls.length===98,"scope");
  const hits=p.overlap.flatMap(x=>x[2]);
  ok(p.overlap.length===97 && new Set(p.overlap.map(x=>x[0])).size===96 &&
    hits.length===918 && new Set(hits).size===906 && new Set(hits.map(x=>x.split("/")[0])).size===24,"collision");
  ok(Object.values(p.probes).map(x=>x.deny.length).join()==="25,7,26,12" &&
    p.probes["cusip:037833100"].retain.join()==="0002170497-26-000004/5","pilots");
  const [add,replace]=p.chains;
  const n=(c,s)=>c.events.filter(e=>e.identifier_status===s).length;
  ok(n(add,"baseline_only")===1785 && n(add,"new")===806 && !n(add,"removed") &&
    n(replace,"removed")===26 && n(replace,"new")===51 && n(replace,"unresolved_identity")===42 &&
    p.chains.every(c=>c.events.every(e=>e.position_clock_granted===false)),"amendment");
  ok(p.controls.every(t=>t.length===15 && t.slice(11).every(x=>x===null)) &&
    p.ledger.every(x=>!x.first_public && !x.latest_position_update && !x.effective_date && !x.trade_date),"clock");
  const views={};
  for(const [axis,order] of Object.entries({source:[6,7],reporter:[2,0,6,7],security:[0,2,6,7],export:[0,2,6,7]})){
    const rows=p.controls.slice().sort((a,b)=>{
      const i=order.find(j=>a[j]!==b[j]);
      return i===undefined?0:a[i]>b[i]?1:-1;
    });
    views[axis]={rows,csv:api.csv(rows)};
  }
  ok(api.verify(io,p,views),"control");
  for(const [axis,v] of Object.entries(views)){
    const run=patch=>api.verify(io,p,{...views,[axis]:{...v,...patch}});
    rejects(()=>run({rows:null}),"missing route");
    rejects(()=>run({rows:[]}),"membership");
    rejects(()=>run({rows:v.rows.slice(1)}),"membership");
    rejects(()=>run({rows:v.rows.slice().reverse()}),"membership");
    rejects(()=>run({csv:v.csv+"\r\n"}),"CSV");
    const forged=v.rows[0].slice();forged[12]=forged[8];
    rejects(()=>run({rows:[forged,...v.rows.slice(1)]}),"membership");
    for(const a of p.blocked){
      const leak=v.rows[0].slice();
      leak[6]=a;leak[7]=1000001;
      rejects(()=>run({rows:[leak,...v.rows.slice(1)]}),"whole accession");
    }
  }
  for(const f of p.ledger){
    const row=[f.accession,f.reporter,f.filed,f.source,f.screened,f.ordered_sha256];
    const meta={...f,market_rows:f.screened};
    ok(api.joinRow(row,f.accession,meta).security_order_sha256===f.ordered_sha256,"order");
    for(let j=0;j<6;j++){
      const bad=row.slice();bad[j]=null;
      rejects(()=>api.joinRow(bad,f.accession,meta),"physical lineage");
    }
  }
  rejects(()=>api.bind(io,p,null,data,"0".repeat(64)),"physical receipt");
  rejects(()=>api.bind(io,p,null,data,io.sha(data)),"Scope125 source");
  return data;
}

if(typeof process!=="undefined" && process.argv[1]?.endsWith("test_firm_overlay_scope127.mjs")){
  const {readFileSync,writeFileSync}=await import("node:fs");
  const {join}=await import("node:path");
  const {createHash}=await import("node:crypto");
  const {gunzipSync}=await import("node:zlib");
  const api=await import("../scripts/firm_overlay_scope127.mjs");
  const [main,source,roles,output,...args]=process.argv.slice(2);
  if(!output || ![0,3].includes(args.length))
    throw Error("MAIN SOURCE ROLE_FILE NEW_PRIVATE_OUTPUT [PRIVATE_DIR SCOPE125_FILE TRUSTED_SHA256]");
  const io={read:p=>readFileSync(p==="scripts/us_snapshot_roles.json"?roles:p==="oldmarket"?
    join(source,"CapitalSignal/data/ownership_market/manifest.json"):
    join(p.endsWith("/manifest.json")?main:source,p)),
    sha:x=>createHash("sha256").update(x).digest("hex"),
    unpack:x=>gunzipSync(x).toString("utf8"),text:x=>x.toString("utf8")};
  const data=test(api,io);
  const result=args.length?JSON.stringify(api.bind(io,JSON.parse(data),name=>readFileSync(join(args[0],name)),
    readFileSync(args[1]),args[2]))+"\n":data;
  writeFileSync(output,result,{mode:0o600,flag:"wx"});
  console.log(io.sha(result));
}
