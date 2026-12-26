"""Quarantined reviewed-line bridge for the standalone fundamentals SQLite model.

Explicit review digest required. No acquisition, production pointer, raw XBRL
insertion, FX conversion, ADS conversion, or ownership dependencies.
"""
import datetime as dt
from decimal import Decimal, InvalidOperation
import hashlib
import json
import re

SCHEMA = """
CREATE TABLE IF NOT EXISTS reviewed_filed_line (
 cik TEXT NOT NULL REFERENCES issuer(cik),
 metric TEXT NOT NULL, canonical_metric TEXT NOT NULL, scope TEXT NOT NULL,
 unit TEXT NOT NULL, currency TEXT NOT NULL, start_date TEXT NOT NULL,
 end_date TEXT NOT NULL, filed TEXT NOT NULL, accession TEXT NOT NULL,
 form TEXT NOT NULL, value_text TEXT NOT NULL, batch_blob_sha TEXT NOT NULL,
 row_json TEXT NOT NULL,
 PRIMARY KEY(cik,metric,scope,unit,start_date,end_date,filed,accession)
);
CREATE TABLE IF NOT EXISTS reviewed_filing_notice (
 cik TEXT NOT NULL REFERENCES issuer(cik),
 accession TEXT NOT NULL, form TEXT NOT NULL, filed TEXT NOT NULL,
 report_date TEXT NOT NULL, capture_sha TEXT NOT NULL,
 PRIMARY KEY(cik,accession,form,filed,report_date,capture_sha)
);
CREATE INDEX IF NOT EXISTS reviewed_notice_lookup ON reviewed_filing_notice
 (cik,filed,report_date,accession);
CREATE INDEX IF NOT EXISTS reviewed_notice_accession ON reviewed_filing_notice
 (cik,accession);
CREATE TABLE IF NOT EXISTS reviewed_submission_capture (
 cik TEXT NOT NULL REFERENCES issuer(cik),
 capture_sha TEXT NOT NULL, observed_on TEXT NOT NULL, earliest_filed TEXT NOT NULL,
 PRIMARY KEY(cik,capture_sha,observed_on)
);
CREATE INDEX IF NOT EXISTS reviewed_line_lookup ON reviewed_filed_line
 (cik,end_date,filed DESC,currency,canonical_metric);
"""
# Scope is part of metric identity, not guessed from the consolidated report header.
SPECIAL = {
    "net_income_attributable_to_parent": ("net_income", "parent_attributable"),
    "net_income_consolidated": ("net_income_consolidated", "including_noncontrolling"),
    "equity_attributable_to_parent": ("equity", "parent_attributable"),
    "equity_including_noncontrolling": ("equity_including_noncontrolling", "including_noncontrolling"),
    "eps_basic": ("eps_basic", "ordinary_share"),
    "eps_diluted": ("eps_diluted", "ordinary_share"),
    # These are cash-flow statement observations, never balance-sheet cash.
    # A net change is explicitly as filed; FX inclusion is separately reconciled.
    "cash_begin": ("cash_begin", "cashflow_statement_cash"),
    "cash_end": ("cash_end", "cashflow_statement_cash"),
    "cash_change": ("cash_change", "cashflow_statement_change_as_filed"),
    "cash_fx_effect": ("cash_fx_effect", "cashflow_statement_fx"),
}
# Explicit reviewed issuer/statement policy, not inferred from a ticker or USD.
# HSBC 2025 20-F R3/R6/R9 uses bank operating income before credit losses.
# This is a narrowly pinned identity policy pending a general sector taxonomy.
BANK_SCOPE_CIKS = frozenset({"0001089113"})
BANK_SCOPE = {
    "revenue": "bank_operating_income_before_credit_impairments",
    "operating_income": "bank_operating_profit",
    "operating_cash_flow": "bank_operating_cash_flow",
    "investing_cash_flow": "bank_investing_cash_flow",
    "financing_cash_flow": "bank_financing_cash_flow",
}

def industrial_formula_policy(cik):
    return "withheld_bank_scope_no_reviewed_sector_formula" if cik in BANK_SCOPE_CIKS else "standard"

GROUPS = {
    "income": set("revenue cost_of_revenue gross_profit research_and_development operating_income pretax_income income_tax_expense net_income_consolidated net_income_attributable_to_parent eps_basic eps_diluted".split()),
    "balance": set("current_assets assets property_plant_equipment current_liabilities liabilities equity_attributable_to_parent equity_including_noncontrolling".split()),
    "cashflow": set("operating_cash_flow investing_cash_flow financing_cash_flow capital_expenditure cash_fx_effect cash_change cash_begin cash_end".split()),
}


