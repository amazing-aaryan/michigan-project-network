export function countyName(name) {
  return (name || "").toLowerCase().replace(/ county$/, "").replaceAll(/[^a-z]/g, "");
}

export function countyProjectURL(county, project, related) {
  if (!county && !project) return "/";
  const params = new URLSearchParams({ county: county ?? "" });
  if (project) {
    params.set("project", project);
    if (related) params.set("related", related);
  }
  return "/?" + params;
}

export function predictionURL(id, county, view, section = "prediction") {
  const params = new URLSearchParams({ forecast: id });
  if (county) params.set("county", county);
  if (view) params.set("view", view);
  return "/logic/?" + params + "#" + section;
}

export async function optionalForecastJSON(path) {
  try {
    const response = await fetch(path, { cache: "no-store" });
    return response.ok ? await response.json() : null;
  } catch {
    return null;
  }
}

export function bidWindows(issue, tracking, discovery, industry) {
  const closed = new Set(tracking && issue && tracking.issue_id === issue.id ? tracking.outcomes
    .filter(row => row.state !== "pending").map(row => row.id) : []);
  const revised = new Set(Object.keys(discovery?.latest ?? {}));
  const held = new Set(discovery?.holds ?? []);
  const roads = [...(issue?.projects ?? []).filter(row => !closed.has(row.id) && !revised.has(row.job) && !held.has(row.job))
    .map(row => ({ ...row, noticeReview: issue.notice_review })),
    ...(discovery?.projects ?? [])].map(row => ({ ...row, sector: "Roads, bridges and pathways",
    buyer: "Michigan Department of Transportation", reference: "JobNet " + row.job, lag: issue?.lag }));
  return [...roads, ...(industry?.projects ?? [])]
    .sort((a, b) => a.window.central.localeCompare(b.window.central) || a.title.localeCompare(b.title));
}

export function forecastPortfolio(windows, model, today) {
  const posted = new Set((model?.posted_notices ?? []).map(row => row.id));
  const byId = new Map(windows.filter(row => !Object.hasOwn(model?.possible_matches ?? {}, row.id)).map(row => [
    row.id, { ...row, method: row.letting ? "MDOT letting estimate" : "Buyer-published timing" },
  ]));
  for (const [index, row] of (model?.projects ?? []).entries()) {
    byId.set(row.id, { ...byId.get(row.id), ...row, method: model.dependency_fit
      ? "Plans, text and dependencies" : "Plans plus text",
      modelRank: index + 1, forecastView: "ranked" });
  }
  return [...byId.values()].filter(row => !posted.has(row.id) && row.window.latest >= today)
    .sort(compareForecasts);
}

export function compareForecasts(a, b) {
  const dateA = a.window?.central ?? a.window?.[0] ?? "";
  const dateB = b.window?.central ?? b.window?.[0] ?? "";
  return (a.modelRank ?? Infinity) - (b.modelRank ?? Infinity)
    || dateA.localeCompare(dateB)
    || a.title.localeCompare(b.title);
}

export function dependencyStatus(row) {
  if (!row.dependency_ranking) return "";
  const count = row.dependency_ranking.edges.length;
  return count ? `${count} reviewed ${count === 1 ? "prerequisite" : "prerequisites"} used`
    : "No reviewed prerequisite available";
}

const modelScoreFormat = new Intl.NumberFormat("en-US", { maximumSignificantDigits: 6 });

export function formatModelScore(value) {
  return Number.isFinite(value) ? modelScoreFormat.format(value) : null;
}

export function calendarDistance(first, last) {
  return (Date.parse(last) - Date.parse(first)) / 86_400_000;
}

const forecastDate = new Intl.DateTimeFormat("en-US", { dateStyle: "medium", timeZone: "UTC" });
const forecastNumber = new Intl.NumberFormat("en-US");

