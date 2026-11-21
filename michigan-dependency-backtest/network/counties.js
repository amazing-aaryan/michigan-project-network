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
  if (row.prior_window) facts.push(["Previous window", date(row.prior_window.earliest) + " – " + date(row.prior_window.latest)]);
  if (row.kind !== "current") facts.push(["Probability", "Unavailable"], ...(row.score == null ? [] : [["Rank points", row.score]]));
  const fields = add(node, "dl");
  for (const [label, value] of facts) {
    add(fields, "dt", label);
    add(fields, "dd", value);
  }
  add(node, "h4", row.kind === "current" ? "Why it is listed" : row.noticeReview ? "Why a bid ad is likely" : "Why we’re watching it");
  add(node, "p", row.reason);
  if (row.noticeReview) {
    add(node, "p", "The estimate uses the draft letting date and historical advertisement timing. No matching job was found in the checked ads. The archive is incomplete, and the schedule may change.");
    add(node, "a", "MDOT bid notice index").href = evidenceURL({ url: row.noticeReview.index_url });
    if (row.trackedOutcome?.actual) {
      const actual = row.trackedOutcome.actual;
      add(node, "p", "Official ad observed " + date(actual.ad_day));
      add(node, "a", "Open official bid notice").href = evidenceURL({ url: actual.source_url, page: actual.page });
    }
    add(node, "p", "Follow the original forecast and any bid outcomes.");
    add(node, "a", "View the weekly bid tracker").href = "/forecast/#tracking-heading";
  }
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

  function list(id, rows, county, limit = 4) {
    const node = get(id);
    node.replaceChildren();
    for (const row of county || limit === null ? rows : rows.slice(0, limit)) {
      const item = add(node, "li");
      const link = add(item, "a", row.title);
      link.id = "link-" + row.id;
      const targetCounty = county?.id ?? row.county;
      link.href = href(targetCounty, row.id);
      add(link, "small", [county ? null : (row.counties ?? [row.county]).map(id => counties.get(id).name).join(", "), row.status,
        row.kind === "current" ? "Letting " + date(row.letting) : null].filter(Boolean).join(" · "));
      link.addEventListener("click", event => {
        if (event.button || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
        event.preventDefault();
        focusedProject = row.id;
        select(targetCounty, row.id, true);
      });
    }
  }

  function render() {
    const params = new URLSearchParams(location.search);
    const county = counties.get(params.get("county"));
    const name = county ? county.name + " County" : "All counties";
    const records = county ? projects.filter(row => (row.counties ?? [row.county]).includes(county.id)) : projects;
    const selected = records.find(row => row.id === params.get("project"));
    if (county?.id !== priorSelection || !map.dataset.ready) {
      map.setAttribute("viewBox", fit(county?.bounds ?? statewideBounds, county ? 2 : 1.10));
      map.dataset.ready = "true";
      priorSelection = county?.id;
      picker.value = county?.id ?? "";
      showMapLabel(county);
    }
    const covered = new Set(projects.flatMap(row => row.counties ?? [row.county]));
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
      showProject(content, selected, name, snapshot.as_of);
      return;
    }
    const current = records.filter(row => row.kind === "current");
    const forecast = records.filter(row => row.kind === "forecast" &&
      (!row.trackedOutcome || row.trackedOutcome.state === "pending"));
    const outlook = records.filter(row => row.kind === "outlook");
    get("current-empty").textContent = current.length
      ? county ? "Advertised work in the source snapshot." : `Showing ${Math.min(4, current.length)} of ${current.length} advertised contracts. Choose a county for its full list.`
      : "No advertised work in this county in the source snapshot.";
    const oldSchedule = scheduleIssue && Date.now() - Date.parse(scheduleIssue.cutoff) >= 8 * dayMs;
    get("prediction-status").textContent = scheduleIssue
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
    list("predicted-projects", forecast, county, null);
    list("outlook-projects", outlook, county);
  }

  picker.onchange = () => select(picker.value);
  get("map-reset").onclick = () => { select(); picker.focus(); };
  get("back-to-projects").onclick = () => {
    select(picker.value);
    (get("link-" + focusedProject) ?? picker).focus();
  };
  window.addEventListener("popstate", render);
  render();
  Promise.allSettled([load("/forecast/status.json"), load("/forecast/schedule.json"),
    load("/forecast/tracking.json"), load("/forecast/discovery.json")])
    .then(([regional, scheduled, tracking, discovery]) => {
    const status = regional.status === "fulfilled" ? regional.value : null;
    scheduleIssue = scheduled.status === "fulfilled" ? scheduled.value : null;
    issue = status?.issue;
    lastGood = issue && (status.latest_attempt?.state !== "success" || Date.now() - Date.parse(issue.cutoff) >= 8 * dayMs);
    const changes = discovery.status === "fulfilled" ? discovery.value : null;
    const replaced = new Set([...Object.keys(changes?.latest ?? {}), ...(changes?.holds ?? [])]);
    const originalRows = scheduleIssue ? scheduledProjects(scheduleIssue, countyLookup) : [];
    const freshRows = scheduleIssue && changes ? scheduledProjects({
      ...scheduleIssue, projects: changes.projects,
    }, countyLookup) : [];
    const scheduleRows = [...originalRows.filter(row => !replaced.has(row.job)), ...freshRows];
    if (tracking.status === "fulfilled" && tracking.value.issue_id === scheduleIssue?.id) {
      const outcomes = new Map(tracking.value.outcomes.map(row => [row.id, row]));
      for (const row of originalRows) row.trackedOutcome = outcomes.get(row.id);
    }
    const forecastIds = new Set([...originalRows, ...freshRows].map(row => row.id));
    const forecastJobs = new Set(scheduleRows.map(row => row.job));
    const regionalRows = verifiedProjects(issue, countyLookup).filter(row => !forecastJobs.has(row.jobs[0]));
    projects = [...snapshot.projects.filter(row => !forecastIds.has(row.id)), ...scheduleRows, ...regionalRows];
    liveState = status ? "loaded" : "unavailable";
    const focusId = document.activeElement?.id;
    render();
    if (focusId && document.activeElement === document.body) get(focusId)?.focus();
  });
}

Promise.all([load("/michigan-counties.json"), load("/county-projects.json")])
  .then(([geo, snapshot]) => start(geo, snapshot))
  .catch(() => { get("coverage").textContent = "County project data could not be loaded. Try reloading the page."; });
