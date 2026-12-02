import { comparableProjects, createBidWalk } from "./bid-random-walk.mjs";
import { evidenceURL, mdotPhaseURL, projectDependencies } from "/graph-data.mjs";
import { countyProjectURL, forecastExplanation, formatModelScore, predictionURL } from "/forecast-data.mjs";

function add(parent, tag, text, className) {
  const element = document.createElement(tag);
  if (className) element.className = className;
  if (text != null) element.textContent = text;
  parent.append(element);
  return element;
}

function node(parent, type, title, className) {
  const card = add(parent, "div", null, "prediction-node " + className);
  add(card, "span", type);
  add(card, "strong", title);
  return card;
}

function renderRank(panel, row, ranked) {
  if (!ranked) {
    add(panel, "h4", row.window ? "Estimated bid window" : "Published regional rank");
    add(panel, "p", row.window ? `${row.window.earliest} to ${row.window.latest}`
      : `Rank ${row.rank} · ${row.score} points`, "prediction-rank");
    add(panel, "p", forecastExplanation(row).timing);
    return;
  }
  add(panel, "h4", "Published ranking");
  const prior = row.dependency_ranking?.base_rank;
  const edges = row.dependency_ranking?.edges ?? [];
  if (Number.isFinite(row.model_score)) {
    const score = formatModelScore(row.rank_score ?? row.model_score);
    add(panel, "p", Number.isInteger(prior) ? `#${prior} → #${row.modelRank}` : `#${row.modelRank}`, "prediction-rank");
    const change = Number.isInteger(prior) ? " · Plans and text → Published rank" : "";
    add(panel, "p", "Uncalibrated score " + score + change, "muted");
  }
  add(panel, "p", edges.length
    ? "Plans and text produce a base score. A cited prerequisite adds one fitted term before projects are reranked. The bid window comes from the timing evidence."
    : "This row has no verified prerequisite in its published score. Its score uses plan and text inputs.");
  add(panel, "p", "The matched historical test found zero additional bids and zero earlier alerts at the same review budget.", "muted");
}

function renderPaperInputs(panel, row, { reviewed, portfolio, selectedCounty }) {
  add(panel, "h4", "Paper method inputs for this project");
  const inputs = add(panel, "div", null, "bid-walk-graphs");
  const buyer = node(inputs, "Public buyer", row.buyer || "Buyer unspecified", "bid-walk-buyer");
  const scope = node(inputs, "Selected project", row.title, "bid-walk-project");
  add(scope, "p", [row.reference, row.sector].filter(Boolean).join(" · "));
  for (const source of row.sources.slice(0, 3)) {
    add(add(scope, "p"), "a", [source.label, source.day].filter(Boolean).join(" · ")).href = evidenceURL(source);
  }

  const dependencies = projectDependencies(row, reviewed);
  if (dependencies.length) {
    add(buyer, "p", "Documented project relationships");
    for (const dependency of dependencies) {
      const { direction, related, quote, source } = dependency;
      add(add(buyer, "p"), "strong", `${direction} · ${related.title}`);
      add(buyer, "p", quote);
      const line = add(buyer, "p");
      const relatedRoute = dependency.package
        ? selectedCounty && countyProjectURL(selectedCounty, row.id, related.id)
        : "/logic/?" + new URLSearchParams({ project: related.id }) + "#graph-title";
      if (relatedRoute) {
        add(line, "a", "Open related project").href = relatedRoute;
        line.append(" · ");
      }
      add(line, "a", "Open original source").href = evidenceURL(source);
      for (const extra of dependency.additionalEvidence ?? []) {
        add(buyer, "p", extra.quote);
        add(add(buyer, "p"), "a", "Open additional source").href = evidenceURL(extra.source);
      }
    }
  } else {
    add(buyer, "p", reviewed ? "No documented dependency in the reviewed records."
      : "Reviewed relationship records are unavailable.");
  }
  const phaseURL = mdotPhaseURL(row);
  if (phaseURL) add(add(buyer, "p"), "a", "Check approved phases for this JobNet ID").href = evidenceURL({ url: phaseURL });

  add(panel, "h5", "Projects with overlapping scope text");
  const matches = comparableProjects(row, [...portfolio.values()].map(entry => entry.row));
  if (matches.length) {
    add(panel, "p", "Matches use shared words and phrases in the same industry.", "muted");
    const list = add(panel, "ul");
    for (const match of matches) {
      const item = add(list, "li");
      const { ranked, counties } = portfolio.get(match.id);
      const county = counties.includes(selectedCounty) ? selectedCounty : counties[0];
      add(item, "a", match.title).href = predictionURL(match.id, county, ranked ? "ranked" : null);
      if (match.buyer) item.append(` · ${match.buyer}`);
    }
  } else {
    add(panel, "p", "No comparable scope in the published projects for this industry.", "muted");
  }

  add(panel, "h5", "Outcome evidence needed");
  add(panel, "p", "The published data here has no reviewed set of dated joint-buyer links and verified 180-day outcomes for comparable buyer–project pairs. An outcome score is unavailable for this project.");
  const example = add(panel, "details");
  add(example, "summary", "Open the fictional worked example");
  renderWalk(example);
}

