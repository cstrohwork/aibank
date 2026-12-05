"""Discover primary financial statement reports in SEC FilingSummary.xml."""
import re
import xml.etree.ElementTree as ET

def discover(xml):
    root = ET.fromstring(xml)
    result = {}
    for report in root.iter():
        if report.tag.split("}")[-1] != "Report":
            continue
        fields = {c.tag.split("}")[-1]: (c.text or "").strip() for c in report}
        if fields.get("MenuCategory", "").lower() != "statements":
            continue
        name = fields.get("ShortName", "").lower()
        if re.search(r"parenthetical|detail|schedule", name):
            continue
        file = fields.get("HtmlFileName", "")
        if not re.fullmatch(r"R[0-9]+\.htm[l]?", file, re.I):
            continue
        if re.search(r"cash flows?", name):
            key = "cash_flow"
        elif re.search(r"balance sheets?|financial position", name):
            key = "balance_sheet"
        elif re.search(r"operations|income|earnings|profit or loss", name) and not re.search(r"comprehensive|equity", name):
            key = "income_statement"
        else:
            continue
        result.setdefault(key, {"file": file, "title": fields.get("ShortName", ""), "role": fields.get("Role", "")})
    return result
