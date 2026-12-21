import assert from "node:assert/strict";
import { test } from "node:test";

import { LIGHT } from "../../src/archview/ui/colour.js";
import { drawSvg, edgeWidth } from "../../src/archview/ui/draw.js";
import { edgeKey, layoutView } from "../../src/archview/ui/layout.js";
import { loadViz, sampleView } from "./support.mjs";

const sample = async () => {
  const view = sampleView();
  return { view, layout: layoutView(await loadViz(), view) };
};
const count = (text, needle) => text.split(needle).length - 1;
const group = (svg, attrs) => {
  const start = svg.indexOf(attrs);
  return svg.slice(start, svg.indexOf("</g>", start));
};

test("one node group per box, with its id and classes", async () => {
  const { view, layout } = await sample();
  const svg = drawSvg(view, layout);
  assert.equal(count(svg, 'class="node '), 3);
  assert.ok(svg.includes('data-id="core.api"'));
  assert.ok(svg.includes('class="node module abstract"'));
  assert.ok(svg.includes('class="node package tangled zone-pain"'));
  assert.ok(svg.includes('class="node package" data-id="app"'));
});

test("one edge group per edge, hit path under the line", async () => {
  const { view, layout } = await sample();
  const svg = drawSvg(view, layout);
  assert.equal(count(svg, 'class="edge'), 2);
  const g = group(svg, 'data-source="app" data-target="core"');
  assert.ok(g.length > 0);
  assert.ok(g.indexOf('class="hit"') < g.indexOf('class="line"'));
  assert.ok(g.includes('class="arrow"') && g.includes('class="count"'));
});

test("an abstract edge gets a hollow arrow class", async () => {
  const { view, layout } = await sample();
  const svg = drawSvg(view, layout);
  assert.ok(svg.includes('<g class="edge abstract" data-source="app" data-target="core.api"'));
});

test("package labels carry the module count and the tangle mark", async () => {
  const { view, layout } = await sample();
  const svg = drawSvg(view, layout);
  assert.ok(svg.includes(">core ⟲</text>"));
  assert.ok(svg.includes(">(3 modules)</text>"));
  assert.ok(svg.includes(">api</text>"));
  assert.ok(!svg.includes("(1 module)"));
});

test("a view with no edges draws its boxes only", async () => {
  const { view, layout } = await sample();
  const svg = drawSvg({ ...view, edges: [] }, { ...layout, routes: {} });
  assert.equal(count(svg, 'class="edge'), 0);
  assert.equal(count(svg, 'class="node '), 3);
});

const near = (a, b, tol) => assert.ok(Math.abs(a - b) <= tol, `${a} is not within ${tol} of ${b}`);

test("a line's width grows with its import count, up to 6", () => {
  assert.equal(edgeWidth(1), 1);
  near(edgeWidth(10), 2.85, 0.01);
  near(edgeWidth(94), 4.64, 0.01);
  assert.equal(edgeWidth(1e6), 6);
});

test("lines against the flow and rule-break lines are at least 2 wide", () => {
  assert.equal(edgeWidth(1, { against: true }), 2);
  assert.equal(edgeWidth(1, { violation: true }), 2);
  near(edgeWidth(94, { against: true }), 4.64, 0.01);
});

const PAIR = 'data-source="app" data-target="core"';
const lineColour = (svg) => group(svg, PAIR).match(/class="line"[^>]*? stroke="(#\w+)"/)[1];

test("a line in a tangle that does not go up is plain: no against class, plain colour, 1 wide", async () => {
  const { view, layout } = await sample();
  const plain = lineColour(drawSvg(view, layout, { mode: "export" }));
  view.edges[1].in_cycle = true;
  const svg = drawSvg(view, layout, { weighted: true });
  assert.ok(svg.includes('class="edge cycle"') && !svg.includes("against"));
  assert.ok(group(svg, PAIR).includes('stroke-width="1.00"'));
  assert.equal(lineColour(drawSvg(view, layout, { mode: "export" })), plain);
});

test("a line against the flow is red, on the page and in an export, and at least 2 wide", async () => {
  const { view, layout } = await sample();
  view.edges[1].in_cycle = true;
  view.edges[1].against = true;
  const svg = drawSvg(view, layout, { weighted: true });
  assert.ok(svg.includes('class="edge cycle against"') && group(svg, PAIR).includes('stroke-width="2.00"'));
  assert.equal(lineColour(drawSvg(view, layout, { mode: "export" })), LIGHT["--danger"]);
});

