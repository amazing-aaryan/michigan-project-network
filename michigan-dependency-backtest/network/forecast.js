import { evidenceURL } from "/graph-data.mjs";
import { bidWindows, calendarDistance, countyName, countyProjectURL, dependencyStatus, forecastExplanation, forecastPortfolio,
  formatModelScore, optionalForecastJSON, predictionURL } from "/forecast-data.mjs";

const element = id => document.getElementById(id);
const formatTime = stamp => new Intl.DateTimeFormat("en-US", {
  timeZone: "America/Detroit", dateStyle: "medium", timeStyle: "short",
}).format(new Date(stamp));

function append(parent, tag, content) {
  const node = document.createElement(tag);
  node.textContent = content;
  parent.append(node);
  return node;
}

function sourceLink(parent, source) {
  const url = new URL(source.url);
  if (url.protocol !== "https:") return;
  if (source.page) url.hash = "page=" + source.page;
  const link = append(parent, "a", source.kind + " · " + source.document_date + " · page " + source.page);
  link.href = url.href;
}

function show({ latest_attempt: attempt, issue, scheduled_service_verified: scheduled }) {
  const status = element("status");
  const stale = issue && (attempt?.state !== "success"
    || Date.now() - Date.parse(issue.cutoff) >= 8 * 86_400_000);
  status.dataset.stale = String(Boolean(stale || (attempt && attempt.state !== "success")));
  if (!issue) {
    status.textContent = "No verified regional shortlist has been issued.";
  } else {
    status.textContent = stale ? "Stale forecast. Showing the last verified issue."
      : scheduled ? "Current forecast. Weekly publication verified."
        : "Current forecast. Scheduled service verification pending.";
  }
  if (attempt) {
    status.textContent += " Latest attempt " + formatTime(attempt.finished_at) + " ET (" + attempt.state + ").";
    for (const gap of attempt.gaps) {
      append(element("gaps"), "li", gap.source + (gap.letting ? " · " + gap.letting : "") + " · " + gap.reason);
    }
  }
  if (!issue) return;
  element("forecast").hidden = false;
  element("coverage").textContent = "Cutoff " + issue.cutoff_day + " · Window " + issue.window_start
    + " through " + issue.window_end + " · " + issue.coverage.region + " · "
    + issue.counts.quarantined + " jobs withheld · Outcomes pending";
  for (const row of issue.shortlist) {
    const item = append(element("rows"), "li", "");
    append(item, "h3", "Job " + row.job + " · " + row.scope);
    append(item, "a", "How this was ranked").href = predictionURL("forecast-" + row.job);
    append(item, "p", [row.county, "Programmed FY " + row.year, row.score + " rank points"]
      .filter(Boolean).join(" · "));
    const details = append(item, "details", "");
    append(details, "summary", "Dated evidence");
    const list = append(details, "ul", "");
    for (const source of row.supporting_evidence) {
      const line = append(list, "li", "");
      sourceLink(line, source);
      append(line, "p", source.detail + " · First observed " + formatTime(source.known_public_by) + " ET");
    }
  }
  if (!issue.shortlist.length) append(element("rows"), "li", "No eligible jobs this issue.");
  for (const change of issue.changes) {
    const positions = [change.rank_before, change.rank_after].map(value => value ?? "Outside top 10");
    const item = append(element("changes"), "li", "Job " + change.job + " · " + positions.join(" → ")
      + (change.reason ? " · " + change.reason : ""));
    if (change.evidence) {
      item.append(" · ");
      sourceLink(item, change.evidence);
    }
  }
  if (!issue.changes.length) append(element("changes"), "li", "No recorded changes.");
}

fetch("/forecast/status.json", { cache: "no-store" })
  .then(response => {
    if (!response.ok) throw new Error(String(response.status));
    return response.json();
  })
  .then(show)
  .catch(() => {
    element("status").textContent = "Forecast status is unavailable.";
  });

const day = new Intl.DateTimeFormat("en-US", { dateStyle: "medium", timeZone: "UTC" });
const showDay = iso => day.format(new Date(iso));
const outcomeLabels = {
  pending: "No matched ad yet",
  in_window: "Advertised in window",
  early: "Advertised before window",
  late: "Advertised after window",
  preexisting: "Advertised by the issue date",
  date_unknown: "Matched notice, exact ad date unverified",
  window_elapsed_unresolved: "Window passed, outcome unverified",
};

