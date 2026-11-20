"use strict";

const byId = id => document.getElementById(id);
const snapshots = globalThis.roadNetworkSnapshots;
const canvas = byId("network");
const ctx = canvas.getContext("2d");
const colors = { project: "#62ded0", phase: "#aad5ff", route: "#ffcd82", county: "#a8b6c8", work: "#daafff" };
const radii = { project: 6, county: 9, route: 8, work: 8, phase: 5 };
const kindNames = { project: "Project", county: "County", route: "Referenced route", phase: "Phase", work: "Work type" };
const edgeNames = { county: "County listed in plan", route: "Route referenced in plan", work: "Work type from plan",
  phase: "Construction phase", predecessor: "Linked same-job phase" };
const edgeOrder = { route: 0, phase: 1, predecessor: 1, county: 2, work: 3 };
const usd = new Intl.NumberFormat("en-US", { style: "currency", currency: "USD", maximumFractionDigits: 0 });

let graph, nodes, links, adjacency, positions, points;
let selected = null;
let hovered = null;
let searchMatches = [];

function element(tag, value, className) {
  const el = document.createElement(tag);
  if (value) el.textContent = value;
  if (className) el.className = className;
  return el;
}

function layout() {
  const spots = [...nodes.values()].map((node, index) => {
    const angle = index * 2.3999632;
    const radius = 10 + Math.sqrt(index) * 15;
    return { id: node.id, x: Math.cos(angle) * radius, y: Math.sin(angle) * radius, dx: 0, dy: 0 };
  });
  const index = new Map(spots.map(spot => [spot.id, spot]));
  const springs = links.map(link => [index.get(link.source), index.get(link.target), link.type]);
  for (let step = 0; step < 170; step++) {
    for (let i = 0; i < spots.length; i++) {
      const a = spots[i];
      for (let j = i + 1; j < spots.length; j++) {
        const b = spots[j];
        const x = a.x - b.x, y = a.y - b.y;
        const strength = 420 / (x * x + y * y + 40);
        a.dx += x * strength; a.dy += y * strength;
        b.dx -= x * strength; b.dy -= y * strength;
      }
    }
    for (const [a, b, kind] of springs) {
      const x = b.x - a.x, y = b.y - a.y;
      const length = Math.max(Math.hypot(x, y), 1);
      const desired = kind === "phase" || kind === "predecessor" ? 28 : 59;
      const pull = .032 * (length - desired) / length;
      a.dx += x * pull; a.dy += y * pull;
      b.dx -= x * pull; b.dy -= y * pull;
    }
    const cap = 2 + 16 * (1 - step / 170);
    for (const spot of spots) {
      const dx = spot.dx - spot.x * .014, dy = spot.dy - spot.y * .014;
      const scale = Math.min(1, cap / Math.max(Math.hypot(dx, dy), 1));
      spot.x += dx * scale; spot.y += dy * scale;
      spot.dx = 0; spot.dy = 0;
    }
  }
  return spots;
}

function neighborhood(root, depth) {
  if (!root) return new Map();
  const reached = new Map([[root, []]]);
  let level = [root];
  for (let hop = 0; hop < depth; hop++) {
    const next = [];
    for (const id of level) {
      for (const { other, link } of adjacency.get(id)) {
        if (reached.has(other)) continue;
        reached.set(other, [...reached.get(id), { other, link }]);
        next.push(other);
      }
    }
    level = next;
  }
  return reached;
}

