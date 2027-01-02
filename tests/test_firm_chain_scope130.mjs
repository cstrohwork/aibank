export function test(api,io){
  const p=api.prepare(io),data=JSON.stringify(p)+"\n";
  const check=(x,m)=>{if(!x)throw Error(m);};
  function veto(run,why){
    try{run();}catch(e){check(e.message===why,e.message);return;}
    throw Error("missing "+why);
  }
  check(io.sha(data)==="2acee52f0a2d42263f6007fd8decaaaed9fe31aba071edf83e37996daafff5a3" &&
    !p.approved && p.admitted===0 && !p.physical_checked,"receipt");
  check(p.reports.map(r=>r.rows.reduce((n,t)=>n+Number(t[5]),0)).join()===
    "61098083,8531520,916962,1729788,1008271817,111923566,421595","USD");
  check(p.reports.every(r=>r.rows.every((t,i)=>t[7]===i+1 && t[6]===r.accession &&
    t[8]===r.day && t[10]===p.period) && !r.first_public && !r.latest_position_update &&
    !r.effective_date && !r.trade_date),"source");
  const [a,b]=p.chains;
  check(a.map(x=>x.remaining).join()==="2591,0,0,1785,0" &&
    a.map(x=>x.dependency_only).join()==="0,806,806,0,0" &&
    a[4].ledger[1].reasons.length===2 && a[2].before===806,"dependent addition");
  check(b.map(x=>x.remaining).join()==="93,93,93,0,0" &&
    b.every(x=>!x.dependency_only && x.ledger[0].reasons.includes("superseded")),"replacement");
  const rows=p.reports.slice(4,6).flatMap(x=>x.rows);
  const views=Object.fromEntries(Object.keys(p.hashes).map(k=>[k,api.sorted(rows,k)]));
  api.verify(io,p,views);
  check(p.shared.length===43 && p.shared.reduce((n,s)=>n+s[3].length,0)===65,"collisions");
  for(const k of Object.keys(views)){
    const run=x=>api.verify(io,p,{...views,[k]:x});
    veto(()=>run(views[k].slice(1)),"control membership");
    for(const a of p.blocked){
      const t=rows[0].slice();t[6]=a;t[7]=999999;
      veto(()=>run([t,...views[k].slice(1)]),"whole accession leak");
    }
  }
  const evidence=p.reports.filter(r=>p.blocked.includes(r.accession));
  for(const r of evidence)for(const t of r.rows)
    veto(()=>api.verify(io,p,{...views,source:[t]}),"whole accession leak");
  veto(()=>api.chain([p.reports[0],p.reports[3]],"source"),"chain");
  veto(()=>api.prepare({...io,read:k=>k.startsWith("w")?"":io.read(k)}),"witness");
  veto(()=>api.checkCandidate(p,{},{},""),"candidate");
  veto(()=>api.checkCandidate(p,{...p,sha256:io.sha(data)}, {bytes:data.length,sha256:io.sha(data)},io.sha(data)),"candidate");
  veto(()=>api.bindLedger(io,{...p,approved:true}),"source receipt");
  veto(()=>api.bindLedger(io,p,null,null,null,null,null,io.read("CapitalSignal/data/ownership_market/manifest.json"),{},""),"candidate");
  const stale={...p,tag:"ownership-market-20260930-715e49b01273e0f3"};
  veto(()=>api.bindLedger(io,stale),"source receipt");
  return data;
}

if(typeof process!=="undefined" && process.argv[1]?.endsWith("test_firm_chain_scope130.mjs")){
  const {readFileSync,writeFileSync,createReadStream}=await import("node:fs");
  const {join}=await import("node:path");
  const {createHash}=await import("node:crypto");
  const {gunzipSync}=await import("node:zlib");
  const api=await import("../scripts/firm_chain_scope130.mjs");
  const [root,witness,out,...args]=process.argv.slice(2);
  if(!out || ![0,7].includes(args.length))
    throw Error("MAIN COMMENT_DIR NEW_OUTPUT [PRIVATE_DIR SCOPE125 PIN125 SCOPE127 SCOPE129 FIRM_DIR PIN_SQLITE]");
  const io={read:k=>readFileSync(k.startsWith("w")?join(witness,k.slice(1)+".txt"):join(root,k)),
    sha:x=>createHash("sha256").update(x).digest("hex"),unpack:b=>gunzipSync(b).toString("utf8"),text:b=>b.toString("utf8")};
  const source=test(api,io);
  let result=source;
  if(args.length){
    const [dir,path,pin,overlay,old,firm,candidatePin]=args;
    const hash=createHash("sha256");let bytes=0;
    for await(const chunk of createReadStream(join(firm,"firm.sqlite"))){hash.update(chunk);bytes+=chunk.length;}
    const bound=api.bindLedger(io,JSON.parse(source),n=>readFileSync(join(dir,n)),readFileSync(path),
      pin,readFileSync(overlay),readFileSync(old),readFileSync(join(firm,"receipt.json")),
      {sha256:hash.digest("hex"),bytes},candidatePin);
    result=JSON.stringify(bound)+"\n";
  }
  writeFileSync(out,result,{flag:"wx",mode:0o600});
  console.log(io.sha(result));
}
