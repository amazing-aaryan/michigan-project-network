import { checkedGraph, edgeKey, evidenceURL, mdotPhases, mdotPhaseURL, projectRelationships } from "/graph-data.mjs";
import { renderPredictionNetwork } from "/prediction-network.mjs";
import { bidWindows, calendarDistance, countyName, countyProjectURL, dependencyStatus, forecastExplanation,
  optionalForecastJSON, showWharfTimeline } from "/forecast-data.mjs";

const get = id => document.getElementById(id);
const diagram = get("diagram");
const evidence = get("evidence");
const picker = get("project");
const kindNames = { enables: "Enables", required_for: "Scoped requirement" };
const integer = new Intl.NumberFormat("en-US", { maximumFractionDigits: 1 });
const calendar = new Intl.DateTimeFormat("en-US", { dateStyle: "medium", timeZone: "UTC" });
const day = value => calendar.format(new Date(value));
const scoreNumber = new Intl.NumberFormat("en-US", { maximumSignificantDigits: 6 });
const featureLabels = new Map([
  ["candidate", "Candidate source indicator"], ["source", "Project source indicator"],
  ["has_plan", "Plan record present"], ["has_schedule", "Schedule present"],
  ["days_to_projected_ad", "Time until projected ad"], ["fiscal_distance", "Distance to programmed fiscal year"],
  ["planned_amount", "Programmed amount"], ["record_age", "Age of record"],
  ["minutes", "Meeting records"], ["news", "News coverage"],
  [String.raw`\bbridge\b|\broad\b|pavement|corridor|sidewalk`, "Road, bridge or sidewalk language"],
  [String.raw`\bconstruct\w*\b|reconstruct|rehab|replacement|resurfac`, "Construction or rehabilitation language"],
  [String.raw`\bdesign\b|engineering|geotechnical|site plan`, "Design or engineering language"],
  [String.raw`\bpark\b|\btrail\b|pavilion`, "Park or trail language"],
  [String.raw`appropriat|\bgrant\b|\bfund\w*\b|bond`, "Funding or grant language"],
  [String.raw`approv\w*|adopt\w*|authoriz\w*`, "Approval or authorization language"],
  ["bid document|bid package|plans and specifications|solicitation", "Bid preparation language"],
  ["defer|cancel|pending|draft", "Delay or draft language"],
  ["easement|right.of.way|permit", "Property or permit language"],
  [String.raw`water|\bsewer\b|\bstorm\w*\b`, "Water, sewer or stormwater language"],
]);

function add(parent, tag, text, className) {
  const element = document.createElement(tag);
  if (text != null) element.textContent = text;
  if (className) element.className = className;
  parent.append(element);
  return element;
}

async function load(path) {
  const response = await fetch(path, { cache: "no-store" });
  if (!response.ok) throw new Error("HTTP " + response.status);
  return response.json();
}

function link(parent, label, url) {
  const anchor = add(parent, "a", label);
  anchor.href = url;
}

function showMdotPhases(parent, row, url) {
  const detail = add(parent, "details");
  add(detail, "summary", "Other approved phases for " + row.reference);
  detail.addEventListener("toggle", async () => {
    if (!detail.open || detail.dataset.requested) return;
    detail.dataset.requested = "true";
    const status = add(detail, "p", "Checking the MDOT construction program…", "muted");
    status.setAttribute("role", "status");
    try {
      const phases = mdotPhases(await optionalForecastJSON(url), row.reference);
      status.textContent = phases.length ? "These phases share the project’s exact JobNet ID. The program lists phase status and fiscal year."
        : "The approved program returned no matching engineering, right-of-way or utility phases.";
      if (phases.length) {
        const list = add(detail, "ul");
        for (const phase of phases) add(list, "li", phase);
      }
    } catch {
      status.textContent = "MDOT phase records could not be loaded.";
    }
    link(add(detail, "p"), "Open matching MDOT program records", evidenceURL({ url }));
  });
}

