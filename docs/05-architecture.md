# Architecture

How archview is built. It follows Bob's advice (43:52): don't port his Clojure tools, build the equivalent for our stack, using the best existing pieces.

## 1. Architecture of the tool (one core, several faces)

```
archview/
  extract/
    extractor.py     # what an extractor is: takes a Source, returns an Extraction (ADR 0047)
    registry.py      # which extractor reads which language
    discover.py      # which top-level packages a Python repo has, and which one a folder is in (ADR 0034)
    import_graph.py  # the only caller of grimp: tells it where each package is, words its errors
    readable.py      # leaves out the files grimp cannot read, with a stand-in for their package (ADR 0034)
    python.py        # grimp -> the model: modules, package tree, imports with file:line
    facts.py         # one `ast` pass per file: TYPE_CHECKING, lazy and dynamic imports, definitions
    definitions.py   # which definitions count towards abstractness, in either language (ADR 0048)
    siblings.py      # imports between sibling packages in a workspace (ADR 0013)
    typescript.py    # the TypeScript compiler's report -> the same model (ADR 0010)
    errors.py        # ExtractionError: one sentence about code that cannot be read
  model/
    graph.py         # language-agnostic: a tree of nodes plus the imports between them
    language.py      # what archview knows about each language, as plain data (ADR 0047)
    index.py         # where things are in a model, built once, so a view reads only its own package
    view.py          # aggregation for one root: boxes, counted edges, layers, cycles
    cycles.py        # SCCs, cycle listing
    flow.py          # the main direction: which lines go up inside a tangle, which are main lines (ADR 0040)
    layers.py        # the row of each box: its depth along the lines that point down
    metrics.py       # Ca, Ce, I, A, D, zones (dependency-checker formulas)
    chains.py        # the shortest chains of imports from one place to another (ADR 0035)
    plan.py          # a plan (ADR 0025): read, validate, apply to the model as code plus plan
    filter.py, names.py, patterns.py, query.py, serialize.py
  rules/
    config.py        # the rules as plain data: what a rules file can say
    rules_file.py    # find, read and validate archview.toml / [tool.archview], with helpful errors
    components.py    # which component a module belongs to
    edges.py         # the imports grouped by component, less the exceptions
    check.py         # one project or nested scope against its rules -> a report
    refused.py       # rules that could never fire
    problems.py      # grouped imports vs rules -> problems; also between a workspace's packages
    indirect.py      # rules with `indirect = true`, along chains of imports (ADR 0035)
    notices.py       # what was not checked or does nothing (ADR 0014)
    report.py        # what a check found, as plain data for render/ and the overlay
    scopes.py        # nested rules files inside sub-packages (ADR 0016)
    init.py          # infer starter rules from the current graph
    baseline.py, overlay.py, qualified.py, why.py
    archview.toml    # what these modules may import from each other (ADR 0039)
  render/            # text, JSON, DOT and Mermaid output for the CLI and the server
  project.py         # open a repo: its rules, its package, the filtered model
  workspace.py       # several packages checked and drawn as one architecture (ADR 0012)
  cli.py             # archview serve | check | init | graph | metrics | why | deps | rdeps | cycles
  server/            # local FastAPI app: /api/view?root=..., /api/source?module=..., static UI
  ui/                # plain ES modules, no build step; Graphviz-WASM lays out, the UI draws the SVG
    types.d.ts       # what the server sends; tsc checks the modules against it, strict (ADRs 0043, 0044)
    app.js           # starts the viewer and wires the modules below (ADR 0027)
    view.js, toolbar.js, files.js, report.js, panel.js, diagram.js, stage.js,
    navigation.js, options.js, api.js, state.js     # the page, one responsibility each
    planpanel.js     # the Plan panel; its plan lives in the URL hash (plan.js)
    html-builders/   # what those say, as HTML made without the page: box.js, rules.js, source.js, ... (ADR 0041)
    draw.js, paint.js, layout.js, lines.js, colour.js, zoom.js, focus.js, keys.js, text.js, ...  # no DOM either
```

Rules of the house: only `extract` reads code, one extractor per language; what else differs between languages is data in `model/language.py`, and the rest of the code asks it for a fact instead of asking which language it is (ADR 0047, which also has the steps for adding a language and the few places that still name one); `cli`/`server`/`ui` are presentation. The repo commits its own `archview.toml` and `archview check` runs in its CI — the tool must pass its own checker (requirement N8).

## 2. Key technical choices

