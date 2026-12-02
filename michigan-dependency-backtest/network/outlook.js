const get = id => document.getElementById(id);
const county = get("county");
const year = get("year");
const search = get("search");
const status = get("status");
const projects = get("projects");
const more = get("more");
const batchSize = 15;

function add(parent, tag, label) {
  const element = document.createElement(tag);
  element.textContent = label ?? "";
  parent.append(element);
  return element;
}

function link(parent, label, href) {
  add(parent, "a", label).href = href;
}

function title(row) {
  return row.title || [row.routes.slice(0, 2).join(" / "), row.work || row.location]
    .filter(Boolean).join(" · ") || "Job " + row.job;
}

function projectURL(row, code) {
  const params = new URLSearchParams({ year: row.year, job: row.job });
  if (code) params.set("county", code);
  return "/outlook/?" + params + "#project-" + row.year + "-" + row.job;
}

function sourceURL(gis, layer, row, construction) {
  const phase = construction ? `AND STIP_FSCL_YR = ${row.year} AND PHASE_TYPE_ABBRV = 'CON'`
    : `AND STIP_FSCL_YR <= ${row.year} AND PHASE_TYPE_ABBRV IN ('PE','PES','ROW','UTL')`;
  return gis + "/" + layer + "/query?" + new URLSearchParams({
    where: `JOBNET_ID = ${row.job} AND STIP_STAT_DESC = 'Approved' ${phase}`,
    outFields: "JOBNET_ID,STIP_FSCL_YR,AGN_NAME,CNTY_DESC,RPT_RTE_NAME,RPT_LOC_DESC,RPT_WK_DESC,PHASE_TYPE_ABBRV,PHASE_STATUS",
    returnGeometry: "false",
    f: "pjson",
  });
}

function renderProject(row, data, names) {
  const item = add(projects, "li");
  item.id = "project-" + row.year + "-" + row.job;
  add(item, "h3", title(row));
  add(item, "p", [`FY${row.year} · Job ${row.job}`, row.buyer,
    row.counties.map(code => names.get(code)).join(", ")].filter(Boolean).join(" · "));
  if (row.location) add(item, "p", row.location);
  add(item, "h4", "Why it’s on the watchlist");
  add(item, "p", row.reason ?? (row.phases.length
    ? `The approved program lists preparatory work for this exact job and targets FY${row.year} for construction. Track the recorded phases and check whether the buyer posts or revises the construction package.`
    : `The approved program targets FY${row.year} for this construction job. The matched records show no earlier engineering, property or utility phase. Track amendments and buyer notices for the next signal.`));
  if (row.caution) add(item, "p", row.caution);
  if (row.phases.length) {
    const phaseList = add(item, "ul");
    const seen = new Set();
    for (const [phaseYear, phase, state] of row.phases) {
      const label = `FY${phaseYear} · ${phase} · ${state}`;
      if (!seen.has(label)) add(phaseList, "li", label);
      seen.add(label);
    }
  }
  if (row.related) {
    link(add(item, "p"), row.related.label, projectURL(row.related, row.counties[0]));
  }
  const sources = add(item, "details");
  add(sources, "summary", "Original sources");
  const list = add(sources, "ul");
  for (const source of row.sources ?? []) link(add(list, "li"), source.label, source.url);
  for (const layer of row.layers) {
    link(add(list, "li"), "Approved construction record · " + (layer === 2 ? "point" : "segment"),
      sourceURL(data.gis, layer, row, true));
  }
  for (const layer of new Set(row.phases.map(phase => phase[3]))) {
    link(add(list, "li"), "Same-job preparatory records · " + (layer === 2 ? "point" : "segment"),
      sourceURL(data.gis, layer, row, false));
  }
}

async function init() {
  const response = await fetch("/outlook/data.json");
  if (!response.ok) throw new Error("Outlook API " + response.status);
  const data = await response.json();
  const names = new Map(data.counties.map(row => [row.id, row.name]));
  const params = new URLSearchParams(location.search);
  let requestedJob = Number(params.get("job"));
  let limit = batchSize;
  for (const [id, name] of names) add(county, "option", name + " County").value = id;
  county.value = names.has(params.get("county")) ? params.get("county") : "";
  year.value = ["2028", "2029"].includes(params.get("year")) ? params.get("year") : "";
  search.value = params.get("q") ?? "";

  const picks = data.walkthrough.map(pick => data.projects.find(row => row.job === pick.job && row.year === pick.year));
  const walkthrough = get("walkthrough-jobs");
  add(add(walkthrough, "li"), "p", "FY2027 · From M-33 east · Job 214557");
  for (const pick of picks) {
    link(add(walkthrough, "li"), `FY${pick.year} · ${title(pick)}`, projectURL(pick, pick.counties[0]));
  }
  const ordered = [...data.projects].sort((a, b) => Number(b.job === requestedJob) - Number(a.job === requestedJob)
    || Number(Boolean(b.reason)) - Number(Boolean(a.reason))
    || Number(Boolean(b.phases.length)) - Number(Boolean(a.phases.length))
    || title(a).localeCompare(title(b)));
  const observed = new Intl.DateTimeFormat("en-US", { dateStyle: "medium", timeZone: "UTC" })
    .format(new Date(data.as_of));

  function render() {
    get("walkthrough").hidden = Boolean(requestedJob) || (county.value !== "" && !picks[0].counties.includes(county.value));
    get("map-link").href = county.value ? "/?county=" + county.value : "/";
    const query = search.value.trim().toLowerCase();
    const matches = ordered.filter(row => {
      return (!county.value || row.counties.includes(county.value)) && (!year.value || row.year === Number(year.value))
        && (!query || [row.job, title(row), row.buyer, row.location, ...row.routes].join(" ").toLowerCase().includes(query));
    });
    const coverage = new Set(matches.flatMap(row => row.counties)).size;
    status.textContent = matches.length
      ? `Showing ${Math.min(limit, matches.length)} of ${matches.length} programmed job-year records across ${coverage} ${coverage === 1 ? "county" : "counties"}. Snapshot ${observed}.`
      : `No programmed jobs match these filters in the ${observed} snapshot.`;
    projects.replaceChildren();
    matches.slice(0, limit).forEach(row => renderProject(row, data, names));
    more.hidden = matches.length <= limit;
  }

  function changeFilters() {
    requestedJob = 0;
    const next = new URLSearchParams();
    if (county.value) next.set("county", county.value);
    if (year.value) next.set("year", year.value);
    if (search.value.trim()) next.set("q", search.value.trim());
    history.replaceState(null, "", "/outlook/" + (next.size ? "?" + next : ""));
    limit = batchSize;
    render();
  }
  for (const control of [county, year, search]) control.disabled = false;
  county.addEventListener("change", changeFilters);
  year.addEventListener("change", changeFilters);
  search.addEventListener("input", changeFilters);
  more.addEventListener("click", () => {
    limit += batchSize;
    render();
  });
  render();
  const selected = projectTarget();
  if (selected) selected.scrollIntoView();
}

function projectTarget() {
  const match = /^#(project-\d{4}-\d+)$/.exec(location.hash);
  return match && get(match[1]);
}

init().catch(error => {
  status.textContent = "The county outlook could not be loaded.";
  console.error(error);
});
