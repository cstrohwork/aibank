// Node 22+ . A supplied group runs only its byte-pinned replay.
export function test(api,io){
  const ok=(v,msg)=>{if(!v)throw Error(msg);};
  function rejects(fn,reason){
    try{fn();}catch(e){ok(e.message===reason,e.message);return;}
    throw Error("missing veto "+reason);
  }
  const root="CapitalSignal/data/fundamentals/";
  const data=api.replay(io),p=JSON.parse(data),keys=new Set();
  ok(!p.approved && !p.exportable && p.admitted===0 && p.issuers.length===14,"scope");
  const windows=p.issuers.flatMap(x=>x.windows);
  ok(windows.length===28 && windows.filter(x=>x.missing).length===26 &&
    windows.filter(x=>x.reason).length===1 && !windows.some(x=>x.reason && x.missing),"coverage");
  const [bio,cw,ecl,hsy]=p.issuers;
  ok([bio,cw,ecl,hsy].map(i=>i.windows[0].q4).join()==="693200000,946981000,4196000000,3091021000" &&
    cw.windows[1].q4===824313000 && hsy.windows[1].q4===2887540000,"six gaps");
  const prior=bio.windows[1];
  ok(prior.reason==="competing_revenue" && prior.q4===null && prior.ttm===null && prior.margin===null &&
    prior.audit[2].candidates.join()==="91,92" && prior.audit[2].selected===null &&
    bio.revenue.find(r=>r.ordinal===343).tag.endsWith("IncludingAssessedTax"),"BIO hold");

  let held=0;
  for(const i of p.issuers){
    const d=JSON.parse(io.text(io.read(root+"read_projection/"+i.file)));
    const a=d.views.annual.statement_history,q=d.views.quarterly.statement_history;
    const cf=q.statements.cash_flow,rev=q.statements.income_statement.revenue;
    const raw=JSON.parse(io.unpack(io.read(root+"companyfacts/"+i.cik+".json.gz"))).fields;
    for(const {ordinal,...r} of i.revenue)
      ok(JSON.stringify(raw.revenue[ordinal-1])===JSON.stringify(r),"revenue ordinal");
    for(const c of Object.values(i.cash)){
      const f=raw[c.cache_metric][c.cache_ordinal-1];
      ok(f.accn===c.accession && f.filed===c.filed && f.tag===c.tag && f.val===c.value &&
        f.start===c.start_date && f.end===c.end_date && f.unit==="USD","cash ordinal");
    }
    for(const [j,w] of i.windows.entries()){
      const offset=j*4,annual=a.statements.income_statement.revenue[j];
      const source=a.sources[annual[4][0]],fy=raw.revenue[w.audit[0].selected-1];
      ok(annual[3]==="reported" && annual[0]===fy.val && a.periods[j]===w.quarter_end &&
        source[0]===fy.accn && source[1]===fy.filed && source[4]===fy.tag,"annual source");
      ok(w.last_input_filed_on<=p.vintage && q.periods[offset]===w.period_end &&
        (rev[offset+3]===null)===w.missing,"dates");
      if(w.reason){ok(i===bio && j===1,"unexpected hold");continue;}
      const sum=(cells,n)=>cells.slice(offset,offset+n).reduce((v,c)=>v+c[0],0);
      const nine=raw.revenue[w.audit[2].selected-1];
      if(!j)ok(nine.val===rev.slice(4,7).reduce((v,c)=>v+c[0],0),"prior strip");
      ok(w.q4===annual[0]-nine.val && (w.missing || rev[offset+3][0]===w.q4),"fourth quarter");
      const fcf=sum(cf.operating_cash_flow,4)-sum(cf.capital_expenditure,4);
      ok(w.ttm===w.q4+sum(rev,3) && w.margin===fcf/w.ttm,"strip reconciliation");
    }
    ok(i.metrics.length===9,"slots");
    for(const [k,r] of i.metrics.entries()){
      keys.add(JSON.stringify(r.key));
      ok(!r.exportable && r.value===null && r.cik===i.cik && r.formula_version===p.version,"isolation");
      if(i===bio && k%3!==0){
        ok(r.review_value===null && r.status==="held" && r.reason===prior.reason,"propagation");
        held++;continue;
      }
      const field=["q4","ttm","margin"][Math.floor(k/3)];
      const [x,y]=i.windows.map(w=>w[field]);
      const v=[x,y,field==="margin"?(x-y)*100:x/y-1][k%3];
      ok(!r.reason && r.status==="source_review" && r.last_input_filed_on<=p.vintage &&
        Math.abs(v-r.review_value)<1e-12,"metric");
    }
  }
  ok(keys.size===126 && held===6,"ledger");
  const anchor=bio.cash[prior.cash_ids[2]],f=bio.revenue.find(r=>r.ordinal===92);
  ok(api.match(bio.revenue,anchor).reason==="competing_revenue" &&
    api.match([f,f],anchor).reason==="duplicate_ordinal" && api.match([f],anchor).fact===f,"rivals");
  for(const change of [{start:"2024-01-02"},{unit:"EUR"},{accn:"0000012208-24-000063"},
    {tag:"SalesRevenueNet"},{filed:"2026-12-24"}]){
    const ref=change.filed?{...anchor,filed:change.filed}:anchor;
    ok(api.match([{...f,...change}],ref).reason==="unbound_revenue","wrong source");
  }
  rejects(()=>api.prepare(io,"0"),"group");
  rejects(()=>api.prepare({...io,read:path=>path.endsWith(".gz")?new Uint8Array(0):io.read(path)},"1"),"packed pin");
  for(let n=0;n<4;n++){
    const reads=[],group=String(n+1);
    const part=JSON.parse(api.replay({...io,read:path=>{reads.push(path);return io.read(path);}},group));
    ok(part.group===group && JSON.stringify(part.issuers)===JSON.stringify(p.issuers.slice(4*n,4*n+4)) &&
      reads.length===1+2*part.issuers.length && new Set(reads).size===reads.length,"bounded replay");
  }
  return data;
}

if (typeof process !== "undefined" && process.argv[1]?.endsWith("test_us_revenue_scope131.mjs")){
  const {readFileSync,writeFileSync}=await import("node:fs");
  const {join}=await import("node:path");
  const {createHash}=await import("node:crypto");
  const {gunzipSync}=await import("node:zlib");
  const api=await import("../scripts/us_revenue_scope131.mjs");
  const [root,file,group,...extra]=process.argv.slice(2);
  if(!root || !file || extra.length)throw Error("ROOT NEW_PRIVATE_OUTPUT [GROUP]");
  const io={read:p=>readFileSync(join(root,p)),text:x=>x.toString("utf8"),
    unpack:x=>gunzipSync(x).toString("utf8"),sha:x=>createHash("sha256").update(x).digest("hex")};
  const result=group===undefined?test(api,io):api.replay(io,group);
  writeFileSync(file,result,{flag:"wx",mode:0o600});
  console.log(io.sha(result));
}
