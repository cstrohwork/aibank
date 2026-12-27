#!/usr/bin/env python3
"""Read-only production static projection acceptance probe; no SEC requests or writes."""
import argparse
import datetime
import gzip
import hashlib
import io
import json
import math
import pathlib
import re
import time
from urllib.request import Request, urlopen

# The existing public site redirects www to the apex host. Start at the
# canonical HTTPS origin and retain the exact-URL/no-redirect gate.
BASE = 'https://ainvestmentbank.ai/CapitalSignal/'
PILOTS = {'NVDA': '0001045810', 'AAPL': '0000320193',
          'KDP': '0001418135', 'SPGI': '0000064040'}
STATEMENTS = {'income_statement', 'balance_sheet', 'cash_flow'}
MAX_MANIFEST = 16 * 1024 * 1024
MAX_BUNDLE = 4 * 1024 * 1024

def require(condition, message):
    if not condition:
        raise ValueError(message)

def digest(body):
    return hashlib.sha256(body).hexdigest()

MANIFEST_TRANSPORT_KEYS = ('transport_schema_version', 'transport_status',
                           'transport_publication_status')
ENTRY_TRANSPORT_KEYS = ('transport_file', 'transport_bytes', 'transport_sha256',
                        'transport_encoding')


def transport_mode(manifest):
    if not any(key in manifest for key in MANIFEST_TRANSPORT_KEYS):
        return 'raw'
    require(type(manifest.get('transport_schema_version')) is int and
            manifest['transport_schema_version'] == 1 and
            manifest.get('transport_status') == 'verified_gzip' and
            manifest.get('transport_publication_status') == 'approved',
            'unsupported or unapproved transport manifest')
    return 'gzip'


def bundle_filename(entry, mode):
    require(isinstance(entry.get('cik'), str) and
            re.fullmatch(r'[0-9]{10}', entry['cik']) and
            isinstance(entry.get('sha256'), str) and
            re.fullmatch(r'[a-f0-9]{64}', entry['sha256']) and
            entry.get('file') == entry['cik'] + '-' + entry['sha256'] + '.json' and
            type(entry.get('bytes')) is int and 1 <= entry['bytes'] <= MAX_BUNDLE,
            'invalid immutable raw bundle reference')
    if mode == 'raw':
        require(not any(key in entry for key in ENTRY_TRANSPORT_KEYS),
                'unexpected transport metadata on raw entry')
        return entry['file']
    require(mode == 'gzip' and entry.get('transport_file') == entry['file'] + '.gz' and
            entry.get('transport_encoding') == 'gzip' and
            isinstance(entry.get('transport_sha256'), str) and
            re.fullmatch(r'[a-f0-9]{64}', entry['transport_sha256']) and
            type(entry.get('transport_bytes')) is int and
            1 <= entry['transport_bytes'] <= MAX_BUNDLE,
            'invalid immutable gzip bundle reference')
    return entry['transport_file']


def require_raw_gzip_headers(headers):
    mime = headers.get('content-type', '').split(';', 1)[0].strip().lower()
    require(mime in ('application/gzip', 'application/x-gzip') and
            not headers.get('content-encoding'),
            'raw gzip HTTP MIME and no Content-Encoding required')


def decode_bundle(entry, manifest, body, headers=None):
    mode = transport_mode(manifest)
    bundle_filename(entry, mode)
    if mode == 'gzip':
        require_raw_gzip_headers(headers or {})
        require(len(body) == entry['transport_bytes'] and
                digest(body) == entry['transport_sha256'],
                'compressed byte or digest mismatch')
        # Read no more than declared raw length + 1, including on hostile input.
        # GzipFile verifies the gzip checksum/trailer when EOF is reached.
        with gzip.GzipFile(fileobj=io.BytesIO(body), mode='rb') as stream:
            body = stream.read(entry['bytes'] + 1)
    require(len(body) == entry['bytes'] and digest(body) == entry['sha256'],
            'raw byte or digest mismatch')
    return body


def fetch(path, cap, *, raw_gzip=False):
    url = BASE + path
    request = Request(url, headers={'User-Agent': 'CapitalSignal production readback',
                                    'Cache-Control': 'no-cache',
                                    'Accept-Encoding': 'identity'})
    start = time.perf_counter()
    with urlopen(request, timeout=12) as response:
        require(response.status == 200, f'HTTP {response.status}: {url}')
        require(response.geturl() == url, f'unexpected redirect: {response.geturl()}')
        headers = {k.lower(): v for k, v in response.headers.items()}
        if raw_gzip:
            require_raw_gzip_headers(headers)
        body = response.read(cap + 1)
    require(len(body) <= cap, f'oversize response: {url}')
    elapsed = (time.perf_counter() - start) * 1000
    return (body, elapsed, headers) if raw_gzip else (body, elapsed)


def valid_date(value):
    if not isinstance(value, str) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}', value):
        return False
    try:
        return datetime.date.fromisoformat(value).isoformat() == value
    except ValueError:
        return False


def check_filed_cutoff(value, cutoff):
    """Check structured filed dates recursively; compact source tuples are separate."""
    if isinstance(value, dict):
        if 'filed' in value:
            filed = value['filed']
            require(valid_date(filed) and filed <= cutoff,
                    'missing, invalid or post-cutoff filing date')
        for child in value.values():
            check_filed_cutoff(child, cutoff)
    elif isinstance(value, list):
        for child in value:
            check_filed_cutoff(child, cutoff)


def check_selected_fact(fact, cik, cutoff):
    """Validate issuer-bound source provenance, not merely a nonempty URL."""
    accession = fact.get('accession')
    require(fact.get('cik') == cik and isinstance(accession, str) and
            re.fullmatch(r'\d{10}-\d{2}-\d{6}', accession) and
            valid_date(fact.get('end_date')) and valid_date(fact.get('filed')) and
            fact['end_date'] <= fact['filed'] <= cutoff,
            'selected fact issuer/accession/date mismatch')
    url = fact.get('source_url')
    companyfacts = f'https://data.sec.gov/api/xbrl/companyfacts/CIK{cik}.json'
    prefix = f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/{accession.replace('-', '')}/"
    require(isinstance(url, str) and (url == companyfacts or
            (url.startswith(prefix) and
             re.fullmatch(r'[A-Za-z0-9_.-]+\.html?', url[len(prefix):], re.IGNORECASE))),
            'selected fact source URL not bound to issuer/accession')


