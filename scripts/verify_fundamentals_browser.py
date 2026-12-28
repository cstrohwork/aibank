#!/usr/bin/env python3
"""Bounded live browser acceptance of the fundamentals workspace; read only."""
import argparse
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



def check_history_table(page, root, view, statement, cik):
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
    # Browser locale formatter is used only for numeric presentation.
    expected = page.evaluate("""({rows, periods, cik}) => rows.map(r => r.cells.map((o,i) => {
        if (!o) return {missing:true, aria:'Unavailable', title:'Unavailable; not zero',
                        text:'—', details:[], links:[]};
        const value = o.unit === 'ratio'
            ? (/_margin$|liabilities_to_assets$/.test(r.metric)
                ? (o.value*100).toFixed(2)+'%' : o.value.toFixed(2)+'x')
            : o.unit === 'USD/shares' ? '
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
        context = browser.new_context(accept_downloads=False, service_workers="block")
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
        page.on("pageerror", lambda exc: errors.append(str(exc)))
        origin = BASE + "data/fundamentals/read_projection/"
        manifest_reads = []
        def capture(response):
            if response.url == origin + "manifest.json":
                manifest_reads.append(response)
        page.on("response", capture)
        try:
            response = page.goto(BASE + "fundamentals/", wait_until="domcontentloaded", timeout=30000)
            assert response and response.ok and page.url == BASE + "fundamentals/"
            root = page.locator("#financialView")
            expect(page.locator("#issuerMeta")).to_contain_text("Database cutoff", timeout=30000)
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
                item = {"normalized_rows": 0, "normalized_cells": 0, "filed_rows": 0, "source_links": 0, "summary_charts": {}}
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
                        row_count, cell_count, link_count = check_history_table(page, root, view, statement, cik)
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
            "manifest_reads": len(manifest_reads),
            "scope": "live Chromium search, annual/quarterly three-statement toggle, normalized values/units/links, filed cell fidelity and summary charts; no external source requests or writes"}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("expected_manifest", type=pathlib.Path)
    args = parser.parse_args()
    print("FUNDAMENTALS_BROWSER_READBACK " + json.dumps(inspect_browser(args.expected_manifest.read_bytes())), flush=True)
+o.value.toFixed(2)
                : new Intl.NumberFormat('en-US',{maximumFractionDigits:2,notation:'compact'}).format(o.value)+' '+o.unit;
        return {missing:false, aria:null, title:null, text:value,
            details:[new Intl.NumberFormat('en-US',{maximumFractionDigits:8}).format(o.value)+' '+o.unit,
                (o.start?o.start+' – ':'')+periods[i],o.method||'Method not specified',
                ...o.inputs.map(f=>(f[3]||'')+':'+(f[4]||'')+' · '+f[2]+' · '+f[1])],
            links:o.inputs.map(f=>'https://www.sec.gov/Archives/edgar/data/'+Number(cik)+'/'+
                f[0].replaceAll('-','')+'/'+f[0]+'-index.htm')};
    }))""", dict(rows=rows, periods=periods, cik=cik))
    assert len(actual) == len(expected), (cik, statement, "history height")
    for row, got, want in zip(rows, actual, expected):
        assert len(got) == len(want), (cik, statement, row["metric"], "history width")
        for date, cell, required in zip(periods, got, want):
            assert cell == required, (cik, statement, row["metric"], date, cell, required)
    return len(rows), len(rows)*len(periods), sum(len(c["links"]) for row in expected for c in row)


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
    value = page.evaluate("n=>n.toFixed(2)+'x'", h["multiples"]["pe"])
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
        context = browser.new_context(accept_downloads=False, service_workers="block")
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
        page.on("pageerror", lambda exc: errors.append(str(exc)))
        origin = BASE + "data/fundamentals/read_projection/"
        manifest_reads = []
        def capture(response):
            if response.url == origin + "manifest.json":
                manifest_reads.append(response)
        page.on("response", capture)
        try:
            response = page.goto(BASE + "fundamentals/", wait_until="domcontentloaded", timeout=30000)
            assert response and response.ok and page.url == BASE + "fundamentals/"
            root = page.locator("#financialView")
            expect(page.locator("#issuerMeta")).to_contain_text("Database cutoff", timeout=30000)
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
                expect(page.locator("#issuerMeta")).to_contain_text("CIK " + cik + " · Database cutoff " + manifest["as_of"])
                expect(root).to_contain_text("generation " + manifest["generation"]["sha256"][:12])
                item = {"normalized_rows": 0, "filed_rows": 0, "source_links": 0, "summary_charts": {}}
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
                        row_count, cell_count, link_count = check_history_table(page, root, view, statement, cik)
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
            "manifest_reads": len(manifest_reads),
            "scope": "live Chromium search, annual/quarterly three-statement toggle, normalized values/units/links, filed cell fidelity and summary charts; no external source requests or writes"}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("expected_manifest", type=pathlib.Path)
    args = parser.parse_args()
    print("FUNDAMENTALS_BROWSER_READBACK " + json.dumps(inspect_browser(args.expected_manifest.read_bytes())), flush=True)