function showScore(parent, row) {
  if (!Number.isFinite(row.model_score)) return;
  const format = value => scoreNumber.format(value);
  add(parent, "p", "Model score " + format(row.rank_score ?? row.model_score));
  if (row.dependency_ranking) add(parent, "p", dependencyStatus(row), "muted");
  add(parent, "p", "Uncalibrated score for ordering projects.", "muted");
  const calc = row.score_calculation;
  if (!calc) return;
  const terms = calc.terms.filter(term => term.contribution !== 0);
  const strongest = direction => terms.filter(term => direction * term.contribution > 0)
    .sort((a, b) => direction * (b.contribution - a.contribution)).slice(0, 2)
    .map(term => featureLabels.get(term.feature) ?? "Text or source indicator").join(", ");
  if (strongest(1)) add(parent, "p", `Largest inputs raising the base score · ${strongest(1)}.`);
  if (strongest(-1)) add(parent, "p", `Largest inputs lowering the base score · ${strongest(-1)}.`);
  const breakdown = add(parent, "details", null, "forecast-calculation");
  add(breakdown, "summary", "Show the score calculation");
  add(breakdown, "p", `As of ${day(calc.as_of)}. For each input, multiply its value by its fitted weight.`);
  if (calc.program) {
    const { year, amount, gap_years: gap } = calc.program;
    const dollars = new Intl.NumberFormat("en-US", { style: "currency", currency: "USD", maximumFractionDigits: 0 });
    add(breakdown, "p", year === null ? "Programmed fiscal year and annual funding are unavailable in the reviewed records."
      : `Programmed FY ${year} · ${gap === 0 ? "current fiscal year" : gap + " fiscal years ahead"} · ${amount === null
        ? "annual program amount unavailable" : dollars.format(amount) + " programmed construction cost"}.`);
  }
  add(breakdown, "p", `z = intercept (${format(calc.intercept)}) + sum of contributions = ${format(calc.logit)}.`);
  add(breakdown, "p", `Plans-and-text score = 1 ÷ (1 + exp(−z)) = ${format(row.model_score)}.`);
  if (row.dependency_ranking) {
    const { base_rank: baseRank, contribution } = row.dependency_ranking;
    add(breakdown, "p", `Rank before dependencies ${baseRank}. Add ${format(contribution)} to z for the prerequisite term.`);
    add(breakdown, "p", `Final z = ${format(calc.logit + contribution)}. Final score = ${format(row.rank_score)}.`);
  }
  add(breakdown, "p", "Text terms use 1 for a match and 0 otherwise. Date, age and source counts are scaled before scoring.", "muted");
  const list = add(breakdown, "ul");
  for (const term of terms) {
    const label = featureLabels.get(term.feature) ?? "Text or source indicator";
    add(list, "li", `${label} · ${format(term.value)} × ${format(term.weight)} = ${format(term.contribution)}`);
  }
}

