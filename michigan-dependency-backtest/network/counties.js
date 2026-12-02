import { checkedGraph, evidenceURL, projectDependencies } from "/graph-data.mjs";
import { compareForecasts, countyName, countyProjectURL as href, dependencyStatus, forecastExplanation,
  formatModelScore, predictionURL, showWharfTimeline } from "/forecast-data.mjs";

const get = id => document.getElementById(id);
const picker = get("county-select");
const map = get("county-map");
const formatDate = new Intl.DateTimeFormat("en-US", { dateStyle: "medium", timeZone: "UTC" });
const dollars = new Intl.NumberFormat("en-US", { style: "currency", currency: "USD", maximumFractionDigits: 0 });
const dayMs = 86_400_000;
const date = value => formatDate.format(new Date(value));
const today = () => new Intl.DateTimeFormat("sv-SE", { timeZone: "America/Detroit" }).format(new Date());
const openForecast = row => row.kind === "forecast" && !row.alternateForecast &&
  !row.windowElapsed &&
  (!row.trackedOutcome || row.trackedOutcome.state === "pending");
// The six projects in the current reviewed graph are documented in Ann Arbor.
const reviewedCounties = new Map([
  ["elbel", "26161"], ["wolverine", "26161"], ["P00012150", "26161"],
  ["P00019104", "26161"], ["sewer-part-a", "26161"], ["housing-complex", "26161"],
]);

async function load(path) {
  const response = await fetch(path, { cache: "no-store" });
  if (!response.ok) throw new Error("HTTP " + response.status);
  return response.json();
}

function add(parent, tag, text) {
  const node = document.createElement(tag);
  if (text != null) node.textContent = text;
  parent.append(node);
  return node;
}

function fit(bounds, factor) {
  const [left, top, right, bottom] = bounds;
  const width = Math.max((right - left) * factor, 65);
  const height = Math.max((bottom - top) * factor, 65);
  return [(left + right - width) / 2, (top + bottom - height) / 2, width, height].join(" ");
}

function verifiedProjects(issue, countyLookup) {
  return (issue?.shortlist ?? []).flatMap(row => {
    const county = countyLookup.get(countyName(row.county));
    if (!county) return [];
    return [{
      id: "forecast-" + row.job,
      jobs: [row.job],
      county,
      title: row.scope,
      kind: "forecast",
      status: "Rank " + (row.rank ?? issue.shortlist.indexOf(row) + 1),
      score: row.score,
      agency: "Michigan Department of Transportation",
      estimate: Number.isFinite(row.plan_cost) ? row.plan_cost : null,
      reason: row.reason ?? "Dated plan evidence placed the job in the published shortlist.",
      sources: row.supporting_evidence.map(source => ({
        url: source.url, label: source.kind, day: source.document_date,
        page: source.page, passage: source.detail,
      })),
      asOf: issue.cutoff_day,
    }];
  });
}

function scheduledProjects(issue, countyLookup) {
  return issue.projects.flatMap(row => {
    const counties = row.counties.map(name => countyLookup.get(countyName(name))).filter(Boolean);
    if (!counties.length) return [];
    return [{
      ...row,
      county: counties[0],
      counties,
      jobs: [row.job],
      kind: "forecast",
      status: "Expected ad " + date(row.window.earliest) + " – " + date(row.window.latest),
      agency: "Michigan Department of Transportation",
      window: [row.window.earliest, row.window.latest],
      asOf: row.issued_at?.slice(0, 10) ?? issue.cutoff_day,
      noticeReview: issue.notice_review,
      lag: issue.lag,
    }];
  });
}

function industryProjects(feed, countyLookup) {
  return (feed?.projects ?? []).map(row => {
    const counties = row.counties.map(name => countyLookup.get(countyName(name))).filter(Boolean);
    return {
      ...row,
      county: counties[0] ?? null,
      counties,
      kind: "forecast",
      status: "Expected ad " + date(row.window.earliest) + " – " + date(row.window.latest)
        + (row.stale ? " · Source check stale" : ""),
      agency: row.buyer,
      window: [row.window.earliest, row.window.latest],
      asOf: (row.issued_at ?? feed.checked_at).slice(0, 10),
    };
  });
}

function projectHeading(node, title) {
  const heading = add(node, "h3", title);
  heading.id = "detail-heading";
  heading.tabIndex = -1;
}

