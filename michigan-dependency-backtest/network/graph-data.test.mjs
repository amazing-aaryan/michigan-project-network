import { readFileSync } from "node:fs";
import { strict as assert } from "node:assert";
import { test } from "node:test";
import { checkedGraph, evidenceURL, mdotPhases, projectDependencies, projectRelationships } from "./graph-data.mjs";
import { countyProjectURL } from "./forecast-data.mjs";

const graph = () => JSON.parse(readFileSync(new URL("./reviewed-relationships.json", import.meta.url)));

test("reviewed source evidence has stable direction and valid links", () => {
  const data = checkedGraph(graph());
  assert.equal(data.relationships.length, 3);
  assert.equal(data.relationships[0].from, "elbel");
  assert.equal(data.relationships[0].to, "wolverine");
  assert.match(evidenceURL(data.relationships[0].source), /#page=1$/);
});

test("incomplete, unsafe and duplicate edges fail closed", () => {
  for (const change of [
    data => { delete data.relationships[0].review; },
    data => { data.relationships[0].to = "unregistered"; },
    data => { data.relationships[0].source.url = "javascript:alert(1)"; },
    data => { data.relationships.push(data.relationships[0]); },
  ]) {
    const data = graph();
    change(data);
    assert.throws(() => checkedGraph(data));
  }
});

test("reviewed project links require the same agency and exact project identity", () => {
  const data = checkedGraph(graph());
  const reviewed = data.projects.find(project => project.id === "P00012150");
  const row = { id: "forecast-1", reference: reviewed.id, buyer: reviewed.buyer, sources: [] };
  assert.equal(projectRelationships(row, data).edges.length, 1);
  assert.equal(projectRelationships({ ...row, buyer: "Another buyer" }, data).edges.length, 0);
  assert.equal(projectRelationships({ ...row, reference: "Another project" }, data).edges.length, 0);
});

test("project dependencies link in both directions and retain the same source", () => {
  const data = checkedGraph(graph());
  const incoming = projectDependencies({ id: "housing-complex", agency: "University of Michigan", sources: [] }, data);
  const outgoing = projectDependencies({ id: "sewer-part-a", buyer: "City of Ann Arbor", sources: [] }, data);
  assert.deepEqual(incoming.map(link => [link.direction, link.related.id]), [["Depends on", "sewer-part-a"]]);
  assert.deepEqual(outgoing.map(link => [link.direction, link.related.id]), [["Supports", "housing-complex"]]);
  assert.equal(incoming[0].source, outgoing[0].source);
  assert.deepEqual(projectDependencies({ id: "housing-complex", buyer: "Another buyer", sources: [] }, data), []);
});

test("county dependency links deduplicate a ranked handoff and keep its original record", () => {
  const url = "https://engage.zencity.io/muskegon-mi/en-US/projects/new-park/updates/medc-grant-extended-for-waterfront-park";
  const id = "muskegon-third-street-wharf-design";
  const source = { url, passage: "put the project out to bid in April 2027" };
  const additional = { source: id, url: "https://muskegon-mi.gov/design", label: "Design record", quote: "Updated design" };
  const row = { buyer: "City of Muskegon", reference: "Third Street Wharf", sources: [source],
    dependency_ranking: { edges: [
      { source: id, url, label: "Design to rebid", quote: "prepare the plans and documents" },
      additional,
      additional,
      { source: "invalid", url: "javascript:alert(1)", label: "Untrusted", quote: "Do not display" },
    ] } };
  const links = projectDependencies(row);
  assert.equal(links.length, 1);
  assert.equal(links[0].related.id, id);
  assert.equal(links[0].package, true);
  assert.equal(links[0].source, source);
  assert.deepEqual(links[0].additionalEvidence, [{ quote: additional.quote, source: additional }]);
  assert.equal(countyProjectURL("26121", "wharf", id), "/?county=26121&project=wharf&related=" + id);
});

test("MDOT phase rows match the exact job and cannot silently truncate", () => {
  const row = { JOBNET_ID: 123456, PHASE_TYPE_ABBRV: "ROW", STIP_FSCL_YR: 2026, PHASE_STATUS: "Active" };
  const response = { features: [{ attributes: row }, { attributes: row }] };
  assert.deepEqual(mdotPhases(response, "JobNet 123456"), ["Right of way · FY 2026 · Active"]);
  assert.throws(() => mdotPhases(response, "JobNet 654321"));
  assert.throws(() => mdotPhases({ ...response, exceededTransferLimit: true }, "JobNet 123456"));
});
