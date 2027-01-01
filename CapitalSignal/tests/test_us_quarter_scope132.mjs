// Node 22+. Without a group, test all 14 and verify each subpacket.
export function test(api,io){
  const ok=(x,msg)=>{if(!x)throw Error(msg);};
  const data=api.replay(io),p=JSON.parse(data),keys=new Set();
  const root="CapitalSignal/data/fundamentals/";
  ok(p.issuers.length===14 && !p.admitted && !p.exportable && !p.approved,"coverage");
  for(const i of p.issuers){
    const d=JSON.parse(io.text(io.read(root+"read_projection/"+i.file)));
    const cache=JSON.parse(io.unpack(io.read(root+"companyfacts/"+i.cik+".json.gz")));
    const q=d.views.quarterly.statement_history,cf=q.statements.cash_flow;
    const rev=q.statements.income_statement.revenue;
    const fy=d.views.annual.statement_history.statements.income_statement.revenue;
    for(const e of Object.values(i.evidence)){
      const r=cache.fields[e.cache_metric][e.cache_ordinal-1];
      ok(r.val===e.value && r.filed===e.filed && r.accn===e.accession &&
        r.start===e.start_date && r.end===e.end_date && r.tag===e.tag &&
        r.unit==="USD" && r.filed<=p.as_of,"cache provenance");
    }
    const amounts=[],margins=[];
    for(const [j,x] of i.quarters.entries()){
      const fcf=cf.operating_cash_flow[j][0]-cf.capital_expenditure[j][0];
      ok(x.end===q.periods[j] && x.fcf===fcf && x.cash_date<=p.as_of,"cash strip");
      if(x.reason){
        ok(i.cik==="0000012208" && j===7 && x.revenue===null && x.revenue_date===null,"BIO");
        amounts.push(null);margins.push(null);continue;
      }
      const rows=x.revenue_ids.map(n=>cache.fields.revenue[n-1]);
      const amount=j%4===3?fy[j>>2][0]-rows[1].val:rev[j][0];
      if(j===3)ok(fy[0][0]===amount+rev.slice(4,7).reduce((s,c)=>s+c[0],0),"Q4");
      ok(rows.every(r=>r.unit==="USD" && r.filed<=p.as_of &&
        r.tag==="RevenueFromContractWithCustomerExcludingAssessedTax") &&
        rows.map(r=>r.filed).sort().at(-1)===x.revenue_date &&
        (rows.length===1?rows[0].val:rows[0].val-rows[1].val)===amount && amount===x.revenue,"revenue");
      amounts.push(amount);margins.push(fcf/amount);
    }
    for(const r of i.metrics){
      keys.add(JSON.stringify(r.key));
      const [j,k]=r.input_ids,margin=r.metric==="fcf_margin",v=margin?margins:amounts;
      ok(!r.exportable && r.value===null && r.cik===i.cik && r.period_end===q.periods[j] &&
        r.calculation===(k===undefined?"actual":k-j===4?"yoy":k-j===1?"qoq":"invalid"),"key");
      const hold=i.cik==="0000012208" && r.input_ids.includes(7)?"competing_revenue":
        i.cik==="0000047111" && (j===2 || j===6) && k===j+1?"duration_mismatch":null;
      ok(r.reason===hold,"hold");
      if(hold){
        ok(r.review_value===null && r.last_input_filed_on===null && r.status==="held","held value");
        continue;
      }
      const v0=k===undefined?v[j]:margin?(v[j]-v[k])*100:(v[j]-v[k])/v[k];
      ok(r.status==="source_review" && r.last_input_filed_on<=p.as_of &&
        Number.isFinite(r.review_value) && Math.abs(v0-r.review_value)<1e-12,"recalculation");
    }
  }
  const rows=p.issuers.flatMap(i=>i.metrics);
  ok(keys.size===364 && rows.filter(x=>x.reason).length===8 &&
    rows.filter(x=>x.sign==="sign_change").length===18 &&
    rows.filter(x=>x.sign==="negative").length===11,"count");
  const qs=p.issuers[1].quarters;
  const probe=change=>api.compare([{...qs[0],...change},...qs.slice(1)],0,1,"fcf_margin");
  for(const [change,reason] of [[{start:"2026-07-02"},"noncontiguous_quarters"],
    [{revenue:0},"zero_revenue"],[{revenue:null},"missing_revenue"],
    [{revenue:-1},"negative_revenue"],[{fcf:null},"missing_cash"]]){
    const r=probe(change);
    ok(r.reason===reason && r.review_value===null,"mutation");
  }
  ok(probe({fcf:0}).sign==="zero","zero cash");
  for(let j=0;j<4;j++){
    const paths=new Set(),group=String(j+1);
    const packet=JSON.parse(api.replay({...io,read:path=>{
      ok(!paths.has(path),"duplicate read");paths.add(path);return io.read(path);
    }},group));
    ok(paths.size===1+2*packet.issuers.length && packet.group===group &&
      JSON.stringify(packet.issuers)===JSON.stringify(p.issuers.slice(j*4,j*4+4)),"packet membership");
  }
  return data;
}

if (typeof process !== "undefined" && process.argv[1]?.endsWith("test_us_quarter_scope132.mjs")){
  const {readFileSync,writeFileSync}=await import("node:fs");
  const {join}=await import("node:path");
  const {createHash}=await import("node:crypto");
  const {gunzipSync}=await import("node:zlib");
  const api=await import("../scripts/us_quarter_scope132.mjs");
  const [root,file,option,...extra]=process.argv.slice(2);
  if(!root || !file || extra.length)throw Error("ROOT NEW_PRIVATE_OUTPUT [GROUP]");
  const io={read:p=>readFileSync(join(root,p)),text:x=>x.toString("utf8"),
    unpack:x=>gunzipSync(x).toString("utf8"),sha:x=>createHash("sha256").update(x).digest("hex")};
  const result=option===undefined?test(api,io):api.replay(io,option);
  writeFileSync(file,result,{flag:"wx",mode:0o600});
  console.log(io.sha(result));
}
