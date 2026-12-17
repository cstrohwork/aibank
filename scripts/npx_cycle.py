"""Validate N-PX reporting cycle from the SEC submission header only."""
import datetime as dt
import re

TARGET = dt.date(2026, 6, 30)

def reporting_period(raw: bytes):
    # Never infer eligibility from filing date or meeting date.
    header = re.search(rb"<SEC-HEADER>\s*(.*?)</SEC-HEADER>", raw, re.S | re.I)
    if not header:
        return None
    values = re.findall(rb"(?im)^\s*CONFORMED PERIOD OF REPORT:\s*([0-9]{8})\s*$", header.group(1))
    if len(set(values)) != 1:
        return None
    try:
        return dt.datetime.strptime(values[0].decode("ascii"), "%Y%m%d").date()
    except ValueError:
        return None

def cycle_status(raw: bytes):
    period = reporting_period(raw)
    return "unverified" if period is None else "confirmed" if period == TARGET else "out_of_cycle"
