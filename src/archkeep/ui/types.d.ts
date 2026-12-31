// What the server sends the viewer, and the two libraries index.html loads before it.
//
// Types only: no page loads this file, and nothing builds the viewer (ADR 0043). tsc reads
// it to check the viewer's JavaScript, whose JSDoc names these types, and to check the
// server's answers for examples/shop in tests/golden against them. A field renamed on the
// Python side fails `npm run typecheck:js` until this file says the same.
//
// Each shape names the Python that builds it.

export type Kind = "package" | "module" | "external";
export type Zone = "main_sequence" | "pain" | "useless" | "unmeasured" | "isolated" | "external";

/** Two components, a plan's import or removal, or an allowance nothing uses. */
export interface Pair {
  from: string;
  to: string;
}

/** model/graph.py's ExtractionWarning: what the extractor could not read. */
export interface Warning {
  kind: string;
  module: string;
  file: string;
  line: number;
  text: string;
  target: string | null;
}

/** model/graph.py's Import, as the check report gives it. */
export interface ModelImport {
  importer: string;
  imported: string;
  file: string;
  line: number;
  text: string;
  type_checking: boolean;
  lazy: boolean;
  resolved: string | null;
}

/** An import behind a line or in a file's source, with what server/state.py marks on it. */
export interface Import extends ModelImport {
  violation: boolean;
  planned?: true;
  removing?: true;
}

/** model/plan.py's not_built(): what a plan has that the code does not yet. */
export interface PlanSummary {
  plan: string;
  components: string[];
  imports: Pair[];
  removes: Pair[];
}

/** /api/project: server/state.py's summary(). A workspace has no one language. */
export interface ProjectSummary {
  project: string;
  repo: string;
  language: string | null;
  separator: string | null;
  rules: string | null;
  rules_error: string | null;
  modules: number;
  imports: number;
  generation: number;
  watching: boolean;
  error: string | null;
  failing: number;
  warnings: Warning[];
  workspace: boolean;
  packages?: string[];
  plan?: PlanSummary;
}

/** One box: model/view.py's ViewNode, with server/state.py's marks. */
export interface ViewNode {
  id: string;
  name: string;
  kind: Kind;
  module_count: number;
  layer: number;
  in_cycle: boolean;
  fan_in: number;
  fan_out: number;
  ca: number;
  ce: number;
  abstract: boolean;
  abstractness: number | null;
  instability: number | null;
  distance: number | null;
  zone: Zone;
  parent: string | null;
  has_children: boolean;
  tangled: boolean;
  planned?: true;
  note?: string;
}

/** A rule the imports behind a line break: rules/overlay.py's line_rules(). */
export interface LineRule {
  rule: string;
  reason: string | null;
  from?: string;
  to?: string;
  chain?: string[];
}

/** One line: model/view.py's ViewEdge, with server/state.py's marks. */
export interface ViewEdge {
  source: string;
  target: string;
  count: number;
  in_cycle: boolean;
  against: boolean;
  main: boolean;
  abstract: boolean;
  type_checking: boolean;
  imports: Import[];
  violation: boolean;
  rules: LineRule[];
  planned?: true;
  removing?: true;
}

/** /api/view: model/serialize.py's view_to_dict() and server/state.py's _draw(). */
export interface View {
  root: string;
  nodes: ViewNode[];
  edges: ViewEdge[];
  cycles: string[][];
  parent: string | null;
  dot: string;
  project: string;
  separator: string;
  language: string | null;
  threshold: number;
}

/** A package or module in the file drawer: server/state.py's tree(). */
export interface TreeItem {
  id: string;
  name: string;
  kind: Kind;
  abstract: boolean;
  tangled: boolean;
  children: TreeItem[];
  planned?: true;
}

/** /api/tree: the root's item, and the package above it. */
export interface Tree extends TreeItem {
  parent: string | null;
}

/** /api/source: server/state.py's source(). */
export interface Source {
  module: string;
  file: string;
  abstract: boolean;
  /** null in a saved map that keeps no text; api.js's sourceText() then fetches it. */
  text: string | null;
  imports: Import[];
  warnings: Warning[];
}

/** A source whose text is there: the answer had it, or sourceText() fetched it. */
export interface ReadSource extends Source {
  text: string;
}

/** model/metrics.py's Metrics. */
export interface Metrics {
  ca: number;
  ce: number;
  instability: number | null;
  abstractness: number | null;
  distance: number | null;
  zone: Zone;
}

export type ProblemKind =
  | "not_allowed"
  | "forbidden"
  | "undeclared"
  | "cycle"
  | "zone"
  | "outside"
  | "private"
  | "undeclared_externals";

/** render/check.py's _problem_dict(). `chains` only for a rule with `indirect = true`. */
export interface Problem {
  kind: ProblemKind;
  rule: string;
  from: string | null;
  to: string | null;
  components: string[];
  count: number;
  fails: boolean;
  baselined: number;
  reason: string | null;
  hint: string;
  imports: ModelImport[];
  chains?: ModelImport[][];
}

/** rules/report.py's Notice: a warning of `archkeep check`. */
export interface Notice {
  kind: string;
  message: string;
}

/** /api/check for one project: render/check.py's report_to_dict(). */
export interface Report {
  project: string;
  ok: boolean;
  components: string[];
  problems: Problem[];
  warnings: Notice[];
  metrics: Record<string, Metrics>;
  unused_allowances: Pair[];
  scopes: (Report & { rules: string })[];
  planned_not_built?: PlanSummary;
}

/** /api/check at a workspace's top: render/workspace.py's workspace_to_dict(). */
export interface WorkspaceReport {
  workspace: string;
  ok: boolean;
  packages: (Report & { package: string })[];
  between: Report;
}

/** snapshot.json on the static site: server/snapshot.py's write_site(). */
export interface Snapshot {
  about: string | null;
  answers: Record<string, unknown>;
  /** The note's title, and whether it opens with the page; the demo leaves both out. */
  about_title?: string;
  about_open?: boolean;
  /** Where a file's text is read from when an answer has none: a URL ending in "/". */
  raw?: string;
}

/**
 * The part of Graphviz's `json` format that layout.js reads: the drawing's bounding box,
 * its boxes and clusters, and its lines. Every number in it is text.
 */
export interface GraphvizJSON {
  bb: string;
  objects?: GraphvizObject[];
  edges?: GraphvizEdge[];
}

/**
 * A box, with its centre in points and its size in inches, or a subgraph, with its frame
 * when Graphviz drew one and the `_gvid`s of its boxes.
 */
export interface GraphvizObject {
  _gvid: number;
  name: string;
  pos?: string;
  width?: string;
  height?: string;
  bb?: string;
  nodes?: number[];
}

/** A line from the box with `_gvid` `tail` to the one with `head`, and its spline. */
export interface GraphvizEdge {
  tail: number;
  head: number;
  pos: string;
}

/** The part of @viz-js/viz (vendor/viz-global.js) the viewer uses. */
export interface VizInstance {
  renderJSON(dot: string): GraphvizJSON;
  render(
    dot: string,
    options: { engine: string; format: string },
  ): { status: "success" | "failure"; output: string; errors: { message: string }[] };
}

/** The part of highlight.js (vendor/highlight.min.js) the viewer uses. */
export interface Highlighter {
  getLanguage(name: string): object | undefined;
  highlight(code: string, options: { language: string; ignoreIllegals: boolean }): { value: string };
}

declare global {
  const Viz: { instance(): Promise<VizInstance> };
  // Missing when the vendored script did not load; the viewer then shows plain text.
  var hljs: Highlighter | undefined;
}
