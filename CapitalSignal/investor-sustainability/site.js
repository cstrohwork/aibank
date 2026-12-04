"use strict";

const byId = id => document.getElementById(id);
const issuer = byId("issuer");
const viewInputs = [...document.querySelectorAll('input[name="view"]')];
const quantity = new Intl.NumberFormat("en-US", {maximumFractionDigits: 0});
const dollars = new Intl.NumberFormat("en-US", {style: "currency", currency: "USD", maximumFractionDigits: 0});
const compactDollars = new Intl.NumberFormat("en-US", {style: "currency", currency: "USD", notation: "compact", maximumFractionDigits: 2});
const signed = (number, format) => (number > 0 ? "+" : "") + format.format(number);

function element(tag, value, className) {
  const node = document.createElement(tag);
  if (value !== undefined) node.textContent = value;
  if (className) node.className = className;
  return node;
}

function link(label, url) {
  const node = element("a", label);
  if (url.startsWith("#") || new URL(url).protocol === "https:") node.href = url;
  return node;
}

function stack(tag, title, subtitle) {
  const node = element(tag);
  node.append(element("span", title), element("small", subtitle, "subline"));
  return node;
}

function card(manager, funds) {
  const article = element("article");
  article.id = "profile-" + manager.id;
  const details = element("dl");
  for (const [label, value] of [
    ["Investment decisions", manager.decision], ["Portfolio approach", manager.portfolio],
    ["Voting and engagement", manager.stewardship], ["Question for issuer engagement", manager.question]
  ]) details.append(element("dt", label), element("dd", value));
  const sources = element("div", undefined, "links");
  sources.append(link("Investment policy", manager.programUrl), link("Stewardship source", manager.stewardshipUrl));
  article.append(element("h3", manager.name),
    element("p", "Disclosed through " + funds.map(f => f.ticker).join(", "), "note"), details, sources);
  return article;
}

function aggregate(funds, period, ticker) {
  const filings = funds.map(fund => fund[period]);
  if (new Set(filings.map(filing => filing.date)).size !== 1) return null;
  const positions = filings.map(filing => filing.positions[ticker]);
  const hasAllPositions = positions.every(Boolean);
  return {
    eaum: filings.reduce((total, filing) => total + filing.eaum, 0),
    shares: hasAllPositions ? positions.reduce((total, position) => total + position.shares, 0) : null,
    value: hasAllPositions ? positions.reduce((total, position) => total + position.value, 0) : null
  };
}

function holdingRow(manager, funds, firmView, ticker) {
  const row = element("tr");
  const [first] = funds;
  const entity = element("td");
  entity.append(link(firmView ? manager.name : first.ticker, firmView ? "#profile-" + manager.id : first.url),
    element("small", firmView ? funds.map(fund => fund.ticker).join(", ") : first.name, "subline"));
  const single = funds.length === 1;
  const styles = [...new Set(funds.map(fund => fund.style))];
  const cities = [...new Set(funds.map(fund => fund.current.city))];
  const turnover = element("td", single ? undefined : "See fund view");
  if (single) {
    turnover.append(link(first.turnover.pct + "%", first.turnover.source),
      element("small", first.turnover.period, "subline"));
  }
  const current = aggregate(funds, "current", ticker);
  const prior = aggregate(funds, "prior", ticker);
  const changeAvailable = current && prior && current.shares !== null && prior.shares !== null;
  const periods = element("td");
  for (const fund of funds) {
    periods.append(link(fund.current.date, fund.current.source), element("span", " / "), link(fund.prior.date, fund.prior.source));
    if (!single) periods.append(element("small", fund.ticker, "subline"));
  }
  row.append(entity, stack("td", styles.join(", "), cities.join(", ")),
    element("td", current ? compactDollars.format(current.eaum) : "Mixed dates"),
    turnover, element("td", single ? quantity.format(first.current.count) : "See fund view"),
    current ? stack("td", quantity.format(current.shares) + " shares", dollars.format(current.value)) : element("td", "Mixed dates"),
    changeAvailable ? stack("td", signed(current.shares - prior.shares, quantity) + " shares",
      signed(current.value - prior.value, dollars)) : element("td", "Comparison unavailable"),
    periods);
  return row;
}

function render(data, firmView) {
  const selected = data.issuers.find(item => item.ticker === issuer.value);
  const observed = data.funds.filter(fund => fund.current.positions[selected.ticker]);
  const managers = data.managers.filter(manager => observed.some(fund => fund.manager === manager.id));
  const groups = managers.map(manager => ({manager, funds: observed.filter(fund => fund.manager === manager.id)}));
  const rows = groups.flatMap(({manager, funds}) => firmView ?
    [holdingRow(manager, funds, true, selected.ticker)] :
    funds.map(fund => holdingRow(manager, [fund], false, selected.ticker)));
  if (!rows.length) {
    const row = element("tr");
    const cell = element("td", "No ESG holdings verified in the available filings.");
    cell.colSpan = 8;
    row.append(cell);
    rows.push(row);
  }
  byId("entity-title").textContent = firmView ? "Firm" : "Fund";
  byId("holdings").replaceChildren(...rows);
  byId("profiles").replaceChildren(...groups.map(({manager, funds}) => card(manager, funds)));
  const counts = [[managers.length, "Firms represented"], [observed.length, "Qualifying ESG funds"],
    [new Set(observed.map(fund => fund.current.date)).size, "Latest filing dates"]];
  byId("metrics").replaceChildren(...counts.map(([number, label]) => {
    const node = element("div", undefined, "metric");
    node.append(element("b", String(number)), label);
    return node;
  }));
  byId("coverage").textContent = selected.name + " · Evidence reviewed " + data.reviewed;
}

async function initialize() {
  try {
    const response = await fetch("evidence.json");
    if (!response.ok) throw Error("Evidence request failed");
    const data = await response.json();
    const params = new URLSearchParams(location.search);
    const requested = params.get("issuer");
    issuer.replaceChildren(...data.issuers.map(entry => {
      const option = element("option", entry.ticker + " · " + entry.name);
      option.value = entry.ticker;
      return option;
    }));
    issuer.value = data.issuers.some(entry => entry.ticker === requested) ? requested : data.issuers[0].ticker;
    const currentView = () => viewInputs.find(input => input.checked).value;
    if (params.get("view") === "firm") viewInputs.find(input => input.value === "firm").checked = true;
    function update() {
      const url = new URL(location.href);
      url.searchParams.set("issuer", issuer.value);
      url.searchParams.set("view", currentView());
      history.replaceState(null, "", url);
      render(data, currentView() === "firm");
    }
    render(data, currentView() === "firm");
    issuer.disabled = false;
    issuer.addEventListener("change", update);
    for (const input of viewInputs) input.addEventListener("change", update);
  } catch {
    byId("coverage").textContent = "Investor evidence is temporarily unavailable.";
  }
}

initialize();
