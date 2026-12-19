/* Isolated browser rehearsal. Inject into the staged ownership page only. */
(() => {
  const tickers = new Set(["AAPL", "KDP", "NVDA"]);
  const panel = document.createElement("section");
  panel.className = "panel ownership-preview";
  panel.setAttribute("aria-labelledby", "ownership-preview-title");
  panel.innerHTML = [
    '<style>.ownership-preview button:disabled{opacity:.6;cursor:default}',
    '.ownership-preview .scroll{max-height:34rem}',
    '.ownership-preview th{position:sticky;top:0;z-index:1}',
    '.ownership-preview th:first-child,.ownership-preview td:first-child{position:sticky;left:0;background:#f1f5f9}',
    '.ownership-preview th:first-child{z-index:2}</style>',
    '<h2 id="ownership-preview-title">Reported holdings by rank</h2>',
    '<div class="controls"><label>Security <select id="ownership-preview-ticker">',
    '<option>NVDA</option><option>KDP</option><option>AAPL</option></select></label>',
    '<label>Filing type <select id="ownership-preview-lane">',
    '<option value="firm">Firm · 13F</option><option value="fund">Fund · N-PORT</option></select></label>',
    '<label>Filter this page <input id="ownership-preview-filter" type="search"></label>',
    '<button id="ownership-preview-export" type="button" disabled>Export filtered CSV</button></div>',
    '<p role="status" class="muted" id="ownership-preview-status"></p>',
    '<div class="scroll" tabindex="0" aria-label="Ranked holdings">',
    '<table><thead><tr><th scope="col">Reporter</th><th scope="col">Rank</th><th scope="col">Shares</th>',
    '<th scope="col">Reported USD</th><th scope="col">Filed</th><th scope="col">Source</th></tr></thead>',
    '<tbody id="ownership-preview-rows"></tbody></table></div>',
    '<div class="controls"><button id="ownership-preview-previous" type="button" disabled>Previous page</button>',
    '<button id="ownership-preview-next" type="button" disabled>Next page</button></div>',
  ].join("");
  document.querySelector("main footer").before(panel);
  const node = suffix => panel.querySelector("#ownership-preview-" + suffix);
  const locationTicker = new URLSearchParams(location.search).get("ticker")?.toUpperCase();
  if (tickers.has(locationTicker)) node("ticker").value = locationTicker;

  let generation = 0;
  let view = null;
  let filtered = [];
  const keys = ["ticker", "report_date", "source_commit", "candidate_sha256"];
  function label(row) {
    return row.institution ?? row.fund_name ?? row.manager_cik ?? row.fund_id;
  }
  function render() {
    const body = node("rows");
    body.replaceChildren();
    const search = node("filter").value.trim().toLowerCase();
    filtered = view ? view.page.positions.map((row, index) => ({row, rank: view.page.first_rank + index}))
      .filter(({row}) => [label(row), row.manager_cik ?? row.fund_id].some(value => value.toLowerCase().includes(search))) : [];
    for (const {row, rank} of filtered) {
      const tr = body.insertRow();
      const values = [label(row), rank, row.shares, row.value_usd, row.filed_at];
      values.forEach((value, index) => {
        const cell = tr.insertCell();
        cell.textContent = value ?? "Unavailable";
        if (index >= 1 && index <= 3) cell.className = "num";
      });
      const source = tr.insertCell();
      const url = new URL(row.source_url);
      if (url.origin === "https://www.sec.gov" && url.pathname.startsWith("/Archives/edgar/data/")) {
        const link = document.createElement("a");
        link.href = url.href;
        link.textContent = row.accession;
        source.append(link);
      } else {
        source.textContent = "Unavailable";
      }
    }
    node("export").disabled = filtered.length === 0;
    const page = view?.page.page ?? 0;
    node("previous").disabled = page <= 1;
    node("next").disabled = !view || page >= Object.keys(view.index.pages).length;
    if (view) {
      const eligible = view.index.eligible_managers ?? view.index.eligible_funds;
      node("status").textContent = view.index.report_date + " · Ranks " + view.page.first_rank + "–" +
        view.page.last_rank + " of " + eligible + " eligible reported positions · " + filtered.length + " visible on this page";
    }
  }

  async function request(url) {
    const response = await fetch(url, {cache: "no-store"});
    if (!response.ok) throw Error("ranked data unavailable");
    return response;
  }
  async function load(number) {
    const ticket = ++generation;
    view = null;
    render();
    node("status").textContent = "Loading ranked holdings…";
    try {
      const ticker = node("ticker").value;
      const lane = node("lane").value;
      if (!tickers.has(ticker) || !["firm", "fund"].includes(lane)) throw Error("unavailable selection");
      const root = "./data/" + (lane === "fund" ? "funds" : "pages") + "/" + ticker + "/";
      const index = await (await request(root + "index.json")).json();
      const name = String(number).padStart(4, "0") + ".json";
      const entry = index.pages?.[name];
      if (index.ticker !== ticker || (index.lane ?? "firm") !== lane || !entry) {
        throw Error("ranked index does not match the selection");
      }
      const bytes = await (await request(root + name)).arrayBuffer();
      const hash = new Uint8Array(await crypto.subtle.digest("SHA-256", bytes));
      const digest = Array.from(hash, byte => byte.toString(16).padStart(2, "0")).join("");
      const page = JSON.parse(new TextDecoder().decode(bytes));
      if (digest !== entry.sha256 || keys.some(key => page[key] !== index[key])
          || (page.lane ?? "firm") !== lane || page.page !== number || page.positions.length !== entry.rows) {
        throw Error("ranked page did not verify against its index");
      }
      if (ticket !== generation) return;
      view = {index, page};
      render();
    } catch {
      if (ticket !== generation) return;
      view = null;
      render();
      node("status").textContent = "Verified ranked data is unavailable for this selection.";
    }
  }
  const csvCell = value => {
    const text = String(value ?? "");
    const literal = /^\s*[=+@-]/.test(text) && !/^-?[0-9]+(?:\.[0-9]+)?$/.test(text) ? "'" + text : text;
    return '"' + literal.replaceAll('"', '""') + '"';
  };
  node("export").addEventListener("click", () => {
    if (!view || !filtered.length) return;
    const data = [["Reporter", "Rank", "Shares", "Reported USD", "Report date", "Filed date", "Accession", "SEC source"]];
    for (const {row, rank} of filtered) {
      data.push([label(row), rank, row.shares, row.value_usd, view.index.report_date, row.filed_at, row.accession, row.source_url]);
    }
    const link = document.createElement("a");
    link.download = [view.index.ticker, view.index.lane ?? "firm", "page", view.page.page].join("-") + ".csv";
    link.href = URL.createObjectURL(new Blob([data.map(row => row.map(csvCell).join(",")).join("\r\n")], {type:"text/csv"}));
    link.click();
    setTimeout(() => URL.revokeObjectURL(link.href), 0);
  });
  for (const field of ["ticker", "lane"]) {
    node(field).addEventListener("change", () => {
      node("filter").value = "";
      load(1);
    });
  }
  node("filter").addEventListener("input", render);
  node("previous").addEventListener("click", () => { if (view) load(view.page.page - 1); });
  node("next").addEventListener("click", () => { if (view) load(view.page.page + 1); });
  load(1);
})();
