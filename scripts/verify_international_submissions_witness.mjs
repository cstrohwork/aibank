// #57 offline-only staging witness. No fetch, database, production or admission operations.
function makeQueue(q) {
  const seen=new Set(),urls=new Set();
  const result=q.map(x=>{
    if(!/^\d{10}$/.test(x.cik)||!/^\d{10}-\d{2}-\d{6}$/.test(x.accession)||!Number.isInteger(x.count)||x.count<=0||seen.has(x.cik))throw Error("invalid/duplicate issuer");
    seen.add(x.cik);
    const root="https://www.sec.gov/Archives/edgar/data/"+Number(x.cik)+"/"+x.accession.replaceAll("-","")+"/";
    if(!x.urls.length)throw Error("no source URLs");
    for(const url of x.urls){if(!url.startsWith(root)||!/^[A-Za-z0-9_.-]+$/.test(url.slice(root.length))||urls.has(url))throw Error("invalid/duplicate source URL");urls.add(url)}
    return {cik:x.cik,accession:x.accession,fixture_blob:x.blob,currency:x.currency,held_rows:x.count,priority:!!x.priority,document_urls:x.urls,index_url:root+x.accession+"-index.htm",submission_url:"https://data.sec.gov/submissions/CIK"+x.cik+".json",admission:"held"};
  });
  return result;
}

function chronology(queue, root, shards) {
  const fail=s=>{throw Error(s)};
  if(String(root.cik).padStart(10,"0")!==queue.cik)fail("CIK mismatch");
  const date=s=>typeof s==="string"&&/^\d{4}-\d{2}-\d{2}$/.test(s)&&!isNaN(Date.parse(s))&&new Date(s).toISOString().slice(0,10)===s;
  const stamp=s=>typeof s==="string"&&/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:\d{2})$/.test(s)&&date(s.slice(0,10))&&Number.isFinite(Date.parse(s));
  const forms=/^(20-F|40-F|6-K)(\/A)?$/;
  const recent=root.filings?.recent,files=root.filings?.files;
  if(!recent||!Array.isArray(files))fail("missing issuer history");
  const rows=new Map();
  function collect(a) {
    const keys=["accessionNumber","filingDate","reportDate","acceptanceDateTime","form","primaryDocument"];
    if(!a||!keys.every(k=>Array.isArray(a[k])&&a[k].length===a.accessionNumber.length))fail("misaligned filing columns");
    const local=new Set();
    for(let i=0;i<a.accessionNumber.length;i++){
      const row=Object.fromEntries(keys.map(k=>[k,a[k][i]]));
      if(!/^\d{10}-\d{2}-\d{6}$/.test(row.accessionNumber)||!date(row.filingDate))fail("invalid accession/date");
      if(local.has(row.accessionNumber))fail("duplicate accession within filing block");
      local.add(row.accessionNumber);
      if(forms.test(row.form)&&(!stamp(row.acceptanceDateTime)||!row.primaryDocument||!date(row.reportDate)))fail("foreign filing chronology incomplete");
      const prior=rows.get(row.accessionNumber);
      if(prior&&JSON.stringify(prior)!==JSON.stringify(row))fail("conflicting accession");
      rows.set(row.accessionNumber,row);
    }
  }
  collect(recent);
  const cutoff=rows.get(queue.accession)?.filingDate;
  const needed=new Set(),declared=new Set();
  for(const x of files){
    if(!x||typeof x.name!=="string"||!new RegExp("^CIK"+queue.cik+"-submissions-[0-9]+\\.json$").test(x.name)||!date(x.filingFrom)||!date(x.filingTo)||x.filingFrom>x.filingTo||!Number.isSafeInteger(x.filingCount)||x.filingCount<=0)fail("invalid historical shard metadata");
    if(declared.has(x.name))fail("duplicate shard manifest entry");
    declared.add(x.name);
    if(!cutoff||x.filingTo>=cutoff){
      needed.add(x.name);
      const a=shards[x.name];
      if(!a)fail("required historical shard missing");
      if(!Array.isArray(a.filingDate)||a.filingDate.length!==x.filingCount||a.filingDate.some(d=>!date(d)||d<x.filingFrom||d>x.filingTo))fail("shard count/date mismatch");
      const sorted=[...a.filingDate].sort();
      if(sorted[0]!==x.filingFrom||sorted[sorted.length-1]!==x.filingTo)fail("shard boundary mismatch");
      collect(a);
    }
  }
  const selected=rows.get(queue.accession);
  if(!selected||!forms.test(selected.form))fail("selected foreign accession missing");
  const selectedTime=Date.parse(selected.acceptanceDateTime);
  const relevant=[...rows.values()].filter(x=>forms.test(x.form)&&x.accessionNumber!==queue.accession);
  if(relevant.some(x=>Date.parse(x.acceptanceDateTime)===selectedTime))fail("ambiguous foreign acceptance timestamp");
  const later=relevant.filter(x=>Date.parse(x.acceptanceDateTime)>selectedTime).sort((a,b)=>Date.parse(a.acceptanceDateTime)-Date.parse(b.acceptanceDateTime)||a.accessionNumber.localeCompare(b.accessionNumber));
  return {selected,later_foreign_filings:later,required_shards:[...needed].sort(),unique_accessions:rows.size,admission:"held: chronology witness only; original bytes, source line, scope, raw overlap and review still required"};
}

export { makeQueue, chronology };
