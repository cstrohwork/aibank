// Node 22+ ROOT NEW_PRIVATE_OUTPUT. The receipt is a private offline plan.
// Wire fixtures exercise the retained rows. They are never trust anchors or
// evidence that a physical stage, authenticated request or inverse occurred.
export function test(api,io){
  const ok=(v,msg)=>{if(!v)throw Error(msg);};
  function fail(fn,why){
    try{fn();}catch(e){ok(e.message===why,"unexpected "+e.message);return;}
    throw Error("missing rejection "+why);
  }
  const p=api.prepare(io),data=JSON.stringify(p)+"\n";
  ok(io.sha(data)==="12c612ae312eba48f3df2b7657ccac150622129b52b4a52a11fa1b907ab75a03" && p.scopes.length===4066 &&
    p.columns.length===15 && !p.approved && !p.admitted && !p.host_checked,"plan");
  const db=p.market,ready={lane:"firm",generation:"local",database_sha256:db,report_date:"2026-09-30"};
  const clocks=new Map();
  const all=p.ledger.flatMap(f=>f.rows.map(t=>{
    const ext=[null,f.cited_first_filed,null,f.cited_acceptance];
    if(f.cited_acceptance)clocks.set(t[6]+"/"+t[7],ext);
    return [...t,...ext];
  })).sort((a,b)=>a[6]===b[6]?a[7]-b[7]:a[6]<b[6]?-1:1);
  const filtered=all.filter(t=>!p.blocked.includes(t[6]));
  ok(all.length===4227 && filtered.length===98 && clocks.size===98,"scope");
  function response(type,body,extras={}){
    return {status:200,body,headers:{"content-type":type,"content-length":String(unescape(encodeURIComponent(body)).length),
      "cache-control":"no-store",...extras}};
  }
  function fixture(scope,rows,limit=250){
    const pairs=[],reporter=scope.startsWith("cik:");
    let cursor=null;
    for(let i=0;i<rows.length || i===0;i+=limit){
      const slice=rows.slice(i,i+limit);
      const next=i+limit<rows.length?api.continuation(scope,slice.at(-1),db):null;
      const positions=slice.map(t=>Object.fromEntries(p.columns.map((k,j)=>[k,t[j]])));
      const request={lane:"firm",period:ready.report_date,database_sha256:db,limit,
        ...(reporter?{reporter:scope}:{cusip:scope.slice(6)}),...(cursor?{cursor}:{})};
      pairs.push({request,json:response("application/json",JSON.stringify({...ready,positions,next})),
        csv:response("text/csv; charset=utf-8",api.csv(slice),{"x-ownership-database-sha256":db,
          ...(next?{"x-ownership-next-cursor":next}:{})})});
      cursor=next;
    }
    return pairs;
  }
  function replay(rows,phase){
    const groups=new Map(p.scopes.map(s=>[s,[]]));
    for(const t of rows){groups.get(t[0]).push(t);groups.get(t[2]).push(t);}
    const reporter=[],security=[];
    let pages=0;
    for(const [s,g] of groups){
      const i=s.startsWith("cik:")?0:2;
      // Stable sort preserves source accession and ordinal tie breaks.
      g.sort((a,b)=>a[i]===b[i]?0:a[i]<b[i]?-1:1);
      const batch=fixture(s,g);
      pages+=batch.length;
      const actual=api.pages(s,batch,ready);
      (i?security:reporter).push(...actual);
    }
    ok(api.compare(p,phase,rows,reporter,security,clocks)===rows.length,"reciprocal");
    return {reporter,security,pages};
  }
  const before=replay(all,"before"),after=replay(filtered,"filtered");
  ok(before.pages===4082 && after.pages===4066 &&
    api.compare(p,"inverse",all,before.reporter,before.security,clocks)===4227,"local inverse");
  const s=p.ledger[0].reporter,batch=fixture(s,before.reporter.filter(t=>t[2]===s));
  ok(batch.length===17 && batch[1].request.cursor==="WyJmaXJtIiwiNjlhYmViNGZhZDgzN2ZiZjIxNGZiZDI4ZGI4NGViOTJjZWI5MDAyMjI4MWNlNzY0ODg0YjdhNWQ4ZTcwYzUxYyIsInJlcG9ydGVyX2lkIiwiY2lrOjAwMDE0MTkxODYiLCIyMDI2LTA5LTMwIiwiY3VzaXA6MDM0NjNLNzYwIiwiMDAwMTQxOTE4Ni0yNi0wMDAwMDgiLDI1MF0","cursor bytes");
  ok(batch[0].csv.body.includes('"Cambridge Investment Research Advisors, Inc."'),"CSV quoting");
  fail(()=>api.pages(s,batch.slice(0,-1),ready),"continuation");
  const edit=(fn,msg)=>{
    const b=JSON.parse(JSON.stringify(batch));fn(b);fail(()=>api.pages(s,b,ready),msg);
  };
  edit(b=>b[1].request.cursor="stale","request");
  edit(b=>b[0].request.limit=251,"request");
  edit(b=>b[0].request.cusip="037833100","request");
  edit(b=>b[0].csv.headers["x-ownership-next-cursor"]="other","continuation");
  edit(b=>b[0].csv.headers["x-ownership-database-sha256"]="other","generation");
  edit(b=>b[0].csv.body=b[0].csv.body.replace("native_currency","wrong__currency"),"CSV body");
  edit(b=>b[0].json.status=403,"response");
  edit(b=>b[0].json.body=b[0].json.body.replace("native_currency","wrong__currency"),"15 columns");
  fail(()=>api.pages("cusip:000000000",batch,ready),"firm identifier");
  edit(b=>b[0].json.body=b[0].json.body.replace('"local"','"stale"'),"generation");
  edit(b=>b[0].json.headers["content-length"]="0","response");
  edit(b=>b.at(-1).csv.headers["x-ownership-next-cursor"]="extra","continuation");
  edit(b=>b[0].json.body=b[0].json.body.replace("cusip:000360206","cusip:999999999"),"page order");
  const shared=filtered.filter(t=>t[0]==="cusip:464287200");
  ok(shared.length===2 && api.pages(shared[0][0],fixture(shared[0][0],shared,1),ready).length===2,"shared");
  fail(()=>api.compare(p,"filtered",filtered,after.reporter,after.security.slice(1),clocks),"axis coverage");
  for(const i of [11,12,13,14]){
    const t=after.reporter[0].slice();
    t[i]=t[i]===null?"unexpected":null;
    fail(()=>api.compare(p,"filtered",filtered,[t,...after.reporter.slice(1)],after.security,clocks),"native tuple");
  }
  for(const a of p.blocked){
    const t=all.find(t=>t[6]===a).slice();t[7]=999999;
    fail(()=>api.compare(p,"filtered",filtered,after.reporter,[...after.security,t],clocks),"denied accession");
  }
  fail(()=>api.verify(io,null,"bad",db,null),"trust pin");
  return data;
}

if (typeof process !== "undefined" && process.argv[1]?.endsWith("test_firm_pages_scope120.mjs")) {
  const {readFileSync,writeFileSync}=await import("node:fs");
  const {join}=await import("node:path");
  const {createHash}=await import("node:crypto");
  const {gunzipSync}=await import("node:zlib");
  const api=await import("../scripts/firm_pages_scope120.mjs");
  const [root,file,...extra]=process.argv.slice(2);
  if (!root || !file || extra.length) throw Error("ROOT NEW_PRIVATE_OUTPUT");
  const io={read:p=>readFileSync(join(root,p)),text:x=>x.toString("utf8"),
    unpack:x=>gunzipSync(x).toString("utf8"),sha:x=>createHash("sha256").update(x).digest("hex")};
  const result=test(api,io);
  writeFileSync(file,result,{flag:"wx",mode:0o600});
  console.log(io.sha(result));
}
