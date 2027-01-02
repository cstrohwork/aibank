#!/usr/bin/env python3
"""Bounded live browser acceptance of the fundamentals workspace; read only."""
import argparse
import csv
import io
import hashlib
import json
import pathlib
import re
from urllib.parse import urlsplit

from playwright.sync_api import expect, sync_playwright
from verify_fundamentals_production import (BASE, PILOTS, MAX_MANIFEST, check_bundle,
                                            transport_mode, bundle_filename, decode_bundle)

TABS = {"Income Statement": "income_statement", "Balance Sheet": "balance_sheet",
        "Cash Flow": "cash_flow"}



def strict_wire(value):
    # Python Playwright's structured serializer can encode positive float 0.0
    # as the special negative-zero value. Use JSON text, not numeric arguments.
    return json.dumps(value, allow_nan=False, separators=(",", ":"))


def verify_numeric_wire(page):
    values = [0.0, -0.0, None, -12.5, 1.25]
    got = page.evaluate("""wire => JSON.parse(wire).map(n => ({
        value: n === null ? null : String(n),
        negative_zero: Object.is(n, -0),
        display: n === null ? null : new Intl.NumberFormat('en-US').format(n)
    }))""", strict_wire(values))
    assert got == [
        {"value": "0", "negative_zero": False, "display": "0"},
        {"value": "0", "negative_zero": True, "display": "-0"},
        {"value": None, "negative_zero": False, "display": None},
        {"value": "-12.5", "negative_zero": False, "display": "-12.5"},
        {"value": "1.25", "negative_zero": False, "display": "1.25"},
    ], ("numeric JSON wire regression", got)
    for invalid in (float("nan"), float("inf"), -float("inf")):
        try:
            strict_wire([invalid])
        except ValueError:
            continue
        raise AssertionError("nonfinite number accepted by numeric JSON wire")


def verify_history_csv(page, root, matrix, dates, cik, frequency, statement):
    # Use JS Number-to-string for the same numeric wire representation, but
    # independently construct and parse the CSV from the pinned source cells.
    rows = [["CIK", "Statement", "Metric", "Period end", "Value", "Unit",
             "Method", "Source accessions"]]
    values = page.evaluate("""wire => JSON.parse(wire).map(row => row.cells.map(o =>
        o === null ? '' : String(o.value)))""", strict_wire(matrix))
    for r, row in enumerate(matrix):
        for i, cell in enumerate(row["cells"]):
            rows.append([cik, statement, row["metric"], dates[i], values[r][i],
                         "" if cell is None else cell["unit"],
                         "unavailable" if cell is None else cell["method"],
                         "" if cell is None else ";".join(x[0] for x in cell["inputs"])])
    def safe_field(value):
        if re.match(r"^\s*[=+@\t\r]", value) or (
                re.match(r"^\s*-", value) and
                not re.fullmatch(r"-[0-9]+(?:[.][0-9]+)?(?:e[+-]?[0-9]+)?", value, re.I)):
            return "'" + value
        return value
    expected = [[safe_field(value) for value in row] for row in rows]
    stream = io.StringIO(newline="")
    csv.writer(stream, quoting=csv.QUOTE_ALL, lineterminator="\r\n").writerows(expected)
    expected_bytes = stream.getvalue()[:-2].encode("utf-8")
    with page.expect_download(timeout=20000) as event:
        root.get_by_role("button", name="Export history CSV", exact=True).click()
    download = event.value
    assert download.suggested_filename == f"{cik}-{statement}-{frequency}-history.csv"
    try:
        raw = pathlib.Path(download.path()).read_bytes()
        assert len(raw) <= 4 * 1024 * 1024, "oversize CSV"
        actual = list(csv.reader(io.StringIO(raw.decode("utf-8"), newline="")))
        assert len(actual) == len(expected), (cik, frequency, statement, "CSV row count",
                                               len(actual), len(expected))
        for i, (got, wanted) in enumerate(zip(actual, expected)):
            assert got == wanted, (cik, frequency, statement, "CSV row", i, got, wanted)
        assert raw == expected_bytes, (cik, frequency, statement, "CSV byte mismatch")
        return {"rows": len(actual) - 1, "bytes": len(raw),
                "sha256": hashlib.sha256(raw).hexdigest(),
                "zero_values": sum(row[4] == "0" for row in actual[1:]),
                "unavailable_values": sum(row[4] == "" for row in actual[1:])}
    finally:
        download.delete()