def check_summary_selected(view):
    """Reconcile published summary copies with the selected normalized witnesses."""
    norm, summary = view['normalized'], view['summary']
    require(summary.get('period_end') == norm['period_end'],
            'summary selected period mismatch')
    selected = {row['metric']: row['observation']
                for rows in norm['statements'].values() for row in rows}
    observations, facts = summary['observations'], summary['facts']
    required = {'assets', 'capital_expenditure', 'cash_and_equivalents',
                'current_assets', 'current_liabilities', 'current_long_term_debt',
                'eps_diluted', 'equity', 'gross_profit', 'liabilities',
                'long_term_debt', 'net_income', 'operating_cash_flow',
                'operating_income', 'revenue'}
    require(isinstance(observations, dict) and isinstance(facts, dict) and
            set(observations) == set(facts) == required and required <= set(selected),
            'summary selected metric keys mismatch')
    for metric, obs in observations.items():
        require(obs == selected[metric], 'summary observation differs from normalized witness')
        # Derived discrete and filed-table observations do not masquerade as
        # a direct Companyfacts summary fact.
        expected = (obs['inputs'][0] if obs is not None and
                    obs['method'] in ('reported', 'reported_discrete') else None)
        require(facts[metric] == expected, 'summary direct fact missing or differs')
    require(summary.get('statement_coverage') == norm['coverage'],
            'summary coverage differs from normalized denominator')
    require(summary.get('multiples_status') ==
            'unavailable_without_dated_price_and_share_count_source' and
            summary.get('multiples') == {'pe': None, 'ev_ebitda': None, 'ev_revenue': None},
            'unsupported current multiples must remain unavailable')
    check_summary_derived(view, observations)


# Exact formula contract for the currently retained four-issuer projection.
# TTM candidates and dated market inputs are separately reviewed under #227.
SUMMARY_FORMULAS = {
    'cash_ratio': ('cash_and_equivalents/current_liabilities', '1.0', 'ratio'),
    'current_ratio': ('current_assets/current_liabilities', '1.0', 'ratio'),
    'gross_margin': ('gross_profit/revenue', '1.0', 'ratio'),
    'operating_margin': ('operating_income/revenue', '1.0', 'ratio'),
    'net_margin': ('net_income/revenue', '1.1', 'ratio'),
    'liabilities_to_assets': ('liabilities/assets', '1.0', 'ratio'),
    'free_cash_flow': ('operating_cash_flow-capital_expenditure', '1.0', None),
    'reported_long_term_debt_total': ('long_term_debt+current_long_term_debt', '1.0', None),
    'reported_long_term_debt_less_cash': (
        'long_term_debt+current_long_term_debt-cash_and_equivalents', '1.0', None),
}


def check_summary_derived(view, observations):
    summary = view['summary']
    derived = summary['derived']
    ttm = {'ttm_net_income', 'ttm_operating_income', 'ttm_revenue'} if (
        summary['frequency'] == 'quarterly') else set()
    require(set(derived) == set(SUMMARY_FORMULAS) | ttm,
            'summary derived catalog mismatch')
    require(all(derived[key] is None for key in ttm),
            'TTM requires separately reviewed source lineage')
    history = view.get('statement_history')
    if history is not None:
        require(summary['period_end'] in history['periods'], 'summary history period missing')
        column = history['periods'].index(summary['period_end'])
    for key, (formula, version, output_unit) in SUMMARY_FORMULAS.items():
        item = derived[key]
        cell = None
        if history is not None:
            cells = history['derived'].get(key)
            require(isinstance(cells, list) and len(cells) == len(history['periods']),
                    'summary derived history missing or misaligned')
            cell = cells[column]
            require((item is None) == (cell is None), 'summary derived availability differs')
        if item is None:
            continue
        operands = [observations[name] for name in re.split(r'[+/-]', formula)]
        require(all(o is not None for o in operands), 'missing derived operand')
        require(all(o['end_date'] == summary['period_end'] and
                    o['unit'] == operands[0]['unit'] for o in operands),
                'derived operand period or unit mismatch')
        inputs = [fact for o in operands for fact in o['inputs']]
        require(item.get('formula') == formula and item.get('formula_version') == version and
                item.get('period_end') == summary['period_end'] and
                item.get('unit') == (output_unit or operands[0]['unit']) and
                item.get('inputs') == inputs and
                item.get('input_accessions') == [fact['accession'] for fact in inputs],
                'summary derived formula or source lineage mismatch')
        values = [o['value'] for o in operands]
        if '/' in formula:
            require(values[1] != 0, 'zero derived ratio denominator')
            expected = values[0] / values[1]
        elif key == 'free_cash_flow':
            expected = values[0] - values[1]
        else:
            expected = values[0] + values[1] - (values[2] if len(values) == 3 else 0)
        require(type(item.get('value')) in (int, float) and math.isfinite(item['value']) and
                math.isclose(item['value'], expected, rel_tol=1e-12, abs_tol=1e-12),
                'summary derived arithmetic mismatch')
        if history is not None:
            require(cell[0] == item['value'] and cell[1] == item['unit'],
                    'summary derived value/unit differs from history')


# Compact v1 records preserve ordered source tuples. These are the reviewed
# cumulative concept families in the retained pilot, not generic tag aliases.
CUMULATIVE_TAGS = {
    'financing_cash_flow': 'NetCashProvidedByUsedInFinancingActivities',
    'investing_cash_flow': 'NetCashProvidedByUsedInInvestingActivities',
    'operating_cash_flow': 'NetCashProvidedByUsedInOperatingActivities',
    'share_repurchases': 'PaymentsForRepurchaseOfCommonStock',
    'capital_expenditure': 'PaymentsToAcquirePropertyPlantAndEquipment',
    'depreciation_amortization': 'DepreciationDepletionAndAmortization',
    'dividends_paid': 'PaymentsOfDividends',
}


