const kinds = new Set(["enables", "required_for"]);
const stages = new Set(["documented_plan", "observed"]);
const text = value => typeof value === "string" && Boolean(value.trim());

export function evidenceURL(source) {
  const url = new URL(source.url);
  if (url.protocol !== "https:" || url.username || url.password) throw new Error("Invalid evidence URL");
  if (source.page != null) {
    if (!Number.isInteger(source.page) || source.page < 1) throw new Error("Invalid evidence page");
    url.hash = "page=" + source.page;
  }
  return url.href;
}

export function edgeKey(edge) {
  return JSON.stringify([edge.from, edge.to, edge.kind, edge.source.sha256, edge.source.page]);
}

// Reviewed package handoffs within one capital project. Match the buyer, project
// reference and underlying document before showing a relationship on a forecast.
const packageHandoffs = [{
  id: "glwa-contract-2004549",
  buyer: "Great Lakes Water Authority",
  reference: "111012",
  url: "https://glwater.legistar.com/LegislationDetail.aspx?FullText=1&GUID=FE8EE7AB-7710-4B45-9805-DD38F5A0E53F&ID=5028192&Options=&Search=",
  title: "Engineering design and bid support · Contract 2004549",
  passage: "technical assistance to GLWA during public bidding of the construction contract",
  detail: "The GLWA board approved a separate engineering contract for CIP 111012. Its scope includes design deliverables and support for bidding the construction package.",
}, {
  id: "muskegon-third-street-wharf-design",
  buyer: "City of Muskegon",
  reference: "Third Street Wharf",
  url: "https://engage.zencity.io/muskegon-mi/en-US/projects/new-park/updates/medc-grant-extended-for-waterfront-park",
  title: "Third Street Wharf design and bid documents",
  passage: "prepare the plans and documents needed to put the project out to bid in April 2027",
  capturedPassage: "put the project out to bid in April 2027",
  detail: "The city identified Progressive Companies’ bid-document work as a step before re-advertising construction.",
}];

export function projectRelationships(row, graph) {
  const handoffs = packageHandoffs.flatMap(record => {
    if (record.buyer !== row.buyer || record.reference !== row.reference) return [];
    const source = row.sources.find(source => source.url === record.url
      && source.passage === (record.capturedPassage ?? record.passage));
    return source ? [{ ...record, source }] : [];
  });
  const project = graph?.projects.find(node => node.buyer === row.buyer
    && (node.id === row.id || node.id === row.reference));
  const edges = project ? graph.relationships.filter(edge => edge.from === project.id || edge.to === project.id) : [];
  return { handoffs, project, edges };
}

export function projectDependencies(row, graph) {
  const { handoffs, project, edges } = projectRelationships({ ...row, buyer: row.buyer ?? row.agency }, graph);
  const links = edges.map(edge => {
    const incoming = edge.to === project.id;
    const related = graph.projects.find(node => node.id === (incoming ? edge.from : edge.to));
    return { related, direction: incoming ? "Depends on" : "Supports", scope: edge.scope,
      quote: edge.quote, source: edge.source };
  });
  for (const handoff of handoffs) {
    const { id, title, buyer, detail, passage, source } = handoff;
    links.push({ related: { id, title, buyer }, direction: "Depends on", scope: detail,
      quote: passage, source, package: true });
  }
  for (const edge of row.dependency_ranking?.edges ?? []) {
    if (!text(edge.source) || !text(edge.label) || !text(edge.quote)) continue;
    try {
      evidenceURL(edge);
    } catch {
      continue;
    }
    const existing = links.find(link => link.package && link.related.id === edge.source);
    const evidence = { quote: edge.quote, source: edge };
    if (!existing) {
      links.push({ related: { id: edge.source, title: edge.label }, direction: "Depends on",
        ...evidence, package: true });
    } else if (![existing, ...(existing.additionalEvidence ?? [])].some(item =>
      evidenceURL(item.source) === evidenceURL(edge))) {
      (existing.additionalEvidence ??= []).push(evidence);
    }
  }
  return links;
}

const phaseNames = {
  PE: "Preliminary engineering", PES: "Structural engineering", ROW: "Right of way", UTL: "Utilities",
};

export function mdotPhaseURL(row) {
  const job = /^JobNet (\d+)$/.exec(row.reference)?.[1];
  if (!job || row.buyer !== "Michigan Department of Transportation") return null;
  const url = new URL("https://mdotgis.state.mi.us/arcgis/rest/services/Planning/MdotStip/FeatureServer/4/query");
  url.search = new URLSearchParams({
    where: `JOBNET_ID = ${job} AND STIP_STAT_DESC = 'Approved' AND PHASE_TYPE_ABBRV IN ('PE','PES','ROW','UTL')`,
    outFields: "JOBNET_ID,PHASE_TYPE_ABBRV,PHASE_STATUS,STIP_FSCL_YR",
    returnGeometry: "false", returnDistinctValues: "true", f: "json",
  });
  return url;
}

export function mdotPhases(data, reference) {
  if (!Array.isArray(data?.features) || data.exceededTransferLimit) throw new Error("Incomplete STIP phase response");
  const phases = new Set();
  for (const { attributes: row } of data.features) {
    if ("JobNet " + row?.JOBNET_ID !== reference || !Object.hasOwn(phaseNames, row.PHASE_TYPE_ABBRV)
        || !Number.isInteger(row.STIP_FSCL_YR) || !text(row.PHASE_STATUS)) {
      throw new Error("Unexpected JobNet or phase in STIP phase response");
    }
    phases.add(`${phaseNames[row.PHASE_TYPE_ABBRV]} · FY ${row.STIP_FSCL_YR} · ${row.PHASE_STATUS}`);
  }
  return [...phases].sort();
}

export function checkedGraph(data) {
  if (data?.schema !== 1 || !Array.isArray(data.projects) || !Array.isArray(data.relationships)
      || !Number.isInteger(data.source_documents_read) || data.source_documents_read < 0) {
    throw new Error("Invalid relationship export");
  }
  const ids = new Set();
  for (const node of data.projects) {
    if (!text(node.id) || ids.has(node.id) || !text(node.title) || !text(node.buyer)) {
      throw new Error("Invalid project in relationship export");
    }
    ids.add(node.id);
  }
  const edges = new Set();
  for (const edge of data.relationships) {
    if (!ids.has(edge.from) || !ids.has(edge.to) || edge.from === edge.to || !kinds.has(edge.kind)
        || !stages.has(edge.stage) || !text(edge.scope) || !text(edge.quote)
        || !text(edge.review?.reviewer) || !text(edge.review?.date) || !text(edge.review?.reason)
        || !text(edge.source?.publisher) || !text(edge.source.section)
        || !/^\d{4}-\d{2}-\d{2}$/.test(edge.source.date) || !/^[a-f0-9]{64}$/.test(edge.source.sha256)) {
      throw new Error("Unreviewed or incomplete relationship");
    }
    evidenceURL(edge.source);
    const key = edgeKey(edge);
    if (edges.has(key)) throw new Error("Duplicate reviewed relationship");
    edges.add(key);
  }
  return data;
}