function draw() {
  const { width, height } = canvas.getBoundingClientRect();
  if (!width || !height) return;
  const dpr = window.devicePixelRatio || 1;
  canvas.width = Math.round(width * dpr);
  canvas.height = Math.round(height * dpr);
  ctx.scale(dpr, dpr);
  const maxX = Math.max(...positions.map(p => Math.abs(p.x)), 1);
  const maxY = Math.max(...positions.map(p => Math.abs(p.y)), 1);
  const scale = Math.min((width / 2 - 24) / maxX, (height / 2 - 32) / maxY);
  points = new Map(positions.map(p => [p.id, [width / 2 + p.x * scale, height / 2 + p.y * scale]]));
  const nearby = neighborhood(selected, +byId("hops").value);
  for (const link of links) {
    const [x, y] = points.get(link.source), [tx, ty] = points.get(link.target);
    const focused = !selected || nearby.has(link.source) && nearby.has(link.target);
    ctx.globalAlpha = focused ? (link.type === "predecessor" ? .9 : .55) : .09;
    ctx.strokeStyle = link.type === "predecessor" ? colors.phase : "#71869b";
    ctx.lineWidth = link.type === "predecessor" ? 2 : 1.2;
    ctx.beginPath(); ctx.moveTo(x, y); ctx.lineTo(tx, ty); ctx.stroke();
    if (link.type === "predecessor") {
      const angle = Math.atan2(ty - y, tx - x);
      const tipX = tx - Math.cos(angle) * 6, tipY = ty - Math.sin(angle) * 6;
      ctx.fillStyle = colors.phase;
      ctx.beginPath(); ctx.moveTo(tipX, tipY);
      ctx.lineTo(tipX - Math.cos(angle - .5) * 8, tipY - Math.sin(angle - .5) * 8);
      ctx.lineTo(tipX - Math.cos(angle + .5) * 8, tipY - Math.sin(angle + .5) * 8);
      ctx.closePath(); ctx.fill();
    }
  }
  for (const [id, node] of nodes) {
    const [x, y] = points.get(id);
    ctx.globalAlpha = !selected || nearby.has(id) || id === hovered ? 1 : .21;
    ctx.fillStyle = colors[node.kind];
    ctx.beginPath(); ctx.arc(x, y, radii[node.kind], 0, 2 * Math.PI); ctx.fill();
    if (id === selected || id === hovered) {
      ctx.lineWidth = 2; ctx.strokeStyle = "#ffffff";
      ctx.beginPath(); ctx.arc(x, y, radii[node.kind] + 4, 0, 2 * Math.PI); ctx.stroke();
    }
  }
  const labeled = [...nodes.values()].filter(node => node.id === selected || node.id === hovered ||
    (["county", "route"].includes(node.kind) && (!selected || nearby.has(node.id))));
  labeled.sort((a, b) => Number(b.id === selected || b.id === hovered) - Number(a.id === selected || a.id === hovered));
  const labels = [];
  ctx.font = "600 12px system-ui";
  ctx.textBaseline = "middle";
  for (const node of labeled) {
    const [cx, cy] = points.get(node.id);
    const size = Math.ceil(ctx.measureText(node.label).width);
    const x = Math.max(4, Math.min(cx + 13, width - size - 8));
    const y = Math.max(34, Math.min(cy + 1, height - 12));
    if (labels.some(box => Math.abs(box.y - y) < 18 && x < box.x + box.size + 9 && box.x < x + size + 9)) continue;
    labels.push({ x, y, size });
    ctx.globalAlpha = 1;
    ctx.fillStyle = "#101922";
    ctx.fillRect(x - 3, y - 8, size + 6, 16);
    ctx.fillStyle = "#ecf5f7";
    ctx.fillText(node.label, x, y);
  }
  ctx.globalAlpha = 1;
}

function sourceLink(proof) {
  if (!proof) return null;
  const url = new URL(proof.url);
  if (url.protocol !== "https:") return null;
  url.hash = "page=" + proof.page;
  const anchor = element("a", "Open plan PDF · p. " + proof.page + " · plan record " + proof.date);
  anchor.href = url.href;
  anchor.target = "_blank";
  anchor.rel = "noopener";
  return anchor;
}

function nodeButton(node) {
  const button = element("button", node.label);
  button.type = "button";
  button.addEventListener("click", () => {
    byId("search").value = "";
    choose(node.id, true);
  });
  return button;
}