# Independent pilot acceptance catalog, pinned to the reviewed US producer
# concept catalog v3 at c0c53e33d. The readback is intentionally stdlib-only
# (sparse checkout). A new producer concept requires explicit review here.
DIRECT_TAGS = {
    'revenue': ('RevenueFromContractWithCustomerExcludingAssessedTax', 'Revenues', 'SalesRevenueNet', 'RevenueFromContractWithCustomerIncludingAssessedTax',),
    'net_income': ('NetIncomeLoss', 'ProfitLoss',),
    'equity': ('StockholdersEquity', 'StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest',),
    'assets': ('Assets',),
    'liabilities': ('Liabilities',),
    'operating_income': ('OperatingIncomeLoss',),
    'operating_cash_flow': ('NetCashProvidedByUsedInOperatingActivities',),
    'capital_expenditure': ('PaymentsToAcquirePropertyPlantAndEquipment',),
    'eps_diluted': ('EarningsPerShareDiluted',),
    'shares_outstanding': ('EntityCommonStockSharesOutstanding', 'CommonStockSharesOutstanding',),
    'dividends_per_share': ('CommonStockDividendsPerShareDeclared', 'CommonStockDividendsPerShareCashPaid',),
    'gross_profit': ('GrossProfit',),
    'cost_of_revenue': ('CostOfRevenue',),
    'research_and_development': ('ResearchAndDevelopmentExpense',),
    'selling_general_administrative': ('SellingGeneralAndAdministrativeExpense',),
    'interest_expense': ('InterestExpense',),
    'income_tax_expense': ('IncomeTaxExpenseBenefit',),
    'pretax_income': ('IncomeLossFromContinuingOperationsBeforeIncomeTaxesExtraordinaryItemsNoncontrollingInterest',),
    'eps_basic': ('EarningsPerShareBasic',),
    'weighted_average_diluted_shares': ('WeightedAverageNumberOfDilutedSharesOutstanding',),
    'current_assets': ('AssetsCurrent',),
    'current_liabilities': ('LiabilitiesCurrent',),
    'cash_and_equivalents': ('CashAndCashEquivalentsAtCarryingValue',),
    'inventory': ('InventoryNet',),
    'accounts_receivable': ('AccountsReceivableNetCurrent',),
    'property_plant_equipment': ('PropertyPlantAndEquipmentNet',),
    'goodwill': ('Goodwill',),
    'accounts_payable': ('AccountsPayableCurrent',),
    'long_term_debt': ('LongTermDebtNoncurrent',),
    'current_long_term_debt': ('LongTermDebtCurrent',),
    'retained_earnings': ('RetainedEarningsAccumulatedDeficit',),
    'investing_cash_flow': ('NetCashProvidedByUsedInInvestingActivities',),
    'financing_cash_flow': ('NetCashProvidedByUsedInFinancingActivities',),
    'operating_cash_flow_continuing': ('NetCashProvidedByUsedInOperatingActivitiesContinuingOperations',),
    'operating_cash_flow_discontinued': ('CashProvidedByUsedInOperatingActivitiesDiscontinuedOperations',),
    'investing_cash_flow_continuing': ('NetCashProvidedByUsedInInvestingActivitiesContinuingOperations',),
    'investing_cash_flow_discontinued': ('CashProvidedByUsedInInvestingActivitiesDiscontinuedOperations',),
    'financing_cash_flow_continuing': ('NetCashProvidedByUsedInFinancingActivitiesContinuingOperations',),
    'financing_cash_flow_discontinued': ('CashProvidedByUsedInFinancingActivitiesDiscontinuedOperations',),
    'depreciation_amortization': ('DepreciationDepletionAndAmortization',),
    'dividends_paid': ('PaymentsOfDividends',),
    'share_repurchases': ('PaymentsForRepurchaseOfCommonStock',),
}
# The retained four-issuer compact v1 generation uses only these reviewed
# filed-row labels. These are not XBRL tags or proof of original-source parity.
FILED_HISTORY_TAGS = {
    ('filed_income_statement_row', 'cost_of_revenue'): {'cost of sales'},
    ('filed_annual_cash_flow_row', 'capital_expenditure'): {'capital expenditures'},
    ('filed_annual_cash_flow_row', 'dividends_paid'): {'dividends paid to shareholders'},
}
QUARTERLY_NULL_TTM = {'ttm_net_income', 'ttm_operating_income', 'ttm_revenue'}


def check_history_statement_cell(metric, period, cell, inputs):
    method = cell[3]
    # This readback is scoped to the four retained US USD issuers. Native
    # currency admission requires a separate reviewed identity/currency contract.
    expected_unit = ('shares' if metric in ('shares_outstanding',
                        'weighted_average_diluted_shares') else
                     'USD/shares' if metric in ('eps_basic', 'eps_diluted',
                        'dividends_per_share') else 'USD')
    require(cell[1] == expected_unit and
            all(source[8] == expected_unit for source in inputs),
            'compact statement dimensional unit mismatch')
    require(cell[2] in (None, '') or valid_date(cell[2]), 'invalid compact start date')
    if method in ('reported', 'reported_discrete', 'filed_income_statement_row',
                  'filed_annual_cash_flow_row'):
        require(len(inputs) == 1, 'direct compact history requires one source')
        source = inputs[0]
        require(cell[0] == source[7] and cell[1] == source[8] and
                period == source[6] and (cell[2] or '') == (source[5] or ''),
                'direct history value/unit/period differs from source')
        require((source[3] == 'filed_table') == method.startswith('filed_'),
                'filed history method and source taxonomy differ')
        if method.startswith('filed_'):
            require(source[4].strip().lower() in
                    FILED_HISTORY_TAGS.get((method, metric), set()),
                    'filed history metric/source label mismatch')
        else:
            expected_taxonomy = ('dei' if source[4] == 'EntityCommonStockSharesOutstanding'
                                 else 'us-gaap')
            require(source[3] == expected_taxonomy and
                    source[4] in DIRECT_TAGS.get(metric, ()),
                    'direct history metric/source concept mismatch')
        return
    require(method in ('cumulative_difference', 'scope_aligned_cumulative_difference'),
            'unsupported compact statement method')
    tag = CUMULATIVE_TAGS.get(metric)
    require(tag is not None, 'unsupported cumulative metric')
    if method == 'cumulative_difference':
        tags = [tag, tag]
    else:
        require(metric in ('financing_cash_flow', 'investing_cash_flow',
                           'operating_cash_flow'), 'unsupported scope-aligned metric')
        tags = [tag + 'ContinuingOperations',
                tag.removeprefix('Net') + 'DiscontinuedOperations', tag]
    require([source[4] for source in inputs] == tags and
            all(source[3] == 'us-gaap' for source in inputs),
            'cumulative concept/scope/source order mismatch')
    earlier = inputs[-1]
    require(valid_date(earlier[5]) and valid_date(cell[2]) and
            all(source[5] == earlier[5] and source[8] == cell[1] for source in inputs) and
            all(source[6] == period for source in inputs[:-1]) and
            earlier[6] < period and
            datetime.date.fromisoformat(cell[2]) - datetime.date.fromisoformat(earlier[6]) ==
            datetime.timedelta(days=1),
            'cumulative periods or units mismatch')
    require(cell[0] == sum(source[7] for source in inputs[:-1]) - earlier[7],
            'cumulative arithmetic mismatch')


def check_history_derived_cell(metric, column, cell, statements):
    require(metric in SUMMARY_FORMULAS, 'unsupported compact derived metric')
    formula, _, output_unit = SUMMARY_FORMULAS[metric]
    require(cell[3] == 'derived: ' + formula, 'compact derived formula mismatch')
    keys = re.split(r'[+/-]', formula)
    require(all(key in statements for key in keys), 'missing compact derived operand row')
    operands = [statements[key][column] for key in keys]
    require(all(o is not None for o in operands), 'missing compact derived operand')
    require(all(o[1] == operands[0][1] and (o[2] or '') == (operands[0][2] or '')
                for o in operands) and
            cell[1] == (output_unit or operands[0][1]) and
            (cell[2] or '') == (operands[0][2] or '') and
            cell[4] == [j for o in operands for j in o[4]],
            'compact derived source order/unit/period mismatch')
    values = [o[0] for o in operands]
    if '/' in formula:
        require(values[1] != 0, 'zero compact derived denominator')
        expected = values[0] / values[1]
    elif metric == 'free_cash_flow':
        expected = values[0] - values[1]
    else:
        expected = values[0] + values[1] - (values[2] if len(values) == 3 else 0)
    require(math.isclose(cell[0], expected, rel_tol=1e-12, abs_tol=1e-12),
            'compact derived arithmetic mismatch')


