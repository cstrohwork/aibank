"use strict";

const byId = id => document.getElementById(id);
const issuer = byId("issuer");
const approach = byId("approach");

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
    element("p", "Observed in " + funds.map(f => f.ticker).join(", "), "note"), details, sources);
  return article;
}

function render(data) {
  const selected = data.issuers.find(item => item.ticker === issuer.value);
  const observed = data.funds.filter(fund => fund.issuers.includes(selected.ticker));
  const managers = data.managers.filter(manager => observed.some(fund => fund.manager === manager.id));
  const rows = observed.filter(fund => !approach.value || fund.strategy === approach.value).map(fund => {
    const manager = managers.find(item => item.id === fund.manager);
    const row = element("tr");
    const name = element("td");
    name.append(link(manager.name, "#profile-" + manager.id));
    const type = element("td");
    type.append(element("span", fund.strategy, "badge" + (fund.strategy === "Sustainability index" ? " sustainability" : "")));
    const source = element("td");
    source.append(link("Fund disclosure", fund.url));
    row.append(name, element("td", fund.ticker + " · " + fund.name), type, element("td", fund.rule), source);
    return row;
  });
  if (!rows.length) {
    const row = element("tr");
    const cell = element("td", "No pilot holdings match this filter.");
    cell.colSpan = 5;
    row.append(cell);
    rows.push(row);
  }
  byId("holdings").replaceChildren(...rows);
  byId("profiles").replaceChildren(...managers.map(manager => card(manager, observed.filter(f => f.manager === manager.id))));
  const counts = [[managers.length, "managers represented"], [observed.length, "funds holding the stock"],
    [observed.filter(f => f.strategy === "Sustainability index").length, "sustainability-index funds"]];
  byId("metrics").replaceChildren(...counts.map(([number, label]) => {
    const node = element("div", undefined, "metric");
    node.append(element("b", String(number)), label);
    return node;
  }));
  byId("coverage").textContent = selected.name + " · Pilot sources reviewed " + data.reviewed;
}

async function initialize() {
  try {
    const response = await fetch("evidence.json");
    if (!response.ok) throw Error("Evidence request failed");
    const data = await response.json();
    const requested = new URLSearchParams(location.search).get("issuer");
    issuer.replaceChildren(...data.issuers.map(entry => {
      const option = element("option", entry.ticker + " · " + entry.name);
      option.value = entry.ticker;
      return option;
    }));
    issuer.value = data.issuers.some(entry => entry.ticker === requested) ? requested : data.issuers[0].ticker;
    render(data);
    issuer.disabled = false;
    issuer.addEventListener("change", () => {
      const url = new URL(location.href);
      url.searchParams.set("issuer", issuer.value);
      history.replaceState(null, "", url);
      render(data);
    });
    approach.addEventListener("change", () => render(data));
  } catch {
    byId("coverage").textContent = "Investor evidence is temporarily unavailable.";
  }
}

initialize();
