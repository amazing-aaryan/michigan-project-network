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
