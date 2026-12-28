const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const vm = require("node:vm");

const page = readFileSync(path.join(__dirname, "../CapitalSignal/ownership/market.html"), "utf8");
const start = page.indexOf("function catalogHeading(");
const end = page.indexOf("function search()", start);
assert.ok(start >= 0 && end > start);
const heading = vm.runInNewContext(`(${page.slice(start, end).trim()})`);

test("security results and headings use the identifier instead of a conflicting filing label", () => {
  for (const [id, filingName, ticker] of [
    ["cusip:67066G104", "BOOKING HOLDINGS INC", "NVDA"],
    ["cusip:78409V104", "INNOVATOR ETFS TRUST", "SPGI"],
    ["cusip:49271V100", "DR PEPPER SNAPPL", "KDP"],
    ["cusip:037833100", "AAPL", "AAPL"],
  ]) {
    const item = ["security", id, filingName, 3, 2, ticker];
    assert.equal(heading(item), `${ticker} · ${id}`);
    assert.equal(heading(item, true), `${ticker} · ${id}`);
  }
  assert.equal(heading(["security", "cusip:000000000", "UNRESOLVED NAME", 1, 0, null]), "cusip:000000000");
  assert.match(page, /text\(b,"span",catalogHeading\(item,true\)\)/);
  assert.match(page, /\$\("selected"\)\.textContent=catalogHeading\(item\)/);
});

test("reporter names, reported-name search and row provenance stay available", () => {
  const item = ["reporter", "cik:0000009631", "Example adviser", 7, 0, null];
  assert.equal(heading(item), "Example adviser");
  assert.equal(heading(item, true), "Example adviser — cik:0000009631");
  assert.match(page, /\[item\[1\],item\[2\],item\[5\]\]\.some/);
  assert.match(page, /Issuer as filed \/ security ID/);
  assert.match(page, /r\[7\]\+" \/ "\+r\[8\]/);
});
