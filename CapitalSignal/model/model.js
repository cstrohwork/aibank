(()=>{'use strict';const $=id=>document.getElementById(id),money=n=>Number.isFinite(n)?new Intl.NumberFormat('en-US',{style:'currency',currency:'USD',notation:Math.abs(n)>=1e6?'compact':'standard',maximumFractionDigits:2}).format(n):'Unavailable',pct=n=>Number.isFinite(n)?(n*100).toFixed(1)+'%':'Unavailable';let data,current,security,scenario='base',rows=[],selectionVersion=0;
function metric(label,value){const d=document.createElement('div');d.className='metric';const s=document.createElement('span'),v=document.createElement('strong');s.textContent=label;v.textContent=value;d.append(s,v);return d}
async function json(path){const r=await fetch(path,{cache:'no-store'});if(!r.ok)throw Error('Data request failed ('+r.status+')');return r.json()}
async function init(){
    try {
        const status = await json('../data/fundamentals/model_status.json');
        const coverage = status.coverage;
        $('coverage').replaceChildren(
            metric('Issuers ingested', coverage.ingested_issuers.toLocaleString() + ' / ' + coverage.unique_issuers.toLocaleString()),
            metric('Issuers with modeling inputs', coverage.model_ready_issuers.toLocaleString()),
            metric('Universe securities', coverage.securities.toLocaleString())
        );
        $('gate-detail').textContent = 'Last published coverage snapshot: ' + new Date(status.updated_at).toLocaleString() + '. Universe as of ' + status.universe_as_of + '.';
        $('universe-basis').textContent = status.membership_basis;
        $('blockers').textContent = status.activation.blockers.join(' · ');
        const age = Date.now() - Date.parse(status.updated_at);
        const expires = Date.parse(status.expires_at);
        if (!Number.isFinite(age) || age < 0 || age > 36 * 3600 * 1000 || !Number.isFinite(expires) || Date.now() >= expires) {
            throw Error('The published snapshot is stale. Company search requires a fresh, verified dataset.');
        }
        if (!status.activation.ready) {
            $('gate-title').textContent = 'Company modeling is awaiting verified inputs';
            return;
        }
        const latest = await json('../data/fundamentals/model_data.json');
        if (!latest.activation.ready || latest.updated_at !== status.updated_at) {
            throw Error('Manifest changed during load; reload to check the latest coverage.');
        }
        data = latest;
        $('company-picker').hidden = false;
        $('gate-title').textContent = 'Fundamentals ready';
        $('demo-launch').hidden = true;
        $('workspace').hidden = false;
        search();
    } catch (error) {
        $('gate-title').textContent = 'Company modeling is awaiting verified inputs';
        $('gate-detail').append(' ' + error.message);
    } finally {
        $('demo-launch').hidden = Boolean(data);
    }
}
function openDemo() {
    const period = {start: '2025-01-01', end: '2025-12-31'};
    const revenue = {...period, val: 100000000};
    const netIncome = {...period, val: 12000000};
    const sample = {
        baseline: {...period, facts: {revenue, net_income: netIncome, eps_diluted: {val: 2}, operating_cash_flow: {val: 18000000}, capital_expenditure: {val: 6000000}}},
        history: {revenue: [revenue], net_income: [netIncome]}
    };
    $('company-picker').hidden = true;
    $('workspace').hidden = false;
    $('demo-launch').hidden = true;
    showCompany({ticker: 'DEMO', name: 'Illustrative company'}, sample, true);
    $('name').focus();
}
$('demo-launch').addEventListener('click', openDemo);
function search(){const q=$('search').value.trim().toLowerCase();const matched=data.securities.filter(s=>!q||[s.ticker,s.name].some(x=>String(x).toLowerCase().includes(q))).slice(0,12);$('matches').replaceChildren();for(const s of matched){const b=document.createElement('button');b.textContent=s.ticker+' · '+s.name;b.type='button';b.onclick=()=>select(s);$('matches').append(b)}if(!matched.length)$('matches').textContent='No matching company.'}
function addRow(target,values){const tr=document.createElement('tr');for(const v of values){const td=document.createElement('td');td.textContent=v;tr.append(td)}target.append(tr)}
async function select(s){const version=++selectionVersion;$('company').hidden=true;current=null;$('company-status').textContent='Loading sourced company fundamentals…';try{if(Date.now()>=Date.parse(data.expires_at))throw Error('Inputs have expired; reload to verify current coverage.');const meta=data.companies[s.cik];if(!meta?.ready)throw Error('Company modeling inputs are unavailable.');if(!/^model_companies\/\d{10}\.json$/.test(meta.data_file))throw Error('Invalid company data path.');const loaded=await json('../data/fundamentals/'+meta.data_file);if(version!==selectionVersion)return;if(loaded.cik!==s.cik||loaded.dataset_updated_at!==data.updated_at||!loaded.ready)throw Error('Company inputs changed during publication; reload to verify the dataset.');showCompany(s,loaded)}catch(e){if(version===selectionVersion){current=null;$('company').hidden=true;$('company-status').textContent=e.message}}}
function showCompany(s,loaded,demo=false){security=s;current=loaded;$('export').hidden=demo;$('foundation-title').textContent=demo?'Illustrative baseline':'Reported foundation';$('company-status').textContent='';$('company').hidden=false;$('ticker').textContent=s.ticker;$('name').textContent=s.name;$('period').textContent=(demo?'Hypothetical annual baseline: ':'Reported annual baseline: ')+current.baseline.start+' to '+current.baseline.end+' · USD';const f=current.baseline.facts,margin=f.net_income.val/f.revenue.val,fcf=f.operating_cash_flow&&f.capital_expenditure?f.operating_cash_flow.val-f.capital_expenditure.val:null;$('margin').value=String(margin*100);$('fcf-margin').value=Number.isFinite(fcf)?String(fcf/f.revenue.val*100):'';$('fcf-margin').disabled=!Number.isFinite(fcf);$('eps-growth').disabled=!f.eps_diluted;$('facts').replaceChildren(metric('Annual revenue',money(f.revenue.val)),metric('Annual net income',money(f.net_income.val)),metric('Diluted EPS',money(f.eps_diluted?.val)),metric('Annual free cash flow',money(fcf)));$('history').replaceChildren();for(const p of [...current.history.revenue].reverse()){const ni=current.history.net_income.find(n=>n.start===p.start&&n.end===p.end);addRow($('history'),[p.end,money(p.val),money(ni?.val),ni&&p.val>0?pct(ni.val/p.val):'Unavailable'])}$('sources').replaceChildren();if(demo)$('sources').textContent='All baseline values are hypothetical.';else for(const [key,p]of Object.entries(f)){const para=document.createElement('p'),a=document.createElement('a');a.textContent=key+' · '+p.tag+' · filed '+p.filed;a.href=p.accn?'https://www.sec.gov/Archives/edgar/data/'+Number(current.cik)+'/'+p.accn.replaceAll('-','')+'/':'https://www.sec.gov/edgar/browse/?CIK='+current.cik;a.target='_blank';a.rel='noopener';para.append(a);$('sources').append(para)}render()}
function assumptions(){const val=id=>$(id).value.trim()===''?null:Number($(id).value);return {growth:val('growth'),margin:val('margin'),epsGrowth:val('eps-growth'),fcfMargin:val('fcf-margin'),pe:val('pe'),ev:val('ev'),growthSpread:val('growth-spread'),marginSpread:val('margin-spread')}}
function render(){if(!current)return;try{if([...document.querySelectorAll('.inputs input')].some(e=>!e.disabled&&!e.checkValidity()))throw Error('Correct assumptions outside the displayed input limits.');const a=assumptions();rows=ModelCore.project(current.baseline,a,scenario);$('input-error').textContent='';$('projection').replaceChildren();for(const r of rows)addRow($('projection'),[r.year,money(r.revenue),pct(r.netMargin),money(r.netIncome),money(r.eps),money(r.fcf)]);$('scenario-title').textContent=scenario[0].toUpperCase()+scenario.slice(1)+' scenario';const last=rows.at(-1);$('valuation').replaceChildren(metric('Year-five EV at '+a.ev+'× revenue',money(last.enterpriseValue)),metric('Year-five per-share value at '+a.pe+'× EPS',money(last.impliedShareValue)));$('sensitivity').replaceChildren(...[.75,1,1.25].map(scale=>metric((a.pe*scale).toFixed(1)+'× P/E',last.eps>0?money(last.eps*a.pe*scale):'Unavailable')));$('export').disabled=false}catch(e){rows=[];$('projection').replaceChildren();$('valuation').replaceChildren();$('sensitivity').replaceChildren();$('input-error').textContent=e.message;$('export').disabled=true}}
$('search').addEventListener('input',search);document.querySelectorAll('.inputs input').forEach(e=>e.addEventListener('input',render));document.querySelectorAll('[data-case]').forEach(b=>b.onclick=()=>{scenario=b.dataset.case;document.querySelectorAll('[data-case]').forEach(x=>x.setAttribute('aria-pressed',String(x===b)));render()});
$('export').onclick=()=>{if(!data||!rows.length)return;const escape=v=>'"'+String(v??'').replaceAll('"','""')+'"';let records=[['ticker',security.ticker],['company',security.name],['scenario',scenario],['annual_baseline_end',current.baseline.end],['universe_as_of',data.universe_as_of],['source',current.source_url],['projection_basis',data.projection_basis],...Object.entries(assumptions()).map(([k,v])=>['user_assumption_'+k,v]),[],['year','revenue_usd','net_margin','net_income_usd','diluted_eps_usd','free_cash_flow_usd','implied_share_value_usd','enterprise_value_usd'],...rows.map(r=>[r.year,r.revenue,r.netMargin,r.netIncome,r.eps,r.fcf,r.impliedShareValue,r.enterpriseValue])];const url=URL.createObjectURL(new Blob([records.map(r=>r.map(escape).join(',')).join('\r\n')],{type:'text/csv'})),a=document.createElement('a');a.href=url;a.download='model-'+security.ticker.replace(/[^a-z0-9-]/gi,'')+'-'+scenario+'.csv';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000)};init();})();
