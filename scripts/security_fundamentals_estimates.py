"""Immutable forward-estimate candidate for #227, separate from reported facts.

No market feed, external request, invented estimate or production DB migration.
Callers supply reviewed source observations and explicit reuse permission.
"""
import datetime as dt
import hashlib
import json
import math
import re
from urllib.parse import urlsplit

SCHEMA = """
CREATE TABLE IF NOT EXISTS forward_estimate (
 observation_id TEXT PRIMARY KEY, cik TEXT NOT NULL, metric TEXT NOT NULL,
 source_type TEXT NOT NULL, source_id TEXT NOT NULL, published_date TEXT NOT NULL,
 period_start TEXT NOT NULL, period_end TEXT NOT NULL, currency TEXT NOT NULL,
 unit TEXT NOT NULL, basis TEXT NOT NULL, scope TEXT NOT NULL, payload TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS forward_lookup
 ON forward_estimate(cik,metric,period_end,source_type,published_date DESC);
"""
METRICS = {"revenue", "ebitda", "operating_income", "net_income", "eps_diluted",
           "free_cash_flow", "capital_expenditure"}
SOURCE_TYPES = {"issuer_guidance", "third_party_consensus", "capital_signal_model"}
FIELDS = {"cik", "metric", "source_type", "source_id", "source_url", "published_date",
          "period_start", "period_end", "currency", "unit", "basis", "scope",
          "value", "low", "high", "analyst_count", "assumptions", "reuse_evidence"}


def date(value):
    d = dt.date.fromisoformat(value)
    if d.isoformat() != value:
        raise ValueError("ISO date required")
    return d


def validate(record):
    if set(record) != FIELDS:
        raise ValueError("explicit forward data contract required")
    r = dict(record)
    if not re.fullmatch(r"[0-9]{10}", r["cik"]) or r["metric"] not in METRICS:
        raise ValueError("issuer/metric")
    if r["source_type"] not in SOURCE_TYPES or r["basis"] not in {"GAAP", "IFRS", "adjusted", "model_defined"}:
        raise ValueError("source/accounting basis")
    if not re.fullmatch(r"[A-Z]{3}", r["currency"]):
        raise ValueError("currency")
    expected_unit = r["currency"] + ("/share" if r["metric"] == "eps_diluted" else "")
    if r["unit"] != expected_unit:
        raise ValueError("unit")
    if any(not isinstance(r[key], str) or not r[key].strip()
           for key in ("source_id","source_url","scope","reuse_evidence")):
        raise ValueError("source, scope, reuse evidence required")
    url = urlsplit(r["source_url"])
    if url.scheme != "https" or not url.hostname or url.username or url.password:
        raise ValueError("secure source reference required")
    start, end, published = map(date, (r["period_start"],r["period_end"],r["published_date"]))
    if start > end or not 65 <= (end-start).days+1 <= 400 or published > end:
        raise ValueError("forward fiscal period")
    for key in ("value","low","high"):
        v = r[key]
        if v is not None and (isinstance(v,bool) or not isinstance(v,(int,float)) or not math.isfinite(v)):
            raise ValueError("finite estimate")
    if (r["low"] is None) != (r["high"] is None):
        raise ValueError("complete range required")
    if r["value"] is None and r["low"] is None:
        raise ValueError("missing estimate")
    if r["low"] is not None and (r["low"] > r["high"] or
        r["value"] is not None and not r["low"] <= r["value"] <= r["high"]):
        raise ValueError("invalid estimate range")
    count = r["analyst_count"]
    if count is not None and (r["source_type"] != "third_party_consensus" or
                              type(count) is not int or count < 1):
        raise ValueError("analyst count only for observed consensus")
    if r["source_type"] == "capital_signal_model":
        if not isinstance(r["assumptions"],str) or not r["assumptions"].strip():
            raise ValueError("model assumptions required")
    elif r["assumptions"] is not None:
        raise ValueError("model assumptions must not label third-party information")
    return r


def insert(db, record):
    """Exact replay does not mutate a historical observation."""
    r = validate(record)
    payload = json.dumps(r, sort_keys=True, separators=(",",":"), allow_nan=False)
    identity = hashlib.sha256(payload.encode()).hexdigest()
    before = db.total_changes
    db.execute("INSERT OR IGNORE INTO forward_estimate VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
               (identity,r["cik"],r["metric"],r["source_type"],r["source_id"],
                r["published_date"],r["period_start"],r["period_end"],r["currency"],
                r["unit"],r["basis"],r["scope"],payload))
    return {"observation_id":identity,"inserted":db.total_changes>before}


def latest(db, *, cik, metric, period_start, period_end, source_type, source_id,
           currency, unit, basis, scope, asof):
    """Never substitute a different source type, basis, scope, period or currency."""
    date(asof)
    date(period_start)
    date(period_end)
    args=(cik,metric,period_start,period_end,source_type,source_id,currency,unit,basis,scope,asof)
    rows=db.execute("""SELECT published_date,payload FROM forward_estimate
      WHERE cik=? AND metric=? AND period_start=? AND period_end=? AND source_type=?
       AND source_id=? AND currency=? AND unit=? AND basis=? AND scope=? AND published_date<=?
       ORDER BY published_date DESC LIMIT 2""",args).fetchall()
    if not rows:
        return {"status":"unavailable","estimate":None}
    if len(rows)>1 and rows[0][0]==rows[1][0]:
        return {"status":"ambiguous_same_day_vintage","estimate":None}
    return {"status":"available","estimate":json.loads(rows[0][1])}


def forward_pe(price, estimate, *, price_currency, share_basis_matches, price_date=None):
    """Dated price / full fiscal-year point EPS, not NTM or annualized quarterly EPS.

    Date-only guidance is conservatively usable from the next calendar day.
    Reject expired forecasts, unmatched share basis and missing price dates.
    """
    if not estimate or share_basis_matches is not True:
        return None
    try:
        e = validate(estimate)
        start, end, published, priced = map(date, (
            e["period_start"], e["period_end"], e["published_date"], price_date))
    except (TypeError, ValueError, KeyError, OverflowError):
        return None
    if (e["metric"] != "eps_diluted" or not 350 <= (end-start).days+1 <= 380
            or not published < priced <= end):
        return None
    eps = e["value"]
    if (e["currency"] != price_currency or eps is None or eps <= 0
            or isinstance(price, bool) or not isinstance(price, (int, float))
            or not math.isfinite(price) or price <= 0):
        return None
    ratio = price / eps
    return ratio if math.isfinite(ratio) else None