function showDependencyEvidence(node, dependency) {
  let index = 0;
  for (const { scope, quote, source } of [dependency, ...(dependency.additionalEvidence ?? [])]) {
    if (scope) add(node, "p", scope);
    add(node, "blockquote", quote);
    const original = add(node, "a", "Open original source");
    original.id = "dependency-source-" + index++;
    original.href = evidenceURL(source);
    add(node, "p", [source.publisher ?? source.label, source.date ?? source.day,
      source.section, source.page ? "PDF page " + source.page : null].filter(Boolean).join(" · "));
  }
}

function showForecastSummary(node, row) {
  if (!row.window && !row.modelRank) return;
  const before = row.dependency_ranking?.base_rank;
  const after = row.modelRank;
  const score = formatModelScore(row.rank_score ?? row.model_score);
  const summary = add(node, "div");
  summary.className = "dependency-summary";
  if (row.window) {
    const bidWindow = add(summary, "div");
    add(bidWindow, "span", "Conditional ad window");
    add(bidWindow, "strong", date(row.window[0]) + " – " + date(row.window[1]));
  }
  if (Number.isInteger(after)) {
    const adjusted = row.dependency_ranking?.edges.length && Number.isInteger(before);
    const rank = add(summary, "div");
    add(rank, "span", adjusted ? "Rank before and after prerequisites" : "Model rank");
    add(rank, "strong", adjusted ? "#" + before + " → #" + after : "#" + after);
    if (score !== null) {
      add(rank, "span", "Model score · " + score + " (uncalibrated)");
      const baseline = formatModelScore(row.model_score);
      if (baseline !== null && baseline !== score) add(rank, "span", "Plans and text score · " + baseline);
    }
  }
  if (row.kind !== "current") add(node, "p", "Probability · Calibrated estimate unavailable").className = "graph-instruction";
}

function dependencyKey(dependency) {
  return JSON.stringify([dependency.direction, dependency.related.id, evidenceURL(dependency.source), dependency.quote]);
}

function showDependencies(node, row, dependencies, { graph, previous, remember, linkTo }) {
  const section = add(node, "section");
  section.className = "project-dependencies";
  section.setAttribute("aria-labelledby", "dependency-heading");
  add(section, "h4", "Project dependencies").id = "dependency-heading";
  if (!dependencies.length) {
    add(section, "p", graph === undefined ? "Checking reviewed relationships."
      : graph === null ? "Reviewed relationships are unavailable."
        : "No documented dependencies in the reviewed records.");
    return;
  }
  add(section, "p", "Select a node to switch the explanation.").className = "graph-instruction";
  const diagram = add(section, "div");
  diagram.className = "project-graph";
  diagram.setAttribute("role", "group");
  diagram.setAttribute("aria-label", "Dependency graph");
  const choices = [];

  function graphButton(parent, title, label, selection) {
    const button = add(parent, "button");
    button.type = "button";
    button.className = "project-graph-node";
    button.id = "dependency-choice-" + (selection ? encodeURIComponent(dependencyKey(selection)) : "project");
    button.setAttribute("aria-controls", "dependency-explanation");
    add(button, "small", label);
    add(button, "span", title);
    choices.push({ button, selection });
    button.addEventListener("click", () => {
      remember(selection ? dependencyKey(selection) : null);
      showExplanation(selection);
    });
  }

  function connector() {
    const arrow = add(diagram, "span", "→");
    arrow.className = "project-graph-arrow";
    arrow.setAttribute("aria-hidden", "true");
  }

  function branches(incoming) {
    const connections = dependencies.filter(item => (item.direction === "Depends on") === incoming);
    if (!connections.length) return;
    if (!incoming) connector();
    const group = add(diagram, "div");
    group.className = "project-graph-branches";
    for (const dependency of connections) {
      graphButton(group, dependency.related.title, incoming ? "Prerequisite" : "Supported project", dependency);
    }
    if (incoming) connector();
  }

  branches(true);
  const project = add(diagram, "div");
  project.className = "project-graph-current";
  graphButton(project, row.title, "This project", null);
  branches(false);

  const explanation = add(section, "div");
  explanation.id = "dependency-explanation";
  explanation.className = "dependency-explanation";
  explanation.setAttribute("aria-live", "polite");
  function showExplanation(dependency) {
    for (const { button, selection } of choices) {
      button.setAttribute("aria-pressed", String(selection === dependency));
    }
    explanation.replaceChildren();
    if (!dependency) {
      add(explanation, "h5", "Project explanation");
      if (row.reason) add(explanation, "p", row.reason);
      else {
        const incoming = dependencies.filter(item => item.direction === "Depends on").length;
        add(explanation, "p", "Documented prerequisites · " + incoming
          + " · Supported projects · " + (dependencies.length - incoming));
      }
      if (row.window_source) add(explanation, "p", "Bid window source · " + row.window_source);
      return;
    }
    add(explanation, "h5", "Why these projects are linked");
    const related = add(explanation, "p");
    add(related, "span", dependency.direction + " ");
    linkTo(related, dependency).id = "dependency-related-project";
    showDependencyEvidence(explanation, dependency);
  }
  const initial = previous === null ? null
    : dependencies.find(dependency => dependencyKey(dependency) === previous) ?? dependencies[0];
  if (initial) remember(dependencyKey(initial));
  showExplanation(initial);
}