function showPredictions(schedule, tracking, discovery, industry, regional, geo, model, reviewed) {
  const windows = bidWindows(schedule, tracking, discovery, industry);
  const regionalRows = (regional?.issue?.shortlist ?? []).map(row => ({
    ...row, id: "forecast-" + row.job, title: row.scope, buyer: "Michigan Department of Transportation",
    counties: [row.county], reference: "JobNet " + row.job, sector: "Roads, bridges and pathways",
    sources: row.supporting_evidence.map(source => ({
      url: source.url, label: source.kind, day: source.document_date, page: source.page, passage: source.detail,
    })),
  }));
  const active = new Map([...windows, ...regionalRows].map(row => [row.id, row]));
  const ranked = new Map((model?.projects ?? []).map((row, index) => [row.id, {
    ...row, modelRank: index + 1, lag: schedule?.lag,
  }]));
  const experimental = new Map((model?.experimental_dependency_ranking?.projects ?? []).map(row => [row.id, row]));
  const original = new Map((schedule?.projects ?? []).map(row => [row.id, {
    ...row, buyer: "Michigan Department of Transportation", reference: "JobNet " + row.job,
    sector: "Roads, bridges and pathways", lag: schedule.lag,
    noticeReview: schedule.notice_review,
  }]));
  const counties = new Map((geo?.counties ?? []).map(row => [countyName(row.name), row]));
  const portfolio = new Map();
  for (const [rows, rankedView] of [[active, false], [ranked, true]]) {
    for (const [id, row] of rows) {
      portfolio.set(id, { row, ranked: rankedView,
        counties: row.counties.map(name => counties.get(countyName(name))?.id).filter(Boolean) });
    }
  }
  const select = get("prediction-select");
  const status = get("prediction-status");
  const content = get("prediction-content");
  const rankedPrefix = "ranked:";
  for (const [label, rows, prefix] of [["Ranked forecasts", ranked, rankedPrefix], ["Published schedules and regional ranking", active, ""]]) {
    if (!rows.size) continue;
    const group = add(select, "optgroup");
    group.label = label;
    for (const row of [...rows.values()].sort((a, b) => a.title.localeCompare(b.title))) {
      add(group, "option", [row.title, row.reference].filter(Boolean).join(" · ")).value = prefix + row.id;
    }
  }
  select.disabled = !active.size && !ranked.size;

  function render() {
    const params = new URLSearchParams(location.search);
    const id = params.get("forecast");
    const isRanked = params.get("view") === "ranked";
    const row = isRanked ? ranked.get(id) : active.get(id) ?? original.get(id);
    const selectedCounty = params.get("county");
    select.value = isRanked && ranked.has(id) ? rankedPrefix + id : !isRanked && active.has(id) ? id : "";
    content.replaceChildren();
    status.textContent = row ? [!isRanked && !active.has(id) && "Showing the original schedule forecast.",
      row.stale && "The latest buyer source check is stale."].filter(Boolean).join(" ")
      : id ? "This forecast is unavailable in the published feed."
        : !select.disabled ? "Select a project to trace its sources and forecast." : "No published forecasts are available.";
    if (!row) return;

    add(content, "h3", row.title);
    add(content, "p", [row.buyer, row.reference, row.counties.filter(Boolean).join(", ") || "County unspecified"]
      .filter(Boolean).join(" · "), "muted");
    const projectCounties = row.counties.map(name => counties.get(countyName(name))).filter(Boolean);
    const mapLinks = add(content, "p");
    const ordered = projectCounties.sort((a, b) => Number(b.id === selectedCounty) - Number(a.id === selectedCounty));
    for (const county of ordered) {
      if (mapLinks.childNodes.length) mapLinks.append(" · ");
      link(mapLinks, "View in " + county.name + " County", countyProjectURL(county.id, row.id));
    }
    if (!ordered.length) link(mapLinks, "Browse the county map", countyProjectURL(null, null));
    mapLinks.append(" · ");
    link(mapLinks, "Explore the prediction graph", "#prediction-graph");
    showWharfTimeline(content, row);

    const flow = add(content, "ol", null, "forecast-flow");
    flow.setAttribute("aria-label", "Sources, calculation and forecast");
    function step(title, connects = true) {
      const item = add(flow, "li", null, "forecast-step");
      add(item, "h3", title);
      if (connects) add(item, "span", "→", "forecast-connector").setAttribute("aria-hidden", "true");
      return item;
    }

    const input = step("Source evidence");
    function showSources(records) {
      const sources = add(input, "ul", null, "forecast-inputs");
      for (const source of records) {
        const detail = add(add(sources, "li"), "details");
        add(detail, "summary", source.label);
        if (source.day || source.page) {
          add(detail, "p", [source.day && day(source.day), source.page && "PDF page " + source.page].filter(Boolean).join(" · "), "muted");
        }
        if (source.passage) add(detail, "p", source.passage);
        link(detail, "Open original source", evidenceURL(source));
      }
    }
    showSources(row.sources);
    if (!row.sources.length) add(input, "p", "Source evidence unavailable.");
    else add(input, "p", `${row.sources.length} project source ${row.sources.length === 1 ? "record" : "records"}.`, "muted");
    if (row.notice_checks?.length) {
      add(input, "h4", "Bid records checked");
      showSources(row.notice_checks);
    }

    const method = step("Matched project");
    add(method, "p", row.title);
    if (row.reference) add(method, "p", row.reference, "muted");
    add(method, "h4", "Why this forecast");
    if (row.reason) add(method, "p", row.reason);
    else if (!row.window) add(method, "p", "Dated plan evidence and prior-ad checks placed this job in the regional ranking.");
    const { timing, ranking, notice } = forecastExplanation(row);
    add(method, "p", timing);
    if (ranking) add(method, "p", ranking);
    if (notice) add(method, "p", notice);
    if (row.noticeReview?.index_url) link(add(method, "p"), "MDOT bid notice index", evidenceURL({ url: row.noticeReview.index_url }));

    const result = step(row.window ? "Expected bid advertisement" : "Published regional rank", false);
    add(result, "p", row.window
      ? day(row.window.earliest) + " – " + day(row.window.latest)
      : `Rank ${row.rank} · ${row.score} points · Programmed FY ${row.year}`);
    if (row.window) {
      const length = calendarDistance(row.window.earliest, row.window.latest) + 1;
      add(result, "p", `${length} calendar days, including both dates.`);
      add(result, "p", "Planning date in the window " + day(row.window.central) + ".", "muted");
    }
    if (isRanked) {
      add(result, "p", `Rank ${row.modelRank} of ${ranked.size} · 180-day model`, "muted");
      showScore(result, row);
      const adjusted = experimental.get(row.id);
      if (row.dependency_ranking?.edges.length) {
        const detail = add(result, "details", null, "forecast-calculation");
        add(detail, "summary", "Prerequisites used in the rank");
        for (const edge of row.dependency_ranking.edges) {
          add(detail, "blockquote", edge.quote);
          link(add(detail, "p"), "Open the prerequisite record", evidenceURL(edge));
        }
      } else if (adjusted) {
        const detail = add(result, "details", null, "forecast-calculation");
        add(detail, "summary", "Experimental rank using dependencies");
        add(detail, "p", `Rank ${adjusted.rank} of ${ranked.size} · score ${scoreNumber.format(adjusted.score)}`);
        add(detail, "p", `Added to the logit for documented incoming dependencies: ${scoreNumber.format(adjusted.dependency_contribution)}.`);
        for (const edge of adjusted.edges) {
          add(detail, "blockquote", edge.quote);
          link(add(detail, "p"), "Open the prerequisite record", evidenceURL(edge));
        }
      }
    }
    add(result, "p", row.letting ? "Window depends on the projected letting date." : row.window
      ? "Confirm the release with the buyer." : "The ranking covers a 365-day horizon.", "muted");

    const { handoffs, project, edges } = projectRelationships(row, reviewed);
    renderPredictionNetwork(content, row, { handoffs, reviewed, portfolio, selectedCounty: ordered[0]?.id, ranked: isRanked });
    if (location.hash === "#prediction-graph") get("prediction-graph").scrollIntoView();
    const relationships = add(content, "section", null, "prediction-relationships");
    add(relationships, "h4", "Documented project relationships");
    const phaseURL = mdotPhaseURL(row);
    if (phaseURL) showMdotPhases(relationships, row, phaseURL);
    if (!handoffs.length && !edges.length && !row.dependency_ranking?.edges.length) {
      add(relationships, "p", reviewed ? "No dependency between projects has been verified in the reviewed records for this project."
        : "Reviewed project relationships are unavailable.", "muted");
    }
    if (handoffs.length) {
      const list = add(relationships, "ul");
      for (const handoff of handoffs) {
        const item = add(list, "li");
        add(item, "strong", handoff.title + " → " + row.title);
        add(item, "p", handoff.detail);
        add(item, "blockquote", handoff.passage);
        link(item, "Open the documented handoff", evidenceURL(handoff.source));
      }
    }
    if (edges.length) {
      const list = add(relationships, "ul");
      const titles = new Map(reviewed.projects.map(node => [node.id, node.title]));
      for (const edge of edges) {
        const params = new URLSearchParams(location.search);
        params.set("project", project.id);
        params.set("edge", edgeKey(edge));
        link(add(list, "li"), titles.get(edge.from) + " → " + titles.get(edge.to), "?" + params + "#graph-title");
      }
    }
    if (handoffs.length || edges.length || row.dependency_ranking?.edges.length) {
      const note = row.dependency_ranking?.edges.length ? "See the prerequisite documents used in the score above."
        : "These records give project context.";
      add(relationships, "p", note, "muted");
    }
  }

  select.onchange = () => {
    const url = new URL(location.href);
    const isRanked = select.value.startsWith(rankedPrefix);
    if (select.value) url.searchParams.set("forecast", isRanked ? select.value.slice(rankedPrefix.length) : select.value);
    else url.searchParams.delete("forecast");
    if (isRanked) url.searchParams.set("view", "ranked");
    else url.searchParams.delete("view");
    url.hash = "prediction";
    history.pushState(null, "", url);
    render();
  };
  window.addEventListener("popstate", render);
  render();
}

