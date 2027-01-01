// Node 22+ offline verification. Private output created only after every test succeeds.
export function test(api,io){
  const assert=(x,msg)=>{if(!x)throw Error(msg);};
  const p=api.prepare(io),data=JSON.stringify(p)+"\n";
  assert(io.sha(data)==="b92cb4aa66e9ce1ea3c39c5913a4956c10ccf6bd683e03e03c030e46b727cf36","receipt");
  assert(!p.approved && !p.exportable && !p.admitted && p.batches.length===2,"authority");
  const [a,b]=p.batches;
  assert(a.issuers.length===32 && a.pilots.length===4 && b.issuers.length===43 &&
    b.quarantined.length===5 && b.quarantined.flatMap(h=>h.errors).length===11,"quarantine");
  const overrides=[],keys=new Set(),decisions=["f5d73139aea4a9d40ae3a55c1bb83498e3919bf2ab42a29b567a7556aa00cc3e","3a10adc247e552fed9fdc52fb06056a7643e5fe27e45d3aa22b1f3997d8eaced"];
  let slots=0,defaults=0,exact=0,held=0,review=0;
  for(const [i,q] of p.batches.entries()){
    const issuers=[...q.issuers,...q.pilots],rows=issuers.flatMap(b=>b.metrics);
    const parity=rows.map(r=>[r.key.slice(0,6),r.input_ids,r.status,r.review_value,
      Object.hasOwn(r,"predecessor_reason")?r.predecessor_reason:r.reason]);
    assert(io.sha(JSON.stringify(parity))===decisions[i],"numeric or predecessor decision changed");
    for(const h of q.sources){
      slots+=h.slots;
      defaults+=h.defaults;
      const file=q.files.find(f=>f.startsWith(h.cik+"-"));
      const doc=JSON.parse(io.text(io.read("CapitalSignal/data/fundamentals/read_projection/"+file)));
      const history={fy:doc.views.annual.statement_history,q:doc.views.quarterly.statement_history};
      const tuple=id=>{const [k,j]=id.split("/");return history[k].sources[j];};
      assert(h.slots===history.fy.sources.length+history.q.sources.length &&
        h.defaults===Object.values(history).flatMap(x=>x.sources).filter(t=>t[9]===null).length,"denominator");
      for(const o of h.overrides){
        const t=tuple(o.id);
        assert(t[3]==="filed_table" && t[9]===o.source_url_override && t[9]===o.source_url &&
          JSON.stringify(t)===JSON.stringify(o.tuple),"filed source");
        overrides.push([h.cik,o.id,t[7],o.source_url.split("/").at(-1)].join(":"));
      }
      const x=issuers.find(c=>c.cik===h.cik);
      if(!x){
        assert(q.quarantined.some(c=>c.cik===h.cik) && !h.overrides.length,"quarantine drift");
        continue;
      }
      const cache=JSON.parse(io.unpack(io.read("CapitalSignal/data/fundamentals/companyfacts/"+h.cik+".json.gz")));
      for(const [id,s] of Object.entries(x.evidence)){
        const t=tuple(id);
        assert(!Object.hasOwn(s,"frame") && s.source_url_override===t[9] &&
          s.source_url===(t[9]??doc.issuer.companyfacts_url),"URL semantics");
        if(s.cache_ordinal!==null){
          const r=cache.fields[s.cache_metric][s.cache_ordinal-1];
          assert(t[9]===null && !s.mapping_hold && s.source_url===cache.source_url &&
            [r.accn,r.filed,r.form,r.taxonomy,r.tag,r.start,r.end,r.val,r.unit].every((v,j)=>v===t[j]) &&
            (r.frame??null)===s.cache_frame,"exact Companyfacts only");
          exact++;
        } else assert(s.mapping_hold && s.cache_frame===null && s.cache_metric===null,"false match");
      }
      for(const m of x.metrics){
        const key=JSON.stringify(m.key);
        assert(m.key[6]===q.version && m.formula_version===q.version && !keys.has(key) &&
          m.value===null && !m.exportable,"metric identity");
        keys.add(key);
        if(m.reason) held++; else review++;
      }
      if(h.cik==="0000064040"){
        const s=x.evidence["fy/25"],affected=x.metrics.filter(m=>m.input_ids.includes("fy/25"));
        assert(s.source_url==="https://www.sec.gov/Archives/edgar/data/64040/000006404026000013/R7.htm" &&
          affected.length===12 && affected.every(m=>m.reason==="non_companyfacts_source" &&
          m.predecessor_reason==="scope_or_unit" && m.review_value===null),"SPGI capex");
      }
      if(h.cik==="0000764180"){
        const s=x.evidence["fy/0"];
        assert(s.cache_frame==="CY2025" && s.cache_ordinal===131 && s.source_url_override===null,"cache-only frame");
        const row=tuple("fy/0");
        // Controlled change only on this local test copy. Even a matching tag, value and ordinal cannot rescue HTML.
        row[9]="https://www.sec.gov/Archives/edgar/data/764180/000076418026000017/R7.htm";
        const changed=api.correct(x,doc,q.version),e=changed.evidence["fy/0"];
        const affected=changed.metrics.filter(m=>m.input_ids.includes("fy/0"));
        assert(e.cache_ordinal===null && e.cache_frame===null && e.source_url===row[9] &&
          affected.length>0 && affected.every(m=>m.review_value===null && m.reason==="non_companyfacts_source"),"override veto");
        row[9]=row[9].replace("000017/","000018/");
        let caught=false;
        try{api.correct(x,doc,q.version);}catch(err){caught=err.message==="unverified source override";}
        assert(caught,"wrong filing");
      }
    }
  }
  assert(overrides.sort().join()===["0000320193:fy/1:245232000000:R3.htm","0000320193:q/29:54647000000:R2.htm",
    "0001418135:fy/1:7604000000:R2.htm","0001418135:q/1:3819000000:R2.htm",
    "0000064040:fy/25:195000000:R7.htm","0000064040:fy/29:1170000000:R7.htm"].sort().join(),"direct URLs");
  const frames=g=>g.flatMap(x=>Object.values(x.evidence)).filter(s=>s.cache_frame!==null).length;
  assert(frames(a.issuers)===685 && frames(a.pilots)===78 && frames(b.issuers)===899,"cache metadata");
  assert(slots===18530 && defaults===18524 && exact===2445 && keys.size===2765 && review===1736 && held===1029,"counts");
  return data;
}

if (typeof process !== "undefined" && process.argv[1]?.endsWith("test_us_lineage_scope123.mjs")) {
  const {readFileSync,writeFileSync}=await import("node:fs");
  const {join}=await import("node:path");
  const {createHash}=await import("node:crypto");
  const {gunzipSync}=await import("node:zlib");
  const api=await import("../scripts/us_lineage_scope123.mjs");
  const [root,file,...extra]=process.argv.slice(2);
  if (!root || !file || extra.length) throw Error("ROOT NEW_PRIVATE_OUTPUT");
  const io={read:p=>readFileSync(join(root,p)),text:x=>x.toString("utf8"),
    unpack:x=>gunzipSync(x).toString("utf8"),sha:x=>createHash("sha256").update(x).digest("hex")};
  const result=test(api,io);
  writeFileSync(file,result,{flag:"wx",mode:0o600});
  console.log(io.sha(result));
}
