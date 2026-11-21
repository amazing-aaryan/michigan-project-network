import { readFileSync } from "node:fs";
import { strict as assert } from "node:assert";
import { test } from "node:test";
import { checkedGraph, evidenceURL } from "./graph-data.mjs";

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
