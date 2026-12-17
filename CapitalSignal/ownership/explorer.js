'use strict';
const el = id => document.getElementById(id);
const number = new Intl.NumberFormat('en-US', {maximumFractionDigits: 2});
const usd = new Intl.NumberFormat('en-US', {style: 'currency', currency: 'USD', maximumFractionDigits: 0});
const compact = new Intl.NumberFormat('en-US', {style: 'currency', currency: 'USD', notation: 'compact'});
let snapshot, visible = [], selected = '', sortColumn = 'usd', descending = true, profileVersion = 0;
const cell = (row, value, numeric = false) => {
  const td = row.insertCell();
  if (value instanceof Node) td.append(value);
  else td.textContent = value;
  if (numeric) td.className = 'num';
};
function filing(url, label) {
  const a = document.createElement('a');
  if (!/^https:\/\/www\.sec\.gov\/Archives\/edgar\/data\//.test(url)) return 'Unavailable';
  a.href = url; a.textContent = label; a.target = '_blank'; a.rel = 'noopener';
  return a;
}
function renderProfile(id, scroll) {
  const lane = el('lane').value, portfolio = snapshot.lanes[lane].investors[id];
  const version = ++profileVersion;
  selected = id;
  el('profile').hidden = !portfolio;
  if (!portfolio) return;
  const first = portfolio[0];
  el('investor').textContent = first.name;
  el('metadata').textContent = id + ' · ' + snapshot.period + ' · Showing ' + portfolio.length + ' of ' + first.eligible_securities.toLocaleString() + ' eligible securities';
  el('analytics').textContent = 'EAUM, turnover, style and orientation unavailable for this reporting scope.';
  el('portfolio').replaceChildren();
  for (const p of portfolio) {
    const tr = el('portfolio').insertRow();
    cell(tr, p.issuer || 'Unavailable'); cell(tr, p.security); cell(tr, number.format(p.shares), true);
    cell(tr, usd.format(p.usd), true); cell(tr, filing(p.source, p.filed));
  }
  if (lane === 'firm' && /^cik:\d{10}$/.test(id)) {
    const cik = id.slice(4);
    fetch('../spotlight/investors/' + cik + '/profile.json').then(async response => {
      if (!response.ok) return;
      const p = await response.json(), h = p.holdings_analytics;
      if (version !== profileVersion || p.manager_cik !== cik || p.latest_report_date !== snapshot.period ||
          !h?.available || h.report_date !== snapshot.period || h.accession !== first.accession ||
          h.source !== first.source) return;
      const value = h.reported_long_equity_value_usd;
      const parts = ['Reported long equity (EAUM proxy): ' + (Number.isFinite(value) ? usd.format(value) : 'unavailable'),
        'Turnover: unavailable', 'Style: ' + (p.investor_style || 'unavailable'),
        'Orientation: ' + (p.orientation || 'unavailable')];
      el('analytics').textContent = parts.join(' · ') + '. ' + (h.value_basis || '');
    }).catch(() => {});
  }
  if (scroll) el('profile').scrollIntoView({block:'start'});
}
function investorLink(p) {
  const b = document.createElement('button'); b.className = 'link';
  b.textContent = p.name; b.onclick = () => renderProfile(p.reporter, true); return b;
}
function render() {
  const lane = el('lane').value, ticker = el('issuer').value, query = el('find').value.trim().toLowerCase();
  const view = snapshot.lanes[lane], slice = view.securities[ticker];
  const matches = p => p.name.toLowerCase().includes(query) || p.reporter.toLowerCase().includes(query);
  visible = slice.rows.filter(matches).sort((a,b) => {
    const left = a[sortColumn], right = b[sortColumn];
    if (left == null || right == null) return left == right ? 0 : left == null ? 1 : -1;
    const diff = ['shares','usd','share_change'].includes(sortColumn) ? Number(left)-Number(right) : left.localeCompare(right);
    return descending ? -diff : diff;
  });
  el('title').textContent = snapshot.issuers[ticker][0] + ' (' + ticker + ') · ' + (lane === 'firm' ? 'Institutional firms' : 'Individual funds');
  el('coverage').textContent = snapshot.period + ' · CUSIP ' + snapshot.issuers[ticker][1] + ' · ' + visible.length + ' visible of ' + slice.rows.length + ' published holders · ' + slice.eligible.toLocaleString() + ' eligible in checkpoint';
  el('status').replaceChildren();
  if (query) {
    const list = Object.values(view.investors).map(rows => rows[0]).filter(matches);
    el('status').append('Matching investors across the four securities (' + list.length + '): ');
    for (const p of list) el('status').append(investorLink(p), '  ');
  }
  el('columns').replaceChildren();
  const head = el('columns').insertRow();
  for (const [key,title] of [['name','Reporting entity'],['shares','Shares'],['usd','Reported USD'],['share_change','Share change vs June'],['filed','Filing date']]) {
    const th = document.createElement('th'), b = document.createElement('button');
    th.setAttribute('aria-sort',key === sortColumn ? (descending ? 'descending':'ascending') : 'none');
    b.textContent = title; b.onclick = () => { descending = key === sortColumn ? !descending : ['shares','usd','share_change'].includes(key); sortColumn = key; render(); };
    th.append(b); head.append(th);
  }
  el('rows').replaceChildren();
  for (const p of visible) {
    const tr = el('rows').insertRow(); cell(tr,investorLink(p)); cell(tr,number.format(p.shares),true);
    cell(tr,usd.format(p.usd),true); cell(tr,p.prior_source ? filing(p.prior_source,number.format(p.share_change)) : 'Unavailable',true);
    cell(tr,filing(p.source,p.filed));
  }
  if (!visible.length) { const td = el('rows').insertRow().insertCell(); td.colSpan=5; td.textContent='No matching holder in this published slice.'; }
  const chart = el('chart'); chart.replaceChildren();
  const top = [...visible].sort((a,b)=>Number(b.usd)-Number(a.usd)).slice(0,5);
  if (top.length) {
    const cap = document.createElement('figcaption'); cap.textContent='Largest displayed positions by reported USD'; chart.append(cap);
    for (const p of top) {
      const r=document.createElement('div'), n=document.createElement('span'), t=document.createElement('span'), bar=document.createElement('div'), label=document.createElement('strong');
      r.className='barrow'; n.textContent=p.name; n.title=p.name; bar.className='bar';
      bar.style.width=(Number(top[0].usd)>0 ? 100*Number(p.usd)/Number(top[0].usd) : 0)+'%';
      t.append(bar); label.textContent=compact.format(p.usd); label.title=usd.format(p.usd);
      r.append(n,t,label); chart.append(r);
    }
  }
  el('csv').disabled=!visible.length;
}
el('csv').onclick=()=>{
  const fields=['reporter','name','security','period','shares','usd','share_change','prior_source','accession','source_row','filed','source'];
  const quote=x=>'"'+String(x??'').replace(/^[=+@\t\r]/,"'$&").replaceAll('"','""')+'"';
  const lines=[fields.join(','),...visible.map(p=>fields.map(f=>quote(p[f])).join(','))];
  const url=URL.createObjectURL(new Blob([lines.join('\r\n')],{type:'text/csv;charset=utf-8'}));
  const a=document.createElement('a'); a.href=url;a.download=el('issuer').value+'-'+el('lane').value+'-'+snapshot.period+'.csv';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
};
async function start() {
  const r=await fetch('./data/reported-holdings.json');
  if(!r.ok)throw Error();
  snapshot=await r.json();
  for(const [ticker,[name]] of Object.entries(snapshot.issuers))el('issuer').add(new Option(ticker+' · '+name,ticker));
  const params=new URLSearchParams(location.search), ticker=params.get('ticker')?.toUpperCase();
  if(Object.hasOwn(snapshot.issuers,ticker))el('issuer').value=ticker;
  if(params.get('lane')==='fund')el('lane').value='fund';
  el('lane').onchange=el('issuer').onchange=()=>{renderProfile('',false);render();};
  el('find').oninput=()=>{renderProfile('',false);render();};
  render();
}
start().catch(()=>{el('status').textContent='Ownership records could not be loaded. Reload to retry.';});
