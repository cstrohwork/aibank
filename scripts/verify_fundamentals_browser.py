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
                candidate = page.locator("#issuerResults button").filter(has_text=re.compile("^" + ticker + r" · "))
                expect(candidate).to_have_count(1)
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
                    expect(root).to_contain_text("Current multiples: unavailable")
                    expect(root).to_contain_text("Historical retrospective fiscal P/E:")
                    expect(root.get_by_text("Price disclosure", exact=True)).to_have_attribute(
                        "href", bundle["historical_fiscal_multiples"]["inputs"]["market"]["price_source_url"])
                    charts = root.locator(".chartrow").count()
                    assert charts > 0, (ticker, frequency, "missing charts")
                    item["summary_charts"][frequency] = charts
                    view = bundle["views"][frequency]
                    for tab, statement in TABS.items():
                        page.locator("#financialTabs").get_by_role("button", name=tab, exact=True).click()
                        root.get_by_role("button", name="Normalized", exact=True).click()
                        expect(root).to_contain_text("Period end " + view["normalized"]["period_end"])
                        expected = view["normalized"]["statements"][statement]
                        rows = root.locator("table tr")
                        expect(rows).to_have_count(len(expected) + 1)
                        actual = rows.evaluate_all("""rs => rs.slice(1).map(r => ({
                            value:r.cells[1].textContent, unit:r.cells[2].textContent,
                            links:[...r.cells[3].querySelectorAll('a[href]')].map(a=>a.href)
                        }))""")
                        expected_values = page.evaluate("""rows => rows.map(row => row.observation
                            ? new Intl.NumberFormat('en-US',{maximumFractionDigits:6}).format(row.observation.value)
                            : '—')""", expected)
                        for row, rendered, value in zip(expected, actual, expected_values):
                            obs = row["observation"]
                            links = []
                            if obs:
                                for source in obs["inputs"]:
                                    accession = source["accession"]
                                    links.append("https://www.sec.gov/Archives/edgar/data/" + str(int(cik)) +
                                                 "/" + accession.replace("-", "") + "/" + accession + "-index.htm")
                            assert rendered == {"value": value, "unit": obs["unit"] if obs else "—",
                                                "links": links}, (ticker, frequency, statement, row["metric"])
                            item["normalized_rows"] += 1
                            item["source_links"] += len(links)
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