function drawGraph(data) {
  const projects = new Map(data.projects.map(project => [project.id, project]));
  for (const project of [...projects.values()].sort((a, b) => a.title.localeCompare(b.title))) {
    const option = add(picker, "option", project.title);
    option.value = project.id;
  }
  picker.disabled = false;

  function showEvidence(edge) {
    evidence.replaceChildren();
    if (!edge) {
      add(evidence, "p", "No source evidence is available for this selection.");
      return;
    }
    add(evidence, "h3", projects.get(edge.from).title + " → " + projects.get(edge.to).title);
    add(evidence, "p", edge.scope);
    add(evidence, "p", edge.stage === "documented_plan" ? "Documented in a plan or approval" : "Reported as having occurred", "muted");
    add(evidence, "blockquote", edge.quote);
    const { publisher, date, page, section } = edge.source;
    add(evidence, "p", [publisher, date, page == null ? section : "PDF page " + page].join(" · "), "muted");
    link(evidence, "Open original record", evidenceURL(edge.source));
  }

  function update(project, edge, focus = false) {
    const url = new URL(location.href);
    if (project) url.searchParams.set("project", project);
    else url.searchParams.delete("project");
    if (edge) url.searchParams.set("edge", edge);
    else url.searchParams.delete("edge");
    if (url.href !== location.href) history.pushState(null, "", url);
    render();
    if (focus) get("evidence-heading").focus();
  }

  function render() {
    const params = new URLSearchParams(location.search);
    const project = projects.has(params.get("project")) ? params.get("project") : "";
    const visible = data.relationships.filter(edge => !project || [edge.from, edge.to].includes(project));
    const selected = visible.find(edge => edgeKey(edge) === params.get("edge")) ?? visible[0];
    picker.value = project;
    diagram.replaceChildren();
    get("coverage").textContent = visible.length + " of " + data.relationships.length + " reviewed links shown · "
      + data.source_documents_read + " pilot documents read · Selected Michigan records";
    if (!visible.length) add(diagram, "p", "No documented links in this selection.", "muted");
    for (const edge of visible) {
      const row = add(diagram, "article", null, "connection");
      for (const id of [edge.from, null, edge.to]) {
        if (id == null) {
          const button = add(row, "button", null, "arrow");
          button.type = "button";
          const glyph = add(button, "span", "→");
          glyph.setAttribute("aria-hidden", "true");
          button.append(kindNames[edge.kind]);
          button.setAttribute("aria-label", "Read evidence for " + projects.get(edge.from).title
            + " → " + projects.get(edge.to).title + ". " + kindNames[edge.kind]);
          button.setAttribute("aria-pressed", String(edge === selected));
          button.onclick = () => update(project, edgeKey(edge), true);
        } else {
          const node = projects.get(id);
          const button = add(row, "button", node.title, "node");
          button.type = "button";
          add(button, "small", node.buyer);
          button.setAttribute("aria-pressed", String(project === id));
          button.onclick = () => {
            update(project === id ? "" : id, edgeKey(edge));
            picker.focus();
          };
        }
      }
    }
    showEvidence(selected);
  }

  picker.onchange = () => update(picker.value, null);
  window.addEventListener("popstate", render);
  render();
}