function showTracking(tracking) {
  const observed = tracking.outcomes.filter(row => row.actual).length;
  const hits = tracking.outcomes.filter(row => row.state === "in_window").length;
  const status = element("tracking-status");
  status.textContent = `Checked ${formatTime(tracking.checked_at)} ET · ${hits} in window · ${observed} with dated ads · ${tracking.outcomes.length} tracked`;
  status.append(document.createElement("br"));
  status.append(tracking.state === "partial"
    ? "Some official reports were unavailable. Verified outcomes are retained while the check retries."
    : `Next weekly check ${formatTime(tracking.next_check_at)} ET.`);
  element("tracking-download").hidden = false;
  for (const row of tracking.outcomes) {
    const item = append(element("tracking-projects"), "li", "");
    append(item, "h3", row.title);
    append(item, "p", `${row.counties.join(", ")} · JobNet ${row.job}`);
    append(item, "p", `Original window ${showDay(row.window.earliest)} – ${showDay(row.window.latest)}`);
    const line = append(item, "p", outcomeLabels[row.state]);
    const match = row.actual ?? row.undated_match;
    if (match) {
      if (row.actual) line.append(" · " + showDay(match.ad_day));
      line.append(" · ");
      append(line, "a", "Official bid notice").href = evidenceURL({ url: match.source_url, page: match.page });
    }
  }
}

const trackingPromise = fetch("/forecast/tracking.json", { cache: "no-store" })
  .then(response => {
    if (!response.ok) throw new Error(String(response.status));
    return response.json();
  })
  .then(tracking => {
    showTracking(tracking);
    return tracking;
  }).catch(() => {
    element("tracking-status").textContent = "The latest weekly bid check is unavailable.";
    return null;
  });

function showDiscovery(discovery) {
  const leadCounts = discovery.counts;
  const newsCount = ["Michigan Public", "WEMU", "WGVU", "Michigan Advance"].reduce((total, name) => total + (leadCounts[name] ?? 0), 0);
  element("discovery-status").textContent = `Checked ${formatTime(discovery.checked_at)} ET · ${leadCounts.schedule_rows ?? 0} projected letting rows · ${leadCounts["Ann Arbor minutes"] ?? 0} final meeting records · ${newsCount} news articles checked · ${discovery.gaps.length} source gaps`;
  const leads = element("discovery-leads");
  if (discovery.gaps.length) {
    const detail = append(element("discovery-status").parentElement, "details", "");
    append(detail, "summary", "Sources with access or coverage gaps");
    const list = append(detail, "ul", "");
    for (const gap of discovery.gaps) append(list, "li", gap.source + " · " + gap.reason);
  }
  if (!discovery.leads.length) append(leads, "li", "No qualifying passages from the checked minutes or feeds this week.");
  for (const lead of discovery.leads) {
    const item = append(leads, "li", "");
    const source = lead.sources[0];
    append(item, "a", lead.title).href = evidenceURL(source);
    append(item, "p", source.label + " · " + source.day);
    if (source.passage !== lead.title) append(item, "p", source.passage);
  }
  const versions = element("forecast-versions");
  append(append(versions, "li", ""), "a", "Original seven forecasts · November 21, 2026").href = "/forecast/original.json";
  for (const row of [...discovery.history].reverse()) {
    const item = append(versions, "li", "");
    append(item, "a", row.title + " · " + formatTime(row.issued_at) + " ET").href =
      "/forecast/versions/" + row.version + ".json";
    const window = showDay(row.window.earliest) + " – " + showDay(row.window.latest);
    append(item, "p", "Expected " + window + " · " + row.outcome.state);
    if (row.outcome.actual) {
      const ad = row.outcome.actual;
      append(item, "a", "Official ad · " + showDay(ad.day)).href = evidenceURL(ad);
    }
  }
}

const discoveryPromise = fetch("/forecast/discovery.json", { cache: "no-store" })
  .then(response => {
    if (!response.ok) throw new Error(String(response.status));
    return response.json();
  }).then(discovery => {
    showDiscovery(discovery);
    return discovery;
  }).catch(() => {
    element("discovery-status").textContent = "The latest discovery scan is unavailable.";
    return null;
  });