def expected_history_cells(page, rows, periods, cik):
    # Browser locale formatter is used only for numeric presentation.
    return page.evaluate("""wire => { const {rows, periods, cik}=JSON.parse(wire); return rows.map(r => r.cells.map((o,i) => {
        if (!o) return [{missing:true, aria:'Unavailable', title:'Unavailable; not zero',
                        text:'—', details:[], links:[]}];
        const render = numeric => {
        const value = o.unit === 'ratio'
            ? (/_margin$|liabilities_to_assets$/.test(r.metric)
                ? (numeric*100).toFixed(2)+'%' : numeric.toFixed(2)+'x')
            : o.unit === 'USD/shares' ? '$'+numeric.toFixed(2)
                : new Intl.NumberFormat('en-US',{maximumFractionDigits:2,notation:'compact'}).format(numeric)+' '+o.unit;
        return {missing:false, aria:null, title:null, text:value,
            details:[new Intl.NumberFormat('en-US',{maximumFractionDigits:8}).format(numeric)+' '+o.unit,
                (o.start?o.start+' – ':'')+periods[i],o.method||'Method not specified',
                ...o.inputs.map(f=>(f[3]||'')+':'+(f[4]||'')+' · '+f[2]+' · '+f[1])],
            links:o.inputs.map(f=>'https://www.sec.gov/Archives/edgar/data/'+Number(cik)+'/'+
                f[0].replaceAll('-','')+'/'+f[0]+'-index.htm')};
        };
        // Only exact mathematical zero has two permitted sign presentations.
        // Negative nonzero values, even if they round to zero, retain their sign.
        return o.value === 0 ? [render(0), render(-0)] : [render(o.value)];
    })); }""", strict_wire(dict(rows=rows, periods=periods, cik=cik)))


def verify_signed_zero_contract(page):
    # Test the same expected-cell generator used by the live comparisons.
    source = ["0001045810-26-000001", "2026-02-25", "10-K", "us-gaap", "Debt"]
    values = [0, -0.0, -0.000000001, -125, None]
    cells = [None if v is None else dict(value=v, unit="USD", start=None,
             method="reported", inputs=[source]) for v in values]
    candidates = expected_history_cells(page, [dict(metric="debt", cells=cells)],
                                        ["2025-01-26"] * len(cells), "0001045810")[0]
    assert [[c["text"] for c in options] for options in candidates] == [
        ["0 USD", "-0 USD"], ["0 USD", "-0 USD"], ["-0 USD"], ["-125 USD"], ["—"]]
    assert [c["details"][0] for c in candidates[0]] == ["0 USD", "-0 USD"]
    assert candidates[0] == candidates[1] and len(candidates[2]) == 1
    assert candidates[0][0] not in candidates[2]
    assert candidates[4][0]["missing"] and candidates[4][0]["text"] == "—"
    assert dict(candidates[0][0], links=[]) not in candidates[0]
    assert dict(candidates[0][0], details=["0 USD", "wrong period", "reported"]) not in candidates[0]


def check_history_table(page, root, view, statement, cik, frequency):
    # Expected data comes from the independently validated, pinned bundle,
    # never from workspace JS or the rendered table.
    hist = view["statement_history"]
    periods = hist["periods"]
    compact = hist["statements"][statement]
    metrics = list(dict.fromkeys([r["metric"] for r in view["normalized"]["statements"][statement]] + list(compact)))
    rows = []
    for metric in metrics:
        if metric not in compact:
            continue
        cells = []
        for cell in compact[metric]:
            if cell is None:
                cells.append(None)
                continue
            value, unit, start, method, indices = cell
            cells.append(dict(value=value, unit=unit, start=start, method=method,
                              inputs=[hist["sources"][i] for i in indices]))
        assert len(cells) == len(periods), (cik, statement, metric, "history width")
        label = metric.replace("_", " ").capitalize()
        if metric == "net_income":
            label = ("Net income (parent attributable)" if
                     view["normalized"].get("net_income_scope") == "parent_attributable_only"
                     else "Net income (legacy scope; check source)")
        rows.append(dict(metric=metric, label=label, cells=cells))
    assert periods and rows, (cik, statement, "missing history")
    table = root.locator("table.history-table")
    expect(table).to_have_count(1)
    assert table.locator("thead th").all_text_contents() == ["Metric"] + periods
    assert table.locator("tbody th").all_text_contents() == [r["label"] for r in rows]
    actual = table.locator("tbody tr").evaluate_all("""rs => rs.map(r =>
        [...r.querySelectorAll('td')].map(c => ({
            missing:c.classList.contains('data-unavailable'),
            aria:c.getAttribute('aria-label'), title:c.getAttribute('title'),
            text:c.querySelector('strong')?.textContent ?? c.textContent,
            details:[...c.querySelectorAll('details > div')].map(d=>d.textContent),
            links:[...c.querySelectorAll('a[href]')].map(a=>a.href)
        })))""")
    expected = expected_history_cells(page, rows, periods, cik)
    assert len(actual) == len(expected), (cik, statement, "history height")
    for row, got, want in zip(rows, actual, expected):
        assert len(got) == len(want), (cik, statement, row["metric"], "history width")
        for date, cell, required in zip(periods, got, want):
            assert cell in required, (cik, statement, row["metric"], date, cell, required)
    csv_receipt = verify_history_csv(page, root, rows, periods, cik, frequency, statement)
    return len(rows), len(rows)*len(periods), sum(len(c[0]["links"]) for row in expected for c in row), csv_receipt