// On the page the stylesheet says it: the rule-break colours come last (stylesheet.test.mjs).
test("a line that goes up and breaks a rule is exported in the rule's colour, as on the page", async () => {
  const { view, layout } = await sample();
  Object.assign(view.edges[1], { in_cycle: true, against: true, violation: true });
  const line = group(drawSvg(view, layout, { mode: "export" }), PAIR);
  assert.equal(line.match(/class="line"[^>]*? stroke="(#\w+)"/)[1], LIGHT["--violation"]);
  assert.ok(line.includes('stroke-dasharray="6 4"'));
  assert.ok(line.includes(`<polygon class="arrow"`) && !line.includes(LIGHT["--danger"]));
  assert.equal(line.match(/class="count"[^>]*? fill="(#\w+)"/)[1], LIGHT["--violation"]);
});

test("a planned line in a tangle is purple, and red only when it goes up", async () => {
  const { view, layout } = await planned();
  view.edges[1].in_cycle = true;
  assert.equal(lineColour(drawSvg(view, layout, { mode: "export" })), LIGHT["--planned"]);
  view.edges[1].against = true;
  assert.equal(lineColour(drawSvg(view, layout, { mode: "export" })), LIGHT["--danger"]);
});

test("a weighted drawing writes each line's width", async () => {
  const { view, layout } = await sample();
  const svg = drawSvg(view, layout, { weighted: true });
  assert.ok(group(svg, 'data-target="core.api"').includes('class="line" d="') && group(svg, 'data-target="core.api"').includes('stroke-width="2.11"'));
  assert.ok(group(svg, 'data-source="app" data-target="core"').includes('stroke-width="1.00"'));
  assert.ok(!drawSvg(view, layout).includes("stroke-width"));
});

test("an export stands alone: light colours written in, no stylesheet needed", async () => {
  const { view, layout } = await sample();
  for (const scheme of ["role", "instability", "zone", "none"]) {
    const svg = drawSvg(view, layout, { mode: "export", scheme, weighted: true });
    assert.ok(svg.startsWith('<svg xmlns="http://www.w3.org/2000/svg"'), scheme);
    assert.ok(!svg.includes("var("), `${scheme} export still uses a CSS variable`);
    assert.match(svg, /<svg [^>]*width="[\d.]+" height="[\d.]+"/);
    assert.ok(svg.includes('fill="#ffffff"'), "white background");
    assert.ok(!svg.includes('class="hit"'), "no hit paths");
  }
});

test("an export carries the scheme's legend, except under None", async () => {
  const { view, layout } = await sample();
  assert.ok(drawSvg(view, layout, { mode: "export", scheme: "role" }).includes(">entry point</text>"));
  assert.ok(!drawSvg(view, layout, { mode: "export", scheme: "role" }).includes(">on its own</text>"), "a class with no boxes is left out");
  assert.ok(!drawSvg(view, layout, { mode: "export", scheme: "none" }).includes('class="legend"'));
});

test("a weighted export keeps the line widths", async () => {
  const { view, layout } = await sample();
  const svg = drawSvg(view, layout, { mode: "export", weighted: true });
  assert.ok(group(svg, 'data-target="core.api"').includes('stroke-width="2.11"'));
});

test("a red cycle name on a scheme fill gets a halo to be read against", async () => {
  const { view, layout } = await sample();
  view.nodes[0].in_cycle = true;  // app: an entry point, so a blue fill under Role
  const name = (svg) => {
    const g = group(svg, 'data-id="app"');
    return g.slice(g.indexOf('<text class="name"'), g.indexOf(">", g.indexOf('<text class="name"')));
  };
  assert.ok(name(drawSvg(view, layout, { scheme: "role" })).includes("stroke:#ffffff"), "screen: white halo behind light-theme red");
  assert.ok(name(drawSvg(view, layout, { scheme: "role", palette: { "--danger": "#ff6b6b" } })).includes("stroke:#1d232b"), "screen: dark halo behind dark-theme red");
  const exported = name(drawSvg(view, layout, { scheme: "role", mode: "export" }));
  assert.ok(exported.includes('stroke="#ffffff"') && exported.includes('paint-order="stroke"'));
  assert.ok(!name(drawSvg(view, layout, { scheme: "none" })).includes("stroke"), "no halo on today's pale fills");
});