function showLead(data) {
  const plan = data.plan;
  get("lead").textContent = plan.measured
    ? `In the 2023–2025 replay, the plan-only queue found ${plan.matched} checked contracts in ${data.slots} review slots. `
      + `For the ${plan.measured} matches with printed ad dates, the simulated cutoff was a median of ${integer.format(plan.median)} days ahead `
      + `(range ${plan.minimum}–${plan.maximum} days).`
    : "The replay has no matched contracts with a verified advertisement date.";
  get("comparison").textContent = (data.same_matched_contract_dates
    ? "The same-job phase rule found the same contracts at the same cutoffs. "
    : "") + "The reviewed links above were outside this roads replay. Live forecast lead time needs published issues and later matched ads.";
  for (const row of data.contracts) {
    if (!row.ad) continue;
    const item = add(get("lead-list"), "li");
    link(item, row.contract + " · " + row.ad.days + " days", evidenceURL(row.ad));
    item.append(` · Simulated cutoff ${row.cutoff} · Advertised ${row.ad.date}`);
  }
  get("lead-details").hidden = !get("lead-list").children.length;
}

function showLive(data) {
  const issue = data.issue;
  if (!issue) {
    get("live").textContent = "Regional ranking · No verified shortlist has been published.";
    return;
  }
  const stale = data.latest_attempt?.state !== "success" || Date.now() - Date.parse(issue.cutoff) >= 8 * 86_400_000;
  get("live").textContent = `Regional ranking · ${issue.shortlist.length} shortlisted jobs in the ${issue.cutoff_day} issue.`
    + (stale ? " Showing the last verified issue. A fresh issue is pending." : "");
}

const reviewedGraph = load("/reviewed-relationships.json").then(checkedGraph);
reviewedGraph.then(drawGraph).catch(() => {
  get("coverage").textContent = "Reviewed relationships could not be loaded.";
});
load("/historical-lead.json").then(showLead).catch(() => {
  get("lead").textContent = "Historical lead-time results could not be loaded.";
});
const regional = load("/forecast/status.json");
regional.then(showLive).catch(() => {
  get("live").textContent = "Live forecast status could not be loaded.";
});
Promise.all([
  ...["schedule", "tracking", "discovery", "industry"].map(name => optionalForecastJSON("/forecast/" + name + ".json")),
  regional.catch(() => null),
  optionalForecastJSON("/michigan-counties.json"),
  optionalForecastJSON("/forecast/predictions.json"),
  reviewedGraph.catch(() => null),
]).then(data => showPredictions(...data)).catch(() => {
  get("prediction-status").textContent = "Forecast explanation could not be loaded.";
});
