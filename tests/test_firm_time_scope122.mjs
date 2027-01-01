// Node 22+ from the isolated branch with a separate pinned source checkout.
export function test(api,io){
  const ok=(x,msg)=>{if(!x)throw Error(msg);};
  function reject(fn,msg){
    try{fn();}catch(e){ok(e.message===msg,e.message);return;}
    throw Error("missing veto "+msg);
  }
  const p=api.prepare(io),data=JSON.stringify(p)+"\n";
  ok(io.sha(data)==="fafadec8d3dc4c21d194daeec87a36eb2868505801cc950a577c9fa1e8691db6" &&
    !p.raw_bound && !p.host_checked && !p.approved && p.admitted===0,"pin");
  ok(p.probes.length===2753 && new Set(p.probes.map(x=>x[0]+"/"+x[1])).size===2753,"ordinal coverage");
  const [base,add,old,restated]=p.reports;
  const lookup=(f,n)=>f.rows[n-1].tuple;
  ok([17,18].every(n=>old.rows[n-1].issue==="option_text_on_plain_share" &&
    lookup(old,n)[0]==="cusip:65290E101") && lookup(restated,60)[0]===lookup(add,529)[0] &&
    lookup(add,529)[0]===lookup(old,17)[0] && add.reporter!==restated.reporter,"instrument");
  const conflict=p.chains[1].events.find(x=>x.id==="cusip:65290E101");
  ok(conflict.before.join()==="17,18" && conflict.after.join()==="60" &&
    conflict.identity_hold==="instrument_conflict" && !conflict.position_clock_granted,"conflict");
  ok(p.chains[1].events.filter(x=>x.identifier_status==="removed").length===26 &&
    p.chains[1].events.filter(x=>x.identifier_status==="new").length===51 &&
    p.chains[1].events.filter(x=>x.identifier_status==="unresolved_identity").length===42,"restatement");
  ok(p.chains[0].events.filter(x=>x.identifier_status==="baseline_only").length===1785 &&
    p.chains[0].events.filter(x=>x.identifier_status==="new").length===806,"increment");
  const routes=rows=>({source:rows,by_reporter:rows,by_security:rows.slice().reverse(),export:rows});
  const lines=f=>f.rows.map(x=>x.tuple);
  const expected=[[[],[base],[base],[base,add],[base,add]],[[],[old],[old],[restated],[restated]]];
  for(const [i,chain] of p.chains.entries()){
    for(const [j,cut] of chain.cuts.entries()){
      const rows=expected[i][j].flatMap(lines);
      ok(cut.count===rows.length && api.compare(p,i,cut.cutoff,routes(rows)).source===rows.length,"cut");
      if(rows.length){
        reject(()=>api.compare(p,i,cut.cutoff,{...routes(rows),export:rows.slice(1)}),"route membership");
      }
    }
  }
  const current=p.chains[0].cuts.at(-1),last=p.chains[1].cuts.at(-1);
  ok(current.pilot.map(x=>x[1][0][1]).join()==="115,891,1148,1388,529" &&
    last.pilot.map(x=>x[1][0]?.[1]??0).join()==="0,0,61,0,60","pilots");
  const day="2026-12-31";
  reject(()=>api.compare(p,1,day,routes([...lines(old),...lines(restated)])),"whole accession leak");
  reject(()=>api.compare(p,0,day,routes(lines(add))),"route membership");
  reject(()=>api.compare(p,1,day,routes([...lines(restated),lookup(restated,60)])),"duplicate");
  for(const [i,f] of p.reports.entries()){
    const j=i>>1,t=lookup(f,1).slice();t[7]=999999;
    api.compare(p,j,day,routes([]),true);
    for(const k of Object.keys(routes([]))){
      reject(()=>api.compare(p,j,day,{...routes([]),[k]:[t]},true),"whole accession leak");
    }
  }
  ok(api.knowledge(base.day,null)===null && api.knowledge(add.day,base.cited)===add.day,"day");
  reject(()=>api.asOf([base,{...add,cited:null}],day),"order unresolved");
  reject(()=>api.asOf([old,add],day),"chain");
  reject(()=>api.asOf([old,restated],"2026-11-31"),"cutoff");
  reject(()=>api.knowledge(old.day,old.cited.replace("-04:00","-05:00")),"offset");
  return data;
}

if (typeof process !== "undefined" && process.argv[1]?.endsWith("test_firm_time_scope122.mjs")){
  const {readFileSync,writeFileSync}=await import("node:fs");
  const {join}=await import("node:path");
  const {createHash}=await import("node:crypto");
  const {gunzipSync}=await import("node:zlib");
  const api=await import("../scripts/firm_time_scope122.mjs");
  const [root,file,...extra]=process.argv.slice(2);
  if(!root || !file || extra.length)throw Error("ROOT NEW_PRIVATE_OUTPUT");
  const io={read:p=>readFileSync(join(root,p)),text:x=>x.toString("utf8"),
    unpack:x=>gunzipSync(x).toString("utf8"),sha:x=>createHash("sha256").update(x).digest("hex")};
  const result=test(api,io);
  writeFileSync(file,result,{flag:"wx",mode:0o600});
  console.log(io.sha(result));
}