test("boxes carry no title, since the hover card replaces it", async () => {
  const { view, layout } = await sample();
  assert.ok(!group(drawSvg(view, layout), 'data-id="app"').includes("<title>"));
});

test("each box and line carries a readable label for whoever selects it", async () => {
  const { view, layout } = await sample();
  const svg = drawSvg(view, layout);
  const app = group(svg, 'data-id="app"');
  assert.ok(app.includes('data-kind="package" role="img" aria-label="app (package app, 2 modules): imports 2 components here (5 imports); nothing here imports it."'));
  const line = group(svg, 'data-source="app" data-target="core.api"');
  assert.ok(line.includes('data-count="4" data-status="abstract" role="img" aria-label="app imports api: 4 imports, to an abstraction (app → core.api)"'));
  assert.ok(!group(svg, 'data-source="app" data-target="core"').includes("data-status"));
});

test("a line has no title on screen, where its hover card replaces it, but keeps it in an export", async () => {
  const { view, layout } = await sample();
  const pair = 'data-source="app" data-target="core.api"';
  assert.ok(!group(drawSvg(view, layout), pair).includes("<title>"));
  assert.ok(group(drawSvg(view, layout, { mode: "export" }), pair).includes("<title>app imports api: 4 imports, to an abstraction (app → core.api)</title>"));
});

test("ids with quotes and slashes are escaped", () => {
  const id = 'src/@types/a"b.ts';
  const view = { root: "src", nodes: [{ ...sampleView().nodes[2], id, name: 'a"b.ts', parent: null }], edges: [], cycles: [] };
  const layout = { w: 100, h: 50, nodes: { [id]: { x: 50, y: 25, w: 60, h: 30 } }, clusters: [], routes: {} };
  const svg = drawSvg(view, layout);
  assert.ok(svg.includes('data-id="src/@types/a&quot;b.ts"'));
  assert.ok(!svg.includes('a"b'));
});

// A plan (ADR 0025): the sample with app planned, app -> core planned, app -> core.api going.
const planned = async () => {
  const { view, layout } = await sample();
  view.nodes[0].planned = true;
  view.edges[1].planned = true;
  view.edges[0].removing = true;
  return { view, layout };
};

test("what a plan adds carries data-plan=add and the planned class", async () => {
  const { view, layout } = await planned();
  const svg = drawSvg(view, layout);
  assert.ok(svg.includes('class="node package planned" data-id="app" data-kind="package" data-plan="add"'));
  const g = group(svg, 'data-source="app" data-target="core"');
  assert.ok(g.includes('data-plan="add"') && g.includes("will be added"));
  assert.ok(svg.slice(0, svg.indexOf('data-source="app" data-target="core"')).includes('class="edge planned"'));
});

test("a line the plan removes carries data-plan=remove and is struck through", async () => {
  const { view, layout } = await planned();
  const svg = drawSvg(view, layout);
  const g = group(svg, 'data-source="app" data-target="core.api"');
  assert.ok(g.includes('data-plan="remove"') && g.includes("will be removed"));
  assert.ok(g.includes('class="strike"'));
  assert.equal(count(svg, 'data-plan="remove"'), 1);
});

test("an export paints the plan purple and the removal grey, without the stylesheet", async () => {
  const { view, layout } = await planned();
  const svg = drawSvg(view, layout, { mode: "export", weighted: true });
  const box = group(svg, 'data-id="app"');
  assert.ok(box.includes('stroke="#7048e8"') && box.includes('stroke-dasharray="5 4"'));
  const line = group(svg, 'data-source="app" data-target="core"');
  assert.ok(line.includes('stroke="#7048e8" stroke-dasharray="6 4"'));
  const gone = group(svg, 'data-source="app" data-target="core.api"');
  assert.ok(gone.includes('stroke="#a8b1bc"') && gone.includes('text-decoration="line-through"'));
});

test("a planned line that breaks a rule keeps the rule's colour", async () => {
  const { view, layout } = await planned();
  view.edges[1].violation = true;
  const svg = drawSvg(view, layout, { mode: "export" });
  const line = group(svg, 'data-source="app" data-target="core"');
  assert.ok(line.includes('stroke="#d9480f"') && !line.includes('stroke="#7048e8"'));
});