function renderWalk(panel) {
  add(panel, "h4", "Random walks over buyers and projects");
  add(panel, "p", "This example uses fictional buyers, projects and past buyer-specific outcomes.");
  const figure = add(panel, "figure", null, "bid-walk-figure");
  const graph = add(figure, "div", null, "bid-walk-graphs");
  const buyerGraph = node(graph, "Buyer graph", "Joint project history", "bid-walk-buyer");
  add(buyerGraph, "p", "Walk with restart on buyers linked by joint work.");
  const projectGraph = node(graph, "Project graph", "Scope similarity", "bid-walk-project");
  add(projectGraph, "p", "Walk with restart on projects linked by similar wording.");
  const round = add(figure, "div", null, "bid-walk-round");
  const controls = add(figure, "div", null, "prediction-mode");
  const advance = add(controls, "button", "Infer next link");
  const reset = add(controls, "button", "Reset example");
  advance.type = reset.type = "button";
  const status = add(figure, "p", null, "muted");
  status.setAttribute("role", "status");
  const history = add(figure, "ol", null, "bid-walk-history");
  add(figure, "figcaption", "Each step inserts the highest-information eligible link into the bid or no-bid graph and recomputes the next scores. Scores are normalized walk mass.");
  const details = add(panel, "details");
  add(details, "summary", "Model settings");
  add(details, "p", "The example keeps the six-neighbor limit and 6/7 buyer-path weight used in the paper. Each walk has a 15% restart chance per step. Text similarity uses 1–5 word counts without a corpus frequency filter. Adding half a count to each outcome prior lets the method score unseen projects. Pairs with tied scores or zero walk mass stay unresolved.");
  const percent = new Intl.NumberFormat("en", { style: "percent", maximumFractionDigits: 1 });
  let walk = createBidWalk();

  function update() {
    round.replaceChildren();
    const next = walk.next();
    advance.disabled = !next;
    if (!next) {
      add(round, "p", walk.scores().length ? "Remaining pairs lack decisive walk evidence." : "All eligible links inferred.");
      return;
    }
    const buyer = walk.buyers[next.buyer].name;
    const project = walk.projects[next.project].name;
    add(round, "h5", `Next missing link · ${buyer} → ${project}`);
    const outcomes = add(round, "div", null, "bid-walk-graphs");
    for (const [title, evidence, share, edgeLabel, style] of [
      ["Bid within 180 days", next.yes, next.probability, "Bid link", "bid-walk-yes"],
      ["No bid within 180 days", next.no, 1 - next.probability, "No-bid link", "bid-walk-no"],
    ]) {
      const outcome = node(outcomes, title, percent.format(share) + " of walk mass", style);
      const paths = add(outcome, "ul", null, "bid-walk-paths");
      function path(firstEdge, middle, secondEdge, link, mass) {
        const line = add(paths, "li", null, "bid-walk-path");
        add(line, "span", buyer, "bid-walk-node");
        add(line, "span", firstEdge + " →", "bid-walk-edge");
        add(line, "span", middle, "bid-walk-node");
        add(line, "span", secondEdge + " →", "bid-walk-edge");
        add(line, "span", project, "bid-walk-node");
        add(line, "small", `${link.predicted ? "Inferred seed" : "Example outcome"} · ${mass.toFixed(4)} weighted mass`);
      }
      for (const { link, mass } of evidence.paths.buyer) {
        path("Buyer walk", walk.buyers[link.buyer].name, edgeLabel, link, mass);
      }
      for (const { link, mass } of evidence.paths.project) {
        path(edgeLabel, walk.projects[link.project].name, "Project walk", link, mass);
      }
      if (!paths.childElementCount) add(paths, "li", "No contributing path.");
    }
  }

  reset.addEventListener("click", () => {
    walk = createBidWalk();
    history.replaceChildren();
    status.textContent = "Example reset.";
    update();
  });
  advance.addEventListener("click", () => {
    const step = walk.step();
    if (!step) return;
    const result = step.probability > .5 ? "bid within 180 days" : "no bid within 180 days";
    add(history, "li", `${walk.buyers[step.buyer].name} → ${walk.projects[step.project].name} · Inferred ${result}`);
    status.textContent = `Step ${history.childElementCount} complete.`;
    update();
    if (advance.disabled) reset.focus();
  });
  update();
}