def check_compact_history(view, cutoff):
    """Validate the published compact v1 matrix without expanding missing cells."""
    history = view['statement_history']
    require(type(history.get('schema_version')) is int and
            history['schema_version'] == 1, 'unsupported compact history schema')
    periods, sources = history['periods'], history['sources']
    require(isinstance(periods, list) and 0 < len(periods) <= 8 and
            all(valid_date(date) and date <= cutoff for date in periods) and
            periods == sorted(set(periods), reverse=True),
            'invalid or unordered compact periods')
    require(isinstance(sources, list) and sources, 'missing compact source catalog')
    for source in sources:
        require(isinstance(source, list) and len(source) in (10, 11) and
                isinstance(source[0], str) and
                re.fullmatch(r'\d{10}-\d{2}-\d{6}', source[0]) and
                valid_date(source[1]) and source[1] <= cutoff and
                all(isinstance(source[i], str) and source[i] for i in (2, 3, 4, 8)) and
                valid_date(source[6]) and source[6] <= source[1] and
                (source[5] in (None, '') or
                 valid_date(source[5]) and source[5] <= source[6]) and
                type(source[7]) in (int, float) and math.isfinite(source[7]),
                'invalid compact source lineage or cutoff')
        # Permit the actual retained filing classes; proxy net-income
        # comparatives are source witnesses, not new annual financial filings.
        require(source[2] in ('10-K', '10-Q', '10-K/A', '10-Q/A') or
                (source[2] == 'DEF 14A' and source[3:5] ==
                 ['us-gaap', 'NetIncomeLoss']), 'unsupported compact filing form')
        cik = view['normalized']['cik']
        prefix = f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/{source[0].replace('-', '')}/"
        companyfacts = f'https://data.sec.gov/api/xbrl/companyfacts/CIK{cik}.json'
        # Field 9 is the optional URL in compact v1. Null means the issuer
        # bound SEC index is derived by the UI. No unreviewed trailing field.
        require(len(source) == 10, 'unsupported compact source tuple shape')
        url = source[9]
        require(url is None or (isinstance(url, str) and
                ((source[3] != 'filed_table' and url == companyfacts) or
                 (url.startswith(prefix) and re.fullmatch(
                  r'[A-Za-z0-9_.-]+\.html?', url[len(prefix):], re.IGNORECASE)))),
                'compact source URL not bound to issuer/accession')
        require(source[3] != 'filed_table' or url is not None,
                'filed table witness requires its document URL')
    groups = history['statements']
    require(set(groups) == STATEMENTS and isinstance(history['derived'], dict),
            'compact statement groups mismatch')
    available = 0
    statements = {}
    for group in groups.values():
        require(isinstance(group, dict) and not (set(group) & set(statements)),
                'invalid or duplicate compact statement metric group')
        statements.update(group)
    placeholder_keys = (QUARTERLY_NULL_TTM if
                        view['normalized']['period_type'] == 'quarterly' else set())
    require(set(history['derived']) <= set(SUMMARY_FORMULAS) | placeholder_keys,
            'unsupported compact derived catalog')
    for key in placeholder_keys & set(history['derived']):
        cells = history['derived'][key]
        require(isinstance(cells, list) and len(cells) == len(periods) and
                all(cell is None for cell in cells),
                'compact TTM placeholder must be aligned and entirely unavailable')
    for is_derived, group in ((False, statements), (True, history['derived'])):
        for metric, cells in group.items():
            require(isinstance(cells, list) and len(cells) == len(periods),
                    'compact metric period alignment mismatch')
            for column, cell in enumerate(cells):
                if cell is None:
                    continue
                require(isinstance(cell, list) and len(cell) == 5 and
                        type(cell[0]) in (int, float) and math.isfinite(cell[0]) and
                        isinstance(cell[1], str) and cell[1] and
                        isinstance(cell[3], str) and cell[3] and
                        isinstance(cell[4], list) and cell[4] and
                        all(type(index) is int and 0 <= index < len(sources)
                            for index in cell[4]), 'invalid compact observation/source index')
                require(len(set(cell[4])) == len(cell[4]), 'duplicate compact source index')
                if is_derived:
                    check_history_derived_cell(metric, column, cell, statements)
                else:
                    check_history_statement_cell(metric, periods[column], cell,
                                                 [sources[j] for j in cell[4]])
                available += 1
    norm = view['normalized']
    require(norm['period_end'] in periods, 'normalized period missing from history')
    index = periods.index(norm['period_end'])
    # A fiscal-year-end instant may precede the latest discrete quarter in the
    # history axis (e.g. AAPL); reconcile at the actual selected period, not col 0.
    for statement, rows in norm['statements'].items():
        for row in rows:
            obs = row['observation']
            if obs is None:
                continue
            cells = groups[statement].get(row['metric'])
            require(cells is not None and cells[index] is not None and
                    cells[index][0] == obs['value'] and cells[index][1] == obs['unit'] and
                    cells[index][3] == obs['method'],
                    'normalized value/unit/method differs from matching history period')
            cell = cells[index]
            def source_key(source):
                return tuple('' if value is None else value for value in source[:9])
            actual = [source_key(sources[j]) for j in cell[4]]
            expected = [source_key([fact['accession'], fact['filed'], fact['form'],
                                    fact['taxonomy'], fact['tag'], fact.get('start_date'),
                                    fact['end_date'], fact['value'], fact['unit']])
                        for fact in obs['inputs']]
            require(len(actual) == len(expected) and
                    all(actual.count(key) == expected.count(key) for key in actual),
                    'normalized compact source tuple differs from selected observation lineage')
    require(available > 0, 'empty compact history')
    return {'schema': 'compact-v1', 'periods': len(periods),
            'source_records': len(sources), 'available_history_cells': available}


def check_history(view, cutoff):
    if 'statement_history' in view:
        return check_compact_history(view, cutoff)
    require(bool(view.get('history')) and bool(view.get('cash_flow_history')),
            'missing legacy history')
    return {'schema': 'legacy'}