test("a view without a plan has no data-plan anywhere", async () => {
  const { view, layout } = await sample();
  assert.ok(!drawSvg(view, layout).includes("data-plan"));
});

test("an export draws third-party boxes as dashed outlines, under every scheme", async () => {
  const { view, layout } = await sample();
  Object.assign(view.nodes[2], { kind: "external", abstract: false });
  for (const scheme of ["none", "role", "zone"]) {
    const g = group(drawSvg(view, layout, { mode: "export", scheme }), 'data-id="core.api"');
    assert.ok(g.includes('fill="none" stroke="#9aa6b4" stroke-width="1" stroke-dasharray="4 3"'), scheme);
    assert.ok(g.includes('fill="#5f6b7a" font-size="14">api</text>'), scheme);
  }
});

test("an export colours a line by what is wrong with it", async () => {
  const { view, layout } = await sample();
  const painted = (fields) => {
    const edges = [{ ...view.edges[1], ...fields }];
    return group(drawSvg({ ...view, edges }, layout, { mode: "export" }), 'data-source="app" data-target="core"');
  };
  const line = (fields) => painted(fields).match(/class="line" d="[^"]*" stroke-width="1.00" fill="none" (.*?)\/>/)[1];
  assert.equal(line({}), 'stroke="#6b7785"');
  assert.equal(line({ type_checking: true }), 'stroke="#6b7785" stroke-dasharray="2 3"');
  assert.equal(line({ in_cycle: true }), 'stroke="#6b7785"');
  assert.equal(line({ in_cycle: true, planned: true }), 'stroke="#7048e8" stroke-dasharray="6 4"');
  assert.equal(line({ against: true }), 'stroke="#c62828"');
  assert.equal(line({ against: true, planned: true }), 'stroke="#c62828"');
  assert.equal(line({ against: true, violation: true }), 'stroke="#d9480f" stroke-dasharray="6 4"');
  assert.equal(line({ violation: true, type_checking: true }), 'stroke="#d9480f" stroke-dasharray="6 4"');
  assert.match(painted({ against: true }), /fill="#c62828" font-size="10" stroke=/);
  assert.match(painted({ in_cycle: true }), /fill="#5f6b7a" font-size="10" stroke=/);
  assert.match(painted({ violation: true }), /fill="#d9480f" font-size="10" font-weight="600" stroke=/);
  assert.match(painted({ abstract: true }), /class="arrow" points="[^"]*" fill="#ffffff" stroke="#6b7785"/);
});

test("a type-checking line is dotted on screen, unless it breaks a rule", async () => {
  const { view, layout } = await sample();
  const cls = (fields) => drawSvg({ ...view, edges: [{ ...view.edges[1], ...fields }] }, layout).match(/<g class="(edge[^"]*)"/)[1];
  assert.equal(cls({ type_checking: true }), "edge typing");
  assert.equal(cls({ type_checking: true, violation: true, in_cycle: true }), "edge cycle violation");
  assert.equal(cls({ type_checking: true, in_cycle: true, against: true }), "edge cycle against typing");
  assert.equal(cls({ type_checking: true, violation: true, in_cycle: true, abstract: true, removing: true }), "edge abstract removing");
});

test("a package of one module says so, and a box or a line without a place is left out", async () => {
  const { view, layout } = await sample();
  view.nodes[0].module_count = 1;
  delete layout.nodes.core;
  delete layout.routes["app>core"];
  const svg = drawSvg(view, layout);
  assert.ok(svg.includes(">(1 module)</text>"));
  assert.deepEqual([count(svg, 'class="node '), count(svg, 'class="edge')], [2, 1]);
});

test("a line Graphviz gave no label or tip is drawn without a count or an arrow", async () => {
  const { view, layout } = await sample();
  const edges = [{ ...view.edges[1], removing: true }];
  const bare = (points) => group(drawSvg({ ...view, edges }, layout, { routes: { "app>core": { points, tip: null, label: null } } }), 'data-source="app"');
  assert.match(bare([[0, 0], [1, 1], [2, 2], [3, 3]]), /class="line" d="M0,0C1,1 2,2 3,3"/);
  for (const part of ["count", "arrow", "strike"]) assert.ok(!bare([]).includes(`class="${part}"`), part);
});

