"""Validate legal fund identity from normalized SEC evidence."""

import re

from build_identity_master import cik_id


STANDALONE_FUND_BASES = {
    "matching_registrant_series_lei_and_name",
    "matching_registrant_series_lei",
    "matching_registrant_series_name_series_lei_not_applicable",
    "matching_registrant_series_name_zero_placeholder_series_lei",
    "explicit_none_series_zero_lei",
    "explicit_not_applicable_series",
}
INVALID_MATCHED_FUND_LEI = "fund identity cites an invalid registrant or series LEI match"


def fund_identity(doc, registrant):
    series = doc.get("series_id") or ""
    key = doc.get("fund_id") or ""
    basis = doc.get("identity_basis")
    identity_cik = doc.get("identity_registrant_cik")
    if identity_cik is not None and cik_id(identity_cik) != registrant:
        raise ValueError("conflicting fund registrant")
    legacy = not any(field in doc for field in ("fund_id", "identity_basis", "identity_registrant_cik"))
    if (re.fullmatch(r"S[0-9]{9}", series) and series != "S000000000"
            and (legacy or (key == series and basis == "sec_series_id"))):
        return "series:" + series
    if cik_id(identity_cik) != registrant:
        raise ValueError("unverified fund registrant")
    if re.fullmatch(r"LEI[A-Z0-9]{20}", key) and basis == "sec_series_lei_without_series_id":
        return "fund:lei:" + key[3:]
    if basis in {"matching_registrant_series_lei", "matching_registrant_series_lei_and_name"} and (
        "registrant_lei" in doc or "series_lei_reported" in doc
    ):
        lei = str(doc.get("registrant_lei") or "")
        if not re.fullmatch(r"[A-Z0-9]{20}", lei) or lei == "0" * 20 or lei != doc.get("series_lei_reported"):
            raise ValueError(INVALID_MATCHED_FUND_LEI)
    if key == "CIK" + registrant[4:] and basis in STANDALONE_FUND_BASES:
        return "fund:registrant:" + registrant[4:]
    raise ValueError("unverified fund identity")