function renderDetail() {
  const pane = byId("detail");
  const node = nodes.get(selected);
  pane.replaceChildren();
  pane.scrollTop = 0;
  if (!node) {
    const example = nodes.get("job:208609");
    pane.append(element("h2", "Explore a historical project"),
      element("p", "Pick a project below, search by job ID, or select a dot. The details show its planned cost, ranks, connections, and sources."));
    if (example) {
      const button = nodeButton(example);
      button.textContent = "Open I-94 example · 208609";
      button.className = "example";
      pane.append(button);
    }
    const projects = [...nodes.values()].filter(node => node.kind === "project")
      .sort((a, b) => a.graphRank - b.graphRank);
    const list = element("ol");
    for (const project of projects.slice(0, 5)) {
      const item = element("li");
      item.append(nodeButton(project), element("small", "Phase rank #" + project.graphRank + " · Plan #" + project.planRank + " · " + project.className));
      list.append(item);
    }
    pane.append(element("h3", "Top five by phase-adjusted rank"), list,
      element("h3", "How to read the graph"),
      element("p", "Arrows link phases within a job. Routes and counties show shared context. Rankings use the plan and each job’s own phases.", "meta"),
      element("p", "Across 30 review slots, the plan and the plan with own-job phases each found 13 checked bids. The plan plus prior bids on the same route and in the same county found 12.", "meta"));
    return;
  }
  const back = element("button", "Back to overview", "back");
  back.type = "button";
  back.addEventListener("click", reset);
  pane.append(back);
  pane.append(element("p", node.kind === "phase" ? "Phase · Job " + node.job : kindNames[node.kind], "meta"), element("h2", node.label));
  if (node.year) pane.append(element("p", "Programmed FY" + node.year + (node.status ? " · " + node.status : ""), "meta"));
  if (node.kind === "project") {
    pane.append(element("p", node.cost == null ? "Planned construction cost unavailable" : usd.format(node.cost) + " planned construction cost", "meta"),
      element("p", "Plan #" + node.planRank + " → phase ranking #" + node.graphRank +
        " (" + (node.adjustment > 0 ? "+" : "") + node.adjustment + " point adjustment)", "ranks"));
  }
  if (node.scope) pane.append(element("p", "Extracted scope: " + node.scope));
  const anchor = sourceLink(node.proof);
  if (anchor) pane.append(anchor);
  if (node.kind === "project") pane.append(element("p", "Scope and route extraction can contain errors. Confirm details on the source page.", "meta"));
  const neighbors = adjacency.get(node.id);
  if (neighbors.length) {
    const list = element("ul");
    for (const { other, link } of neighbors) {
      const li = element("li");
      li.append(nodeButton(nodes.get(other)), element("small", edgeNames[link.type]));
      const proof = sourceLink(link.proof);
      if (proof) li.append(proof);
      list.append(li);
    }
    pane.append(element("h3", "Direct connections"), list);
  }

  if (node.kind === "project") {
    const neighbors = [...neighborhood(selected, +byId("hops").value)].filter(([id, path]) =>
      path.length > 1 && nodes.get(id).kind === "project");
    if (neighbors.length) {
      const list = element("ul");
      for (const [id, path] of neighbors) {
        const li = element("li");
        li.append(nodeButton(nodes.get(id)), element("small",
          [node.label, ...path.map(step => nodes.get(step.other).label)].join(" — ")));
        list.append(li);
      }
      pane.append(element("h3", "Projects with shared context (" + neighbors.length + ")"), list);
    }
  }
}

