"""Bounded source-backed reported-growth read helpers for #227.

No acquisition or writes; consume a pinned fundamentals SQLite generation.
Currency/metric/tag and comparable period lengths must agree. This is the
initial US-GAAP actuals lane; forecast and native-currency reads are separate.
"""
import datetime as dt
import math

import security_fundamentals_db as sf

VERSION = "1.0"
METRICS = ("revenue", "gross_profit", "operating_income", "net_income",
           "eps_diluted", "operating_cash_flow", "capital_expenditure",
           "depreciation_amortization")
HORIZONS = {"annual": {"yoy": 1, "cagr_3y": 3, "cagr_5y": 5},
            "quarterly": {"yoy": 1, "qoq": 0}}


def _date(value):
    date = dt.date.fromisoformat(value)
    if date.isoformat() != value:
        raise ValueError("ISO date required")
    return date


def _span(point):
    return (_date(point["end_date"]) - _date(point["start_date"])).days + 1


def _near_years(current, previous, years):
    # 52/53-week fiscal years can drift by days. Reject materially changed
    # fiscal periods and require exactly one eligible duration context.
    return abs((_date(current["end_date"]) - _date(previous["end_date"])).days
               - 365.2425 * years) <= 14


def _compatible(current, previous):
    return (current["metric"] == previous["metric"] and
            current["unit"] == previous["unit"] and
            current["taxonomy"] == previous["taxonomy"] == "us-gaap" and
            current["tag"] == previous["tag"] and
            abs(_span(current) - _span(previous)) <= 8 and
            # A split can change historical EPS basis. Compare only within the
            # same disclosed filing vintage until corporate-action data exist.
            (current["metric"] != "eps_diluted" or
             current["accession"] == previous["accession"]))


def _result(current, previous, years, horizon):
    result = {"value": None, "absolute_change": None, "unit": "ratio",
              "formula_version": VERSION, "horizon": horizon,
              "inputs": [p for p in (current, previous) if p is not None]}
    if current is None or previous is None:
        return dict(result, status="missing_comparable_period")
    if not _compatible(current, previous):
        return dict(result, status="incompatible_basis")
    a, b = current["value"], previous["value"]
    if not math.isfinite(a) or not math.isfinite(b):
        return dict(result, status="invalid_input")
    change = a - b
    if not math.isfinite(change):
        return dict(result, status="invalid_input")
    result["absolute_change"] = change
    if b <= 0 or a < 0:
        return dict(result, status="nonmeaningful_growth_base")
    try:
        value = (a / b) ** (1 / years) - 1 if years > 1 else a / b - 1
    except (OverflowError, ZeroDivisionError):
        return dict(result, status="invalid_input")
    if not math.isfinite(value):
        return dict(result, status="invalid_input")
    return dict(result, value=value, status="available",
                formula="(current/prior)^(1/years)-1" if years > 1 else "current/prior-1")


def reported_growth(db, cik, metric, frequency, period_end, asof):
    if metric not in METRICS or frequency not in HORIZONS:
        raise ValueError("unsupported growth metric or frequency")
    if _date(period_end) > _date(asof):
        raise ValueError("period end after cutoff")
    # Limit is sufficient for six annual or five quarterly periods; the
    # underlying reader resolves filing vintages and withholds conflicts.
    points = sf.history(db, cik, metric, frequency, asof, limit=32)
    points = [p for p in points if p["filed"] <= asof and
              p["end_date"] <= period_end and p["start_date"]]
    matches = [p for p in points if p["end_date"] == period_end]
    current = matches[0] if len(matches) == 1 else None
    values = {}
    for horizon, years in HORIZONS[frequency].items():
        candidates = []
        if current is not None:
            for p in points:
                if p["end_date"] >= period_end:
                    continue
                if years:
                    match = _near_years(current, p, years)
                else:
                    match = (_date(current["start_date"]) -
                             _date(p["end_date"])).days == 1
                if match:
                    candidates.append(p)
        prior = candidates[0] if len(candidates) == 1 else None
        values[horizon] = _result(current, prior, years, horizon)
        if len(candidates) > 1:
            values[horizon]["status"] = "ambiguous_comparable_period"
    return {"cik": cik, "metric": metric, "frequency": frequency,
            "period_end": period_end, "as_of": asof,
            "scope": "reported_us_gaap_actuals_only", "growth": values}
