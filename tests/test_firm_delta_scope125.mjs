// Regression on retained rows only. Full Parquet proof requires both assets.
export function test(api,io){
  const ok=(x,msg)=>{if(!x)throw Error(msg);};
  function veto(fn,msg){
    try{fn();}catch(e){ok(e.message===msg,e.message);return;}
    throw Error("missing veto "+msg);
  }
  const p=api.prepare(io),data=JSON.stringify(p)+"\n";
  ok(io.sha(data)==="7754cc6bd0969b73548e6a063c1836c32e71193ec56cd66d501e1645631c2283" &&
    !p.membership_verified && !p.approved && !p.admitted,"pin");
  const j=p.june.clock,s=p.september.clock;
  ok(!api.control(j.accession,"2026-09-14").in_day_scope &&
    api.control(j.accession,"2026-09-15").in_day_scope &&
    new Date(j.accepted).toISOString()==="2026-09-14T23:58:31.000Z","after cutoff");
  ok(!api.control(s.accession,"2026-11-16").in_day_scope &&
    !api.control(s.accession,"2026-12-30").in_day_scope &&
    api.control(s.accession,"2026-12-31").in_day_scope &&
    new Date(s.accepted).toISOString()==="2026-12-31T13:59:52.000Z","signature");
  veto(()=>api.control(s.accession,"2026-11-31"),"cutoff");
  ok(p.june.rows.reduce((n,t)=>n+t[5],0)===127701 &&
    p.june.rows.filter(t=>t[5]===0).length===39 &&
    p.june.rows.filter(t=>t[5]<Number(t[4])).length===273 &&
    p.overlap.map(t=>t[1]+"/"+t[2]).join()==="16/3,115/13,140/27,155/28,239/32","distinct portfolios");
  const sort=rows=>rows.slice().sort((a,b)=>{
    for(const i of [0,2,6,7])if(a[i]!==b[i])return a[i]<b[i]?-1:1;
    return 0;
  });
  function replay(rows,next){
    const scan=api.scan(io,p,next);
    for(const t of sort(rows))scan.push(t);
    return scan.finish();
  }
  const first=p.controls,second=[...first,...p.exceptions];
  const a=replay(first,false),b=replay(second,true);
  ok(a.rows===98 && b.rows===130 && a.securities===97 && b.securities===119 &&
    a.reporters===2 && b.reporters===3 && a.common===b.common,"local diff");
  const fixture={...p,before:{position_rows:98,security_count:97,reporter_count:2,filing_count:2},
    after:{position_rows:130,security_count:119,reporter_count:3,filing_count:3}};
  const check=api.compare(fixture,a,b);
  ok(check.pre_exclusion.length===3 && !check.admitted && !check.approved,"ledger");
  veto(()=>api.compare(p,a,b),"physical count");
  veto(()=>api.compare(fixture,a,{...b,common:a.common+"bad"}),"common population");
  veto(()=>replay(first,true),"incomplete");
  veto(()=>replay(second,false),"exception identity");
  veto(()=>replay(second.slice(1),true),"incomplete");
  const wrong=p.exceptions[2].slice();wrong[5]="527000.000000000000";
  veto(()=>replay([...first,wrong],true),"exception identity");
  wrong[7]=999999;
  veto(()=>replay([...first,wrong],true),"exception identity");
  const x=first[0].slice();x[7]=999999;
  veto(()=>replay([x],false),"control identity");
  const r=first[0].slice();r[2]="cik:0000000001";r[6]="0000000001-26-999999";
  const u=r.slice();u[0]="cusip:037833100";
  veto(()=>replay([r,u],true),"duplicate ordinal");
  const scan=api.scan(io,p,true);
  scan.push(first[0]);veto(()=>scan.push(first[0]),"order");
  return data;
}

// Local only. With two retained firm assets, each child reads exactly
// the buffer it hashed. No database, network fetch or temp staging.
if(typeof process!=="undefined" && process.argv[1]?.endsWith("test_firm_delta_scope125.mjs")){
  const {readFileSync,writeFileSync}=await import("node:fs");
  const {join}=await import("node:path");
  const {createHash}=await import("node:crypto");
  const {spawn}=await import("node:child_process");
  const {createInterface}=await import("node:readline");
  const api=await import("../scripts/firm_delta_scope125.mjs");
  const [root,previous,output,...assets]=process.argv.slice(2);
  if(!root || !previous || !output || ![0,2].includes(assets.length))
    throw Error("CURRENT_ROOT OLD_MANIFEST NEW_PRIVATE_OUTPUT [OLD_FIRM_PARQUET NEW_FIRM_PARQUET]");
  const {gunzipSync}=await import("node:zlib");
  const io={read:s=>readFileSync(join(root,s)),previous:()=>readFileSync(previous),
    text:b=>b.toString("utf8"),unpack:b=>gunzipSync(b).toString("utf8"),
    hasher:()=>createHash("sha256"),sha:x=>createHash("sha256").update(x).digest("hex")};
  const data=test(api,io),p=JSON.parse(data);
  const reader=`
import hashlib, json, sys
from pathlib import Path
import pyarrow as pa
import pyarrow.parquet as pq
path, pin, fields = sys.argv[1:]
raw = Path(path).read_bytes()
if hashlib.sha256(raw).hexdigest() != pin:
    raise ValueError("asset digest")
file = pq.ParquetFile(pa.BufferReader(raw))
if file.schema_arrow.names != json.loads(fields):
    raise ValueError("columns")
for batch in file.iter_batches(batch_size=4096, use_threads=False):
    for row in zip(*(c.to_pylist() for c in batch.columns)):
        if row[0] != "firm":
            raise ValueError("wrong lane")
        print(json.dumps(row[1:], ensure_ascii=True, separators=(",", ":")))
`;
  async function physical(idx){
    const target=idx?p.after:p.before;
    const child=spawn("python3",["-I","-c",reader,assets[idx],target.asset,JSON.stringify(api.columns)],
      {stdio:["ignore","pipe","inherit"]});
    const done=new Promise(resolve=>{
      child.once("error",()=>resolve(false));
      child.once("close",code=>resolve(code===0));
    });
    const verifier=api.scan(io,p,idx===1);
    try{
      for await(const l of createInterface({input:child.stdout,crlfDelay:Infinity}))
        verifier.push(JSON.parse(l));
      if(!await done)throw Error("asset reader failed");
      return verifier.finish();
    }finally{if(child.exitCode===null)child.kill();}
  }
  let result=data;
  if(assets.length){
    const before=await physical(0),after=await physical(1);
    result=JSON.stringify({...p,physical:api.compare(p,before,after),membership_verified:true})+"\n";
  }
  writeFileSync(output,result,{flag:"wx",mode:0o600});
  console.log(io.sha(result));
}