test("a line to a box outside the view is named by its short name", async () => {
  const { view, layout } = await sample();
  const edges = [{ ...view.edges[1], target: "t.gone" }];
  const svg = drawSvg({ ...view, project: "t", separator: ".", edges }, layout, { routes: { "app>t.gone": layout.routes["app>core"] } });
  assert.ok(svg.includes("app imports gone: 1 import"));
});

test("an exported name in a cycle stays red, with a halo on a scheme's fill only", async () => {
  const { view, layout } = await sample();
  view.nodes[0].in_cycle = true;
  const name = (scheme) => group(drawSvg(view, layout, { mode: "export", scheme }), 'data-id="app"').match(/class="name"[^>]*text-anchor="middle"( [^>]*)>/)[1];
  assert.equal(name("none"), ' fill="#c62828" font-size="14" font-weight="600"');
  assert.equal(name("role"), ' fill="#c62828" font-size="14" font-weight="600" stroke="#ffffff" stroke-width="3" stroke-linejoin="round" paint-order="stroke"');
});

// Lines hidden until asked for: on screen a class, so a focus can bring them back; in an
// export, which has no stylesheet, they are left out.
const API = 'data-source="app" data-target="core.api"';
const QUIET = new Set([edgeKey("app", "core.api")]);

test("a quiet line is in the page but not in an export", async () => {
  const { view, layout } = await sample();
  const svg = drawSvg(view, layout, { quiet: QUIET });
  assert.ok(svg.includes(`<g class="edge abstract quiet" ${API}`));
  assert.ok(svg.includes(`<g class="edge" ${PAIR}`));
  assert.ok(group(svg, API).includes('data-count="4"') && group(svg, API).includes('aria-label="app imports api: 4 imports'));
  const file = drawSvg(view, layout, { quiet: QUIET, mode: "export" });
  assert.equal(count(file, '<g class="edge'), 1);
  assert.ok(file.includes(PAIR) && !file.includes(API) && !file.includes("quiet"));
});

test("the open line keeps its mark when drawn again", async () => {
  const { view, layout } = await sample();
  const open = edgeKey("app", "core.api");
  assert.ok(drawSvg(view, layout, { quiet: QUIET, open }).includes(`<g class="edge abstract quiet selected" ${API}`));
  const svg = drawSvg(view, layout, { open });
  assert.ok(svg.includes(`<g class="edge abstract selected" ${API}`) && count(svg, "selected") === 1);
  assert.ok(!drawSvg(view, layout, { open: edgeKey("core", "app") }).includes("selected"), "no such line in this view");
  assert.ok(!drawSvg(view, layout, { open, mode: "export" }).includes("selected"));
});

const NOTE = /<text class="note" x="([\d.-]+)" y="([\d.-]+)" fill="(#\w+)" font-size="11">([^<]*)<\/text>/;

test("an export says how many lines it leaves out", async () => {
  const { view, layout } = await sample();
  const size = (svg) => svg.match(/viewBox="([\d.-]+) ([\d.-]+) ([\d.]+) ([\d.]+)"/).slice(1).map(Number);
  for (const scheme of ["role", "none"]) {
    const plain = drawSvg(view, layout, { mode: "export", scheme });
    const svg = drawSvg(view, layout, { mode: "export", scheme, quiet: QUIET });
    const [, , y, fill, words] = svg.match(NOTE);
    assert.equal(words, "1 of 2 dependencies not drawn");
    assert.equal(fill, LIGHT["--muted"]);
    assert.ok(Number(y) > layout.h, `${scheme}: under the drawing`);
    const [, top, , height] = size(svg);
    assert.ok(Number(y) < top + height && height > size(plain)[3], `${scheme}: the picture grows to hold it`);
    const legend = svg.match(/<g class="legend"><text x="[\d.-]+" y="([\d.-]+)"/);
    if (scheme === "role") assert.ok(Number(legend[1]) >= Number(y) + 14, "above the colour legend, not over it");
    assert.ok(!NOTE.test(plain), "nothing is said when every line is drawn");
  }
  assert.ok(!drawSvg(view, layout, { mode: "export", quiet: new Set() }).includes("not drawn"));
  assert.ok(!drawSvg(view, layout, { quiet: QUIET }).includes("not drawn"), "on screen the header says it");
});