# Independent retained filed-statement cache receipts. These are derived from
# the source-revision filed_statements files, NOT the published projection.
# Refresh via independent source review for any new generation/source revision;
# unknown revisions fail closed. This checks retained presentation parity only,
# not original SEC acceptance timestamps or full original-document validation.
FILED_RECEIPT_SOURCE_REVISION = 'a2b617cdfd686b9ca6730324fb89acb01d715962'
FILED_RECEIPT_SOURCE_BLOBS = {
    "0000064040": "18c6fb9956df9d1b52a57fafd46f778497d27715",
    "0000320193": "24658c4a5591475fd295315278d4d48b4b04efec",
    "0001045810": "feacf4ce02bc20ec3d777be06754de684a027b8b",
    "0001418135": "73fe43fead91e782074f294f82a9a956883483bc"
}
FILED_RECEIPT_SHA256 = {
    "0000064040/annual/income_statement": "581c5ec774a12e75ded8621e5708523bac41c05140d3e16423df1dec03434ae5",
    "0000064040/annual/balance_sheet": "9359bcae55b8ac3355ad1d0787da31f319a486ed8ab0e33f392ee8c30bb798ce",
    "0000064040/annual/cash_flow": "1db7eed41e4d42266a33adf58cb2a5e063767816300687bbd35a30f748750f98",
    "0000064040/quarterly/income_statement": "cd9b62742c13e9c7dd5b2dca8a96028ca5580f6e55bceb0116d866e629025bd9",
    "0000064040/quarterly/balance_sheet": "8b762f69911be6c0c3b84c826eff884134435e8ad4618959b3a948c29de0069a",
    "0000064040/quarterly/cash_flow": "bce756f46fa1660c3422b5947bd0f2d163d8fa46a06ac905049c4d0c51c90d85",
    "0000320193/annual/income_statement": "ae33ca2c7d040e7b1e86ec07007fe6905a6c9eaaeed7b748668e6d4087e0872a",
    "0000320193/annual/balance_sheet": "3f17562580d4765be8e741e0f2b76b8dd7b1a2eeb2895723eade565ee4a686fb",
    "0000320193/annual/cash_flow": "cd6befe8fe91fcfa615786b4dfb8479bcac13d7bf3e24bc06b5808749cad0617",
    "0000320193/quarterly/income_statement": "e80cf784d15f663d2b5b9ff0fa047ed13d0220547b98416db5b45743dc1322a4",
    "0000320193/quarterly/balance_sheet": "cc56342d48119d7400586b36bfc8cd0bd6cfe43c7058a5e68bbbbe679884db74",
    "0000320193/quarterly/cash_flow": "ba10aab46be1a6778790e0fc4dcc61cc583655b4afaf614a1eb8ac0ee426d877",
    "0001045810/annual/income_statement": "0861dd5dbabc41d374084d5220804a340847d480b93809f1575aa1554fa89d98",
    "0001045810/annual/balance_sheet": "ed40a52ea5c646966fb6a21f45f408c0e81ce82a085cba6e31fbac30a86b3336",
    "0001045810/annual/cash_flow": "56fffe35c0f06137fde528ee59684aac918e9dbeeeb5b8b0193b35339db18212",
    "0001045810/quarterly/income_statement": "7cfcf50eb78e389014d99ca6335d0bcd0f2c962f7272626e8107e20ea5e4b5c7",
    "0001045810/quarterly/balance_sheet": "2c199a078b3bbb6f5f5913fd91a58927bb0132522d8bcf3e02ad770497396990",
    "0001045810/quarterly/cash_flow": "5c5294ca8eedef2435ca8837470d7b92d3aec5905f16b3f1a4e5e2f2601cfcd0",
    "0001418135/annual/income_statement": "fe854b6ab962d50c728f322ccfb6b69f1b3c38e4209ae48547eb369bb06a1efa",
    "0001418135/annual/balance_sheet": "0173bff910ef4b55fb1690588c83989a1f7bb70bbc27179de09ffc1baa3cb164",
    "0001418135/annual/cash_flow": "c4e1cd4fe0a13471c67b00abc606470e00c40145c3d405093e1f1b5f2ea3c363",
    "0001418135/quarterly/income_statement": "f5c96709d3dd385920218fc292d72fe20dcad7b33a6e08a1a8dfa1a82a0ee9dc",
    "0001418135/quarterly/balance_sheet": "c1b8e9d7bd5a02f603f45b93663f12bde23a80d5e3439c7d1f074eaca7c4635f",
    "0001418135/quarterly/cash_flow": "7561364c7cbeb881d0e54017cab85f9a3a843dea93e2d71f8c4fcba48590d533"
}
FILED_RECEIPT_FIELDS = ('accession', 'cik', 'filed', 'form', 'period_end',
                        'period_type', 'rows', 'source_url', 'statement', 'title')


def unique_json_object(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, 'duplicate key in filed rows_json')
        result[key] = value
    return result


def canonical_rows(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=False, allow_nan=False)


def check_rows_json(report):
    require(isinstance(report.get('rows_json'), str), 'filed rows_json missing')
    decoded = json.loads(report['rows_json'], object_pairs_hook=unique_json_object)
    # Python equality conflates bool, int and float. Compare canonical JSON
    # so the redundant serialized representation cannot change cell types.
    require(canonical_rows(decoded) == canonical_rows(report['rows']), 'filed rows_json differs from source-backed rows')


def check_filed_receipt(report, manifest):
    require(manifest['generation'].get('source_revision') == FILED_RECEIPT_SOURCE_REVISION,
            'filed receipt missing for exact source revision')
    require(all(key in report for key in FILED_RECEIPT_FIELDS),
            'filed receipt metadata missing')
    key = '/'.join(report[k] for k in ('cik', 'period_type', 'statement'))
    payload = {k: report[k] for k in FILED_RECEIPT_FIELDS}
    canonical = json.dumps(payload, sort_keys=True, separators=(',', ':'),
                           ensure_ascii=False, allow_nan=False).encode('utf-8')
    require(key in FILED_RECEIPT_SHA256 and digest(canonical) == FILED_RECEIPT_SHA256[key],
            'filed report differs from independent retained-source receipt')
    check_rows_json(report)


