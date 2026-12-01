"""Build the public investor discovery catalog and reproducible daily selection."""
import datetime as dt
import json
import math
import random
from pathlib import Path
from zoneinfo import ZoneInfo

def build(root):
    out = root / 'CapitalSignal/spotlight/investors'
    today = dt.datetime.now(ZoneInfo('America/New_York')).date()
    records = []
    for path in sorted(out.glob('??????????/profile.json')):
        try:
            p = json.loads(path.read_text())
            a = p.get('holdings_analytics') or {}
            value = a.get('reported_long_equity_value_usd')
            valid = p.get('evidence_status') == 'normalized_usd_validated_not_cover_page_reconciled'
            value = float(value) if valid and value is not None else None
            if value is not None and (not math.isfinite(value) or value < 0): value = None
            filing = a.get('filing_date') or p.get('filing_date')
            try: age = (today - dt.date.fromisoformat(filing)).days
            except (TypeError, ValueError): age = None
            records.append({'cik': p['manager_cik'], 'name': p['investor_name'],
                'city':p.get('city'), 'country':p.get('country'), 'style':p.get('investor_style'),
                'orientation':p.get('orientation'), 'value':value, 'securities':a.get('distinct_positions'),
                'filing':filing, 'period':p.get('latest_report_date'), 'age_days':age,
                'top_five':a.get('top_five_pct'), 'top_ten':a.get('top_ten_pct'),
                'holdings':[{k:h.get(k) for k in ('issuer','cusip','weight_pct')} for h in a.get('top_holdings', [])[:5]], 'changes':a.get('changes'),
                'eligible':bool(value is not None and value > 1_000_000_000 and (a.get('distinct_positions') or 0)>25 and age is not None and 0<=age<=30)})
        except (ValueError, TypeError, KeyError, OSError):
            continue
    # Optional editorial/market signals must be explicitly sourced and dated.
    # No name-based guesses about controversial stocks or synthetic performance.
    signals_path = root / 'CapitalSignal/data/intelligence/spotlight_signals.json'
    signals = json.loads(signals_path.read_text()) if signals_path.exists() else []
    if not isinstance(signals, list): signals = []
    verified = {}
    for s in signals:
        try:
            age = (today - dt.date.fromisoformat(s['as_of'])).days
            if s.get('verified') is True and s.get('source_url','').startswith('https://') and 0<=age<=7 and s.get('kind') in ('performance','volatility','material_event'):
                verified.setdefault(s['cusip'], []).append(s)
        except (KeyError, TypeError, ValueError): pass
    for r in records:
        r['signals'] = [dict(s, portfolio_weight_pct=h.get('weight_pct')) for h in r['holdings'] if (h.get('weight_pct') or 0)>=3 for s in verified.get(h.get('cusip'), [])]
    archive = out / 'daily'
    archive.mkdir(exist_ok=True)
    recent = []
    for path in sorted(archive.glob('*.json'))[-7:]:
        try: recent.append(json.loads(path.read_text()).get('cik'))
        except (ValueError, OSError): pass
    eligible = [r for r in records if r['eligible']]
    pool = [r for r in eligible if r['cik'] not in recent] or eligible
    daypath = archive / (str(today)+'.json')
    previous = json.loads(daypath.read_text()) if daypath.exists() else {}
    selected = next((r for r in eligible if r['cik']==previous.get('cik')), None)
    if selected is None and pool:
        weights = [(1+math.log10(r['value']/1e9))**2 * math.exp(-r['age_days']/14) * (1+min(2,len(r['signals'])*.5)) for r in pool]
        selected = random.Random(str(today)).choices(pool, weights=weights, k=1)[0]
    selection = {'date':str(today), 'cik': selected['cik'] if selected else None,
        'eligible_count':len(eligible), 'methodology':'Filed within 30 days; normalized disclosed long-equity exposure > $1bn and >25 distinct securities. Weighted daily draw favors size, recency and sourced notable holdings. Avoid previous seven features where possible. 13F exposure is an EAUM proxy, not total institutional EAUM.',
        'market_signal_coverage':'Verified, sourced signals within seven days; absent signals receive no bonus.'}
    daypath.write_text(json.dumps(selection, indent=2)+'\n')
    catalog={'as_of':str(today), 'feature':selection, 'investors':records}
    (out/'discover.json').write_text(json.dumps(catalog,separators=(',',':'))+'\n')
    page = root / 'CapitalSignal/spotlight/public.html'
    if page.exists():
        old = out/'index.html'
        if old.exists() and 'investor-results' in old.read_text():
            (out/'research.html').write_text(old.read_text())
        old.write_text(page.read_text())
    return catalog