### Extraction: grimp
`grimp.build_graph(package, include_external_packages=False, exclude_type_checking_imports=<config>, cache_dir=<.archview_cache>)`. Walk `graph.modules`, `find_children`, `find_modules_directly_imported_by`, and `get_import_details` to build our own RawGraph. Abstractness needs a small extra pass over each module's AST (`typing.Protocol`, `abc.ABC`, `ABCMeta`, `@abstractmethod`, and what is data or an exception, ADR 0048) — Python's `ast` is enough since we already have file paths. Dynamic imports: a second cheap `ast` pass that flags `importlib.import_module(...)` / `__import__(...)` calls as warnings (or shell out to `ruff analyze graph --detect-string-imports` in a later version).

Requirement to satisfy before trusting it: the fixture package in `tests/fixtures/` covers relative imports, re-exports, function-level imports, `TYPE_CHECKING`, a dynamic import and a cycle, with golden JSON output.

### Model JSON (the interchange format)
Sketch (final schema to be written as a JSON Schema file in the repo):

```json
{
  "schema": 1, "language": "python", "project": "shop", "generated_at": "...",
  "nodes": [
    {"id": "shop.services", "parent": "shop", "kind": "package", "file": null,
     "definitions": 0, "abstractions": 0},
    {"id": "shop.services.pricing", "parent": "shop.services", "kind": "module",
     "file": "src/shop/services/pricing.py", "definitions": 4, "abstractions": 1}
  ],
  "imports": [
    {"importer": "shop.api.routes", "imported": "shop.services.pricing",
     "file": "src/shop/api/routes.py", "line": 12, "text": "from shop.services import pricing",
     "type_checking": false, "dynamic": false}
  ],
  "warnings": [{"kind": "dynamic_import", "file": "...", "line": 40, "text": "importlib.import_module(name)"}]
}
```

Everything else — views per root, aggregated edges with counts, cycles, layers, metrics, violations — is derived from this and can be cached alongside it. `archview graph --root X --json` returns the derived view for one root. In it, each line says whether it goes `against` the flow of its tangle and whether it is a `main` line (ADR 0040).

### Rules file: `archview.toml` (DC-style, agent-friendly)

```toml
[archview]
package = "shop"                     # top-level package to analyse
source_roots = ["src"]
exclude = ["**/tests/**", "**/migrations/**"]
type_checking_imports = "include"         # default (ADR 0014); "ignore" for runtime imports only
fail_on_violations = true
fail_on_cycles = true

[archview.allowed]                        # component -> components it may import
api      = ["services", "domain", "config"]
services = ["domain", "infra", "config"]
infra    = ["domain", "config"]
domain   = ["config"]
config   = []
tests    = "all"

[[archview.forbidden]]                    # optional, checked even if implied by allowed
from = "domain"
to = "infra"
# indirect = true                         # also when domain leads to infra through other code (ADR 0035)

[[archview.exceptions]]                   # module-level exemptions, always with a reason
importer = "shop.services.legacy_export"
imported = "shop.api.schemas"
reason = "to be removed in TT-123"

[archview.components]                     # optional explicit mapping when sub-packages are not the right unit
# "adapters" = ["shop.db.*", "shop.http_clients.*"]
```

A package below the project package may hold its own `archview.toml` with the rule keys only (`allowed`, `forbidden`, `layers`, ...), scoped to that package's children (ADR 0016).

Components default to the direct sub-packages of `package`. A component may always depend on itself. `archview init` writes the `allowed` table from the current graph (plus the two fail flags) so adoption is one command; the human then *removes* the edges that should not exist and the agents get failures until the code matches the design — exactly Bob's loop (27:44–28:06).

### Checker output (what an agent reads)

Text:
```
VIOLATION domain -> infra (3 imports) not allowed by [archview.allowed].domain
  src/shop/domain/pricing.py:4  from shop.infra.db import Session
  src/shop/domain/orders.py:9   from shop.infra.cache import cache
  hint: domain is higher-level than infra; invert the dependency (define a port/Protocol in domain,
        implement it in infra) or move the code that needs infra out of domain.
CYCLE services -> infra -> services (2 edges)
2 problems. exit 1
```
JSON: the same as a list of objects (`kind`, `rule`, `from`, `to`, `count`, `examples[]`, `hint`), stable ordering. No colours, no banners in JSON mode.

### Viewer: Graphviz-WASM first, ELK + React Flow if needed
The first viewer: `archview serve` starts a local FastAPI server (as import-linter does, with uvicorn) that serves `/api/view?root=` (derived view JSON incl. the layout as a DOT string) and `/api/source?module=`. The static page renders DOT with `@viz-js/viz` (vendored, MIT), wires click handlers on node ids (drill-down = fetch new view), keeps a breadcrumb stack with scroll positions, shows the cycles list under the diagram, and opens source in a side panel (`<pre>` + highlight.js is enough; CodeMirror 6 later). Layering: emit `{rank=same; ...}` per layer and `newrank=true`, colour red only the edges that go up inside a tangle (ADR 0040), package nodes as UML component shapes (Graphviz `shape=component`).

