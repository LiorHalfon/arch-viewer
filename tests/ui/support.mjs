// Shared fixtures for the UI's Node tests: the vendored Graphviz build and a small view.
import { createRequire } from "node:module";

const require = createRequire(import.meta.url);
const Viz = require("../../src/archview/ui/vendor/viz-global.js");

let instance = null;
export async function loadViz() {
  instance ??= await Viz.instance();
  return instance;
}

// What render/dot.py's to_layout_dot writes for sampleView(): a package published inside
// a cluster (ADR 0013) with its component in its row, a package above it, two main lines.
const SAMPLE_DOT = `digraph "t" {
  rankdir=TB; newrank=true; splines=true; nodesep=0.5; ranksep=0.5;
  node [shape=box style="rounded,filled" fontname="Helvetica" fillcolor="#e2ecf7" color="#7890a0"];
  edge [color="#556677" fontname="Helvetica" fontsize=9];
  { rank=same; "app" }
  { rank=same; "core" "core.api" }
  "app" [label="app\\n(2 modules)" shape=component style="filled" class="package"];
  subgraph "cluster_core" {
    style="rounded"; color="#7890a0"; labelloc=b; label="";
  "core" [label="core ⟲\\n(3 modules)" fontcolor="red" shape=component style="filled" class="package tangled zone-pain"];
  "core.api" [label="api" fillcolor="#f7f7f7" penwidth=2 fillcolor="#dcefd9" class="module abstract"];
  }
  "app" -> "core";
  "app" -> "core.api";
}
`;

export const node = (id, fields) => ({
  id, name: id.split(".").pop(), kind: "package", parent: null, module_count: 1, layer: 0,
  fan_in: 0, fan_out: 0, ca: 0, ce: 0, in_cycle: false, abstract: false, instability: 0.5, abstractness: 0,
  distance: 0.5, zone: "main_sequence", has_children: true, tangled: false, ...fields,
});

export const edge = (source, target, count, fields = {}) => ({
  source, target, count, in_cycle: false, against: false, main: true, abstract: false, type_checking: false, violation: false, imports: [], ...fields,
});

// A small view, shaped like /api/view.
export function sampleView() {
  return {
    root: "t",
    dot: SAMPLE_DOT,
    nodes: [
      node("app", { module_count: 2, fan_out: 2, instability: 1, zone: "main_sequence" }),
      node("core", { module_count: 3, layer: 1, fan_in: 1, tangled: true, instability: 0, zone: "pain" }),
      node("core.api", { kind: "module", parent: "core", layer: 1, fan_in: 1, abstract: true, has_children: false, instability: 0, abstractness: 1, distance: 0 }),
    ],
    edges: [edge("app", "core.api", 4, { abstract: true }), edge("app", "core", 1)],
    cycles: [],
  };
}