function showIndustry(industry) {
  if (!industry) {
    element("industry-status").textContent = "The latest industry source check is unavailable.";
    return;
  }
  element("industry-status").textContent = "Sources checked " + formatTime(industry.checked_at) + " ET.";
  for (const source of industry.sources) {
    const item = append(element("industry-sources"), "li", "");
    append(item, "a", source.buyer).href = evidenceURL(source);
    append(item, "p", source.state === "checked" ? source.coverage : "Latest check failed. Earlier windows may be stale.");
    if (source.notice_portal) {
      append(item, "a", "Check the buyer’s bid notices").href = evidenceURL({ url: source.notice_portal });
    }
  }
  element("industry-history-panel").hidden = !(industry.history.length || industry.leads.length);
  element("industry-lead-panel").hidden = !industry.leads.length;
  for (const lead of industry.leads) {
    const item = append(element("industry-leads"), "li", "");
    append(item, "a", lead.title).href = evidenceURL(lead.sources[0]);
    append(item, "p", [lead.sector, lead.buyer, "Bid timing unconfirmed", lead.stale ? "Source check stale" : null]
      .filter(Boolean).join(" · "));
    if (lead.reason) append(item, "p", lead.reason);
    for (const source of lead.sources.slice(1)) {
      append(append(item, "p", ""), "a", source.label).href = evidenceURL(source);
    }
  }
  for (const row of industry.history) {
    const item = append(element("industry-history"), "li", "");
    append(item, "a", row.title).href = "/forecast/versions/" + row.version + ".json";
    append(item, "p", formatTime(row.issued_at) + " ET · " + formatWindow(row.window));
    const observation = industry.observations[row.id];
    if (observation) {
      append(item, "a", "Notice listed by " + showDay(observation.by_day)).href = evidenceURL(observation);
    }
  }
}

function formatWindow(window) {
  return showDay(window.earliest) + " – " + showDay(window.latest);
}

function showMunicipalTracking(rows) {
  if (!rows?.length) return;
  element("municipal-tracking-panel").hidden = false;
  const status = {
    pending: "Watching for a matching construction bid.",
    review: "Possible bid found. Scope or procurement stage needs verification.",
    "source gap": "A public bid source could not be checked.",
    unresolved: "Window elapsed. Bid timing remains unresolved.",
  };
  for (const row of rows) {
    const item = append(element("municipal-tracking-projects"), "li", "");
    append(item, "h3", row.title);
    append(item, "p", "Original window · " + formatWindow(row.original_window));
    if (row.publication_date) {
      append(item, "p", "Earliest verified ad · " + showDay(row.publication_date) + " · " + row.comparison);
    } else if (row.first_observed_by) {
      append(item, "p", "Listing seen by " + showDay(row.first_observed_by) + ". Advertisement date unverified.");
    } else {
      append(item, "p", status[row.state]);
    }
    if (row.missing_sources.length) append(item, "p", "Checks unavailable · " + row.missing_sources.join(", "));
    append(item, "p", "Last checked " + formatTime(row.checked_at) + " ET");
    const documents = append(item, "ul", "");
    for (const observation of row.observations) {
      for (const evidence of [observation.source, observation.advertisement].filter(Boolean)) {
        append(append(documents, "li", ""), "a", evidence.label).href = evidenceURL(evidence);
      }
    }
    for (const match of row.possible_matches) {
      append(append(documents, "li", ""), "a", match.title).href = evidenceURL(match);
    }
    append(append(documents, "li", ""), "a", "Original forecast issue").href =
      "/forecast/versions/" + row.original_version + ".json";
  }
}

