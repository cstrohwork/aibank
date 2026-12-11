const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const http=require('node:http');
const {chromium}=require(process.env.OWNERSHIP_PLAYWRIGHT_MODULE || 'playwright');
(async()=>{
 const [, , stagePath, rollbackPath] = process.argv;
 if (!stagePath || !rollbackPath) throw new Error('Provide a staged ownership root and pinned pilot rollback root');
 let active=path.resolve(stagePath);
 const rollback=path.resolve(rollbackPath);
 const data=path.join(active,'CapitalSignal','ownership','data');
 const read=(...parts)=>JSON.parse(fs.readFileSync(path.join(data,...parts),'utf8'));
 const nvda=read('pages','NVDA','index.json');
 const kdp=read('pages','KDP','index.json');
 const kdpFund=read('funds','KDP','index.json');
 const nvdaFiles=Object.keys(nvda.pages).sort();
 const nvdaPage=nvdaFiles.findIndex(file=>
  read('pages','NVDA',file).positions.some(row=>row.manager_cik==='0000002230'));
 assert(nvdaPage>0,'NVDA test manager must be beyond the first page');
 const nvdaRows=read('pages','NVDA',nvdaFiles[nvdaPage]);
 const nvdaRank=nvdaRows.first_rank+nvdaRows.positions.findIndex(row=>row.manager_cik==='0000002230');
 const preview=path.join(__dirname,'..','scripts','ownership_pager_preview.js');
 const server=http.createServer((req,res)=>{
  const url=new URL(req.url,'http://localhost');
  const relative=url.pathname.endsWith('/')?url.pathname+'index.html':url.pathname;
  const source=path.join(active,relative);
  if(!source.startsWith(active+'/')||!fs.existsSync(source))return res.writeHead(404).end();
  res.writeHead(200,{'Content-Type':relative.endsWith('.json')?'application/json':'text/html','Cache-Control':'no-store'});
  res.end(fs.readFileSync(source));
 });
 await new Promise(resolve=>server.listen(0,'127.0.0.1',resolve));
 const browser=await chromium.launch({
  executablePath:process.env.OWNERSHIP_BROWSER_EXECUTABLE || undefined,
  args:['--no-sandbox','--disable-gpu'],
 });
 try{
  const page=await browser.newPage({acceptDownloads:true,viewport:{width:1280,height:900}});
  const origin='http://127.0.0.1:'+server.address().port+'/CapitalSignal/ownership/';
  const ui=suffix=>page.locator('#ownership-preview-'+suffix);
  const status=text=>page.waitForFunction(expected=>document.querySelector('#ownership-preview-status').textContent.includes(expected),text);
  await page.goto(origin+'?ticker=NVDA');
  await page.addScriptTag({path:preview});
  await status('Ranks 1–100 of '+nvda.eligible_managers);
  for(let n=2;n<=nvdaPage+1;n++){
   await ui('next').click();
   await status('Ranks '+((n-1)*100+1)+'–'+(n*100));
  }
  await ui('filter').fill('0000002230');
  await status('1 visible on this page');
  assert.equal(await ui('rows').locator('tr').count(),1);
  assert.equal(await ui('rows').locator('td').nth(1).textContent(),String(nvdaRank));
  const [download]=await Promise.all([page.waitForEvent('download'),ui('export').click()]);
  const csv=fs.readFileSync(await download.path(),'utf8');
  assert.equal(csv.split('\r\n').length,2);
  assert(csv.includes('0001104659-26-117771'));
  assert.equal(download.suggestedFilename(),'NVDA-firm-page-'+(nvdaPage+1)+'.csv');
  console.log('NVDA rank '+nvdaRank+', SEC source and single-row filtered CSV verified');
  await ui('ticker').selectOption('KDP');
  await status('of '+kdp.eligible_managers+' eligible');
  const altered='**/data/funds/KDP/0001.json';
  await page.route(altered,async route=>{
   const response=await route.fetch();
   const body=await response.json();body.positions[0].shares='1';
   await route.fulfill({response,json:body});
  });
  await ui('lane').selectOption('fund');
  await status('Verified ranked data is unavailable');
  assert.equal(await ui('rows').locator('tr').count(),0);
  assert(await ui('export').isDisabled());
  await page.unroute(altered);
  await ui('lane').selectOption('firm');
  await status('of '+kdp.eligible_managers+' eligible');
  await ui('lane').selectOption('fund');
  await status('of '+kdpFund.eligible_funds+' eligible');
  await ui('next').click();
  await status('Ranks 101–200');
  assert.equal(await ui('rows').locator('tr').count(),100);
  await page.setViewportSize({width:390,height:844});
  assert.deepEqual(await page.evaluate(()=>[document.documentElement.scrollWidth,innerWidth]),[390,390]);
  assert(await page.locator('.ownership-preview .scroll').evaluate(e=>e.scrollWidth>e.clientWidth));
  console.log('KDP fund switch, checksum rejection, rank pagination and contained mobile table passed');
  active=rollback;
  await page.goto(origin+'?ticker=KDP');
  await page.addScriptTag({path:preview});
  await status('Verified ranked data is unavailable');
  await page.waitForFunction(()=>document.querySelectorAll('#rows a').length===2);
  assert.match(await page.locator('#rows').textContent(),/FMR LLC/);
  console.log('Pinned KDP pilot rollback remained accessible when paged feeds were removed');
 }finally{await browser.close();server.close();}
})().catch(e=>{console.error(e);process.exit(1);});