def check_bundle(entry, manifest, body):
    cik = entry['cik']
    require(len(body) == entry['bytes'] and digest(body) == entry['sha256'],
            f'byte or digest mismatch: {cik}')
    bundle = json.loads(body)
    require(bundle['generation'] == manifest['generation'] and
            bundle['as_of'] == manifest['as_of'] and
            bundle['issuer']['cik'] == cik and
            bundle['issuer']['ticker'] == entry['ticker'], f'identity mismatch: {cik}')
    cutoff = manifest['as_of']
    require(valid_date(cutoff), 'invalid manifest cutoff')
    evidence = {}
    for frequency in ('annual', 'quarterly'):
        view = bundle['views'][frequency]
        norm = view['normalized']
        require(norm['cik'] == cik and norm['period_type'] == frequency and
                norm.get('as_of') == cutoff and
                valid_date(norm.get('period_end')) and norm['period_end'] <= cutoff and
                norm['coverage'] == entry['coverage'][frequency] and
                set(norm['statements']) == STATEMENTS, f'normalized mismatch: {cik}/{frequency}')
        available = 0
        for rows in norm['statements'].values():
            for row in rows:
                obs = row['observation']
                if obs is None:
                    require(row['status'] == 'unavailable', 'missing observation status')
                    continue
                require(row['status'] == 'available' and obs['unit'] and obs['inputs'] and
                        isinstance(obs['value'], (int, float)) and math.isfinite(obs['value']),
                        'invalid normalized observation')
                require(obs.get('end_date') == norm['period_end'] and
                        obs.get('method') in ('reported', 'reported_discrete',
                            'cumulative_difference', 'scope_aligned_cumulative_difference',
                            'filed_income_statement_row', 'filed_annual_cash_flow_row'),
                        'unsupported selected observation method or period')
                for fact in obs['inputs']:
                    check_selected_fact(fact, cik, cutoff)
                available += 1
        require(available == norm['coverage']['available'] > 0 and
                sum(len(rows) for rows in norm['statements'].values()) ==
                norm['coverage']['catalog_metrics'], 'normalized denominator mismatch')
        filed = view['filed']
        require(len(filed) == 3 and {x['statement'] for x in filed} == STATEMENTS,
                f'filed tables incomplete: {cik}/{frequency}')
        for row in filed:
            accession = row['accession'].replace('-', '')
            prefix = f'https://www.sec.gov/Archives/edgar/data/{int(cik)}/{accession}/'
            require(row['cik'] == cik and row['period_type'] == frequency and
                    row['source_url'].startswith(prefix) and row['rows'] and
                    valid_date(row['period_end']) and valid_date(row['filed']) and
                    row['period_end'] <= row['filed'] <= cutoff,
                    'invalid filed report provenance')
            check_filed_receipt(row, manifest)
        require(view['summary']['cik'] == cik and view['summary'].get('as_of') == cutoff and
                view['summary'].get('frequency') == frequency, 'summary identity/cutoff mismatch')
        # At the view root, 'filed' is a report collection, not a date.
        for child in view.values():
            check_filed_cutoff(child, cutoff)
        check_summary_selected(view)
        history_evidence = check_history(view, cutoff)
        evidence[frequency] = {'coverage': norm['coverage'], 'filed_reports': 3,
                               'history': history_evidence,
                               'normalized_period': norm['period_end'],
                               'filed_periods': sorted({x['period_end'] for x in filed})}
    multiple = bundle['historical_fiscal_multiples']
    market = multiple['inputs']['market']
    eps = multiple['inputs']['eps_fact']
    require(multiple.get('cik') == market.get('cik') == eps.get('cik') == cik and
            multiple.get('as_of') == cutoff and multiple.get('frequency') == 'annual' and
            market.get('ticker') == entry['ticker'], 'historical multiple identity/cutoff mismatch')
    check_filed_cutoff(multiple, cutoff)
    require(all(valid_date(market.get(key)) for key in
                ('price_date', 'disclosed_date', 'fiscal_period_end', 'eps_filed_date')) and
            market['price_date'] <= market['fiscal_period_end'] <= market['disclosed_date'] <= cutoff and
            market['fiscal_period_end'] <= market['eps_filed_date'] <= cutoff and
            multiple.get('price_date') == market['price_date'],
            'historical market date/cutoff mismatch')
    require(eps.get('metric') == 'eps_diluted' and eps.get('fiscal_period') == 'FY' and
            eps.get('taxonomy') == 'us-gaap' and
            eps.get('tag') == 'EarningsPerShareDiluted' and
            eps.get('form') in ('10-K', '10-K/A') and
            eps.get('end_date') == market['fiscal_period_end'] and
            eps.get('filed') == market['eps_filed_date'] and
            eps.get('accession') == market.get('eps_accession') and
            eps.get('unit') == market['currency'] + '/shares' and
            eps.get('value') == market['reported_diluted_eps'] and
            eps.get('source_url') == f'https://data.sec.gov/api/xbrl/companyfacts/CIK{cik}.json',
            'historical EPS fact and disclosed input lineage mismatch')
    for kind in ('price', 'eps'):
        accession = market.get(kind + '_accession')
        require(isinstance(accession, str) and re.fullmatch(r'\d{10}-\d{2}-\d{6}', accession) and
                market.get(kind + '_source_url', '').startswith(
                    f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/{accession.replace('-', '')}/"),
                'historical market accession/source mismatch')
    require(all(type(market.get(key)) in (int, float) and math.isfinite(market[key]) and market[key] > 0
                for key in ('close_price', 'reported_diluted_eps', 'weighted_average_diluted_shares')),
            'invalid historical market inputs')
    require(multiple['basis'] == 'retrospective_fiscal_year_end_not_point_in_time_or_current'
            and market['price_date'] and market['price_source_url'] and market['eps_source_url']
            and market['weighted_average_diluted_shares'] > 0
            and math.isclose(multiple['multiples']['pe'],
                             market['close_price'] / market['reported_diluted_eps'], rel_tol=1e-10),
            'historical P/E mismatch')
    require(multiple['multiples']['ev_ebitda'] is None and
            multiple['multiples']['ev_revenue'] is None, 'unexpected historical EV multiples')
    return evidence

def probe(expected_bytes, reader=fetch):
    expected = json.loads(expected_bytes)
    live, manifest_ms = reader('data/fundamentals/read_projection/manifest.json', MAX_MANIFEST)
    require(live == expected_bytes, 'production manifest does not match pinned repository bytes')
    manifest = json.loads(live)
    entries = manifest['issuers']
    require(manifest['schema_version'] == 1 and
            len(entries) == manifest['selected_issuer_count'] and
            len({x['cik'] for x in entries}) == len(entries), 'manifest count mismatch')
    require(manifest['generation']['sha256'] == expected['generation']['sha256'],
            'generation mismatch')
    available = {f: sum(x['coverage'][f]['available'] for x in entries)
                 for f in ('annual', 'quarterly')}
    denominator = {f: sum(x['coverage'][f]['catalog_metrics'] for x in entries)
                   for f in ('annual', 'quarterly')}
    mode = transport_mode(manifest)
    for entry in entries:
        bundle_filename(entry, mode)
    pilot_entries = {x['ticker']: x for x in entries if x['ticker'] in PILOTS}
    require({k: v['cik'] for k, v in pilot_entries.items()} == PILOTS, 'pilot coverage missing')
    evidence, samples = {}, []
    for ticker, entry in sorted(pilot_entries.items()):
        path = 'data/fundamentals/read_projection/' + bundle_filename(entry, mode)
        for _ in range(3):
            if mode == 'gzip':
                packed, elapsed, headers = reader(path, entry['transport_bytes'], raw_gzip=True)
                body = decode_bundle(entry, manifest, packed, headers)
            else:
                packed, elapsed = reader(path, entry['bytes'])
                body = decode_bundle(entry, manifest, packed)
            evidence[ticker] = check_bundle(entry, manifest, body)
            samples.append(elapsed)
    # Confirm the published workspace actually references this read projection.
    page, page_ms = reader('fundamentals/', 2 * 1024 * 1024)
    workspace, workspace_ms = reader('fundamentals/workspace.js', 2 * 1024 * 1024)
    require(b'workspace.js' in page and b'read_projection/' in workspace,
            'production workspace wiring not found')
    samples.sort()
    return {'generation': manifest['generation'], 'manifest_sha256': digest(live),
            'issuer_count': len(entries), 'transport_mode': mode, 'available_metric_slots': available,
            'catalog_metric_slots': denominator, 'pilot_evidence': evidence,
            'manifest_http_ms': manifest_ms, 'page_http_ms': page_ms,
            'workspace_http_ms': workspace_ms, 'bundle_http_samples': len(samples),
            'bundle_http_p50_ms': samples[math.ceil(.5 * len(samples)) - 1],
            'bundle_http_p95_ms': samples[math.ceil(.95 * len(samples)) - 1],
            'scope': 'live static HTTP transport and exact pinned data readback; not browser interaction, dynamic API latency or full financial statement coverage'}


def replay_retained(expected_bytes, directory):
    """Offline exact-bundle regression; never reports hosted availability."""
    manifest = json.loads(expected_bytes)
    mode = transport_mode(manifest)
    entries = {x['ticker']: x for x in manifest['issuers'] if x['ticker'] in PILOTS}
    require({k: v['cik'] for k, v in entries.items()} == PILOTS, 'pilot coverage missing')
    evidence = {}
    negative_count = 0
    for ticker, entry in sorted(entries.items()):
        filename = bundle_filename(entry, mode)
        with (directory / filename).open('rb') as stream:
            packed = stream.read(MAX_BUNDLE + 1)
        body = decode_bundle(entry, manifest, packed,
                             {'content-type': 'application/gzip'} if mode == 'gzip' else {})
        evidence[ticker] = check_bundle(entry, manifest, body)
        # Replay raw bytes through the gzip verifier with an in-memory test-only
        # declaration. This does not authorize or publish any generation.
        gzip_bytes = gzip.compress(body, mtime=0)
        rehearsal_manifest = dict(manifest, transport_schema_version=1,
                                  transport_status='verified_gzip',
                                  transport_publication_status='approved')
        rehearsal_entry = dict(entry, transport_file=entry['file'] + '.gz',
                               transport_encoding='gzip', transport_bytes=len(gzip_bytes),
                               transport_sha256=digest(gzip_bytes))
        require(check_bundle(entry, manifest, decode_bundle(
            rehearsal_entry, rehearsal_manifest, gzip_bytes,
            {'content-type': 'application/gzip'})) == evidence[ticker],
            'raw/gzip semantic replay differs')
        # Rehash deliberate semantic mutations so a digest rejection alone
        # cannot make this regression pass.
        for frequency in ('annual', 'quarterly'):
            for field in ('cutoff', 'filed', 'history_index', 'history_order',
                          'input_cik', 'input_url', 'observation_period',
                          'observation_method', 'summary_fact', 'summary_observation',
                          'summary_period', 'summary_remove_metric', 'summary_null_direct',
                          'summary_derived_value', 'summary_derived_cik',
                          'summary_derived_formula', 'summary_current_pe'):
                mutated = json.loads(body)
                view = mutated['views'][frequency]
                if field == 'cutoff':
                    view['normalized'].pop('as_of')
                elif field == 'filed':
                    view['filed'][0]['filed'] = '9999-12-31'
                elif field in ('input_cik', 'input_url', 'observation_period', 'observation_method'):
                    obs = next(row['observation'] for rows in view['normalized']['statements'].values()
                               for row in rows if row['observation'] is not None)
                    if field == 'input_cik':
                        obs['inputs'][0]['cik'] = '0000000001'
                    elif field == 'input_url':
                        obs['inputs'][0]['source_url'] = 'https://data.sec.gov/api/xbrl/companyfacts/CIK0000000001.json'
                    elif field == 'observation_period':
                        obs['end_date'] = '1999-12-31'
                    else:
                        obs['method'] = 'unsupported_method'
                elif field == 'summary_fact':
                    next(f for f in view['summary']['facts'].values() if f is not None)['value'] += 1
                elif field == 'summary_observation':
                    next(o for o in view['summary']['observations'].values()
                         if o is not None)['inputs'][0]['cik'] = '0000000001'
                elif field == 'summary_period':
                    view['summary']['period_end'] = '1999-12-31'
                elif field == 'summary_remove_metric':
                    view['summary']['facts'].pop('revenue')
                    view['summary']['observations'].pop('revenue')
                elif field == 'summary_null_direct':
                    view['summary']['facts']['revenue'] = None
                elif field == 'summary_derived_value':
                    view['summary']['derived']['cash_ratio']['value'] *= 2
                elif field == 'summary_derived_cik':
                    view['summary']['derived']['cash_ratio']['inputs'][0]['cik'] = '0000000001'
                elif field == 'summary_derived_formula':
                    view['summary']['derived']['cash_ratio']['formula'] = 'unsupported'
                elif field == 'summary_current_pe':
                    view['summary']['multiples']['pe'] = 999
                elif 'statement_history' not in view:
                    continue
                elif field == 'history_order':
                    view['statement_history']['periods'].reverse()
                else:
                    cells = next(cells for group in view['statement_history']['statements'].values()
                                 for cells in group.values() if any(c is not None for c in cells))
                    next(c for c in cells if c is not None)[4] = [-1]
                changed = json.dumps(mutated).encode()
                try:
                    check_bundle(dict(entry, bytes=len(changed), sha256=digest(changed)),
                                 manifest, changed)
                except ValueError:
                    negative_count += 1
                else:
                    raise ValueError(f'semantic mutation accepted: {ticker}/{frequency}/{field}')
        # Coherently rehash every retained filed report mutation. Receipt
        # trust remains independent of the mutated published bundle.
        for frequency in ('annual', 'quarterly'):
            for report_index in range(3):
                for field in ('cell', 'header', 'row_order', 'form', 'rows_json',
                              'rows_json_header_type', 'rows_json_colspan_type',
                              'rows_json_rowspan_type', 'rows_json_indent_type',
                              'rows_json_duplicate_key'):
                    mutated = json.loads(body)
                    report = mutated['views'][frequency]['filed'][report_index]
                    if field == 'cell':
                        report['rows'][0][0]['text'] += ' altered'
                    elif field == 'header':
                        report['rows'][0][0]['header'] = not report['rows'][0][0]['header']
                    elif field == 'row_order':
                        report['rows'].reverse()
                    elif field == 'form':
                        report['form'] = '8-K'
                    elif field == 'rows_json':
                        report['rows_json'] = '[]'
                    elif field.startswith('rows_json_'):
                        decoded = json.loads(report['rows_json'])
                        cell = decoded[0][0]
                        if field == 'rows_json_header_type':
                            cell['header'] = int(cell['header'])
                        elif field == 'rows_json_colspan_type':
                            cell['colspan'] = (True if cell['colspan'] == 1
                                               else float(cell['colspan']))
                        elif field == 'rows_json_rowspan_type':
                            cell['rowspan'] = float(cell['rowspan'])
                        elif field == 'rows_json_indent_type':
                            cell['indent'] = (False if cell['indent'] == 0
                                              else float(cell['indent']))
                        report['rows_json'] = json.dumps(decoded)
                        if field == 'rows_json_duplicate_key':
                            literal = '"header": ' + json.dumps(cell['header'])
                            require(literal in report['rows_json'], 'missing duplicate-key test fixture')
                            report['rows_json'] = report['rows_json'].replace(
                                literal, literal + ', ' + literal, 1)
                        # These mutations specifically passed ordinary Python
                        # equality while leaving the pinned rows untouched.
                        require(json.loads(report['rows_json']) == report['rows'],
                                'invalid type-coercion regression fixture')
                    if not field.startswith('rows_json'):
                        report['rows_json'] = json.dumps(report['rows'])
                    changed = json.dumps(mutated).encode()
                    try:
                        check_bundle(dict(entry, bytes=len(changed), sha256=digest(changed)),
                                     manifest, changed)
                    except ValueError:
                        negative_count += 1
                    else:
                        raise ValueError(f'filed receipt mutation accepted: {ticker}/{frequency}/{report_index}/{field}')
        # Exercise each available historical witness, including nonselected
        # columns and coherent rehashes. No new data or HTTP dependency.
        for frequency in ('annual', 'quarterly'):
            original_view = json.loads(body)['views'][frequency]
            if 'statement_history' not in original_view:
                continue
            history = original_view['statement_history']
            selected = history['periods'].index(original_view['normalized']['period_end'])
            cases = []
            for statement, metrics in history['statements'].items():
                for metric, cells in metrics.items():
                    for column, cell in enumerate(cells):
                        if cell is not None and cell[3] in (
                                'cumulative_difference', 'scope_aligned_cumulative_difference'):
                            cases.append((statement, metric, column, 'value'))
                            cases.append((statement, metric, column, 'source_order'))
            # At least one nonselected source-backed derived witness of every
            # available formula; the full matrix is checked on every replay.
            for metric, cells in history['derived'].items():
                column = next((i for i, cell in enumerate(cells)
                               if i != selected and cell is not None), None)
                if column is not None:
                    for field in ('value', 'method', 'source_order'):
                        cases.append(('derived', metric, column, field))
            for statement, metrics in history['statements'].items():
                for metric, cells in metrics.items():
                    column = next((i for i, c in enumerate(cells)
                                   if i != selected and c is not None and c[3] in (
                                       'reported', 'reported_discrete',
                                       'filed_income_statement_row',
                                       'filed_annual_cash_flow_row')), None)
                    if column is not None:
                        for field in ('source_tag', 'source_taxonomy', 'source_form',
                                      'source_url', 'source_unit'):
                            cases.append((statement, metric, column, field))
            if frequency == 'quarterly':
                for key in QUARTERLY_NULL_TTM & set(history['derived']):
                    for mutation in ('nonnull', 'short', 'unknown'):
                        view = json.loads(body)['views'][frequency]
                        h = view['statement_history']
                        if mutation == 'nonnull':
                            h['derived'][key][0] = [0, 'USD', '', 'reported', [0]]
                        elif mutation == 'short':
                            h['derived'][key].pop()
                        else:
                            h['derived']['unreviewed_null'] = h['derived'].pop(key)
                        try:
                            check_compact_history(view, manifest['as_of'])
                        except ValueError:
                            negative_count += 1
                        else:
                            raise ValueError(f'TTM placeholder mutation accepted: {ticker}/{key}/{mutation}')
            for group, metric, column, field in cases:
                # Work on a parsed view, not the unchanged immutable payload.
                view = json.loads(body)['views'][frequency]
                h = view['statement_history']
                cell = (h['derived'] if group == 'derived' else
                        h['statements'][group])[metric][column]
                if field == 'value':
                    cell[0] += 12345
                elif field == 'method':
                    cell[3] = 'unsupported_method'
                elif field in ('source_tag', 'source_taxonomy', 'source_form',
                               'source_url', 'source_unit'):
                    # Mutate one historical witness, including coherent
                    # cell/source unit changes, not just mismatched values.
                    source = list(h['sources'][cell[4][0]])
                    if field == 'source_unit':
                        source[8] = cell[1] = ('shares' if cell[1] != 'shares' else 'USD')
                    elif field == 'source_url':
                        source[9] = 'https://example.invalid/fabricated'
                    elif field == 'source_form':
                        source[2] = 'INVENTED-FORM'
                    else:
                        source[4 if field == 'source_tag' else 3] = 'unreviewed_source'
                    h['sources'].append(source)
                    cell[4] = [len(h['sources']) - 1]
                else:
                    cell[4].reverse()
                try:
                    check_compact_history(view, manifest['as_of'])
                except ValueError:
                    negative_count += 1
                else:
                    raise ValueError(
                        f'compact mutation accepted: {ticker}/{frequency}/{group}/{metric}/{column}/{field}')
        for mutation in ('multiple_cik', 'eps_cutoff', 'market_cutoff', 'eps_value',
                         'price_accession', 'eps_tag', 'eps_taxonomy', 'eps_form',
                         'selected_source', 'direct_history_value'):
            mutated = json.loads(body)
            multiple = mutated['historical_fiscal_multiples']
            market = multiple['inputs']['market']
            eps = multiple['inputs']['eps_fact']
            if mutation == 'multiple_cik':
                multiple['cik'] = '0000000001'
            elif mutation == 'eps_cutoff':
                eps['filed'] = '9999-12-31'
            elif mutation == 'market_cutoff':
                market['disclosed_date'] = '9999-12-31'
            elif mutation == 'eps_value':
                eps['value'] += 1
            elif mutation == 'price_accession':
                market['price_accession'] = '0000000001-00-000001'
            elif mutation in ('eps_tag', 'eps_taxonomy', 'eps_form'):
                eps[mutation.removeprefix('eps_')] = '8-K' if mutation == 'eps_form' else 'invented'
            else:
                view = mutated['views']['quarterly']
                if 'statement_history' not in view:
                    continue
                history = view['statement_history']
                selected = history['periods'].index(view['normalized']['period_end'])
                if mutation == 'selected_source':
                    cell = next(history['statements'][statement][row['metric']][selected]
                                for statement, rows in view['normalized']['statements'].items()
                                for row in rows if row['observation'] is not None and
                                len(history['statements'][statement][row['metric']][selected][4]) > 1)
                    original = history['sources'][cell[4][0]]
                    cell[4][0] = next(i for i, source in enumerate(history['sources'])
                                      if source[:9] != original[:9] and i not in cell[4])
                else:
                    cell = next(cell for group in history['statements'].values()
                                for cells in group.values() for i, cell in enumerate(cells)
                                if i != selected and cell is not None and
                                cell[3] in ('reported', 'reported_discrete') and len(cell[4]) == 1)
                    cell[0] += 1
            changed = json.dumps(mutated).encode()
            try:
                check_bundle(dict(entry, bytes=len(changed), sha256=digest(changed)), manifest, changed)
            except ValueError:
                negative_count += 1
            else:
                raise ValueError(f'semantic mutation accepted: {ticker}/{mutation}')
    return {'scope': 'offline retained bundle regression; no hosted/production claim',
            'manifest_sha256': digest(expected_bytes), 'generation': manifest['generation'],
            'transport_mode': mode, 'pilot_evidence': evidence,
            'negative_semantic_checks': negative_count}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('expected_manifest', type=pathlib.Path)
    parser.add_argument('--replay-directory', type=pathlib.Path,
                        help='offline retained immutable bundle directory; no HTTP requests')
    args = parser.parse_args()
    expected = args.expected_manifest.read_bytes()
    require(len(expected) <= MAX_MANIFEST, 'oversize expected manifest')
    if args.replay_directory is not None:
        print('FUNDAMENTALS_OFFLINE_REPLAY ' + json.dumps(
            replay_retained(expected, args.replay_directory)), flush=True)
        return
    # One bounded retry permits deployment propagation or a transient network
    # error; stale or inconsistent data is never reported as successful.
    for attempt in range(2):
        try:
            print('FUNDAMENTALS_PRODUCTION_READBACK ' + json.dumps(probe(expected)), flush=True)
            return
        except Exception as exc:
            print(f'production readback attempt {attempt + 1}: {type(exc).__name__}: {exc}', flush=True)
            if attempt:
                raise
            time.sleep(10)

if __name__ == '__main__':
    main()
