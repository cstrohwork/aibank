// Offline tests and exclusive private output. See the corresponding module.
export function test(api,io) {
  const assert=(ok,label)=>{ if(!ok) throw Error(label); };
  const p=api.prepare(io), data=JSON.stringify(p)+"\n";
  assert(io.sha(data)==="57f3f32ff2cce1d025fbcbd48b438c7ef22f52308752df0b2c6a0eefcf524feb","receipt");
  assert(!p.admitted && !p.exportable && !p.approved,"authority");
  let caught=false;
  try {api.prepare({...io,sha:()=>"drift"});} catch(e){caught=e.message==="projection digest";}
  assert(caught,"pin check");
  assert(api.growth(-1,5).reason==="sign_change" && api.growth(2,0).reason==="zero_base"
    && api.growth(-1,-2).reason==="negative_basis" && api.growth(0,2,3,true).reason==="zero_cagr_endpoint","basis");
  assert(p.issuers.length===43 && p.quarantined.length===5,"scope");
  const keys=new Set();
  let count=0, errors=0, excluded=0;
  for(const h of p.quarantined){
    assert(!p.issuers.some(x=>x.cik===h.cik) && h.errors.length && !h.exportable,"quarantine");
    const c=JSON.parse(io.unpack(io.read("CapitalSignal/data/fundamentals/companyfacts/"+h.cik+".json.gz")));
    for(const e of h.errors){
      const r=c.fields[e.metric][e.ordinal-1];
      assert(e.accession===r.accn && r.end===e.end && r.filed===e.filed && r.filed<r.end,"invalid date");
      errors++;
    }
  }
  assert(errors===11,"chronology");
  for(const b of p.issuers){
    const i=p.files.findIndex(f=>f.startsWith(b.cik+"-"));
    const d=JSON.parse(io.text(io.read("CapitalSignal/data/fundamentals/read_projection/"+p.files[i])));
    const cache=JSON.parse(io.unpack(io.read("CapitalSignal/data/fundamentals/companyfacts/"+b.cik+".json.gz")));
    if(b.cik==="0000825542"){
      const late=cache.fields.net_income.filter(x=>x.filed>p.vintage);
      assert(late.length===5 && late.every(x=>x.accn==="0000825542-26-000075" && !api.visible(x)),"late proxy");
      const snapshot={...cache,fields:{...cache.fields,net_income:cache.fields.net_income.filter(x=>x.filed<=p.vintage)}};
      assert(JSON.stringify(api.calculate(d,snapshot))===JSON.stringify(b),"late facts changed vintage");
    }
    const history={fy:d.views.annual.statement_history,q:d.views.quarterly.statement_history};
    for (const [id,s] of Object.entries(b.evidence)){
      const [kind,j]=id.split("/");
      const tuple=[s.accession,s.filed,s.form,s.taxonomy,s.tag,s.start_date,s.end_date,s.value,s.unit,s.frame];
      assert(JSON.stringify(tuple)===JSON.stringify(history[kind].sources[j]),"detached evidence");
      if(s.cache_ordinal) {
        const r=cache.fields[s.cache_metric][s.cache_ordinal-1];
        assert(r.start===s.start_date && r.end===s.end_date && r.val===s.value && r.accn===s.accession &&
          r.unit===s.unit && r.tag===s.tag && r.taxonomy===s.taxonomy && r.form===s.form &&
          r.filed===s.filed && (r.frame??null)===s.cache_frame,"cache link");
      } else {
        assert(["8-K","20-F","6-K","DEF 14A"].includes(s.form),"unmatched input");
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
    assert(b.metrics.length===35,"slots");
    for(const r of b.metrics) {
      const key=JSON.stringify(r.key);
      assert(!keys.has(key) && r.value===null && !r.exportable && r.cik===b.cik,"key or leak");
      keys.add(key);
      assert(r.input_ids.every(id=>b.evidence[id]),"reference");
      if(r.review_value===null){assert(r.status==="held" && r.reason,"null reason");continue;}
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
  assert(count===892 && keys.size===1505 && excluded===23,"numeric coverage");
  // Mutate a copy of a real source as a regression fixture only. The packet is sealed above.
  const b=p.issuers.find(b=>b.cik==="0000764180"), s=b.evidence["fy/0"];
  const file=p.files.find(f=>f.startsWith(b.cik+"-"));
  const doc=JSON.parse(io.text(io.read("CapitalSignal/data/fundamentals/read_projection/"+file)));
  const cache=JSON.parse(io.unpack(io.read("CapitalSignal/data/fundamentals/companyfacts/"+b.cik+".json.gz")));
  const series=cache.fields.revenue, row=series[s.cache_ordinal-1];
  assert(row.val===s.value && api.visible(row),"control");
  for(const tag of [row.tag,"Revenues"]){
    for(const patch of [{filed:"2026-12-24"},{filed:"2026-02-30"},{filed:null},
      {filed:"2025-12-30"},{form:"8-K"},{taxonomy:"ifrs-full"},{unit:"EUR"},{accn:""}]){
      series.push({...row,tag,val:row.val+1,...patch});
      assert(JSON.stringify(api.calculate(doc,cache))===JSON.stringify(b),"out-of-scope rival");
      series.pop();
    }
    series.push({...row,tag,val:row.val+1,form:"10-K/A",filed:p.vintage});
    const metric=api.calculate(doc,cache).metrics.find(x=>x.metric==="fcf_margin" &&
      x.period_type==="annual" && x.calculation==="actual");
    assert(metric.review_value===null && metric.reason===(tag===row.tag?
      "comparative_vintage_conflict":"revenue_scope_conflict"),"in-scope amendment");
    series.pop();
  }
  return data;
}

if (typeof process !== "undefined" && process.argv[1]?.endsWith("test_us_cash_vintage_scope122.mjs")) {
  const {readFileSync,writeFileSync}=await import("node:fs");
  const {join}=await import("node:path");
  const {createHash}=await import("node:crypto");
  const {gunzipSync}=await import("node:zlib");
  const api=await import("../scripts/us_cash_vintage_scope122.mjs");
  const [root,file,...extra]=process.argv.slice(2);
  if (!root || !file || extra.length) throw Error("ROOT NEW_PRIVATE_OUTPUT");
  const io={read:p=>readFileSync(join(root,p)),text:x=>x.toString("utf8"),
    unpack:x=>gunzipSync(x).toString("utf8"),sha:x=>createHash("sha256").update(x).digest("hex")};
  const result=test(api,io);
  writeFileSync(file,result,{flag:"wx",mode:0o600});
  console.log(io.sha(result));
}
