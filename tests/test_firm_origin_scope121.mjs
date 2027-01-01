// Offline unclocked control. Optional third argument is the directory
// of the four original, privately held receipts for a separate bound run.
export function test(api,io){
  const ok=(x,msg)=>{if(!x)throw Error(msg);};
  const fail=(fn,why)=>{
    try{fn();}catch(e){ok(e.message===why,"unexpected "+e.message);return;}
    throw Error("missing rejection "+why);
  };
  const p=api.prepare(io),raw=JSON.stringify(p)+"\n";
  ok(io.sha(raw)==="7724040409e60bfc629c8365bfb2135d13c26192f0afbd7b1724683676556e4a" &&
    !p.private_bound && !p.approved && !p.host_checked && !p.admitted,"receipt");
  ok(p.revision.length===8 && p.revision.reduce((n,r)=>n+r[4],0)===6980 &&
    p.holds.length===6 && p.probes.length===6882 &&
    new Set(p.probes.map(x=>x[0]+"/"+x[1])).size===6882,"population");
  ok(p.snapshots.map(s=>s.retained).join()==="4033,96,1785,69" &&
    p.snapshots.flatMap(s=>s.omitted.map(x=>[x.revision,x.rows].join("/"))).join()==="add/806,replace/93" &&
    p.snapshots.every(s=>s.review_required_in_snapshot===false && !s.approved),"stale convenience view");
  const rows=p.positions;
  ok(rows.every(t=>t.length===15 && t.slice(11).every(v=>v===null) && !p.holds.includes(t[6])) &&
    new Set(rows.map(t=>t[0])).size===97 && p.classes.every(([id,name],i)=>name && id===rows[i][6]+"/"+rows[i][7]),"unclocked");
  for(const [group,shares,usd,expected] of [
    [rows.slice(0,14),15046576n,1008271817n,"e8c32fbe82b3b9a9b925afa732a94029ce53a1883a08f8498b8580e622209457"],
    [rows.slice(14),1198566n,111923566n,"dd9753815fa60775362b6718a476d00b0342980ab2e5d536265ab4787be3ef12"]
  ]){
    // Only for comparison to Core QA #75/8284871085 integer text.
    // Native checks always require the original exact decimal strings.
    const ints=group.map(t=>t.map((v,i)=>{
      if(i!==4 && i!==5)return v;
      ok(/^\d+\.0{12}$/.test(v),"fraction");
      return v.split(".")[0];
    }));
    ok(io.sha(ints.map(t=>JSON.stringify(t)+"\n").join(""))===expected &&
      ints.reduce((n,t)=>n+BigInt(t[4]),0n)===shares &&
      ints.reduce((n,t)=>n+BigInt(t[5]),0n)===usd,"integer projection");
  }
  api.assertSlice(rows,rows.slice().reverse());
  fail(()=>api.assertSlice(rows,rows.slice(1)),"slice size");
  fail(()=>api.assertSlice(rows,[rows[1],...rows.slice(1)]),"slice tuple");
  for(const i of [0,2,4,6,7,11,12,13,14]){
    const t=rows[0].slice();
    t[i]=i===4?t[i].split(".")[0]:i===6?p.holds[0]:"unverified";
    fail(()=>api.assertSlice(rows,[t,...rows.slice(1)]),"slice tuple");
  }
  fail(()=>api.bind(io,()=>""),"dependency output106.json");
  return raw;
}
if (typeof process !== "undefined" && process.argv[1]?.endsWith("test_firm_origin_scope121.mjs")){
  const {readFileSync,writeFileSync}=await import("node:fs");
  const {join}=await import("node:path");
  const {createHash}=await import("node:crypto");
  const {gunzipSync}=await import("node:zlib");
  const api=await import("../scripts/firm_origin_scope121.mjs");
  const [root,file,dir,...extra]=process.argv.slice(2);
  if(!root || !file || extra.length)throw Error("ROOT NEW_PRIVATE_OUTPUT [PRIVATE_INPUT_DIR]");
  const io={read:p=>readFileSync(join(root,p)),text:x=>x.toString("utf8"),
    unpack:x=>gunzipSync(x).toString("utf8"),sha:x=>createHash("sha256").update(x).digest("hex")};
  const control=test(api,io);
  const result=dir?JSON.stringify(api.bind(io,n=>readFileSync(join(dir,n))))+"\n":control;
  writeFileSync(file,result,{flag:"wx",mode:0o600});
  console.log(io.sha(result));
}