function refreshSelector() {
  const search = byId("search").value.trim().toLowerCase();
  const selector = byId("node-list");
  searchMatches = [...nodes.values()].filter(node => {
    const text = [node.label, node.job, node.county, node.scope, node.className].join(" ").toLowerCase();
    return text.includes(search);
  });
  selector.replaceChildren(new Option("Select a match", "", true, true));
  for (const node of searchMatches) {
    const label = node.kind === "phase" ? node.label + " · Job " + node.job : node.label;
    selector.add(new Option(label, node.id));
  }
  if (searchMatches.some(node => node.id === selected)) selector.value = selected;
  selector.disabled = searchMatches.length === 0;
  const count = searchMatches.length;
  byId("search-status").textContent = !count ? "No matches. Try a different term or forecast year."
    : search ? `${count} ${count === 1 ? "match" : "matches"}. Press Enter to open the first.`
    : "Use the list or select a dot on the graph.";
}

function syncLocation() {
  if (location.protocol === "file:") return;
  const url = new URL(location.href);
  url.searchParams.set("year", byId("year").value);
  if (selected) url.searchParams.set("node", selected);
  else url.searchParams.delete("node");
  history.replaceState(null, "", url);
}

function reset() {
  byId("search").value = "";
  choose(null, true);
}

function restoreLocation() {
  const params = new URLSearchParams(location.search);
  const requestedYear = snapshots.find(item => item.target === Number(params.get("year")));
  if (requestedYear) byId("year").value = requestedYear.target;
  const current = requestedYear || snapshots.find(item => item.target === Number(byId("year").value));
  const node = current.nodes.find(item => item.id === params.get("node"));
  if (node) {
    selected = node.id;
    if (node.kind !== "project") byId(node.kind).checked = true;
  }
}

function choose(id, focusDetail = false) {
  selected = nodes.has(id) ? id : null;
  refreshSelector();
  renderDetail();
  syncLocation();
  draw();
  if (focusDetail) byId("detail").focus();
}

function display() {
  graph = snapshots.find(item => item.target === +byId("year").value);
  nodes = new Map(graph.nodes.filter(node => node.kind === "project" || byId(node.kind).checked)
    .map(node => [node.id, node]));
  links = graph.links.filter(link => nodes.has(link.source) && nodes.has(link.target));
  adjacency = new Map([...nodes.keys()].map(id => [id, []]));
  for (const link of links) {
    adjacency.get(link.source).push({ other: link.target, link });
    adjacency.get(link.target).push({ other: link.source, link });
  }
  for (const neighbors of adjacency.values()) {
    neighbors.sort((a, b) => edgeOrder[a.link.type] - edgeOrder[b.link.type]);
  }
  hovered = null;
  positions = layout();
  byId("snapshot").textContent = graph.cutoff + " cutoff · " + nodes.size + " nodes · " + links.length + " links";
  choose(selected);
}

function hit(event) {
  const rect = canvas.getBoundingClientRect();
  let match = null, distance = 14;
  for (const [id, [x, y]] of points) {
    const next = Math.hypot(x - (event.clientX - rect.left), y - (event.clientY - rect.top));
    if (next < distance) { match = id; distance = next; }
  }
  return match;
}

canvas.addEventListener("pointermove", event => {
  const node = hit(event);
  if (node !== hovered) {
    hovered = node;
    canvas.style.cursor = node ? "pointer" : "default";
    draw();
  }
});
canvas.addEventListener("pointerleave", () => { hovered = null; draw(); });
canvas.addEventListener("click", event => {
  const id = hit(event);
  if (id) {
    byId("search").value = "";
    choose(id, true);
  }
});
byId("year").addEventListener("change", display);
for (const kind of ["route", "county", "phase", "work"]) byId(kind).addEventListener("change", display);
byId("hops").addEventListener("change", () => choose(selected));
byId("node-list").addEventListener("change", event => choose(event.target.value));
byId("search").addEventListener("input", refreshSelector);
byId("search").addEventListener("keydown", event => {
  if (event.key === "Enter" && searchMatches.length) choose(searchMatches[0].id, true);
});
byId("reset").addEventListener("click", reset);
restoreLocation();
display();
new ResizeObserver(draw).observe(canvas);
