#!/usr/bin/env python3
"""Bounded live browser acceptance of the fundamentals workspace; read only."""
import argparse
import csv
import hashlib
import io
import json
import pathlib
import re
from urllib.parse import urlsplit

from playwright.sync_api import expect, sync_playwright
from verify_fundamentals_production import (BASE, PILOTS, MAX_MANIFEST, check_bundle,
                                            transport_mode, bundle_filename, decode_bundle)

TABS = {"Income Statement": "income_statement", "Balance Sheet": "balance_sheet",
        "Cash Flow": "cash_flow"}


def issuer_candidate(page, ticker):
    # The issuer name is a child <small>, not part of the direct ticker text.
    if not re.fullmatch(r"[A-Z0-9. -]+", ticker):
        raise ValueError("unexpected pilot ticker")
    return page.locator("#issuerResults button").locator(
        "xpath=self::button[normalize-space(text()[1])='" + ticker + "']")


def compact_matrix(view, statement):
    """Expected history from pinned source data; require the released compact schema."""
    history = view["statement_history"]
    dates = history["periods"]
    assert dates and len(dates) == len(set(dates))
    compact = history["statements"][statement]
    names = list(dict.fromkeys([r["metric"] for r in view["normalized"]["statements"][statement]]
                               + list(compact)))
    matrix = []
    for metric in names:
        if metric not in compact:
            continue
        assert len(compact[metric]) == len(dates)
        cells = []
        for cell in compact[metric]:
            if cell is None:
                cells.append(None)
                continue
            assert isinstance(cell, list) and len(cell) >= 5 and type(cell[0]) in (int, float)
            inputs = []
            for i in cell[4]:
                assert type(i) is int and 0 <= i < len(history["sources"])
                source = history["sources"][i]
                assert len(source) >= 10
                inputs.append({"accession": source[0]})
            cells.append({"value": cell[0], "unit": cell[1], "start_date": cell[2],
                          "method": cell[3], "inputs": inputs})
        matrix.append({"metric": metric, "cells": cells})
    assert matrix
    return dates, matrix