function showProject(node, row, county, snapshotDate, selectedCounty, showProjectDependencies) {
  projectHeading(node, row.title);
  if (row.kind === "reviewed") {
    add(node, "p", [county, row.buyer, row.status].filter(Boolean).join(" · "));
    showProjectDependencies();
    return;
  }
  add(node, "p", [county, row.sector, row.status, row.jobs?.length ? "Job " + row.jobs.join(", ") : row.reference]
    .filter(Boolean).join(" · "));
  if (row.scope) add(node, "p", row.scope);
  showForecastSummary(node, row);
  showProjectDependencies();
  if (row.kind === "forecast") {
    add(add(node, "p"), "a", "Explore the prediction graph")
      .href = predictionURL(row.id, selectedCounty, row.forecastView, "prediction-graph");
  }

  const earliest = row.sources.map(source => source.day).filter(value => /^\d{4}-\d{2}-\d{2}$/.test(value ?? ""))
    .sort()[0];
  const asOf = row.asOf ?? snapshotDate;
  const days = earliest ? Math.round((Date.parse(asOf) - Date.parse(earliest)) / dayMs) : -1;
  const facts = [
    ["Price range", row.estimate == null ? "No verified construction estimate in the sources" :
      dollars.format(row.estimate) + " programmed estimate"],
    ["Potential client", row.agency ?? "Contracting agency unverified"],
    ["How long tracked", days >= 0 ? `${days} days since first dated source in this record, as of ${date(asOf)}` : "First tracked date unavailable"],
  ];
  if (row.letting) facts.push([row.kind === "current" ? "Listed letting" : "Projected letting", date(row.letting)]);
  if (row.prior_window) facts.push(["Previous window", date(row.prior_window.earliest) + " – " + date(row.prior_window.latest)]);
  if (row.dependency_ranking) facts.push(["Dependency evidence", dependencyStatus(row)]);
  if (row.kind !== "current" && !row.window && !row.modelRank) facts.push(["Probability", "Unavailable"]);
  if (row.kind !== "current" && row.score != null) facts.push(["Rank points", row.score]);
  const fields = add(node, "dl");
  for (const [label, value] of facts) {
    add(fields, "dt", label);
    add(fields, "dd", value);
  }
  add(node, "h4", row.kind === "current" ? "Why it is listed" : row.kind === "forecast" ? "Why this forecast" : "Why we’re watching it");
  add(node, "p", row.reason);
  if (row.kind === "forecast") {
    const { timing, ranking, notice } = forecastExplanation(row);
    add(node, "p", timing);
    if (ranking) add(node, "p", ranking);
    if (notice) add(node, "p", notice);
    showWharfTimeline(node, row);
    add(node, "a", row.score == null ? "How this was predicted" : "How this was ranked")
      .href = predictionURL(row.id, selectedCounty, row.forecastView);
  }
  if (row.noticeReview) {
    add(node, "a", "MDOT bid notice index").href = evidenceURL({ url: row.noticeReview.index_url });
    if (row.trackedOutcome?.actual) {
      const actual = row.trackedOutcome.actual;
      add(node, "p", "Official ad observed " + date(actual.ad_day));
      add(node, "a", "Open official bid notice").href = evidenceURL({ url: actual.source_url, page: actual.page });
    }
    add(node, "p", "Follow the original forecast and any bid outcomes.");
    add(node, "a", "View the weekly bid tracker").href = "/forecast/#tracking-heading";
  }
  if (row.version) add(node, "a", "View the saved forecast").href = "/forecast/versions/" + row.version + ".json";
  add(node, "h4", "Source evidence");
  const list = add(node, "ul");
  for (const source of row.sources) {
    const item = add(list, "li");
    const url = evidenceURL(source);
    if (url) add(item, "a", source.label).href = url;
    else add(item, "span", source.label);
    if (source.day) item.append(" · " + source.day);
    if (source.page) item.append(" · PDF page " + source.page);
    if (source.passage) add(item, "blockquote", source.passage);
  }
}