function renderBacktests(panel) {
  const grid = add(panel, "div", null, "backtest-results-grid");
  const results = add(grid, "div", null, "backtest-card");
  add(results, "h4", "Michigan bid backtests");
  add(results, "p", "The 634-package, 180-day replay found eight GLWA notices with each method. For MDOT, timing found eight and adding text found nine. The random walk changed no selections.");
  add(results, "h5", "Separate comparison across three horizons");
  const table = add(results, "table", null, "backtest-counts");
  add(table, "caption", "Distinct ads found with independently verified dates · 78 weeks · five review slots per method each week");
  const head = add(add(table, "thead"), "tr");
  for (const title of ["Horizon", "Plans + text", "Neural", "GNN"]) {
    add(head, "th", title).scope = "col";
  }
  const body = add(table, "tbody");
  for (const [horizon, ...counts] of [
    ["180 days", 8, 5, 5],
    ["365 days", 6, 7, 5],
    ["730 days", 8, 12, 12],
  ]) {
    const row = add(body, "tr");
    add(row, "th", horizon).scope = "row";
    for (const count of counts) add(row, "td", count);
  }
  add(results, "p", "Both neural models used the same inputs. The GNN also passed messages along graph links. At 730 days, it added two ads and missed two the other model found.", "muted");

  const example = add(grid, "article", null, "backtest-card backtest-example");
  add(example, "h4", "Beaverton · Trail of Two Cities connector");
  add(example, "strong", "542 days", "backtest-lead");
  add(example, "p", "From first historical GNN alert to the city’s recorded bid date.");
  const timeline = add(example, "dl", null, "backtest-dates");
  for (const [label, date, iso] of [
    ["First alert in replay", "Mar 4, 2024", "2024-03-04"],
    ["Bid ad dated by city", "Aug 28, 2025", "2025-08-28"],
  ]) {
    const entry = add(timeline, "div");
    add(entry, "dt", label);
    add(add(entry, "dd"), "time", date).dateTime = iso;
  }
  add(example, "p", "The GNN selected this project in the two-year test. The matched model missed it. This was a historical replay. The contribution of the individual link remains unmeasured.", "muted");
  add(example, "a", "Open the city’s project and bid record").href = "https://beavertonmi.org/trail-of-two-cities/";
}