def check_valuation(page, root, bundle):
    table = root.locator("table.valuation-table")
    expect(table).to_have_count(1)
    assert table.locator("tr").evaluate_all("rs => rs.map(r=>[...r.cells].map(c=>c.textContent))") == [
        ["Metric", "Value", "Basis"],
        *[[label, "Unavailable", "Validated dated price / share inputs required"]
          for label in ("Price / earnings", "EV / EBITDA", "EV / revenue")]
    ]
    h = bundle["historical_fiscal_multiples"]
    expect(root.get_by_role("heading", name="Retrospective fiscal P/E", exact=True)).to_have_count(1)
    value = page.evaluate("wire=>JSON.parse(wire).toFixed(2)+'x'", strict_wire(h["multiples"]["pe"]))
    expect(root.get_by_text("historical disclosure, not a current valuation.", exact=False)).to_have_text(
        value + " · price date " + h["price_date"] + " · disclosed " +
        h["inputs"]["market"]["disclosed_date"] + " · historical disclosure, not a current valuation.")
    for label, key in (("Price disclosure", "price_source_url"), ("EPS disclosure", "eps_source_url")):
        expect(root.get_by_role("link", name=label, exact=True)).to_have_attribute("href", h["inputs"]["market"][key])
    expect(root).to_contain_text("Current price, market capitalization, enterprise value and forward consensus are not implied")