def git_blob_sha(raw):
    return hashlib.sha1(b"blob "+str(len(raw)).encode()+b"\0"+raw).hexdigest()


def iso(value):
    if not isinstance(value, str) or dt.date.fromisoformat(value).isoformat() != value:
        raise ValueError("invalid date")
    return value


def validate(raw, reviewed_blob_sha):
    """Accept only an explicitly reviewed byte-identical candidate."""
    if not re.fullmatch(r"[0-9a-f]{40}", reviewed_blob_sha) or git_blob_sha(raw) != reviewed_blob_sha:
        raise ValueError("unreviewed batch bytes")
    batch = json.loads(raw)
    if batch.get("schema_version") != 1 or batch.get("stage") != "reviewed_filed_line_candidate_not_production":
        raise ValueError("unsupported batch contract")
    checkpoint = batch["checkpoint"]
    cik, accession = checkpoint["cik"], checkpoint["accession"]
    if not re.fullmatch(r"[0-9]{10}", cik) or not re.fullmatch(r"[0-9]{10}-[0-9]{2}-[0-9]{6}", accession):
        raise ValueError("invalid issuer/accession")
    root = "https://www.sec.gov/Archives/edgar/data/"+str(int(cik))+"/"+accession.replace("-", "")+"/"
    rows = batch["rows"]
    if not rows or len(rows) != batch["qa"]["row_count"] or len(rows) > 10000:
        raise ValueError("invalid row count")
    output, seen = [], set()
    for row in rows:
        if row["cik"] != cik or row["accession"] != accession or row["form"] not in ("20-F", "20-F/A", "40-F", "40-F/A"):
            raise ValueError("mixed issuer/accession/form")
        if (row["source_type"] != "reviewed_filed_table_row" or row["scope"] != "consolidated"
                or row["xbrl_taxonomy"] is not None or row["xbrl_tag"] is not None
                or row["requires_reviewed_line_bridge"] is not True):
            raise ValueError("invalid reviewed source type or scope")
        # SEC publishes the same accession index in two exact locations.
        # Preserve the reviewed URL; reject unrelated filenames, hosts and suffixes.
        index_urls = tuple(base+accession+"-index."+ext
                           for base in (root, root.rsplit("/", 2)[0]+"/")
                           for ext in ("htm", "html"))
        if not row["source_url"].startswith(root) or row["filing_index_url"] not in index_urls:
            raise ValueError("source lineage mismatch")
        if not row["source_label"] or not row["source_page"] or not row["accounting_standard"]:
            raise ValueError("missing source metadata")
        metric, group, currency = row["metric"], row["statement"], row["currency"]
        # Exact Ferrari audited FY2025 20-F rows reviewed independently.
        # Additional native concepts are not a blanket permission for other
        # issuers or filings. Match the source label and statement location.
        extra = {
            ("balance", "inventory"): ("Inventories", "212"),
            ("balance", "goodwill"): ("Goodwill", "212"),
            ("balance", "cash_and_equivalents"): ("Cash and cash equivalents", "212"),
            ("cashflow", "depreciation_amortization"): ("Amortization and depreciation", "213"),
        }
        extra_match = (
            cik == "0001648416" and accession == "0001648416-26-000024"
            and currency == "EUR" and row["source_scale"] == 1000
            and extra.get((group, metric)) == (row["source_label"], row["source_page"])
        )
        # Exact independently reviewed Takeda annual audited rows, JPY millions.
        takeda_extra = {
            ("balance", "inventory"): ("Inventories", "F-7"),
            ("balance", "goodwill"): ("Goodwill", "F-7"),
            ("balance", "cash_and_equivalents"): ("Cash and cash equivalents", "F-7"),
            ("cashflow", "depreciation_amortization"): ("Depreciation and amortization", "F-12"),
        }
        extra_match = extra_match or (
            cik == "0001395064" and accession == "0001395064-26-000177"
            and currency == "JPY" and row["source_scale"] == 1000000
            and takeda_extra.get((group, metric)) == (row["source_label"], row["source_page"])
        )
        # Barrick audited 40-F exhibit 99.3: only these extra balance lines.
        barrick_extra = {
            ("balance", "inventory"): ("Inventories (note 17)", "10"),
            ("balance", "goodwill"): ("Goodwill (note 20b)", "10"),
            ("balance", "cash_and_equivalents"): ("Cash and equivalents (note 25a)", "10"),
        }
        extra_match = extra_match or (
            cik == "0000756894" and accession == "0001193125-26-079253"
            and currency == "USD" and row["source_scale"] == 1000000
            and barrick_extra.get((group, metric)) == (row["source_label"], row["source_page"])
        )
        # BCE audited 40-F, CAD millions: exact inventory and goodwill.
        # Cash and cash equivalents are separate, and no generic cash mapping
        # or capex/FCF inference is admitted from this batch.
        bce_extra = {
            ("balance", "inventory"): ("Inventory", "8"),
            ("balance", "goodwill"): ("Goodwill", "8"),
        }
        extra_match = extra_match or (
            cik == "0000718940" and accession == "0001193125-26-095004"
            and currency == "CAD" and row["source_scale"] == 1000000
            and bce_extra.get((group, metric)) == (row["source_label"], row["source_page"])
        )
        if (metric not in GROUPS.get(group, set()) and not extra_match) or not re.fullmatch(r"[A-Z]{3}", currency):
            raise ValueError("unsupported metric or currency")
        canonical, scope = SPECIAL.get(metric, (metric, "consolidated"))
        if cik in BANK_SCOPE_CIKS:
            scope = BANK_SCOPE.get(metric, scope)
        # Barrick presents non-current inventories separately.
        if cik == "0000756894" and accession == "0001193125-26-079253" and metric == "inventory":
            scope = "current_inventory_only"
        # Equinor FY2025 20-F separately presents held-for-sale assets and
        # liabilities outside the reported current subtotals. Preserve native
        # values without treating the subtotals as a comparable current ratio.
        if cik == "0001140625" and accession == "0001140625-26-000013" and metric in ("current_assets", "current_liabilities"):
            scope = "current_excluding_held_for_sale"
        unit = currency+"/shares" if scope == "ordinary_share" else currency
        if row["unit"] != unit:
            raise ValueError("currency/share unit mismatch")
        end, filed, start = iso(row["end_date"]), iso(row["filed"]), row["start_date"]
        filing_end = iso(row["filing_period_end"])
        if not end <= filing_end <= filed or row["fiscal_period"] != "FY":
            raise ValueError("invalid annual vintage")
        if group == "balance":
            if start not in (None, ""):
                raise ValueError("instant metric with duration")
            # Canonical SQLite key; retain original pinned row JSON.
            start = ""
        elif not 300 <= (dt.date.fromisoformat(end)-dt.date.fromisoformat(iso(start))).days <= 400:
            raise ValueError("invalid annual duration")
        if row["observation_role"] != ("current" if end == filing_end else "comparative"):
            raise ValueError("incorrect comparative vintage")
        try:
            value = Decimal(str(row["value"]))
            displayed = Decimal(row["source_display_value"])
            scale = Decimal(str(row["source_scale"]))
        except (InvalidOperation, TypeError):
            raise ValueError("invalid numeric row") from None
        if not all(x.is_finite() for x in (value, displayed, scale)) or scale <= 0:
            raise ValueError("nonfinite source or scale")
        transform = row["sign_transform"]
        if transform == "payment_positive" and metric == "capital_expenditure":
            expected = abs(displayed*scale)
        elif transform == "as_filed":
            expected = displayed*scale
        else:
            raise ValueError("unsupported sign transform")
        if expected != value:
            raise ValueError("displayed value and scale do not reconcile")
        identity = (cik, metric, scope, unit, start, end, filed, accession)
        if identity in seen:
            raise ValueError("duplicate reviewed line")
        seen.add(identity)
        output.append((cik, metric, canonical, scope, unit, currency, start, end, filed,
                       accession, row["form"], str(value), reviewed_blob_sha,
                       json.dumps(row, sort_keys=True, separators=(",", ":"))))
    if len({r[5] for r in output}) != 1:
        raise ValueError("mixed reporting currency")
    if len({(r["form"], r["filed"], r["filing_period_end"],
             r["accounting_standard"]) for r in rows}) != 1:
        raise ValueError("inconsistent accession metadata")
    return output


