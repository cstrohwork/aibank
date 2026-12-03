"use strict";

function element(name, value, cssClass) {
  const node = document.createElement(name);
  node.textContent = value;
  if (cssClass) node.className = cssClass;
  return node;
}

async function loadReports() {
  const summary = document.getElementById("summary");
  try {
    const response = await fetch("status.json", {cache: "no-store"});
    if (!response.ok) throw new Error("Status request failed");
    const data = await response.json();
    if (data.schema_version !== 1 || !Array.isArray(data.reports)) throw new Error("Invalid status");
    const cards = data.reports.map(report => {
      const card = document.createElement("article");
      const name = element("h2", report.issuer);
      name.prepend(element("span", report.ticker));
      const metrics = document.createElement("dl");
      for (const metric of report.metrics) {
        metrics.append(element("dt", metric.label), element("dd", metric.value));
      }
      const link = element("a", "Read issuer disclosure");
      const url = new URL(report.evidence_url);
      if (url.protocol === "https:") link.href = url.href;
      card.append(name, element("p", report.report + " · " + report.period, "detail"),
        metrics, element("p", report.detail, "detail"), link);
      return card;
    });
    document.getElementById("reports").replaceChildren(...cards);
    const checked = new Date(data.checked_at);
    summary.textContent = data.confirmed_count + " of " + data.issuer_count +
      " report titles confirmed · " + data.metric_count + " curated metrics · Last check " +
      checked.toLocaleString("en-US", {timeZone: "America/New_York", timeZoneName: "short"});
  } catch {
    summary.textContent = "Disclosure data is temporarily unavailable.";
  }
}

loadReports();
