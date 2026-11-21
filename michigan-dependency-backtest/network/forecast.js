import { evidenceURL } from "/graph-data.mjs";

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
    status.textContent = "No verified forecast yet.";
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

function showSchedule(issue, tracking) {
  const closed = new Set(tracking?.issue_id === issue.id ? tracking.outcomes
    .filter(row => row.state !== "pending").map(row => row.id) : []);
  const active = issue.projects.filter(row => !closed.has(row.id));
  const stale = Date.now() - Date.parse(issue.cutoff) >= 8 * 86_400_000;
  element("schedule-status").textContent =
    `${stale ? "Last published issue" : "Issued"} ${showDay(issue.cutoff_day)} · ${issue.scope} · ${active.length} active forecasts`;
  const check = issue.notice_review;
  element("schedule-coverage").textContent =
    `Ranges depend on MDOT’s draft letting dates. No matching job was found in the checked notices (${check.lettings_checked} recent letting reports, plus archived records). Calibrated probabilities are unavailable.`;
  element("schedule-issue").hidden = false;
  const group = element("schedule-years");
  for (const year of ["2026", "2027"]) {
    const section = append(group, "section", "");
    append(section, "h3", year + " expected ads");
    const projects = active.filter(row => row.window.central.startsWith(year));
    if (!projects.length) {
      append(section, "p", "No active predictions for this year in this issue. Original windows remain in the tracker above.");
      continue;
    }
    const list = append(section, "ul", "");
    list.className = "schedule-list";
    for (const row of projects) {
      const item = append(list, "li", "");
      append(item, "h4", row.title);
      append(item, "p", `${row.counties.join(", ")} · JobNet ${row.job} · Expected ad ${showDay(row.window.earliest)} – ${showDay(row.window.latest)}`);
      append(item, "p", row.reason);
      const sources = append(item, "ul", "");
      for (const source of row.sources) {
        const line = append(sources, "li", "");
        const link = append(line, "a", source.label);
        link.href = evidenceURL(source);
        if (source.day) line.append(" · " + showDay(source.day));
        if (source.passage) append(line, "p", source.passage);
      }
    }
  }
}

fetch("/forecast/schedule.json", { cache: "no-store" })
  .then(response => {
    if (!response.ok) throw new Error(String(response.status));
    return response.json();
  })
  .then(async issue => showSchedule(issue, await trackingPromise))
  .catch(() => {
    element("schedule-status").textContent = "No published Michigan schedule issue is available.";
  });