def load_reviewed_batch(db, raw, reviewed_blob_sha):
    """Stage in the existing standalone DB; same issuer identity, immutable rows."""
    rows = validate(raw, reviewed_blob_sha)
    if not db.execute("SELECT 1 FROM issuer WHERE cik=?", (rows[0][0],)).fetchone():
        raise ValueError("shared issuer identity not present")
    db.executescript(SCHEMA)
    added = 0
    with db:
        for row in rows:
            # Older candidate contracts keyed cash-flow cash under consolidated.
            # Fail closed rather than silently duplicate an immutable vintage.
            if db.execute("SELECT 1 FROM reviewed_filed_line WHERE cik=? AND metric=? "
                          "AND unit=? AND start_date=? AND end_date=? AND filed=? "
                          "AND accession=? AND scope<>? LIMIT 1",
                          (row[0],row[1],row[4],row[6],row[7],row[8],row[9],row[3])).fetchone():
                raise ValueError("reviewed scope contract changed; rebuild candidate from pinned inputs")
            old = db.execute("SELECT batch_blob_sha,row_json FROM reviewed_filed_line "
                "WHERE cik=? AND metric=? AND scope=? AND unit=? AND start_date=? "
                "AND end_date=? AND filed=? AND accession=?",
                (row[0],row[1],row[3],row[4],row[6],row[7],row[8],row[9])).fetchone()
            if old:
                if tuple(old) != (row[12],row[13]):
                    raise ValueError("conflicting immutable reviewed vintage")
                continue
            db.execute("INSERT INTO reviewed_filed_line VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)", row)
            added += 1
    return {"rows":len(rows),"added":added,"batch_blob_sha":reviewed_blob_sha}


