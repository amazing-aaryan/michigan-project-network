const example = {
  buyers: [
    { name: "Harbor City", jointProjects: ["basin", "harbor-road", "pier"] },
    { name: "Lake District", jointProjects: ["basin", "pier"] },
    { name: "Shore Township", jointProjects: ["harbor-road"] },
  ],
  projects: [
    { name: "East Pier", text: "pier rehabilitation timber deck waterfront access" },
    { name: "West Pier", text: "pier rehabilitation timber deck waterfront access and lighting" },
    { name: "Harbor Road", text: "road resurfacing pavement drainage" },
    { name: "Basin Road", text: "road resurfacing pavement drainage" },
    { name: "North Pier", text: "pier rehabilitation timber deck waterfront access" },
    { name: "South Pier", text: "pier rehabilitation timber deck waterfront access with utility relocation" },
  ],
  observed: [
    { buyer: 0, project: 0, bid: true },
    { buyer: 1, project: 0, bid: false },
    { buyer: 1, project: 1, bid: true },
    { buyer: 0, project: 2, bid: false },
    { buyer: 0, project: 5, bid: false },
    { buyer: 2, project: 2, bid: true },
    { buyer: 2, project: 3, bid: false },
  ],
  candidates: [
    { buyer: 0, project: 1 },
    { buyer: 0, project: 4 },
  ],
};

// Equations 3.11–3.15. A zero-degree row contributes no walk mass.
function relevance(weights, continuation) {
  const degrees = weights.map(row => row.reduce((sum, weight) => sum + weight, 0));
  const total = degrees.reduce((sum, degree) => sum + degree, 0);
  const transitions = weights.map((row, i) => row.map(weight => degrees[i] ? weight / degrees[i] : 0));
  const prior = degrees.map(degree => total ? degree / total : 0);
  let current = weights.map(row => row.map(() => 0));
  for (;;) {
    let residual = 0;
    const next = current.map((row, i) => row.map((value, j) => {
      const walked = transitions[i].reduce((sum, weight, k) => sum + weight * current[k][j], 0);
      const updated = continuation * walked + (i === j ? (1 - continuation) * prior[i] : 0);
      residual = Math.max(residual, Math.abs(updated - value));
      return updated;
    }));
    if (residual < 1e-12) return next;
    current = next;
  }
}

function terms(text) {
  const words = text.toLowerCase().match(/[a-z0-9]+/g) ?? [];
  const counts = new Map();
  for (let start = 0; start < words.length; start++) {
    for (let length = 1; length <= 5 && start + length <= words.length; length++) {
      const term = words.slice(start, start + length).join(" ");
      counts.set(term, (counts.get(term) ?? 0) + 1);
    }
  }
  const norm = Math.hypot(...counts.values());
  return { counts, norm };
}

function cosine(a, b) {
  if (!a.norm || !b.norm) return 0;
  const dot = [...a.counts].reduce((sum, [term, count]) => sum + count * (b.counts.get(term) ?? 0), 0);
  return dot / (a.norm * b.norm);
}

export function comparableProjects(target, projects) {
  const scopeTerms = row => terms([...new Set([row.title, row.scope].filter(Boolean))].join(" "));
  const targetTerms = scopeTerms(target);
  return projects.filter(row => row.id !== target.id && row.sector === target.sector)
    .map(row => ({ row, similarity: cosine(targetTerms, scopeTerms(row)) }))
    .filter(match => match.similarity > 0)
    .sort((a, b) => b.similarity - a.similarity || a.row.id.localeCompare(b.row.id))
    .slice(0, 3).map(match => match.row);
}

function sparseWeights(nodes, weight) {
  return nodes.map((node, i) => {
    const row = nodes.map((other, j) => i === j ? 0 : weight(node, other));
    // Section 4.1 uses the six nearest neighbors.
    const neighbors = row.map((value, j) => ({ value, j })).sort((a, b) => b.value - a.value).slice(0, 6);
    return row.map((value, j) => neighbors.some(neighbor => neighbor.j === j) ? value : 0);
  });
}

function outcomeWalk(bid, candidate, links, buyerRelevance, projectRelevance) {
  const observed = links.filter(link => link.bid === bid);
  const outgoing = buyerRelevance.map((_, i) => observed.filter(link => link.buyer === i).length);
  const paths = { buyer: [], project: [] };
  for (const link of observed) {
    // Equations 3.16–3.18, with the paper's gamma = 6/7.
    if (candidate.project === link.project) {
      const mass = (6 / 7) * buyerRelevance[candidate.buyer][link.buyer] / outgoing[link.buyer];
      if (mass > 0) paths.buyer.push({ link, mass });
    }
    if (candidate.buyer === link.buyer) {
      const mass = (1 / 7) * projectRelevance[link.project][candidate.project] / outgoing[link.buyer];
      if (mass > 0) paths.project.push({ link, mass });
    }
  }
  const total = [...paths.buyer, ...paths.project].reduce((sum, path) => sum + path.mass, 0);
  return { paths, total };
}

export function createBidWalk({ buyers, projects, observed, candidates } = example) {
  const buyerWeights = sparseWeights(buyers, (a, b) => {
    const shared = a.jointProjects.filter(project => b.jointProjects.includes(project)).length;
    return shared ? shared / (a.jointProjects.length + b.jointProjects.length) : 0;
  });
  const projectWeights = sparseWeights(projects.map(project => terms(project.text)), cosine);
  // Continuation is fixed at .85 for both example graphs.
  const buyerRelevance = relevance(buyerWeights, .85);
  const projectRelevance = relevance(projectWeights, .85);
  let links = [...observed];
  let pending = [...candidates];

  function estimate(candidate) {
    const yes = outcomeWalk(true, candidate, links, buyerRelevance, projectRelevance);
    const no = outcomeWalk(false, candidate, links, buyerRelevance, projectRelevance);
    const total = yes.total + no.total;
    if (!total) return { ...candidate, yes, no, probability: null, information: null };
    const probability = yes.total / total;
    // Eq. 3.21 needs nonzero priors even for an unseen project. Use half a count per class.
    const buyerLinks = links.filter(link => link.buyer === candidate.buyer);
    const projectLinks = links.filter(link => link.project === candidate.project);
    const prior = (edges, bid) => (edges.filter(link => link.bid === bid).length + .5) / (edges.length + 1);
    const information = [[true, probability], [false, 1 - probability]].reduce((sum, [bid, p]) =>
      p ? sum + p * Math.log(p / (prior(buyerLinks, bid) * prior(projectLinks, bid))) : sum, 0);
    return { ...candidate, yes, no, probability, information };
  }

  function scores() {
    return pending.map(estimate).sort((a, b) => (b.information ?? -Infinity) - (a.information ?? -Infinity));
  }

  function next() {
    return scores().find(score => score.probability !== null && Math.abs(score.probability - .5) > 1e-12);
  }

  function step() {
    const best = next();
    if (!best) return null;
    const { buyer, project, probability } = best;
    links.push({ buyer, project, bid: probability > .5, predicted: true });
    pending = pending.filter(candidate => candidate.buyer !== buyer || candidate.project !== project);
    return best;
  }

  return { buyers, projects, scores, next, step };
}
