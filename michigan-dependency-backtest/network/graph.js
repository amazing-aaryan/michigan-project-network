import { checkedGraph, edgeKey, evidenceURL } from "/graph-data.mjs";

const get = id => document.getElementById(id);
const diagram = get("diagram");
const evidence = get("evidence");
const picker = get("project");
const kindNames = { enables: "Enables", required_for: "Scoped requirement" };
const integer = new Intl.NumberFormat("en-US", { maximumFractionDigits: 1 });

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

load("/reviewed-relationships.json").then(checkedGraph).then(drawGraph).catch(() => {
  get("coverage").textContent = "Reviewed relationships could not be loaded.";
});
load("/historical-lead.json").then(showLead).catch(() => {
  get("lead").textContent = "Historical lead-time results could not be loaded.";
});
load("/forecast/status.json").then(showLive).catch(() => {
  get("live").textContent = "Live forecast status could not be loaded.";
});