def assert_matrix_row(got, wanted, ticker, frequency, statement, dates):
    """Fail closed with a bounded cell-level witness rather than just the row label."""
    if got == wanted:
        return
    diffs = []
    for i, (actual, expected) in enumerate(zip(got["cells"], wanted["cells"])):
        if actual != expected:
            fields = {k: {"actual": actual.get(k), "expected": expected.get(k)}
                      for k in sorted(actual.keys() | expected.keys())
                      if actual.get(k) != expected.get(k)}
            diffs.append({"period_end": dates[i], "fields": fields})
    raise AssertionError(json.dumps({
        "ticker": ticker, "frequency": frequency, "statement": statement,
        "metric": wanted["metric"], "actual_metric": got["metric"],
        "actual_cell_count": len(got["cells"]), "expected_cell_count": len(wanted["cells"]),
        "differences": diffs}, ensure_ascii=False, sort_keys=True))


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
                         "" if cell is None else ";".join(x["accession"] for x in cell["inputs"])])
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
        fixture = context.new_page()
        fixture.set_content('<div id="issuerResults"><button>NVDA<small>NVIDIA</small></button>'
                            '<button>NVDAX<small>NVDA</small></button>'
                            '<button>AAPL<small>Apple Inc.</small></button></div>')
        expect(issuer_candidate(fixture, "NVDA")).to_have_count(1)
        expect(issuer_candidate(fixture, "AAPL")).to_have_count(1)
        expect(issuer_candidate(fixture, "NV")).to_have_count(0)
        verify_numeric_wire(fixture)
        fixture.close()
        page = context.new_page()
        page.set_default_timeout(20000)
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
            print("FUNDAMENTALS_HOSTED_WORKSPACE " + json.dumps(workspace_hashes), flush=True)
            for ticker, cik in PILOTS.items():
                entry = entries[cik]
                assert entry["ticker"] == ticker
                page.locator("#issuerSearch").fill(cik)
                expect(page.locator("#issuerResults button")).to_have_count(1)
                candidate = issuer_candidate(page, ticker)
                expect(candidate).to_have_count(1)
                # Context routing disables HTTP cache, including initial AAPL reselection.
                path = origin + bundle_filename(entry, mode)
                with page.expect_response(lambda x: x.url == path, timeout=30000) as event:
                    candidate.click()
                response = event.value
                assert response.ok and response.url == path
                raw = decode_bundle(entry, manifest, response.body(), response.all_headers())
                check_bundle(entry, manifest, raw)
                bundle = json.loads(raw)
                expect(page.locator("#issuerMeta")).to_contain_text("CIK " + cik + " · Database cutoff " + manifest["as_of"])
                expect(root).to_contain_text("generation " + manifest["generation"]["sha256"][:12])
                item = {"normalized_rows": 0, "normalized_cells": 0, "filed_rows": 0,
                        "source_links": 0, "summary_charts": {}, "history_csv": {}}
                for frequency in ("annual", "quarterly"):
                    page.locator("#financialTabs").get_by_role("button", name="Financial Summary", exact=True).click()
                    root.get_by_role("button", name=frequency.capitalize(), exact=True).click()
                    view = bundle["views"][frequency]
                    valuation = root.locator("table.valuation-table")
                    expect(valuation).to_have_count(1)
                    expected_values = page.evaluate("""wire => { const v = JSON.parse(wire); return [['Price / earnings','pe'],
                        ['EV / EBITDA','ev_ebitda'],['EV / revenue','ev_revenue']].map(([label,k]) => {
                        const n=v[k]; return [label,Number.isFinite(n)?n.toFixed(2)+'x':'Unavailable',
                        Number.isFinite(n)?'Dated source inputs':'Validated dated price / share inputs required'];
                    }); }""", strict_wire(view.get("multiples", {}).get("multiples", {})))
                    assert valuation.locator("tr").evaluate_all(
                        "rs => rs.slice(1).map(r => [...r.cells].map(c=>c.textContent))") == expected_values
                    historical = bundle["historical_fiscal_multiples"]
                    expect(root.get_by_role("heading", name="Retrospective fiscal P/E", exact=True)).to_have_count(1)
                    market = historical["inputs"]["market"]
                    pe = page.evaluate("wire => JSON.parse(wire).toFixed(2)+'x'", strict_wire(historical["multiples"]["pe"]))
                    expect(root).to_contain_text(pe + " · price date " + historical["price_date"] +
                                                 " · disclosed " + market["disclosed_date"])
                    for label, key in (("Price disclosure", "price_source_url"),
                                       ("EPS disclosure", "eps_source_url")):
                        expect(root.get_by_role("link", name=label, exact=True)).to_have_attribute("href", market[key])
                    charts = root.locator(".chartrow").count()
                    assert charts > 0, (ticker, frequency, "missing charts")
                    item["summary_charts"][frequency] = charts
                    for tab, statement in TABS.items():
                        page.locator("#financialTabs").get_by_role("button", name=tab, exact=True).click()
                        root.get_by_role("button", name="Normalized", exact=True).click()
                        expect(root).to_contain_text("Period end " + view["normalized"]["period_end"])
                        dates, matrix = compact_matrix(view, statement)
                        table = root.locator("table.history-table")
                        expect(table).to_have_count(1)
                        assert table.locator("thead th").all_text_contents() == ["Metric", *dates]
                        rows = table.locator("tbody tr")
                        expect(rows).to_have_count(len(matrix))
                        actual = rows.evaluate_all("""rs => rs.map(r => ({
                            metric:r.cells[0].textContent,
                            cells:[...r.cells].slice(1).map(c=>({
                                display:c.querySelector('strong,span')?.textContent,
                                raw:c.querySelector('details > div')?.textContent ?? null,
                                period:c.querySelector('details > div:nth-of-type(2)')?.textContent ?? null,
                                method:c.querySelector('details > div:nth-of-type(3)')?.textContent ?? null,
                                unavailable:c.getAttribute('aria-label'),
                                links:[...c.querySelectorAll('a[href]')].map(a=>a.href)
                            }))
                        }))""")
                        expected = page.evaluate("""wire => { const {matrix,dates,cik,scope}=JSON.parse(wire); return matrix.map(row=>({
                            metric:row.metric==='net_income'?'Net income'+(scope==='parent_attributable_only'
                                ?' (parent attributable)':' (legacy scope; check source)'):
                                row.metric.replaceAll('_',' ').replace(/^./,x=>x.toUpperCase()),
                            cells:row.cells.map((o,i)=>{
                                if(!o||!Number.isFinite(o.value))return {display:'—',raw:null,period:null,
                                    method:null,unavailable:'Unavailable',links:[]};
                                const n=o.value,u=o.unit,k=row.metric;
                                const display=u==='ratio'?(/_margin$|liabilities_to_assets$/.test(k)
                                    ?(n*100).toFixed(2)+'%':n.toFixed(2)+'x'):u==='USD/shares'
                                    ?'$'+n.toFixed(2):new Intl.NumberFormat('en-US',
                                    {maximumFractionDigits:2,notation:'compact'}).format(n)+' '+u;
                                return {display,raw:new Intl.NumberFormat('en-US',{maximumFractionDigits:8})
                                    .format(n)+' '+u,period:(o.start_date?o.start_date+' – ':'')+dates[i],
                                    method:o.method||'Method not specified',unavailable:null,
                                    links:o.inputs.filter(f=>/^\\d{10}-\\d{2}-\\d{6}$/.test(f.accession))
                                    .map(f=>'https://www.sec.gov/Archives/edgar/data/'+Number(cik)+'/'+
                                        f.accession.replaceAll('-','')+'/'+f.accession+'-index.htm')};
                            })
                        })); }""", strict_wire({"matrix": matrix, "dates": dates, "cik": cik,
                                  "scope": view["normalized"].get("net_income_scope")}))
                        for got, wanted in zip(actual, expected):
                            assert_matrix_row(got, wanted, ticker, frequency, statement, dates)
                            item["normalized_rows"] += 1
                            item["normalized_cells"] += len(wanted["cells"])
                            item["source_links"] += sum(len(c["links"]) for c in wanted["cells"])
                        item["history_csv"][frequency + "/" + statement] = verify_history_csv(
                            page, root, matrix, dates, cik, frequency, statement)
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
            "manifest_reads": len(manifest_reads), "hosted_workspace_sha256": workspace_hashes,
            "scope": "live Chromium search, annual/quarterly three-statement toggle, normalized historical matrix values/units/periods/methods/links, filed cell fidelity, exact normalized CSV and summary charts; no external source requests or writes"}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("expected_manifest", type=pathlib.Path)
    args = parser.parse_args()
    print("FUNDAMENTALS_BROWSER_READBACK " + json.dumps(inspect_browser(args.expected_manifest.read_bytes())), flush=True)
