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
  const stale = issue && (attempt.state !== "success"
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
