// Node 22+. Use repository root at the pinned main and a fresh private output path.
export function test(api,io){
  const assert=(x,label)=>{if(!x)throw Error(label);};
  const p=api.prepare(io),data=JSON.stringify(p)+"\n";
  assert(io.sha(data)==="8fb8634207898ffca13a20e14fce8cf898352c70db0bdaf56dcefb455168f2b4","receipt");
  assert(!p.approved && !p.admitted && !p.exportable && p.census.length===67 && p.issuers.length===52 &&
    p.quarantined.length===15 && new Set([...p.issuers,...p.quarantined].map(x=>x.cik)).size===67,"scope");
  assert(p.census.reduce((n,c)=>n+c.fact_count,0)===323763 && p.census.every((x,i)=>x.rank===(i<64?722+i:[661,675,701][i-64]) && x.revisit===(i>=64) &&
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
      assert((h.reason==="no_current_us_quarter"?h.periods[1][0]<"2026-01-01":!h.periods[1].length) && h.periods[0].join()===d.views.annual.statement_history.periods.join()
        && h.periods[1].join()===d.views.quarterly.statement_history.periods.join(),"short axis");
      axes++;
    }
  }
  assert(errors===22 && axes===3,"holds");
  for(const b of p.issuers){
    const d=doc(b.cik),cache=facts(b.cik);
    const history={fy:d.views.annual.statement_history,q:d.views.quarterly.statement_history};
    if(history.fy.periods.length===8 && history.q.periods.length===8){
      const old=api.baseline(d,cache);
      const decisions=x=>x.metrics.map(r=>[r.key.slice(0,6),r.review_value,r.reason,r.input_ids,r.windows]);
      assert(JSON.stringify(decisions(old))===JSON.stringify(decisions(b)),"full-history parity");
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
  assert(count===1187 && keys.size===1820 && bridges===155 && excluded===0,"coverage");
  const crh=p.issuers.find(x=>x.cik==="0000849395"),algm=p.issuers.find(x=>x.cik==="0000866291");
  const countReady=b=>b.metrics.filter(m=>!m.reason).length;
  assert(countReady(crh)===19 && countReady(algm)===29,"recovered histories");
  assert(crh.metrics.filter(m=>m.reason==="insufficient_fy_history").length===3 &&
    crh.metrics.filter(m=>m.calculation==="cagr_5y").every(m=>m.reason==="insufficient_fy_history" &&
      m.review_value===null && crh.windows[m.windows.at(-1)][1]===null),"missing FY base");
  assert(algm.metrics.filter(m=>m.reason==="53_week_base").length===6 &&
    algm.metrics.find(m=>m.period_type==="ttm" && m.metric==="free_cash_flow" && m.calculation==="actual")
      .review_value===104434000,"ALGM");
  assert(p.quarantined.find(h=>h.cik==="0000890541").reason==="no_current_us_quarter","BLX");
  const b=crh,d=doc(b.cik),name="operating_cash_flow",a=b.bridges[name+"/0"];
  assert(a.amount===5186000000 && b.bridges[name+"/4"].amount===5440000000,"CRH bridge");
  // Shorten a copy only. Seven actual quarters support the current strip but no prior strip.
  const limited=doc(b.cik);
  limited.views.quarterly.statement_history.periods.pop();
  const q=api.calculate(limited,facts(b.cik)).metrics.filter(m=>m.period_type==="ttm");
  assert(q.find(m=>m.metric===name && m.calculation==="actual").review_value===a.amount &&
    q.filter(m=>m.calculation==="yoy").every(m=>m.reason==="insufficient_quarter_history" &&
      m.review_value===null),"short TTM history");
  // Negative controls mutate only the local document or a copy of the input evidence.
  const prior=a.ids[2],old=b.evidence[prior];
  function altered(change){
    return api.bridge({...b,evidence:{...b.evidence,[prior]:{...old,...change}}},d,name,0);
  }
  assert(altered({value:old.value+1}).reason==="bridge_arithmetic","amount drift");
  assert(altered({start_date:old.end_date}).reason==="bridge_period_mismatch","basis drift");
  const j=a.ids[1].split("/")[1],source=d.views.quarterly.statement_history.sources[j];
  source[9]="https://www.sec.gov/Archives/edgar/data/"+Number(b.cik)+"/"+source[0].replaceAll("-","")+"/R1.htm";
  const changed=api.calculate(d,facts(b.cik));
  const hit=changed.metrics.filter(r=>r.input_ids.includes(a.ids[1]));
  assert(hit.length && hit.every(r=>r.reason==="non_companyfacts_source" && r.review_value===null),"override veto");
  return data;
}

if (typeof process !== "undefined" && process.argv[1]?.endsWith("test_us_short_history_scope125.mjs")) {
  const {readFileSync,writeFileSync}=await import("node:fs");
  const {join}=await import("node:path");
  const {createHash}=await import("node:crypto");
  const {gunzipSync}=await import("node:zlib");
  const api=await import("../scripts/us_short_history_scope125.mjs");
  const [root,file,...extra]=process.argv.slice(2);
  if (!root || !file || extra.length) throw Error("ROOT NEW_PRIVATE_OUTPUT");
  const io={read:p=>readFileSync(join(root,p)),text:x=>x.toString("utf8"),
    unpack:x=>gunzipSync(x).toString("utf8"),sha:x=>createHash("sha256").update(x).digest("hex")};
  const result=test(api,io);
  writeFileSync(file,result,{flag:"wx",mode:0o600});
  console.log(io.sha(result));
}