export function forecastExplanation(row) {
  const usesLag = row.letting || row.window_source?.includes("historical");
  let timing;
  if (usesLag) {
    const start = row.window?.earliest ?? row.window?.[0];
    const end = row.window?.latest ?? row.window?.[1];
    if (row.letting && start && end) {
      const early = calendarDistance(start, row.letting);
      const late = calendarDistance(end, row.letting);
      timing = `MDOT projects the bid opening for ${forecastDate.format(new Date(row.letting))}.`
        + ` The historical lag places this window ${early} to ${late} days before the opening.`;
      if (row.lag?.p90 === early && row.lag.p10 === late) {
        timing += ` The lag uses ${forecastNumber.format(row.lag.count)} historical contracts.`;
      }
    } else {
      timing = "The forecast uses historical advertisement lead time. When the published opening is a month, it applies the lag to the first and last days of that month.";
    }
  } else if (row.source_id === "dtmb") {
    timing = "DTMB gives a target posting month with a one-month allowance on either side. The window includes all three months.";
  } else if (row.window) {
    timing = "The window follows the timing recorded in the cited plan, meeting or procurement schedule.";
  } else {
    timing = "This shortlist uses plan evidence to prioritize review. A bid window is unavailable.";
  }

  const ranked = Number.isFinite(row.model_score);
  const edges = row.dependency_ranking?.edges?.length ?? 0;
  const ranking = ranked
    ? "Plan and text signals set review priority. " + (edges
      ? "The score includes a term for the cited prerequisite. "
      : "The score has no reviewed prerequisite term for this project. ") + "Scores are uncalibrated."
    : row.window ? "This estimate uses schedule evidence. Model score unavailable." : "";
  const notice = row.notice_status ?? (row.noticeReview
    ? "The original schedule issue found no matching job in its checked ads. Archive coverage is limited."
    : row.window ? "The timing sources support a watch window. Confirm release in the buyer’s bid notices." : "");
  return { timing, ranking, notice };
}

const wharfEvidence = [
  ["Design work came first", "The August 25 commission packet identifies design services for Third Street Wharf. The city says it needs engineering and updated bid documents to bring the construction package back out.",
    "Commission packet · Aug 25, 2026", "https://www.muskegon-mi.gov/documents/view/3/7381/"],
  ["The first round stopped", "The October 8 advertisement establishes that this work already went to market. The city says it stopped that round and returned the bids unopened.",
    "Original construction advertisement · Oct 8, 2026", "https://muskegon-mi.gov/bid-public-access-path-and-amenities/"],
  ["The city set a new target", "The MEDC grant extension runs through September 2027. The city named April 2027 for the construction rebid. Updated scope, bid documents and buyer approval could still move the date.",
    "City waterfront park update · Nov 24, 2026", "https://engage.zencity.io/muskegon-mi/en-US/projects/new-park/updates/medc-grant-extended-for-waterfront-park"],
  ["The replacement notice was still unverified", "The forecast issue checked Muskegon’s public bid routes on November 24 and found no replacement posting there.",
    "Muskegon bid notices", "https://muskegon-mi.gov/business-engagement/bid-opportunities/"],
];

export function showWharfTimeline(parent, row) {
  const start = row.window?.earliest ?? row.window?.[0];
  const end = row.window?.latest ?? row.window?.[1];
  if (row.id !== "muskegon-third-street-wharf-rebid" || start !== "2027-04-01" || end !== "2027-04-30"
      || !row.sources?.some(source => source.day === "2026-11-24" && source.url === wharfEvidence[2][3])) return;
  const append = (node, tag, copy) => {
    const element = document.createElement(tag);
    element.textContent = copy;
    node.append(element);
    return element;
  };
  const section = append(parent, "div", "");
  section.className = "forecast-evidence-chain";
  append(section, "h4", "Why April 2027 is on the watchlist");
  const list = append(section, "ol", "");
  for (const [title, explanation, label, url] of wharfEvidence) {
    const item = append(list, "li", "");
    append(item, "strong", title);
    append(item, "p", explanation);
    append(item, "a", label).href = url;
  }
}
