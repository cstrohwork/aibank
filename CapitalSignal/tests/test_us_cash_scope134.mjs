// Node 22+. Use repository root at the pinned main and a fresh private output path.
export function test(api,io){
  const assert=(x,label)=>{if(!x)throw Error(label);};
  const p=api.prepare(io),data=JSON.stringify(p)+"\n";
  assert(io.sha(data)==="83db23f57e04d05cab4e0d30263b06339a70bcc0840eb78094241a3deb6d426d","receipt");
  assert(!p.approved && !p.admitted && !p.exportable && p.census.length===128 && p.issuers.length===107 &&
    p.quarantined.length===21 && new Set([...p.issuers,...p.quarantined].map(x=>x.cik)).size===128,"scope");
  assert(p.census.reduce((n,c)=>n+c.fact_count,0)===557058 && p.census.every((x,i)=>x.rank===1426+i &&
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
      assert((h.reason==="no_current_us_quarter"?(h.periods[1][0]<"2026-01-01" || !d.views.quarterly.statement_history.sources.some(t=>t[2]==="10-Q")):!h.periods[0].length && !d.views.annual.statement_history.periods.length) && h.periods[0].join()===d.views.annual.statement_history.periods.join()
        && h.periods[1].join()===d.views.quarterly.statement_history.periods.join(),"short axis");
      axes++;
    }
  }
  assert(errors===37 && axes===6 && p.quarantined.filter(h=>h.errors).length===15,"holds");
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
      assert(!("frame" in s) && s.source_url===(s.source_url_override??cache.source_url),"lineage");
      if(s.source_url_override!==null){
        assert(s.source_url.startsWith("https://www.sec.gov/Archives/edgar/data/"+Number(b.cik)+"/") &&
          s.taxonomy==="filed_table" && !s.cache_ordinal && s.mapping_hold==="non_companyfacts_source" &&
          b.metrics.filter(x=>x.input_ids.includes(id)).every(x=>x.reason && x.review_value===null),"override hold");
      }
      if(s.cache_ordinal) {
        const r=cache.fields[s.cache_metric][s.cache_ordinal-1];
        assert(r.start===s.start_date && r.end===s.end_date && r.val===s.value && r.accn===s.accession &&
          r.unit===s.unit && r.tag===s.tag && r.taxonomy===s.taxonomy && r.form===s.form &&
          r.filed===s.filed && (r.frame??null)===s.cache_frame,"cache link");
      } else {
        assert(s.form==="10-KT" && s.accession==="0001193125-26-396696" && s.mapping_hold==="source_unmatched" &&
          b.metrics.filter(r=>r.input_ids.includes(id)).every(r=>r.reason && r.review_value===null),"unmatched input");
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
    const pathRows=new Set();
    for(const path of b.annual_paths){
      const {metric_index:i,years,points,reason}=path,r=b.metrics[i];
      assert(!pathRows.has(i) && r.calculation==="cagr_"+years+"y" &&
        r.period_type==="annual" && points.length===years+1,"path key");
      pathRows.add(i);
      const ids=points.flatMap(x=>x.ids);
      assert(ids.length===new Set(ids).size && ids.slice().sort().join()===r.input_ids.slice().sort().join(),"path inputs");
      for(const [j,x] of points.entries()){
        const level=amount(r.metric,"annual",j);
        assert(x.usd===level && Math.sign(level)===x.sign && x.end===history.fy.periods[j] &&
          x.ids.every(id=>b.evidence[id].start_date===x.start && b.evidence[id].end_date===x.end),"path value");
      }
      assert(points[0].usd>0 && points.at(-1).usd>0,"endpoints");
      const expected=points.some(x=>x.usd<0)?"intervening_sign_change":
        points.some(x=>!x.usd)?"intervening_zero":null;
      assert(reason===expected && (r.reason??null)===reason && (r.review_value===null)===!!reason,"path veto");
    }
    assert(b.metrics.every((r,i)=>!r.calculation.startsWith("cagr_") || r.review_value===null ||
      pathRows.has(i)),"untraced cagr");
    for(const [key,x] of Object.entries(b.bridges)){
      if(x.reason){
        const [current,,,fy,before]=x.ids.map(id=>b.evidence[id]);
        const dependent=b.metrics.filter(r=>r.bridge_ids?.includes(key));
        assert(x.reason==="bridge_period_mismatch" && x.amount===null && x.ids.length===5 &&
          fy.form==="10-K" && before.start_date===fy.start_date &&
          Date.parse(current.start_date)>Date.parse(fy.end_date)+86400000 &&
          dependent.length>=2 && dependent.every(r=>r.reason===x.reason && r.review_value===null),
          "discrete quarter cannot stand in for YTD");
        continue;
      }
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
  assert(count===2147 && keys.size===3745 && bridges===279 && excluded===4 &&
    p.issuers.flatMap(x=>Object.values(x.bridges)).filter(x=>x.reason).length===5 &&
    p.issuers.flatMap(x=>x.metrics).filter(r=>r.reason==="bridge_period_mismatch").length===14,"coverage");
  const checks=p.issuers.flatMap(x=>x.comparisons.map(c=>[x.cik,c,x.metrics[c.metric_index]]));
  assert(p.census.every(x=>x.listed_as_of_directory) && checks.length===206,"listed cohort");
  const held=[];
  for(const [cik,c,row] of checks){
    assert(row.calculation==="yoy" && row.period_type==="quarterly","quarter comparison");
    if(c.reason){
      assert(c.reason===row.reason && row.review_value===null && c.reason==="fiscal_boundary_count" &&
        c.steps.length===4 && c.steps.every(x=>x.fy_end),"ambiguous year ends");
      held.push(cik);
    }else{
      assert(c.steps.length===4 && c.steps.filter(s=>s.fy_end).length===1 && c.steps.every(s=>
        s.days>=84 && s.days<=98 && s.starts.every(v=>Date.parse(v)-Date.parse(s.prev)===86400000)),"contiguous");
    }
  }
  assert(held.sort().join()==="0001018724","specific gaps");
  const paths=p.issuers.flatMap(x=>x.annual_paths);
  assert(paths.length===519 && paths.filter(x=>x.reason==="intervening_zero").length===0 &&
    paths.filter(x=>x.reason==="intervening_sign_change").length===24,"path coverage");
  const full=p.issuers.filter(b=>b.metrics.every(r=>Number.isFinite(r.review_value)));
  assert(full.map(x=>x.cik).join()==="0000926326,0001000623,0001005284,0001013934,0001027838,0001037646,0001043277,0001109116,0001289945,0001418135" &&
    p.review.full_issuers===10 && io.sha(full.map(x=>JSON.stringify(x)+"\n").join(""))===p.review.full_sha256,"review subset");
  assert(p.census.filter(x=>x.changed).map(x=>x.rank).join()==="1534" &&
    p.census[108].cik==="0001418135" && p.census[108].fact_count===6475 &&
    p.census.filter(x=>x.reopened).length===0 && p.review.index.reduce((s,x)=>s+x.numeric,0)===count,"current pins");
  const issuer=p.issuers.find(x=>x.annual_paths.some(y=>!y.reason && y.years===5 &&
    x.metrics[y.metric_index].metric==="free_cash_flow"));
  const path=issuer.annual_paths.find(x=>x.years===5 && !x.reason &&
    issuer.metrics[x.metric_index].metric==="free_cash_flow");
  const row=issuer.metrics[path.metric_index],id=path.points[2].ids[0];
  function veto(fn,why){
    try{fn();}catch(err){assert(err.message===why,err.message);return;}
    throw Error("missing veto");
  }
  veto(()=>api.annualPath(issuer,{...row,input_ids:row.input_ids.filter(x=>x!==id)}),"annual source coverage");
  veto(()=>api.annualPath(issuer,{...row,review_value:row.review_value+1}),"annual result");
  const source=issuer.evidence[id];
  const altered={...issuer,evidence:{...issuer.evidence,[id]:{...source,filed:"2026-12-24"}}};
  veto(()=>api.annualPath(altered,row),"annual source");
  veto(()=>api.availability({...row,as_of:"2026-02-29"},issuer.evidence),"no vintage");
  veto(()=>api.availability(row,altered.evidence),"source chronology");
  veto(()=>api.select(io,p.census,p.issuers.slice(1),p.quarantined),"review population");
  veto(()=>api.select(io,p.census.map((x,i)=>i?x:{...x,changed:true}),p.issuers,p.quarantined),"review identity");
  veto(()=>api.prepare({...io,read:()=>""}),"directory pin");
  const pathsRead=[];
  const lines=api.replayComplete({...io,read:path=>{pathsRead.push(path);return io.read(path);}});
  assert(lines===full.map(x=>JSON.stringify(x)+"\n").join("") &&
    pathsRead.length===1+full.length*2 && new Set(pathsRead).size===pathsRead.length,"bounded replay");
  veto(()=>api.verifyComplete(io,full.slice(1)),"complete count");
  const bad=JSON.parse(JSON.stringify(full));
  bad[0].metrics[0].review_value+=1;
  veto(()=>api.verifyComplete(io,bad),"issuer pin");
  bad[0].metrics[0].exportable=true;
  veto(()=>api.verifyComplete(io,bad),"complete eligibility");
  veto(()=>api.replayComplete({...io,read:path=>path.includes("/companyfacts/")?"":io.read(path)}),"cache digest");
  const trailing=p.issuers.filter(x=>!full.includes(x) &&
    x.metrics.filter(r=>r.period_type==="ttm" && !r.reason).length===6);
  assert(trailing.length===31,"additional issuers");
  for(let n=0;n<8;n++){
    const paths=[],group=String(n+1),subset=trailing.slice(n*4,n*4+4);
    const packet=api.trailingPacket(io,group,subset);
    const bytes=api.replayTrailing({...io,read:path=>{paths.push(path);return io.read(path);}},group);
    assert(bytes===JSON.stringify(packet)+"\n" && !packet.approved && !packet.exportable &&
      packet.admitted===0 && paths.length===1+2*subset.length && new Set(paths).size===paths.length,"packet");
    for(const [i,b] of packet.packets.entries()){
      const t=subset[i];
      assert(b.cik===t.cik && b.cells.length===6 && Object.keys(b.bridges).length===4,"coverage");
      for(const {row,dependency} of b.cells){
        assert(row===t.metrics[dependency.metric_index] && row.period_type==="ttm" &&
          row.input_ids.every(k=>b.evidence[k]===t.evidence[k]) && row.windows.every(k=>b.windows[k]) &&
          row.bridge_ids.every(k=>b.bridges[k] && b.bridges[k].ids.every(id=>b.evidence[id])),"links");
      }
    }
  }
  for(const g of ["0","9","01","all",1])veto(()=>api.replayTrailing(io,g),"trailing group");
  veto(()=>api.trailingPacket(io,"1",trailing.slice(0,3)),"trailing count");
  veto(()=>api.trailingPacket(io,"1",[full[0],...trailing.slice(1,4)]),"trailing identity");
  veto(()=>api.trailingPacket(io,"1",trailing.slice(0,4).reverse()),"trailing identity");
  return data;
}

export function testKdp(api,io,frozen){
  const data=api.replayKdp(io,frozen),p=JSON.parse(data);
  if(io.sha(data)!=="85d68a1b2157aec648653bc08aee0fd9a53fe628c7ea0d9e3a7cc415286b2d60" ||
    p.approved || p.exportable || p.admitted)throw Error("KDP receipt");
  const {evidence,bridges,metrics}=p.issuer;
  const certs=["0001418135-26-000016","0001418135-26-000066","0001418135-25-000125"];
  function amount(name,k){
    const b=bridges[name+"/"+k],src=b.ids.map(id=>evidence[id]);
    if(b.reason || src.length!==3 || src.some((s,i)=>s.accession!==certs[i] ||
      s.filed>p.vintage || !s.cache_ordinal || s.unit!=="USD"))throw Error("KDP evidence");
    const v=src[0].value+src[1].value-src[2].value;
    if(v!==b.amount)throw Error("KDP bridge");
    return v;
  }
  const fcf=k=>amount("operating_cash_flow",k)-amount("capital_expenditure",k);
  const now=fcf(0),prior=fcf(4);
  const cells=metrics.filter(x=>x.period_type==="ttm" && x.metric==="free_cash_flow");
  if(now!==2327000000 || prior!==1625000000 || cells.length!==2 ||
    !cells.every(r=>r.period_end==="2026-09-30" && !r.exportable && r.value===null) ||
    cells.find(x=>x.calculation==="actual").review_value!==now ||
    Math.abs(cells.find(x=>x.calculation==="yoy").review_value-(now/prior-1))>1e-12)
    throw Error("KDP FCF");
  try{api.replayKdp(io,io.read("CapitalSignal/data/fundamentals/companyfacts/0001418135.json.gz"));}
  catch(e){if(e.message==="frozen KDP digest")return data;throw e;}
  throw Error("accepted swapped vintage");
}

if (typeof process !== "undefined" && process.argv[1]?.endsWith("test_us_cash_scope134.mjs")) {
  const {readFileSync,writeFileSync}=await import("node:fs");
  const {join}=await import("node:path");
  const {createHash}=await import("node:crypto");
  const {gunzipSync}=await import("node:zlib");
  const api=await import("../scripts/us_cash_scope134.mjs");
  const [root,file,mode,...extra]=process.argv.slice(2);
  if (!root || !file || (mode==="--kdp"?extra.length!==1:extra.length || mode!==undefined && mode!=="--complete" && !/^[1-8]$/.test(mode))) throw Error("ROOT NEW_PRIVATE_OUTPUT [--complete|1-8|--kdp FROZEN_GZIP]");
  const io={read:p=>readFileSync(join(root,p)),text:x=>x.toString("utf8"),
    unpack:x=>gunzipSync(x).toString("utf8"),sha:x=>createHash("sha256").update(x).digest("hex")};
  const result=mode==="--kdp"?testKdp(api,io,readFileSync(extra[0])):mode==="--complete"?api.replayComplete(io):mode===undefined?test(api,io):api.replayTrailing(io,mode);
  writeFileSync(file,result,{flag:"wx",mode:0o600});
  console.log(io.sha(result));
}
