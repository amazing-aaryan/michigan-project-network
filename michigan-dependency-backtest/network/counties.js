import { evidenceURL } from "/graph-data.mjs";

const get = id => document.getElementById(id);
const picker = get("county-select");
const map = get("county-map");
const formatDate = new Intl.DateTimeFormat("en-US", { dateStyle: "medium", timeZone: "UTC" });
const dollars = new Intl.NumberFormat("en-US", { style: "currency", currency: "USD", maximumFractionDigits: 0 });
const dayMs = 86_400_000;
const date = value => formatDate.format(new Date(value));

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

function href(county, project) {
  const params = new URLSearchParams();
  if (county) params.set("county", county);
  if (project) params.set("project", project);
  return params.size ? "/?" + params : "/";
}

function countyName(name) {
  return (name || "").toLowerCase().replace(/ county$/, "").replaceAll(/[^a-z]/g, "");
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

function showProject(node, row, county, snapshotDate) {
  const heading = add(node, "h3", row.title);
  heading.id = "detail-heading";
  heading.tabIndex = -1;
  add(node, "p", [county, row.status, row.jobs?.length ? "Job " + row.jobs.join(", ") : null]
    .filter(Boolean).join(" · "));
  if (row.scope) add(node, "p", row.scope);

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
  if (row.window) facts.push(["Conditional ad window", date(row.window[0]) + " – " + date(row.window[1])]);
  if (row.kind !== "current") facts.push(["Probability", "Unavailable"], ...(row.score == null ? [] : [["Rank points", row.score]]));
  const fields = add(node, "dl");
  for (const [label, value] of facts) {
    add(fields, "dt", label);
    add(fields, "dd", value);
  }
  add(node, "h4", row.kind === "current" ? "Why it is listed" : "Why we’re watching it");
  add(node, "p", row.reason);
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
  let projects = snapshot.projects;
  let priorSelection;
  let focusedProject;

  function select(county, project, focus) {
    const path = href(county, project);
    if (path !== location.pathname + location.search) history.pushState(null, "", path);
    render();
    if (focus) {
      get("detail-heading")?.focus();
    }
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

  function list(id, rows, showAll) {
    const node = get(id);
    node.replaceChildren();
    for (const row of showAll ? rows : rows.slice(0, 4)) {
      const item = add(node, "li");
      const link = add(item, "a", row.title);
      link.id = "link-" + row.id;
      link.href = href(row.county, row.id);
      add(link, "small", [showAll ? null : counties.get(row.county).name, row.status,
        row.kind === "current" ? "Letting " + date(row.letting) : null].filter(Boolean).join(" · "));
      link.addEventListener("click", event => {
        if (event.button || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
        event.preventDefault();
        focusedProject = row.id;
        select(row.county, row.id, true);
      });
    }
  }

  function render() {
    const params = new URLSearchParams(location.search);
    const county = counties.get(params.get("county"));
    const name = county ? county.name + " County" : "All counties";
    const records = county ? projects.filter(row => row.county === county.id) : projects;
    const selected = records.find(row => row.id === params.get("project"));
    if (county?.id !== priorSelection || !map.dataset.ready) {
      map.setAttribute("viewBox", fit(county?.bounds ?? statewideBounds, county ? 2 : 1.10));
      map.dataset.ready = "true";
      priorSelection = county?.id;
      picker.value = county?.id ?? "";
      showMapLabel(county);
    }
    const covered = new Set(projects.map(row => row.county));
    for (const [id, path] of paths) {
      path.classList.toggle("has-records", covered.has(id));
      path.classList.toggle("is-selected", id === county?.id);
    }
    get("map-reset").hidden = !county;
    get("county-heading").textContent = name;
    get("coverage").textContent = `Selected public records · Snapshot ${date(snapshot.as_of)}`;
    detail.hidden = !selected;
    get("project-lists").hidden = Boolean(selected);
    if (selected) {
      content.replaceChildren();
      showProject(content, selected, counties.get(selected.county).name + " County", snapshot.as_of);
      return;
    }
    const current = records.filter(row => row.kind === "current");
    const forecast = records.filter(row => row.kind === "forecast");
    const outlook = records.filter(row => row.kind === "outlook");
    get("current-empty").textContent = current.length
      ? county ? "Advertised work in the source snapshot." : `Showing ${Math.min(4, current.length)} of ${current.length} advertised contracts. Choose a county for its full list.`
      : "No advertised work in this county in the source snapshot.";
    get("prediction-status").textContent = liveState === "loading" ? "Checking for a published shortlist."
      : liveState === "unavailable" ? "Published forecast status is unavailable."
        : !issue ? "No verified shortlist has been published."
          : forecast.length ? `${lastGood ? "Last verified issue" : "Published issue"} · ${date(issue.cutoff_day)}`
            : "No projects in the published shortlist for this county.";
    get("outlook-note").textContent = outlook.length
      ? "Draft schedule estimates and early public signals."
      : "No reviewed outlook records for this county.";
    list("current-projects", current, Boolean(county));
    list("predicted-projects", forecast, true);
    list("outlook-projects", outlook, Boolean(county));
  }

  picker.onchange = () => select(picker.value);
  get("map-reset").onclick = () => { select(); picker.focus(); };
  get("back-to-projects").onclick = () => {
    select(picker.value);
    (get("link-" + focusedProject) ?? picker).focus();
  };
  window.addEventListener("popstate", render);
  render();
  load("/forecast/status.json").then(status => {
    const predictions = verifiedProjects(status.issue, countyLookup);
    issue = status.issue;
    lastGood = issue && (status.latest_attempt?.state !== "success" || Date.now() - Date.parse(issue.cutoff) >= 8 * dayMs);
    projects = [...snapshot.projects, ...predictions];
    liveState = "loaded";
  }).catch(() => { liveState = "unavailable"; }).finally(render);
}

Promise.all([load("/michigan-counties.json"), load("/county-projects.json")])
  .then(([geo, snapshot]) => start(geo, snapshot))
  .catch(() => { get("coverage").textContent = "County project data could not be loaded. Try reloading the page."; });