export function renderPredictionNetwork(parent, row, { handoffs, reviewed, portfolio, selectedCounty, ranked }) {
  const section = add(parent, "section", null, "prediction-network");
  add(section, "h3", ranked ? "How the graph feeds the forecast" : "Project evidence and graph").id = "prediction-graph";
  section.setAttribute("aria-labelledby", "prediction-graph");

  const columns = add(section, "div", null, "prediction-network-columns");
  const diagram = add(columns, "div", null, "prediction-network-diagram");
  node(diagram, "Public buyer", row.buyer || "Buyer unspecified", "prediction-buyer");
  add(diagram, "p", "Buyer for target", "prediction-owner");
  const network = add(diagram, "div", null, "prediction-network-lanes");
  const predecessors = add(network, "div", null, "prediction-predecessors");
  node(network, "Forecast target", row.title, "prediction-target");

  const proof = add(diagram, "div", null, "prediction-edge-proof");
  proof.setAttribute("aria-live", "polite");
  const records = (row.dependency_ranking?.edges ?? []).flatMap(edge => {
    if (typeof edge.source !== "string" || !edge.source || !edge.label || !edge.quote) return [];
    try {
      return [{ edge, url: evidenceURL(edge), title: handoffs.find(item => item.id === edge.source)?.title ?? edge.label }];
    } catch {
      return [];
    }
  });
  if (!records.length) {
    network.classList.add("prediction-no-edge");
    add(proof, "p", "No prerequisite record is available to draw for this forecast.", "muted");
  }
  const arrows = [];
  function selectEdge(index) {
    const { edge, url } = records[index];
    for (const [i, arrow] of arrows.entries()) arrow.setAttribute("aria-pressed", String(index === i));
    proof.replaceChildren();
    add(proof, "strong", "Evidence for this link");
    add(proof, "blockquote", edge.quote);
    add(proof, "a", [edge.label, edge.day].filter(Boolean).join(" · ")).href = url;
  }
  for (const [index, record] of records.entries()) {
    const lane = add(predecessors, "div", null, "prediction-predecessor");
    node(lane, "Prerequisite work", record.title, "prediction-prerequisite");
    const arrow = add(lane, "button", "Enables", "prediction-edge");
    arrow.type = "button";
    arrow.setAttribute("aria-label", "Evidence for " + record.title + " enabling " + row.title);
    arrow.addEventListener("click", () => selectEdge(index));
    arrows.push(arrow);
  }
  if (records.length) selectEdge(0);

  const model = add(columns, "div", null, "prediction-model");
  const controls = add(model, "div", null, "prediction-mode");
  controls.setAttribute("role", "group");
  controls.setAttribute("aria-label", "Forecast model view");
  const modes = [
    add(controls, "button", ranked ? "Current ranking" : "Current forecast"),
    add(controls, "button", "Paper method"),
    add(controls, "button", "Backtest results"),
  ];
  const panel = add(model, "div", null, "prediction-model-result");
  panel.setAttribute("aria-live", "polite");
  function showMode(selected) {
    for (const [index, button] of modes.entries()) button.setAttribute("aria-pressed", String(index === selected));
    diagram.hidden = selected !== 0;
    columns.classList.toggle("prediction-design-mode", selected !== 0);
    panel.replaceChildren();
    if (selected === 0) renderRank(panel, row, ranked);
    else if (selected === 1) renderPaperInputs(panel, row, { reviewed, portfolio, selectedCounty });
    else renderBacktests(panel);
  }
  for (const [index, button] of modes.entries()) {
    button.type = "button";
    button.addEventListener("click", () => showMode(index));
  }
  showMode(0);
  const note = add(section, "p", "Adapted from the legislative vote-link model by Wang, Varshney and Mojsilovic.", "muted");
  note.append(" ");
  add(note, "a", "Read the IBM paper").href = "https://www.ee.columbia.edu/~jwang/papers/SDM12_hgraph.pdf";
}
