// Node 22+. Use repository root at the pinned main and a fresh private output path.
export function test(api,io){
  const assert=(x,label)=>{if(!x)throw Error(label);};
  const p=api.prepare(io),data=JSON.stringify(p)+"\n";
  assert(io.sha(data)==="3ef9c97377f1a8fa052c9d1bbdfd96b817a9c308e808570b42fadf4a9f9a28af","receipt");
  assert(!p.approved && !p.admitted && !p.exportable && p.census.length===78 && p.issuers.length===67 &&
    p.quarantined.length===11 && new Set([...p.issuers,...p.quarantined].map(x=>x.cik)).size===78,"scope");
  assert(p.census.reduce((n,c)=>n+c.fact_count,0)===255519 && p.census.every((x,i)=>x.rank===785+i &&
    p.files[i].startsWith(x.cik+"-")),"denominator");
  const doc=c=>JSON.parse(io.text(io.read("CapitalSignal/data/fundamentals/read_projection/"+p.files.find(f=>f.startsWith(c+"-")))));
  const facts=c=>JSON.parse(io.unpack(io.read("CapitalSignal/data/fundamentals/companyfacts/"+c+".json.gz")));
  let errors=0,axes=0,count=0,bridges=0,excluded=0;
  const keys=new Set();
  for(const h of p.quarantined){
    assert(!h.exportable && !h.admitted && !h.metrics,"quarantine");
    if(h.reason==="upstream_digest_review"){
      assert(h.cik==="0001389170" && h.upstream===facts(h.cik).source_sha256,"identity veto");
      continue;
    }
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
  assert(errors===7 && axes===7 && p.quarantined.filter(h=>h.errors).length===3,"holds");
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
        assert(b.cik==="0001094831" && ["fy/0","fy/9"].includes(id) &&
          s.form==="DEF 14A" && s.mapping_hold==="source_unmatched" &&
          b.metrics.filter(r=>r.input_ids.includes(id)).every(r=>r.reason==="scope_or_unit" && r.review_value===null),
          "proxy hold");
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
  assert(count===1318 && keys.size===2345 && bridges===181 && excluded===2 &&
    p.issuers.flatMap(x=>Object.values(x.bridges)).filter(x=>x.reason).length===0 &&
    p.issuers.flatMap(x=>x.metrics).filter(x=>x.reason==="bridge_period_mismatch").length===0,"coverage");
  const all=p.issuers.flatMap(x=>x.metrics);
  assert(all.filter(x=>x.reason==="negative_capex").length===19 &&
    all.filter(x=>x.reason==="53_week_base").length===180,"comparability holds");
  const outside=p.census.filter(x=>!x.listed_as_of_directory);
  assert(outside.length===0 && p.issuers.every(b=>p.census.some(x=>x.cik===b.cik && x.listed_as_of_directory)),"directory segregation");
  const checks=p.issuers.flatMap(x=>x.comparisons.map(c=>[x.cik,c,x.metrics[c.metric_index]]));
  assert(p.census.filter(x=>x.listed_as_of_directory).length===78 && checks.length===136,"listed cohort");
  const held=[];
  for(const [cik,c,row] of checks){
    assert(row.calculation==="yoy" && row.period_type==="quarterly","quarter comparison");
    if(c.reason){
      assert(c.reason===row.reason && row.review_value===null && c.reason==="unverified_intervening_cash_window" &&
        c.steps.at(-1).starts.includes(null) && c.steps.slice(0,-1).every(x=>
          x.starts.every(date=>Date.parse(date)-Date.parse(x.prev)===86400000)),"gap");
      held.push(cik);
    }else{
      assert(c.steps.length===4 && c.steps.filter(s=>s.fy_end).length===1 && c.steps.every(s=>
        s.days>=84 && s.days<=98 && s.starts.every(v=>Date.parse(v)-Date.parse(s.prev)===86400000)),"contiguous");
    }
  }
  assert(held.join()==="","quarter windows");
  const paths=p.issuers.flatMap(x=>x.annual_paths);
  assert(paths.length===329 && paths.filter(x=>x.reason==="intervening_zero").length===0 &&
    paths.filter(x=>x.reason==="intervening_sign_change").length===8,"path coverage");
  const full=p.issuers.filter(b=>b.metrics.every(r=>Number.isFinite(r.review_value)));
  assert(full.map(x=>x.cik).join()==="0001166691,0001398659,0001707925" &&
    p.review.full_issuers===3 && io.sha(full.map(x=>JSON.stringify(x)+"\n").join(""))===p.review.full_sha256,"review subset");
  assert(p.census.every(x=>x.changed) &&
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
  veto(()=>api.select(io,p.census.map((x,i)=>i?x:{...x,changed:false}),p.issuers,p.quarantined),"review identity");
  veto(()=>api.prepare({...io,read:()=>""}),"directory pin");
  const seen=new Set();
  for(const [type,size,expected] of [["annual",17,5],["quarterly",12,10],["ttm",6,30]]){
    const eligible=p.issuers.filter(b=>b.metrics.filter(r=>r.period_type===type && !r.reason).length===size);
    assert(eligible.length===expected,"axes");
    for(let i=0;i<expected;i+=4){
      const group=type+(1+i/4),batch=eligible.slice(i,i+4),reads=[];
      const packet=api.packet(io,group,batch);
      const raw=api.replay({...io,read:path=>{reads.push(path);return io.read(path);}},group);
      assert(raw===JSON.stringify(packet)+"\n" && reads.length===1+2*batch.length &&
        new Set(reads).size===reads.length && !packet.approved && !packet.admitted && !packet.exportable,"bounded");
      for(const [j,x] of packet.packets.entries()){
        assert(!p.quarantined.some(y=>y.cik===x.cik) && x.cells.length===size && x.cik===batch[j].cik,"subset");
        for(const {row,dependency} of x.cells){
          const k=JSON.stringify(row.key);
          assert(row===batch[j].metrics[dependency.metric_index] && row.period_type===type && !seen.has(k) &&
            row.input_ids.every(id=>x.evidence[id]) && row.windows.every(id=>x.windows[id]) &&
            (row.bridge_ids??[]).every(id=>x.bridges[id].ids.every(a=>x.evidence[a])),"source closure");
          seen.add(k);
        }
      }
      veto(()=>api.packet(io,group,batch.slice(1)),"count");
      const bad=JSON.parse(JSON.stringify(batch));
      bad[0].metrics[0].value=0;
      veto(()=>api.packet(io,group,bad),"identity");
    }
  }
  assert(seen.size===385,"unique metric keys");
  for(const g of [0,"annual3","ttm9","quarterly4","__proto__"])veto(()=>api.replay(io,g),"group");
  veto(()=>api.replay({...io,read:p=>p.includes("companyfacts/")?"":io.read(p)},"ttm1"),"cache digest");
  return data;
}

export function drift(api,io,readOld){
  const result=api.vintages(io,readOld),s=JSON.stringify(result)+"\n";
  if(io.sha(s)!=="649b9da4921fd1498205bddecf0d517507c5da9d6949c44c1b2976231acb854e" ||
    result.changes.length!==78 || result.changes.filter(x=>!x.identity).length!==76 ||
    result.changes.some((x,i)=>x.rank!==785+i ||
      (x.identity?x.status!=="upstream_digest_review" || x.upstream[0]===x.upstream[1] :
        x.status!=="retrieval_only" || x.upstream[0]!==x.upstream[1])))
    throw Error("drift census");
  for(const [rank,cik,n] of [[857,"0000002809",1082],[858,"0001389170",5160]]){
    const row=result.changes[rank-785],k="CapitalSignal/data/fundamentals/companyfacts/"+cik+".json.gz";
    const x=JSON.parse(io.unpack(readOld(k))),y=JSON.parse(io.unpack(io.read(k)));
    if(row.cik!==cik || row.identity.fact_count!==n || row.identity.raw_equivalence!==null ||
      row.identity.fields_sha256!==io.sha(JSON.stringify(x.fields)) ||
      JSON.stringify(x.fields)!==JSON.stringify(y.fields))throw Error("identity evidence");
    for(const [bad,why] of [[{...y,entity_name:x.entity_name},"entity name"],
      [{...y,fields:{}},"fact drift"],[{...y,cik:""},"fact drift"]]){
      try{api.metadata(io,cik,x,bad);}catch(e){if(e.message===why)continue;throw e;}
      throw Error("drift bypass");
    }
  }
  try{api.vintages(io,io.read);}catch(e){if(e.message==="vintage bytes")return s;throw e;}
  throw Error("accepted wrong vintage");
}

export function testComplete(api,io){
  let lines="";
  for(const [i,count] of [3].entries()){
    const files=[];
    const data=api.complete({...io,read:p=>{files.push(p);return io.read(p);}},"full"+(i+1));
    if(files.length!==count*2+1 || (new Set(files)).size!==files.length ||
      data.trimEnd().split("\n").length!==count)throw Error("bounded complete");
    lines+=data;
  }
  if(io.sha(lines)!=="e4ed2ebf1096f355ec46e2463ae115d426a5ac8d46d51fa69a857a4b9cfb8110")throw Error("complete population");
  for(const g of ["full0","full2","full01",1]){
    try{api.complete(io,g);}catch(e){if(e.message==="full group")continue;throw e;}
    throw Error("group veto");
  }
  return lines;
}

// Verify the entire supplemental denominator against the ordered tuple
// digest generated from the pinned trees. This is not raw-data verification.
export function audit(io,readScript){
  const rows=[],ids=new Set();
  for(let n=137;n<=147;n++){
    const source=readScript(n);
    const list=name=>{
      const prefix="const "+name+"=";
      const start=source.indexOf(prefix);
      if(start<0 || source.lastIndexOf(prefix)!==start)throw Error("missing or ambiguous manifest");
      return JSON.parse(source.slice(start+prefix.length,source.indexOf(";",start)));
    };
    const facts=list("facts"),files=list("files");
    if(!facts.length || files.length!==facts.length)throw Error("length");
    for(const [i,row] of facts.entries()){
      if(row[4]!==rows.length+1 || ids.has(row[0]) || !files[i].startsWith(row[0]+"-"))throw Error("rank");
      ids.add(row[0]);
      rows.push([...row,files[i]]);
    }
  }
  const data=JSON.stringify(rows)+"\n";
  if(rows.length!==862 || io.sha(data)!=="147a7495d1fe4b8a3b90f8ad431858ef8c7afc670b308b09cfba14acb26ab58d")
    throw Error("manifest digest");
  return data;
}

if(typeof process!=="undefined" && process.argv[1]?.endsWith("test_us_delta_scope147.mjs")){
  const {readFileSync,writeFileSync}=await import("node:fs");
  const {join}=await import("node:path");
  const {createHash}=await import("node:crypto");
  const {gunzipSync}=await import("node:zlib");
  const api=await import("../scripts/us_delta_scope147.mjs");
  const [root,out,group,...extra]=process.argv.slice(2);
  if(!out || (group==="--drift"?extra.length!==1:extra.length!==0))throw Error("MAIN NEW_PRIVATE_OUTPUT [--scope|full1|--complete|annual1-2|quarterly1-3|ttm1-8|--drift PREVIOUS]");
  const io={read:p=>readFileSync(join(root,p)),text:x=>x.toString("utf8"),
    unpack:x=>gunzipSync(x).toString("utf8"),sha:x=>createHash("sha256").update(x).digest("hex")};
  const result=group==="--scope"?audit(io,n=>readFileSync(new URL("../scripts/us_delta_scope"+n+".mjs",import.meta.url),"utf8")):
    group==="--complete"?testComplete(api,io):group?.startsWith("full")?api.complete(io,group):
    group==="--drift"?drift(api,io,p=>readFileSync(join(extra[0],p))):group===undefined?test(api,io):api.replay(io,group);
  writeFileSync(out,result,{flag:"wx",mode:0o600});
  console.log(io.sha(result));
}