function showModel(issue) {
  const status = element("model-status");
  if (!issue) {
    status.textContent = "The latest model issue is unavailable.";
    return;
  }
  showMunicipalTracking(issue.municipal_tracking);
  const stale = Date.now() - Date.parse(issue.checked_at) >= 8 * 86_400_000;
  const today = new Intl.DateTimeFormat("sv-SE", { timeZone: "America/Detroit" }).format(new Date());
  const upcoming = issue.projects.filter(row => row.window.latest >= today);
  status.textContent = (stale ? "Source checks are stale. " : "") +
    `Checked ${formatTime(issue.checked_at)} ET. ${upcoming.length} ranked projects with active windows. ` +
    (issue.dependency_fit ? `Dependencies affected the score of ${upcoming.filter(row => row.dependency_ranking?.edges.length).length} projects. ` : "") +
    "Showing up to five per industry. First-advertisement history remains incomplete. ";
  append(status, "a", "Explore every ranked project").href = "/forecast/?view=ranked#schedule-heading";
  element("model-audit").hidden = false;
  const shown = new Map();
  for (const row of upcoming) {
    const count = shown.get(row.sector) ?? 0;
    if (count >= 5) continue;
    shown.set(row.sector, count + 1);
    const item = append(element("model-projects"), "li", "");
    append(item, "h3", row.title);
    append(item, "p", [row.sector, row.buyer, row.reference, row.event].join(" · "));
    append(item, "p", formatWindow(row.window) + " · " + row.window_source);
    if (row.dependency_ranking) append(item, "p", dependencyStatus(row));
    append(item, "p", row.notice_status);
    append(item, "a", "View project evidence and relationships").href = predictionURL(row.id, null, "ranked");
    const details = append(item, "details", "");
    append(details, "summary", "Why this project and sources");
    append(details, "p", row.reason);
    const sources = append(details, "ul", "");
    for (const source of [...row.sources, ...row.notice_checks]) {
      const line = append(sources, "li", "");
      append(line, "a", source.label).href = evidenceURL(source);
      if (source.day) line.append(" · " + showDay(source.day));
      if (source.passage) append(line, "p", source.passage);
    }
  }
  if (!upcoming.length) append(element("model-projects"), "li", "No current forecasts from the checked sources.");
  for (const row of issue.history) {
    const item = append(element("model-history"), "li", "");
    append(item, "a", formatTime(row.checked_at) + " ET · " + row.projects + " ranked projects").href =
      "/forecast/versions/" + row.version + ".json";
  }
  for (const gap of issue.gaps) append(element("model-gaps"), "li", gap.source + " · " + gap.reason);
  for (const row of Object.values(issue.possible_matches)) {
    const item = append(element("model-gaps"), "li", row.reason);
    for (const match of row.matches ?? []) {
      item.append(" · ");
      append(item, "a", match.title).href = evidenceURL(match);
    }
  }
  for (const record of issue.record_checks ?? []) {
    const row = append(element("model-gaps"), "li", "");
    append(row, "a", record.title).href = evidenceURL(record);
    append(row, "p", record.detail);
  }
  const posted = (issue.posted_notices ?? []).filter(row => row.due >= today);
  element("posted-notice-panel").hidden = posted.length === 0;
  element("posted-notice-heading").textContent = `Already advertised · ${posted.length} open notices`;
  for (const notice of posted) {
    const item = append(element("posted-notices"), "li", "");
    append(item, "a", notice.title).href = evidenceURL({ url: notice.packet_url ?? notice.sources[0].url });
    append(item, "p", notice.buyer + " · Due " + showDay(notice.due));
  }
}

const modelPromise = optionalForecastJSON("/forecast/predictions.json");
modelPromise.then(showModel);