function start(geo, snapshot) {
  const counties = new Map(geo.counties.map(row => [row.id, row]));
  const countyLookup = new Map(geo.counties.map(row => [countyName(row.name), row.id]));
  const paths = new Map();
  const statewideBounds = [
    Math.min(...geo.counties.map(row => row.bounds[0])),
    Math.min(...geo.counties.map(row => row.bounds[1])),
    Math.max(...geo.counties.map(row => row.bounds[2])),
    Math.max(...geo.counties.map(row => row.bounds[3])),
  ];
  const detail = get("project-detail");
  const content = get("detail-content");
  const label = get("map-label");
  let issue = null;
  let liveState = "loading";
  let lastGood = false;
  let scheduleIssue = null;
  let industryFeed = null;
  let discoveryFeed = null;
  let modelFeed = null;
  let projects = snapshot.projects;
  let reviewedGraph;
  let reviewedProjects = [];
  let priorSelection;
  let focusedProject;
  const dependencySelections = new Map();

  function select(county, project, focus, related) {
    const path = href(county, project, related);
    if (path !== location.pathname + location.search) history.pushState(null, "", path);
    render();
    if (focus) {
      get("detail-heading")?.focus();
    }
  }

  function projectLink(parent, title, county, project, related) {
    const link = add(parent, "a", title);
    link.href = href(county, project, related);
    link.addEventListener("click", event => {
      if (event.button || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
      event.preventDefault();
      focusedProject = project;
      select(county, project, true, related);
    });
    return link;
  }

  function showMapLabel(county) {
    label.hidden = !county;
    label.textContent = county ? county.name + " County" : "";
  }

  for (const county of counties.values()) {
    add(picker, "option", county.name).value = county.id;
    const path = document.createElementNS("http://www.w3.org/2000/svg", "path");
    path.dataset.county = county.id;
    path.setAttribute("d", county.path);
    path.setAttribute("fill-rule", "evenodd");
    path.addEventListener("pointerenter", () => showMapLabel(county));
    path.addEventListener("pointerleave", () => showMapLabel(counties.get(picker.value)));
    path.addEventListener("click", () => select(county.id));
    map.append(path);
    paths.set(county.id, path);
  }
  picker.disabled = false;
  get("boundary-source").href = geo.source;

  function list(id, rows, county, limit = 4) {
    const node = get(id);
    node.replaceChildren();
    for (const row of county || limit === null ? rows : rows.slice(0, limit)) {
      const item = add(node, "li");
      const targetCounty = county?.id ?? row.county;
      const link = projectLink(item, row.title, targetCounty, row.id);
      link.id = "link-" + row.id;
      const locations = (row.counties ?? [row.county]).map(id => counties.get(id)?.name).filter(Boolean);
      const score = row.modelRank ? formatModelScore(row.rank_score ?? row.model_score) : null;
      add(link, "small", [county ? null : locations.join(", ") || "County unspecified", row.sector, row.status,
        row.kind === "current" ? "Letting " + date(row.letting) : null,
        row.modelRank ? "Model rank #" + row.modelRank : null,
        score !== null ? "Uncalibrated score " + score : null].filter(Boolean).join(" · "));
    }
  }

  function render() {
    const params = new URLSearchParams(location.search);
    const county = counties.get(params.get("county"));
    const name = county ? county.name + " County" : "All counties";
    const allProjects = [...projects, ...reviewedProjects];
    const records = county ? allProjects.filter(row => (row.counties ?? [row.county]).includes(county.id)) : allProjects;
    const selected = records.find(row => row.id === params.get("project"));
    if (county?.id !== priorSelection || !map.dataset.ready) {
      map.setAttribute("viewBox", fit(county?.bounds ?? statewideBounds, county ? 2 : 1.10));
      map.dataset.ready = "true";
      priorSelection = county?.id;
      picker.value = county?.id ?? "";
      showMapLabel(county);
    }
    const covered = new Set(allProjects.flatMap(row => row.counties ?? [row.county]));
    const forecastCounties = new Set(projects.filter(openForecast).flatMap(row => row.counties ?? [row.county]));
    for (const [id, path] of paths) {
      path.classList.toggle("has-records", covered.has(id));
      path.classList.toggle("has-forecast", forecastCounties.has(id));
      path.classList.toggle("is-selected", id === county?.id);
    }
    get("map-reset").hidden = !county;
    get("county-heading").textContent = name;
    const outlookLink = get("long-range-outlook");
    outlookLink.href = county ? "/outlook/?county=" + county.id : "/outlook/";
    outlookLink.textContent = county ? "2028–29 outlook for " + county.name : "Statewide 2028–29 outlook";
    get("coverage").textContent = `Selected public records · Snapshot ${date(snapshot.as_of)}`;
    detail.hidden = !selected;
    get("project-lists").hidden = Boolean(selected);
    if (selected) {
      content.replaceChildren();
      const locations = (selected.counties ?? [selected.county]).map(id => counties.get(id)?.name).filter(Boolean);
      const dependencies = projectDependencies(selected, reviewedGraph);
      const packageView = dependencies.find(item => item.package && item.related.id === params.get("related"));
      if (packageView) {
        projectHeading(content, packageView.related.title);
        if (packageView.related.buyer) add(content, "p", packageView.related.buyer);
        add(content, "h4", "Dependency evidence");
        showDependencyEvidence(content, packageView);
        projectLink(content, "Return to " + selected.title, county?.id, selected.id);
        return;
      }
      showProject(content, selected, county ? name : locations.join(", ") || "County unspecified",
        snapshot.as_of, county?.id, () => {
          showDependencies(content, selected, dependencies, {
            graph: reviewedGraph,
            previous: dependencySelections.get(selected.id),
            remember: key => dependencySelections.set(selected.id, key),
            linkTo(item, dependency) {
              const { id, title } = dependency.related;
              if (dependency.package) return projectLink(item, title, county?.id, selected.id, id);
              const related = allProjects.find(row => (row.id === id || row.reference === id)
                && (row.buyer ?? row.agency) === dependency.related.buyer);
              return related ? projectLink(item, title, related.county, related.id) : add(item, "span", title);
            },
          });
        });
      return;
    }
    const current = records.filter(row => row.kind === "current");
    const forecast = records.filter(openForecast);
    if (modelFeed?.dependency_fit) forecast.sort(compareForecasts);
    const outlook = records.filter(row => row.kind === "outlook");
    get("current-empty").textContent = current.length
      ? county ? "Advertised work in the source snapshot." : `Showing ${Math.min(4, current.length)} of ${current.length} advertised contracts. Choose a county for its full list.`
      : "No advertised work in this county in the source snapshot.";
    const oldSchedule = scheduleIssue && Date.now() - Date.parse(scheduleIssue.cutoff) >= 8 * dayMs;
    get("prediction-status").textContent = modelFeed || industryFeed || (discoveryFeed && !scheduleIssue)
      ? (forecast.length ? `${forecast.length} published bid windows` : "No published predictions for this county.")
      : scheduleIssue
      ? (forecast.length ? `${oldSchedule ? "Last schedule issue" : "Schedule forecast issued"} ${date(scheduleIssue.cutoff_day)} · Bid ad windows`
        : "No published predictions for this county in this issue.")
      : liveState === "loading" ? "Checking for a published shortlist."
      : liveState === "unavailable" ? "Published forecast status is unavailable."
        : !issue ? "No verified shortlist has been published."
          : forecast.length ? `${lastGood ? "Last verified issue" : "Published issue"} · ${date(issue.cutoff_day)}`
            : "No projects in the published shortlist for this county.";
    get("outlook-note").textContent = outlook.length
      ? "Draft schedule estimates and early public signals."
      : "No reviewed outlook records for this county.";
    list("current-projects", current, county);
    list("predicted-projects", forecast, county, modelFeed || industryFeed ? 10 : null);
    list("outlook-projects", outlook, county);
    const reviewed = records.filter(row => row.kind === "reviewed"
      && !projects.some(project => (project.buyer ?? project.agency) === row.buyer
        && (project.id === row.reference || project.reference === row.reference)));
    get("reviewed-project-group").hidden = !reviewed.length;
    list("reviewed-projects", reviewed, county, null);
  }

  function refresh() {
    reviewedProjects = (reviewedGraph?.projects ?? [])
      .map(node => ({ ...node, id: "reviewed-" + node.id, reference: node.id,
        county: reviewedCounties.get(node.id), kind: "reviewed", status: "Reviewed project", sources: [] }));
    const focusId = document.activeElement?.id;
    render();
    if (focusId && document.activeElement === document.body) get(focusId)?.focus();
  }

  picker.onchange = () => select(picker.value);
  get("map-reset").onclick = () => { select(); picker.focus(); };
  get("back-to-projects").onclick = () => {
    select(picker.value);
    (get("link-" + focusedProject) ?? picker).focus();
  };
  window.addEventListener("popstate", render);
  render();
  load("/reviewed-relationships.json").then(checkedGraph).catch(() => null).then(graph => {
    reviewedGraph = graph;
    refresh();
  });
  Promise.allSettled([load("/forecast/status.json"), load("/forecast/schedule.json"),
    load("/forecast/tracking.json"), load("/forecast/discovery.json"), load("/forecast/industry.json"),
    load("/forecast/predictions.json")])
    .then(([regional, scheduled, tracking, discovery, industry, model]) => {
    const status = regional.status === "fulfilled" ? regional.value : null;
    scheduleIssue = scheduled.status === "fulfilled" ? scheduled.value : null;
    issue = status?.issue;
    lastGood = issue && (status.latest_attempt?.state !== "success" || Date.now() - Date.parse(issue.cutoff) >= 8 * dayMs);
    discoveryFeed = discovery.status === "fulfilled" ? discovery.value : null;
    const replaced = new Set([...Object.keys(discoveryFeed?.latest ?? {}), ...(discoveryFeed?.holds ?? [])]);
    const originalRows = scheduleIssue ? scheduledProjects(scheduleIssue, countyLookup) : [];
    const freshRows = discoveryFeed ? scheduledProjects({
      ...scheduleIssue, projects: discoveryFeed.projects, notice_review: null,
    }, countyLookup) : [];
    const scheduleRows = [...originalRows.filter(row => !replaced.has(row.job)), ...freshRows];
    if (tracking.status === "fulfilled" && tracking.value.issue_id === scheduleIssue?.id) {
      const outcomes = new Map(tracking.value.outcomes.map(row => [row.id, row]));
      for (const row of originalRows) row.trackedOutcome = outcomes.get(row.id);
    }
    const forecastIds = new Set([...originalRows, ...freshRows].map(row => row.id));
    const forecastJobs = new Set(scheduleRows.map(row => row.job));
    const regionalRows = verifiedProjects(issue, countyLookup).map(row => ({
      ...row, alternateForecast: forecastJobs.has(row.jobs[0]),
    }));
    industryFeed = industry.status === "fulfilled" ? industry.value : null;
    modelFeed = model.status === "fulfilled" ? model.value : null;
    const checked = today();
    const modelRows = industryProjects(modelFeed, countyLookup).map((row, index) => ({
      ...row, modelRank: index + 1, forecastView: "ranked", windowElapsed: row.window[1] < checked,
      jobs: row.job ? [row.job] : [], lag: scheduleIssue?.lag,
      sources: [...row.sources, ...(row.notice_checks ?? [])],
    }));
    const byId = new Map([...scheduleRows, ...industryProjects(industryFeed, countyLookup)].map(row => [row.id, row]));
    for (const row of modelRows) byId.set(row.id, { ...byId.get(row.id), ...row });
    projects = [...snapshot.projects.filter(row => !forecastIds.has(row.id) && !byId.has(row.id)),
      ...byId.values(), ...regionalRows];
    liveState = status ? "loaded" : "unavailable";
    refresh();
  });
}

Promise.all([load("/michigan-counties.json"), load("/county-projects.json")])
  .then(([geo, snapshot]) => start(geo, snapshot))
  .catch(() => { get("coverage").textContent = "County project data could not be loaded. Try reloading the page."; });