def load_submission_catalog(db, raw, reviewed_blob_sha, observed_on):
    """Retain all accession metadata, including nonannual notices.

    Only an explicitly pinned SEC submissions capture is accepted. The recent
    window is not a claim of complete historical archive or acceptance times.
    """
    if not re.fullmatch(r"[0-9a-f]{40}", reviewed_blob_sha) or git_blob_sha(raw) != reviewed_blob_sha:
        raise ValueError("unreviewed submissions bytes")
    observed_on = iso(observed_on)
    payload = json.loads(raw)
    raw_cik = str(payload["cik"])
    if not re.fullmatch(r"[0-9]{1,10}", raw_cik):
        raise ValueError("invalid submissions CIK")
    cik = raw_cik.zfill(10)
    if not db.execute("SELECT 1 FROM issuer WHERE cik=?", (cik,)).fetchone():
        raise ValueError("shared issuer identity not present")
    recent = payload["filings"]["recent"]
    columns = [recent[key] for key in ("accessionNumber","form","filingDate","reportDate")]
    if not all(isinstance(c,list) for c in columns) or not columns[0] or len({len(c) for c in columns}) != 1:
        raise ValueError("invalid submissions arrays")
    dates, notices, seen = [], [], set()
    for accession, form, filed, report in zip(*columns):
        if not re.fullmatch(r"[0-9]{10}-[0-9]{2}-[0-9]{6}", accession) or accession in seen:
            raise ValueError("invalid or duplicate submissions accession")
        seen.add(accession)
        filed = iso(filed)
        if filed > observed_on or (report and iso(report) > filed):
            raise ValueError("invalid submissions chronology")
        dates.append(filed)
        if not isinstance(form, str):
            raise ValueError("invalid submissions form")
        # Keep nonannual forms for cross-capture accession consistency.
        notices.append((cik,accession,form,filed,report or "",reviewed_blob_sha))
    db.executescript(SCHEMA)
    with db:
        db.executemany("INSERT OR IGNORE INTO reviewed_filing_notice VALUES (?,?,?,?,?,?)", notices)
        db.execute("INSERT OR IGNORE INTO reviewed_submission_capture VALUES (?,?,?,?)",
                   (cik,reviewed_blob_sha,observed_on,min(dates)))
    return {"cik":cik,"annual_notices":sum(n[2] in ("20-F","20-F/A","40-F","40-F/A") for n in notices),
            "metadata_notices":len(notices),"earliest_filed":min(dates),
            "observed_on":observed_on,"capture_sha":reviewed_blob_sha}


