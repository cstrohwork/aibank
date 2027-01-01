// Node 22+. Use repository root at the pinned main and a fresh private output path.
export function test(api,io){
  const assert=(x,label)=>{if(!x)throw Error(label);};
  const p=api.prepare(io),data=JSON.stringify(p)+"\n";
  assert(io.sha(data)==="6935061ff2262e7f6ce6a645c4fdce8ac2f14936b87b2da8e2047b3d43e9edb1","receipt");
  assert(!p.approved && !p.admitted && !p.exportable && p.census.length===96 && p.issuers.length===87 &&
    p.quarantined.length===9 && new Set([...p.issuers,...p.quarantined].map(x=>x.cik)).size===96,"scope");
  assert(p.census.reduce((n,c)=>n+c.fact_count,0)===314555 && p.census.every((x,i)=>x.rank===850+i &&
    p.files[i].startsWith(x.cik+"-")),"denominator");
  const doc=c=>JSON.parse(io.text(io.read("CapitalSignal/data/fundamentals/read_projection/"+p.files.find(f=>f.startsWith(c+"-")))));
  const facts=c=>JSON.parse(io.unpack(io.read("CapitalSignal/data/fundamentals/companyfacts/"+c+".json.gz")));
  let errors=0,axes=0,count=0,bridges=0,excluded=0;
  const keys=new Set();
  for(const h of p.quarantined){
    assert(!h.exportable && !h.admitted && !h.metrics,"quarantine");
    if(h.errors){
      const cache=facts(h.cik);
      for(const e of h.errors){
        const r=cache.fields[e.metric][e.ordinal-1];
        assert(r.accn===e.accession && r.filed===e.filed && r.end===e.end && r.end>r.filed && !api.visible(r),"date");
        errors++;
      }
    }else{
      const d=doc(h.cik);
      assert((h.reason==="no_current_us_quarter"?(h.periods[1][0]<"2026-01-01" || !d.views.quarterly.statement_history.sources.some(t=>t[2]==="10-Q")):!h.periods[1].length) && h.periods[0].join()===d.views.annual.statement_history.periods.join()
        && h.periods[1].join()===d.views.quarterly.statement_history.periods.join(),"short axis");
      axes++;
    }
  }
  assert(errors===17 && axes===2,"holds");
  for(const b of p.issuers){
    const d=doc(b.cik),cache=facts(b.cik);
    const history={fy:d.views.annual.statement_history,q:d.views.quarterly.statement_history};
    assert(b.dependencies.length===35,"vintage slots");
    for(const [i,dep] of b.dependencies.entries()){
      const row=b.metrics[i],a=dep.availability;
      assert(i===dep.metric_index && row.key[6]===p.version && row.formula_version===p.version,"identity");
      if(row.reason){assert(a===null,"held vintage");continue;}
      const selected=row.input_ids.map(id=>b.evidence[id]);
      assert(a.last_input_filed_on===selected.map(x=>x.filed).sort().at(-1) &&
        a.filings.length===new Set(selected.map(x=>x.accession)).size &&
        selected.every(s=>a.filings.some(f=>s.accession===f.accession && s.filed===f.filed && s.form===f.form)),"dependencies");
    }
    for (const [id,s] of Object.entries(b.evidence)){
      const [kind,j]=id.split("/");
      const tuple=[s.accession,s.filed,s.form,s.taxonomy,s.tag,s.start_date,s.end_date,s.value,s.unit,s.source_url_override];
      assert(JSON.stringify(tuple)===JSON.stringify(history[kind].sources[j]),"detached evidence");
      assert(!("frame" in s) && s.source_url_override===null && s.source_url===cache.source_url,"lineage");
      if(s.cache_ordinal) {
        const r=cache.fields[s.cache_metric][s.cache_ordinal-1];
        assert(r.start===s.start_date && r.end===s.end_date && r.val===s.value && r.accn===s.accession &&
          r.unit===s.unit && r.tag===s.tag && r.taxonomy===s.taxonomy && r.form===s.form &&
          r.filed===s.filed && (r.frame??null)===s.cache_frame,"cache link");
      } else {
        assert(["10-KT","S-1"].includes(s.form),"unmatched input");
        excluded++;
      }
      for(const r of [...s.rivals,...s.revenueRivals]){
        const v=cache.fields[r.metric][r.ordinal-1];
        assert(v.val===r.val && v.accn===r.accn && v.val!==s.value && v.start===s.start_date && v.end===s.end_date,"rival");
      }
      assert([...s.rivals,...s.revenueRivals].every(api.visible),"rival cutoff");
    }
    function amount(name,period,j){
      const h=history[period==="annual"?"fy":"q"];
      function operand(metric,k){
        const row=h.statements[metric==="revenue"?"income_statement":"cash_flow"][metric][k];
        const raw=row[4].map(ref=>h.sources[ref][7]);
        assert(row[0]===raw[0]-(raw[1]??0) && row[1]==="USD","normalized amount");
        return row[0];
      }
      let sum=0;
      for(let k=j;k<j+(period==="ttm"?4:1);k++) {
        if(name==="free_cash_flow" || name==="fcf_margin"){
          const cash=operand("operating_cash_flow",k)-operand("capital_expenditure",k);
          sum+=name==="fcf_margin"?cash/operand("revenue",k):cash;
        }else sum+=operand(name,k);
      }
      return sum;
    }
    for(const [key,x] of Object.entries(b.bridges)){
      const [name,j]=key.split("/");
      const raw=x.ids.map(id=>b.evidence[id]);
      assert(!x.reason && [1,3].includes(raw.length) && raw[0].form==="10-K","anchor");
      const amountFromAnnual=raw[0].value+(raw.length===3?raw[1].value-raw[2].value:0);
      assert(x.amount===amountFromAnnual && x.amount===amount(name,"ttm",Number(j)),"bridge proof");
      bridges++;
    }
    assert(b.metrics.length===35,"slots");
    for(const r of b.metrics) {
      const key=JSON.stringify(r.key);
      assert(!keys.has(key) && r.value===null && !r.exportable && r.cik===b.cik,"key or leak");
      keys.add(key);
      assert(r.input_ids.every(id=>b.evidence[id]),"reference");
      if(r.review_value===null){assert(r.status==="held" && r.reason,"null reason");continue;}
      if(r.period_type==="ttm")assert(r.bridge_ids.length===(r.calculation==="actual"?1:2)*
        (r.metric==="free_cash_flow"?2:1) && r.bridge_ids.every(k=>b.bridges[k] && !b.bridges[k].reason),"TTM");
      count++;
      assert(!r.reason && r.status==="source_review" && r.input_ids.length &&
        r.input_ids.every(id=>{
          const s=b.evidence[id];
          return s.cache_ordinal && !s.conflict && !s.revenueRivals.length &&
            s.end_date<=s.filed && s.filed<=r.as_of && ["10-Q","10-K"].includes(s.form);
        }),"unsafe input");
      const x=amount(r.metric,r.period_type,0);
      let expected=x;
      if(r.calculation!=="actual"){
        const years=Number(r.calculation.match(/\d+/)?.[0]||1);
        const j=r.period_type==="annual"?years:r.calculation==="qoq"?1:4;
        const y=amount(r.metric,r.period_type,j);
        expected=r.metric==="fcf_margin"?(x-y)*100:Math.pow(x/y,1/years)-1;
      }
      assert(Math.abs(r.review_value-expected)<1e-10,"independent amount");
    }
  }
  assert(count===1641 && keys.size===3045 && bridges===212 && excluded===6,"coverage");
  const b=p.issuers[0],r=b.metrics[0],id=r.input_ids[0],e=b.evidence[id];
  assert(b.dependencies[0].availability.last_input_filed_on==="2026-03-23","filed boundary");
  function veto(row,x,reason){
    try{api.availability(row,x);}catch(err){assert(err.message===reason,"unexpected error");return;}
    throw Error("no veto");
  }
  veto({...r,as_of:"2026-03-22"},b.evidence,"source chronology");
  veto(r,{[id]:{...e,filed:"2026-02-29"}},"source chronology");
  veto({...r,input_ids:[id,"peer"]},{[id]:e,peer:{...e,filed:"2026-03-22"}},"accession metadata conflict");
  const checks=p.issuers.flatMap(x=>x.comparisons.map(c=>[x.cik,c,x.metrics[c.metric_index]]));
  assert(p.census.every(x=>x.listed_as_of_directory) && checks.length===168,"listed cohort");
  const held=[];
  for(const [cik,c,row] of checks){
    assert(row.calculation==="yoy" && row.period_type==="quarterly","quarter comparison");
    if(c.reason){
      assert(c.reason===row.reason && row.review_value===null && c.steps.at(-1).starts.includes(null),"gap");
      held.push(cik);
    }else{
      assert(c.steps.length===4 && c.steps.filter(s=>s.fy_end).length===1 && c.steps.every(s=>
        s.days>=84 && s.days<=98 && s.starts.every(v=>Date.parse(v)-Date.parse(s.prev)===86400000)),"contiguous");
    }
  }
  assert(held.sort().join()==="0001374690,0001484778,0001484778,0001484778","specific gaps");
  const d=doc(b.cik),metric=b.metrics[b.comparisons[0].metric_index];
  d.views.annual.statement_history.periods=[];
  assert(api.alignment(d,metric).reason==="fiscal_boundary_count","missing year end");
  d.views.quarterly.statement_history.periods[1]=d.views.quarterly.statement_history.periods[2];
  assert(api.alignment(d,metric).reason==="irregular_intervening_step","missing quarter");
  let failed=false;
  try{api.prepare({...io,read:()=>""});}catch(err){failed=err.message==="directory pin";}
  assert(failed,"unverified listings");
  return data;
}

if (typeof process !== "undefined" && process.argv[1]?.endsWith("test_us_cash_scope127.mjs")) {
  const {readFileSync,writeFileSync}=await import("node:fs");
  const {join}=await import("node:path");
  const {createHash}=await import("node:crypto");
  const {gunzipSync}=await import("node:zlib");
  const api=await import("../scripts/us_cash_scope127.mjs");
  const [root,file,...extra]=process.argv.slice(2);
  if (!root || !file || extra.length) throw Error("ROOT NEW_PRIVATE_OUTPUT");
  const io={read:p=>readFileSync(join(root,p)),text:x=>x.toString("utf8"),
    unpack:x=>gunzipSync(x).toString("utf8"),sha:x=>createHash("sha256").update(x).digest("hex")};
  const result=test(api,io);
  writeFileSync(file,result,{flag:"wx",mode:0o600});
  console.log(io.sha(result));
}
