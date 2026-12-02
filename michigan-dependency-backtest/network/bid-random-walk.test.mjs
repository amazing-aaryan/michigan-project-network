import assert from "node:assert/strict";
import test from "node:test";
import { comparableProjects, createBidWalk } from "./bid-random-walk.mjs";

test("scope comparisons use the selected project and exclude other industries", () => {
  const road = { id: "road", title: "River road bridge", sector: "Roads" };
  const roads = [road,
    { id: "road-b", title: "River road bridge rehabilitation", sector: "Roads" },
    { id: "road-c", title: "Riverview intersection paving", sector: "Roads" },
    { id: "trail", title: "River road bridge", sector: "Parks" }];
  assert.deepEqual(comparableProjects(road, roads).map(row => row.id), ["road-b"]);
  assert.deepEqual(comparableProjects(roads[3], roads), []);
});

test("combines both walk orders and carries inferred links into the next round", () => {
  const walk = createBidWalk();
  const northBefore = walk.scores().find(score => score.project === 4);
  const west = walk.step();
  assert.equal(west.project, 1);
  assert.ok(west.yes.paths.buyer.length && west.yes.paths.project.length && west.no.paths.project.length);
  assert.equal(west.probability, west.yes.total / (west.yes.total + west.no.total));

  const north = walk.step();
  assert.equal(north.project, 4);
  assert.ok(north.yes.paths.project.some(({ link }) => link.project === west.project && link.predicted));
  assert.notEqual(north.probability, northBefore.probability);
  assert.equal(walk.step(), null);
});

test("infers a no-bid link when only a buyer-side no-bid path has support", () => {
  const walk = createBidWalk({
    buyers: [{ jointProjects: ["shared"] }, { jointProjects: ["shared"] }],
    projects: [{ text: "bridge" }],
    observed: [{ buyer: 1, project: 0, bid: false }],
    candidates: [{ buyer: 0, project: 0 }],
  });
  const step = walk.step();
  assert.equal(step.probability, 0);
  assert.equal(step.yes.total, 0);
  // Two equally weighted buyers alternate, so off-diagonal relevance is .5 * .85 / (1 + .85).
  assert.ok(Math.abs(step.no.total - (6 / 7) * .5 * .85 / 1.85) < 1e-11);
  assert.equal(walk.step(), null);
});

test("preserves unsupported candidates as unknown", () => {
  const walk = createBidWalk({
    buyers: [{ jointProjects: [] }],
    projects: [{ text: "bridge" }],
    observed: [],
    candidates: [{ buyer: 0, project: 0 }],
  });
  assert.equal(walk.next(), undefined);
  assert.equal(walk.step(), null);
  assert.equal(walk.scores()[0].probability, null);
});