def annual_reviewed_view(db, cik, period_end, asof, currency):
    """Native annual candidate only; never silently coalesce USD or unscoped facts."""
    iso(period_end)
    iso(asof)
    if not re.fullmatch(r"[0-9]{10}", cik) or not re.fullmatch(r"[A-Z]{3}", currency):
        raise ValueError("invalid identity or currency")
    rows = db.execute("SELECT canonical_metric,scope,unit,value_text,row_json,filed,accession "
        "FROM reviewed_filed_line WHERE cik=? AND end_date=? AND filed<=? AND currency=? "
        "ORDER BY filed DESC,accession DESC,canonical_metric", (cik,period_end,asof,currency)).fetchall()
    result = {"cik":cik,"period_end":period_end,"as_of":asof,"currency":currency,
              "frequency":"annual","status":"unavailable","observations":[],"derived":{},
              "submissions_coverage":"unverified"}
    if not rows:
        return result
    latest = rows[0][5]
    accessions = {r[6] for r in rows if r[5] == latest}
    if len(accessions) != 1:
        return dict(result,status="ambiguous_reviewed_vintage")
    accession = next(iter(accessions))
    # A newer reviewed filing in another currency cannot make an older native
    # observation current; a same-day competing accession is also ambiguous.
    if db.execute("SELECT 1 FROM reviewed_filed_line WHERE cik=? AND end_date=? "
                  "AND filed<=? AND (filed>? OR (filed=? AND accession<>?)) LIMIT 1",
                  (cik,period_end,asof,latest,latest,accession)).fetchone():
        return dict(result,status="competing_reviewed_vintage")
    # Any pinned contradiction for the selected accession is unsafe,
    # even if the disputed date falls after asof. Empty metadata does not
    # establish positive coverage.
    selected = json.loads(next(r[4] for r in rows if r[5] == latest and r[6] == accession))
    report_date, form = selected["filing_period_end"], selected["form"]
    if db.execute("SELECT 1 FROM reviewed_filing_notice WHERE cik=? AND accession=? "
                  "AND (filed<>? OR (form<>'' AND form<>?) OR "
                  "(report_date<>'' AND report_date<>?)) LIMIT 1",
                  (cik,accession,latest,form,report_date)).fetchone():
        return dict(result,status="conflicting_submission_metadata")
    # A known interim filing can explicitly revise annual comparisons. The
    # independently verified Barrick Q2 exhibit reports a measurement-period
    # adjustment effective in 2025; do not serve stale annual values as current.
    # This is a narrow source-pinned hold, not a generic 6-K supersession rule.
    # SEC 6-K index: accession 0001193125-26-343857, filed 2026-08-11.
    if (cik == "0000756894" and period_end == "2025-12-31"
            and accession == "0001193125-26-079253" and asof >= "2026-08-11"):
        return dict(result, status="newer_unreviewed_vintage",
                    revision_notice={
                        "accession": "0001193125-26-343857", "form": "6-K",
                        "filed": "2026-08-11",
                        "source_url": "https://www.sec.gov/Archives/edgar/data/756894/000119312526343857/d67611dex992.htm",
                        "reason": "explicit revised 2025 comparative; separate vintage review required"
                    })
    # Only annual filings compete for the annual vintage unless an explicit
    # reviewed revision notice establishes a narrower exception.
    if db.execute("SELECT 1 FROM reviewed_filing_notice WHERE cik=? AND filed<=? "
                  "AND form IN ('20-F','20-F/A','40-F','40-F/A') "
                  "AND (filed>? OR (filed=? AND accession<>?)) "
                  "AND (report_date='' OR report_date>=?) LIMIT 1",
                  (cik,asof,latest,latest,accession,period_end)).fetchone():
        return dict(result,status="newer_unreviewed_vintage")
    if db.execute("SELECT 1 FROM reviewed_submission_capture c JOIN reviewed_filing_notice n "
                  "ON c.cik=n.cik AND c.capture_sha=n.capture_sha "
                  "WHERE c.cik=? AND c.earliest_filed<=? AND c.observed_on>=? "
                  "AND n.accession=? AND n.filed=? AND n.form=? AND n.report_date=? LIMIT 1",
                  (cik,latest,asof,accession,latest,form,report_date)).fetchone():
        result["submissions_coverage"]="pinned_recent_window"
    # A later known source for this end requires review. No claim that the
    # latest known filing is necessarily an amendment or equivalent scope.
    if db.execute("SELECT 1 FROM fact WHERE cik=? AND end_date=? AND filed>? AND filed<=? "
                  "AND form IN ('20-F','20-F/A','40-F','40-F/A') LIMIT 1",(cik,period_end,latest,asof)).fetchone() or db.execute(
        "SELECT 1 FROM filed_statement WHERE cik=? AND period_end=? AND filed>? AND filed<=? "
        "AND form IN ('20-F','20-F/A','40-F','40-F/A') LIMIT 1",(cik,period_end,latest,asof)).fetchone():
        return dict(result,status="newer_unreviewed_vintage")
    for canonical,scope,unit,value,raw,filed,acc in rows:
        if filed != latest or acc != accession:
            continue
        source = json.loads(raw)
        # Fact schema lacks dimension/scope; competing native observations
        # require equivalence review before either can take precedence.
        conflict = db.execute("SELECT 1 FROM fact WHERE cik=? AND metric IN (?,?) AND unit=? "
            "AND start_date=? AND end_date=? AND filed<=? LIMIT 1",
            (cik,canonical,source["metric"],unit,source["start_date"] or "",period_end,asof)).fetchone()
        # The raw cache collapses parent and consolidated tags into generic
        # income/equity metrics. A matching period is a scope-review trigger,
        # not proof that a reviewed consolidated value equals the raw fact.
        generic = {"net_income_consolidated": "net_income",
                   "equity_including_noncontrolling": "equity"}.get(canonical)
        if generic and not conflict:
            conflict = db.execute(
                "SELECT 1 FROM fact WHERE cik=? AND metric=? AND unit=? "
                "AND start_date=? AND end_date=? AND filed<=? LIMIT 1",
                (cik,generic,unit,source["start_date"] or "",period_end,asof)).fetchone()
        # Cash-flow endpoints use the annual duration in reviewed rows,
        # whereas raw cash balance facts are instants. Flag potential overlap
        # at the corresponding endpoint without equating cash scopes.
        if canonical in ("cash_begin", "cash_end") and not conflict:
            endpoints = [period_end]
            if canonical == "cash_begin":
                start = dt.date.fromisoformat(source["start_date"])
                endpoints = [start.isoformat(), (start-dt.timedelta(days=1)).isoformat()]
            conflict = db.execute(
                "SELECT 1 FROM fact WHERE cik=? AND metric='cash_and_equivalents' "
                "AND unit=? AND start_date='' AND end_date IN (?,?) "
                "AND filed<=? LIMIT 1",
                (cik,unit,endpoints[0],endpoints[-1],asof)).fetchone()
        result["observations"].append({"metric":canonical,"scope":scope,"unit":unit,
            "value":None if conflict else value,"candidate_value":value,
            "status":"requires_xbrl_scope_review" if conflict else "reviewed_line_candidate",
            "source":source})
    result["status"]="reviewed_native_candidate_not_production"
    result["formula_policy"] = industrial_formula_policy(cik)
    # Explicit cash roll-forward basis from same-vintage visible inputs only.
    # Never identify cash-flow closing cash with the balance-sheet cash line.
    cash = {o["metric"]:o for o in result["observations"] if o["unit"]==currency and o["value"] is not None}
    needed = ("cash_begin","cash_end","cash_change","cash_fx_effect",
              "operating_cash_flow","investing_cash_flow","financing_cash_flow")
    if all(k in cash for k in needed):
        v = {k:Decimal(cash[k]["value"]) for k in needed}
        subtotal = sum(v[k] for k in needed[4:])
        delta = v["cash_end"] - v["cash_begin"]
        includes_fx = delta == v["cash_change"] == subtotal + v["cash_fx_effect"]
        excludes_fx = v["cash_change"] == subtotal and delta == subtotal + v["cash_fx_effect"]
        basis = ("including_fx" if includes_fx and not excludes_fx else
                 "excluding_fx" if excludes_fx and not includes_fx else
                 "ambiguous_or_unreconciled")
        cash["cash_change"]["cash_change_basis"] = basis
    if result["formula_policy"] != "standard":
        # Source rows remain available; no industrial ratios or cash-flow
        # valuation substitutes are derived from banking definitions.
        return result
    index={o["metric"]:o for o in result["observations"]
           if o["scope"]=="consolidated" and o["unit"]==currency and o["value"] is not None}
    for name, a,b,method in (
        ("gross_margin","gross_profit","revenue","ratio"),
        ("operating_margin","operating_income","revenue","ratio"),
        ("current_ratio","current_assets","current_liabilities","ratio"),
        ("free_cash_flow","operating_cash_flow","capital_expenditure","difference")):
        if a not in index or b not in index:
            continue
        x,y=Decimal(index[a]["value"]),Decimal(index[b]["value"])
        if method=="ratio" and y==0:
            continue
        result["derived"][name]={"value":str(x/y if method=="ratio" else x-y),
            "unit":"ratio" if method=="ratio" else currency,
            "formula_version":"reviewed-native-v1","inputs":[index[a],index[b]]}
    return result