function showSchedule(issue, tracking, discovery, industry, model, geography) {
  showIndustry(industry);
  if (!issue && !industry && !model && !discovery?.projects?.length) {
    element("schedule-status").textContent = "No published Michigan schedule issue is available.";
    return;
  }
  const today = new Intl.DateTimeFormat("sv-SE", { timeZone: "America/Detroit" }).format(new Date());
  const active = forecastPortfolio(bidWindows(issue, tracking, discovery, industry), model, today);
  const countyIds = new Map((geography?.counties ?? []).map(county => [countyName(county.name), county.id]));
  const roadStamp = discovery?.checked_at ?? issue?.cutoff;
  element("schedule-status").textContent = [roadStamp && "MDOT checked " + formatTime(roadStamp) + " ET",
    industry && "Other buyers checked " + formatTime(industry.checked_at) + " ET"].filter(Boolean).join(" · ");
  const check = issue?.notice_review;
  element("schedule-coverage").textContent =
    (check ? `MDOT windows use draft letting dates and checked notices. ` : "") +
    "Other windows use dates published by the buyers. Model scores are uncalibrated ranking values. Confirm releases with the original bid portal.";
  element("schedule-issue").hidden = false;
  const group = element("schedule-years");
  const picker = element("forecast-sector");
  const search = element("forecast-search");
  const method = element("forecast-method");
  const sectors = [...new Set(active.map(row => row.sector))].sort();
  for (const name of sectors) {
    const count = active.filter(row => row.sector === name).length;
    append(picker, "option", `${name} (${count})`).value = name;
  }
  const rankedMethod = active.find(row => row.forecastView === "ranked")?.method;
  for (const name of [...new Set(active.map(row => row.method))].sort()) {
    append(method, "option", name).value = name;
  }
  if (new URLSearchParams(location.search).get("view") === "ranked") {
    if (rankedMethod) method.value = rankedMethod;
    else {
      append(method, "option", "Model-ranked projects").value = "ranked";
      method.value = "ranked";
    }
  }
  element("portfolio-count").textContent = `${active.length} upcoming projects across ${sectors.length} industries.`;
  const rankedCount = active.filter(row => row.forecastView === "ranked").length;
  if (active.length) {
    element("portfolio-count").append(` ${rankedCount} model-ranked · ${active.length - rankedCount} schedule-based.`);
  }
  function render() {
    const query = search.value.toLowerCase().trim();
    const filtered = active.filter(row => (!picker.value || row.sector === picker.value) &&
      (!method.value || row.method === method.value) &&
      [row.title, row.buyer, row.reference, ...row.counties].join(" ").toLowerCase().includes(query));
    element("forecast-total").textContent = `${filtered.length} forecast ${filtered.length === 1 ? "window" : "windows"}`;
    group.replaceChildren();
    if (!filtered.length) {
      append(group, "p", "No forecasts match these filters.");
      return;
    }
    const byRank = rankedMethod && method.value === rankedMethod;
    const years = byRank ? [null] : [...new Set(filtered.map(row => row.window.central.slice(0, 4)))].sort();
    for (const year of years) {
      const section = append(group, "section", "");
      append(section, "h3", byRank ? "Model-ranked projects" : year + " expected ads");
      const list = append(section, "ul", "");
      list.className = "schedule-list";
      for (const row of byRank ? filtered : filtered.filter(row => row.window.central.startsWith(year))) {
        const item = append(list, "li", "");
        append(item, "h4", row.title);
        append(item, "p", [row.sector, row.buyer, row.counties.join(", ") || "County unspecified",
          row.reference, row.stage, row.stale ? "Source check stale" : null].filter(Boolean).join(" · "));
        const days = calendarDistance(row.window.earliest, row.window.latest) + 1;
        append(item, "p", formatWindow(row.window) + ` · ${days} days · ${row.method}`);
        if (row.modelRank) {
          const score = formatModelScore(row.rank_score ?? row.model_score);
          append(item, "p", ["Model rank #" + row.modelRank, score !== null ? "Uncalibrated score " + score : null,
            dependencyStatus(row)].filter(Boolean).join(" · "));
        }
        const actions = append(item, "p", "");
        const county = row.counties.map(name => countyIds.get(countyName(name))).find(Boolean);
        if (county) {
          append(actions, "a", "Open in County Explorer").href = countyProjectURL(county, row.id);
          actions.append(" · ");
        }
        append(actions, "a", "How this was predicted").href = predictionURL(row.id, county, row.forecastView);
        const detail = append(item, "details", "");
        append(detail, "summary", "Why this window and sources");
        append(detail, "p", row.reason);
        const { timing, ranking, notice } = forecastExplanation(row);
        append(detail, "p", timing);
        if (ranking) append(detail, "p", ranking);
        if (notice) append(detail, "p", notice);
        if (row.version) append(detail, "a", "Saved forecast").href = "/forecast/versions/" + row.version + ".json";
        const sources = append(detail, "ul", "");
        for (const source of row.sources) {
          const line = append(sources, "li", "");
          append(line, "a", source.label).href = evidenceURL(source);
          if (source.day) line.append(" · " + showDay(source.day));
          if (source.passage) append(line, "p", source.passage);
        }
      }
    }
  }
  picker.addEventListener("change", render);
  search.addEventListener("input", render);
  method.addEventListener("change", render);
  render();
}

Promise.all([optionalForecastJSON("/forecast/schedule.json"), trackingPromise, discoveryPromise,
  optionalForecastJSON("/forecast/industry.json"), modelPromise,
  optionalForecastJSON("/michigan-counties.json")]).then(rows => showSchedule(...rows));