Upgrade path (V2 interactions: focus, collapse in place, hover popups, metrics badges): React + `@xyflow/react` with elkjs layered layout (`hierarchyHandling=INCLUDE_CHILDREN`, `partitioning` per layer, orthogonal edges) — same `/api` JSON, so the server does not change. Alternative to evaluate in one afternoon: LikeC4's Builder API + `<ReactLikeC4 />` for a ready-made drill-down viewer.

The viewer took a smaller step instead (ADR 0017). Graphviz still lays out every view, and the UI draws its own SVG from Graphviz's JSON output. That gave colour schemes, line weights, a hover card and dragging (re-routed by `neato` with the boxes pinned) with no build step and no new dependency. Collapse in place can be built on the same drawing with Graphviz clusters. Since ADR 0040 the main lines alone place the boxes, `neato` then routes every line around them, and a view of more than 30 lines hides the ones a longer chain already makes.

### Agent integration
`archview why A B` (direct imports, else the shortest chain, computed on the model rather than with grimp's `find_shortest_chains` so exclusions apply; ADR 0009), `archview deps M` / `archview rdeps M` (upstream/downstream), `archview cycles`, `archview check --format json`. A pre-commit hook, a GitHub Action and a Claude Code plugin whose Stop hook runs `archview check --stop-hook` (ADR 0036). A paragraph for the target repo's `CLAUDE.md`: "Before handing off, run `archview check`; if it fails, restore the dependency direction (invert / interface / split) — never edit `archview.toml` to make it pass without asking." Optional, not scheduled: a small MCP server (`archview mcp`) exposing `get_view`, `check`, `why`, `deps`, built only when an ADR 0005 trigger fires.

### The hosted viewer (`hosted/`, ADR 0042)
A separate service, `archview-hosted`, draws any public Python repo on GitHub when someone swaps `github.com` for the service's address. It downloads the repo's archive, keeps the `.py` files, reads one package with archview in a short-lived process and saves the map on disk. The normal viewer then runs on that saved map, as it does on the public demo. File text is not stored: the page loads it from GitHub. The service depends on archview; archview does not know it, and the installed tool never contacts it. It is not in the package on PyPI, and ships as one Docker image on Railway.

Its modules, in `hosted/src/archview_hosted/`:

- `names`: what a repo, a package path and an ask are, by GitHub's naming rules.
- `outcomes`: the reasons there is no map.
- `unpack`: archive to a folder of `.py` files, within the limits.
- `packages`: find the packages and choose one.
- `worker`: runs in its own process, reads one package with archview and shapes the saved map.
- `bake`: starts the worker, enforces its time and memory limits and returns the map.
- `github`: repo facts, newest commit and archive. The only part that knows GitHub.
- `store`: saved maps and counts, on disk.
- `draw`: one repo from GitHub to a saved map, using the parts above.
- `jobs`: the queue, shared jobs and the per-visitor limit.
- `pages`: every page's HTML and wording.
- `web`: addresses and the small API.
- `main`: settings and wiring.

Limits: archive 150 MB; 10,000 `.py` files, 100 MB in total and 2 MB each; analysis 60 seconds and 1 GB; saved map 10 MB compressed; 2 jobs at once and 20 waiting; 10 new maps an hour per visitor; 5 GB of saved maps.

## 3. Risks and how to handle them

- **grimp requires the package to be locatable** (it asks the import system where it is, without executing it). `extract/import_graph.py` answers for the packages being read, so no `PYTHONPATH` is needed and nothing else of the same name is found (ADR 0034).
- **Re-exports hide dependencies** (`from shop.services import Pricing` where `Pricing` is re-exported from `services.pricing`). Acceptable at component level (edge still lands on the right component); revisit with scip-python only if module-level precision is needed.
- **Big flat packages** (dozens of modules in one directory) make one view too dense. Mitigate with explicit `[archview.components]` mapping and the auto-collapse rule (V14).
- **Layout churn** between runs makes diffs noisy. Deterministic ordering everywhere (N1); Graphviz is deterministic for identical DOT.
- **Scope creep toward call graphs / class diagrams.** Keep out of scope (section 9 of the requirements); point to pyan3/pyreverse.
- **Licensing.** grimp/import-linter BSD, viz.js MIT, ELK EPL-2.0, React Flow MIT, networkx BSD. Avoid GPL renderers (pyreverse/pylint, PlantUML default, Gephi) in the runtime path.
