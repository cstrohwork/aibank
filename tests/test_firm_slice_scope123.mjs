// Node 22+. Local response fixtures only. No authenticated requests.
import {csv,continuation} from "../scripts/firm_pages_scope120.mjs";
export function test(api,io){
  const ok=(x,s)=>{if(!x)throw Error(s);};
  function reject(fn,msg){
    try{fn();}catch(e){ok(e.message===msg,e.message);return;}
    throw Error("missing veto "+msg);
  }
  const p=api.prepare(io),data=JSON.stringify(p)+"\n";
  ok(io.sha(data)==="f0f558ecb09b5bd9fa3945d00a6b739889246479b9caddbe3b8960696ea8ecbf" &&
    !p.approved && !p.admitted && !p.host_checked && !p.private_bound,"receipt");
  ok(p.rows.every(t=>t.slice(11).every(x=>x===null)) && p.denied.length===6,"clocks");
  const collision=s=>p.collisions.find(x=>x.security===s);
  const shared="cusip:464287200",apple="cusip:037833100";
  ok(p.collisions.length===95 && p.collisions.flatMap(x=>x.controls).length===96 &&
    p.collisions.flatMap(x=>x.exceptions).length===154 &&
    p.collisions.filter(x=>new Set([...x.exceptions,...x.controls].map(y=>y[3])).size>1).length===90,"overlap");
  ok(collision(shared).controls.map(x=>x[1]).join()==="3,29" &&
    collision(shared).exceptions[0][1]===1999 && collision(apple).controls[0][1]===5 &&
    collision(apple).exceptions.map(x=>x[1]).join()==="260,115,10","ordinal mix");
  const db="a".repeat(64),ready={database_sha256:db,position_rows:98,status:"ready",
    lane:"firm",generation:"local-fixture",report_date:p.period};
  const response=(type,body,headers={})=>({status:200,body,headers:{"content-type":type,
    "cache-control":"no-store","content-length":String(unescape(encodeURIComponent(body)).length),...headers}});
  function mock(s,rows){
    const reporter=s.startsWith("cik:");
    const list=rows??p.rows.filter(r=>r[reporter?2:0]===s)
      .sort((a,b)=>a[reporter?0:2]<b[reporter?0:2]?-1:1);
    const out=[];
    let cursor=null;
    for(let j=0;j<Math.max(1,list.length);j+=1){
      const part=list.slice(j,j+1),next=j+1<list.length?continuation(s,list[j],db):null;
      const positions=part.map(t=>Object.fromEntries(p.columns.map((c,i)=>[c,t[i]])));
      out.push({request:{lane:"firm",period:p.period,database_sha256:db,limit:1,
        ...(reporter?{reporter:s}:{cusip:s.slice(6)}),...(cursor?{cursor}:{})},
        json:response("application/json",JSON.stringify({lane:"firm",report_date:p.period,
          generation:ready.generation,database_sha256:db,positions,next})),
        csv:response("text/csv; charset=utf-8",csv(part),{"x-ownership-database-sha256":db,
          ...(next?{"x-ownership-next-cursor":next}:{})})});
      cursor=next;
    }
    return out;
  }
  const read=s=>mock(s);
  const result=api.compare(io,p,ready,p.rows,read);
  ok(result.matched===98 && result.scopes===5194 && result.empty===5095,"full slice");
  const t=p.rows.find(r=>r[0]===apple);
  function mutate(index,value){const row=t.slice();row[index]=value;return row;}
  const probe=row=>api.compare(io,p,ready,p.rows,s=>s===apple?mock(s,[row]):read(s));
  for(const a of p.denied){
    const row=mutate(6,a);row[7]=999999;row[2]="cik:0000000001";
    reject(()=>probe(row),"whole accession");
    reject(()=>api.compare(io,p,ready,[row,...p.rows.slice(1)],read),"whole accession");
  }
  reject(()=>probe(mutate(2,"cik:0000000001")),"scope membership");
  reject(()=>probe(mutate(14,"2026-12-28T00:00:00Z")),"scope membership");
  reject(()=>api.compare(io,p,ready,p.rows,s=>s===shared?mock(s,[]):read(s)),"scope membership");
  reject(()=>api.compare(io,p,{...ready,position_rows:99},p.rows,read),"standalone physical count");
  reject(()=>api.compare(io,p,ready,p.rows.slice().reverse(),read),"source order");
  reject(()=>api.compare(io,p,ready,p.rows,s=>{
    const pages=read(s);
    if(s===apple)pages[0].csv.body=pages[0].csv.body.replace("APPLE","APPLX");
    return pages;
  }),"CSV body");
  return data;
}

if (typeof process !== "undefined" && process.argv[1]?.endsWith("test_firm_slice_scope123.mjs")){
  const {readFileSync,writeFileSync}=await import("node:fs");
  const {join}=await import("node:path");
  const {createHash}=await import("node:crypto");
  const {gunzipSync}=await import("node:zlib");
  const api=await import("../scripts/firm_slice_scope123.mjs");
  const [root,file,option,...extra]=process.argv.slice(2);
  if(!root || !file || extra.length)throw Error("ROOT NEW_PRIVATE_OUTPUT [PRIVATE_INPUT_DIR]");
  const io={read:p=>readFileSync(join(root,p)),text:x=>x.toString("utf8"),
    unpack:x=>gunzipSync(x).toString("utf8"),sha:x=>createHash("sha256").update(x).digest("hex")};
  const result=option===undefined?test(api,io):JSON.stringify(api.prepare(io,n=>readFileSync(join(option,n))))+"\n";
  writeFileSync(file,result,{flag:"wx",mode:0o600});
  console.log(io.sha(result));
}
