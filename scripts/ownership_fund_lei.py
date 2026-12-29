"""Validate the LEI evidence used by normalized N-PORT fund identifiers."""

import re


MATCHED_LEI_BASES = {
    "matching_registrant_series_lei",
    "matching_registrant_series_lei_and_name",
}
STANDALONE_LEI_BASIS = "sec_series_lei_without_series_id"
LEI_IDENTITY_BASES = MATCHED_LEI_BASES | {STANDALONE_LEI_BASIS}


def usable_lei(value):
    """Check the ISO 17442 code format and check digits, without resolving ownership."""
    if not isinstance(value, str) or re.fullmatch(r"[A-Z0-9]{18}[0-9]{2}", value) is None:
        return False
    expanded = "".join(str(ord(char) - 55) if char.isalpha() else char for char in value[:18])
    return int(value[-2:]) == 98 - int(expanded + "00") % 97


def lei_fund_id(document, registrant):
    """Resolve a caller-corroborated filing's LEI-based fund key, if supported."""
    basis = document.get("identity_basis")
    series_lei = document.get("series_lei_reported")
    registrant_lei = document.get("registrant_lei")
    key = document.get("fund_id")
    if document.get("series_id") not in (None, "") or not usable_lei(series_lei):
        return None
    if basis in MATCHED_LEI_BASES:
        if series_lei == registrant_lei and key == "CIK" + registrant[4:]:
            return "fund:registrant:" + registrant[4:]
    elif basis == STANDALONE_LEI_BASIS:
        name = document.get("series_name_reported")
        if isinstance(name, str) and name.strip() and series_lei != registrant_lei and key == "LEI" + series_lei:
            return "fund:lei:" + series_lei
    return None