def inspect_browser(expected_bytes):
    if len(expected_bytes) > MAX_MANIFEST:
        raise ValueError("oversize pinned manifest")
    manifest = json.loads(expected_bytes)
    mode = transport_mode(manifest)
    entries = {x["cik"]: x for x in manifest["issuers"]}
    for entry in entries.values():
        bundle_filename(entry, mode)
    evidence = {}
    errors = []
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True)
        context = browser.new_context(accept_downloads=True, service_workers="block")
        # This is a read-only test of the existing public origin; never fetch SEC
        # directly, click an external source link, or submit a write.
        def guard(route):
            url = urlsplit(route.request.url)
            if (url.scheme, url.netloc) == ("https", "ainvestmentbank.ai") and route.request.method in ("GET", "HEAD"):
                route.continue_()
            else:
                route.abort()
        context.route("**/*", guard)
        page = context.new_page()
        page.set_default_timeout(20000)
        verify_numeric_wire(page)
        verify_signed_zero_contract(page)
        page.on("pageerror", lambda exc: errors.append(str(exc)))
        origin = BASE + "data/fundamentals/read_projection/"
        manifest_reads = []
        workspace_reads = []
        def capture(response):
            if response.url == origin + "manifest.json":
                manifest_reads.append(response)
            if urlsplit(response.url).path.endswith("/fundamentals/workspace.js"):
                workspace_reads.append(response)
        page.on("response", capture)
        try:
            response = page.goto(BASE + "fundamentals/", wait_until="domcontentloaded", timeout=30000)
            assert response and response.ok and page.url == BASE + "fundamentals/"
            root = page.locator("#financialView")
            expect(page.locator("#issuerMeta")).to_contain_text("Database cutoff", timeout=30000)
            assert workspace_reads and all(x.ok for x in workspace_reads), "missing hosted workspace response"
            workspace_hashes = [hashlib.sha256(x.body()).hexdigest() for x in workspace_reads]
            for ticker, cik in PILOTS.items():
                entry = entries[cik]
                assert entry["ticker"] == ticker
                page.locator("#issuerSearch").fill(cik)
                candidate = page.locator("#issuerResults button").filter(
                    has=page.locator("small").filter(has_text=re.compile("^" + re.escape(entry["name"]) + "$")))
                expect(candidate).to_have_count(1)
                assert candidate.evaluate("b=>b.firstChild.textContent") == ticker
                expect(candidate.locator("small")).to_have_text(entry["name"])
                path = origin + bundle_filename(entry, mode)
                with page.expect_response(lambda x: x.url == path, timeout=30000) as event:
                    candidate.click()
                response = event.value
                assert response.ok and response.url == path
                raw = decode_bundle(entry, manifest, response.body(), response.all_headers())
                check_bundle(entry, manifest, raw)
                bundle = json.loads(raw)
                expect(page.locator("#issuerTitle")).to_have_text(entry["name"] + " · " + ticker)
                expect(page.locator("#issuerMeta")).to_contain_text("CIK " + cik + " · Database cutoff " + manifest["as_of"])
                expect(root).to_contain_text("generation " + manifest["generation"]["sha256"][:12])
                item = {"normalized_rows": 0, "normalized_cells": 0, "filed_rows": 0,
                        "source_links": 0, "summary_charts": {}, "history_csv": {}}
                for frequency in ("annual", "quarterly"):
                    page.locator("#financialTabs").get_by_role("button", name="Financial Summary", exact=True).click()
                    root.get_by_role("button", name=frequency.capitalize(), exact=True).click()
                    check_valuation(page, root, bundle)
                    charts = root.locator(".chartrow").count()
                    assert charts > 0, (ticker, frequency, "missing charts")
                    item["summary_charts"][frequency] = charts
                    view = bundle["views"][frequency]
                    for tab, statement in TABS.items():
                        page.locator("#financialTabs").get_by_role("button", name=tab, exact=True).click()
                        root.get_by_role("button", name="Normalized", exact=True).click()
                        expect(root).to_contain_text("Period end " + view["normalized"]["period_end"])
                        row_count, cell_count, link_count, csv_receipt = check_history_table(page, root, view, statement, cik, frequency)
                        item["history_csv"][frequency + "/" + statement] = csv_receipt
                        item["normalized_rows"] += row_count
                        item["normalized_cells"] += cell_count
                        item["source_links"] += link_count
                        root.get_by_role("button", name="As filed", exact=True).click()
                        report = next(x for x in view["filed"] if x["statement"] == statement)
                        expect(root.get_by_role("link", name="SEC-rendered statement (source)")).to_have_attribute(
                            "href", report["source_url"])
                        expect(root).to_contain_text("Period end " + report["period_end"] + " · Filed " + report["filed"])
                        table = root.locator("table.filed-report")
                        expect(table).to_have_count(1)
                        cells = table.locator("tr").evaluate_all("""rs => rs.map(r =>
                            [...r.cells].map(c=>[c.textContent,c.colSpan,c.rowSpan]))""")
                        expected_cells = [[[str(c.get("text") or ""), max(1,min(30,int(c.get("colspan") or 1))),
                                            max(1,min(30,int(c.get("rowspan") or 1)))] for c in row]
                                          for row in report["rows"]]
                        assert cells == expected_cells, (ticker, frequency, statement, "filed cells mismatch")
                        item["filed_rows"] += len(cells)
                        item["source_links"] += 1
                evidence[ticker] = item
            assert manifest_reads and all(x.ok and x.body() == expected_bytes for x in manifest_reads), "unpinned manifest during browser run"
            assert not errors, errors
        finally:
            context.close()
            browser.close()
    return {"manifest_sha256": hashlib.sha256(expected_bytes).hexdigest(),
            "generation": manifest["generation"]["sha256"], "transport_mode": mode, "issuers": evidence,
            "manifest_reads": len(manifest_reads), "workspace_sha256": workspace_hashes,
            "scope": "live Chromium search, annual/quarterly three-statement toggle, normalized values/units/links, filed cell fidelity, exact CSV and summary charts; no external source requests or writes"}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("expected_manifest", type=pathlib.Path)
    args = parser.parse_args()
    print("FUNDAMENTALS_BROWSER_READBACK " + json.dumps(inspect_browser(args.expected_manifest.read_bytes())), flush=True)
