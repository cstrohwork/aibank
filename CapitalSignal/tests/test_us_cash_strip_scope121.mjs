// Offline tests and exclusive private output. See the corresponding module.
export function test(api,io) {
  const assert=(ok,label)=>{ if(!ok) throw Error(label); };
  const p=api.prepare(io), data=JSON.stringify(p)+"\n";
  assert(io.sha(data)==="417fa9910936c94c2cc43e633f61b6b45efac8eddcf636989585decbe171fd9a","receipt");
  assert(!p.admitted && !p.exportable && !p.approved,"authority");
  let caught=false;
  try {api.prepare({...io,sha:()=>"drift"});} catch(e){caught=e.message==="projection digest";}
  assert(caught,"pin check");
  assert(api.growth(-1,5).reason==="sign_change" && api.growth(2,0).reason==="zero_base"
    && api.growth(-1,-2).reason==="negative_basis" && api.growth(0,2,3,true).reason==="zero_cagr_endpoint","basis");
  assert(p.issuers.length===32 && p.pilots.length===4,"scope");
  const keys=new Set(), counts=[0,0], conflicts=new Set();
  for(const [i,b] of [...p.issuers,...p.pilots].entries()){
    const d=JSON.parse(io.text(io.read("CapitalSignal/data/fundamentals/read_projection/"+p.files[i])));
    const cache=JSON.parse(io.unpack(io.read("CapitalSignal/data/fundamentals/companyfacts/"+b.cik+".json.gz")));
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
      } else assert(b.cik==="0000064040" && s.tag==="Capital expenditures","unbound input");
      for(const r of [...s.rivals,...s.revenueRivals]){
        const v=cache.fields[r.metric][r.ordinal-1];
        assert(v.val===r.val && v.accn===r.accn && v.val!==s.value && v.start===s.start_date && v.end===s.end_date,"rival");
      }
      if(s.conflict) conflicts.add(b.cik);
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
      counts[Number(i>=32)]++;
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
  assert(counts.join()==="769,75" && keys.size===1260,"numeric coverage");
  assert([...conflicts].sort().join()==="0000701347,0000715579,0000719220,0000726854","vintage exclusions");
  return data;
}

if (typeof process !== "undefined" && process.argv[1]?.endsWith("test_us_cash_strip_scope121.mjs")) {
  const {readFileSync,writeFileSync}=await import("node:fs");
  const {join}=await import("node:path");
  const {createHash}=await import("node:crypto");
  const {gunzipSync}=await import("node:zlib");
  const api=await import("../scripts/us_cash_strip_scope121.mjs");
  const [root,file,...extra]=process.argv.slice(2);
  if (!root || !file || extra.length) throw Error("ROOT NEW_PRIVATE_OUTPUT");
  const io={read:p=>readFileSync(join(root,p)),text:x=>x.toString("utf8"),
    unpack:x=>gunzipSync(x).toString("utf8"),sha:x=>createHash("sha256").update(x).digest("hex")};
  const result=test(api,io);
  writeFileSync(file,result,{flag:"wx",mode:0o600});
  console.log(io.sha(result));
}
