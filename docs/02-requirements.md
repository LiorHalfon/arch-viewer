# Requirements — Architecture Viewer + Dependency Rules Checker (Python and TypeScript)

Status: draft v1, 2026-08-30. Derived from the video (`01-video-notes.md`, timestamps in parentheses), Bob's real tools (`03-reference-uncle-bob-tools.md`, marked AV = arch-view, DC = dependency-checker), and Lior's decisions (marked LH). Priority: **MVP** = needed for the first useful version, **V2** = next, **Later** = idea parked.

## 1. Vision

A local, deterministic tool that lets a human see the modular structure of a Python code base and the direction of its dependencies at any level of detail, and lets AI coding agents be *held* to a declared dependency structure they cannot argue with. It fits a workflow where agents write most of the code: the human does the strategic work (partitioning, dependency direction) by looking at the picture (26:06–27:31), and the checker keeps the agents inside those lines (27:31–28:06).

The problem it started from (LH): a feature meant for one part of Lior's repo changed files all over it, and the pull request was too hard to review. That spread is a design smell, a sign that the components are split in the wrong places. So the tool has to help a human see the components, regroup them by the component principles, and keep them that way.

Two faces, one model:

- **Viewer** — interactive, drill-down UML-ish diagram of packages/modules and where dependencies run.
- **Checker** — a spec file that says which components may depend on which, and a fast pass/fail command for CI, pre-commit hooks and agent loops.

Both read the *actual* imports from the source. Guidance never overrides reality; it is compared against it (AV: "prioritizes actual dependencies").

## 2. Users and how they use it

| User | Job to be done | Consequence for the tool |
|---|---|---|
| The human architect (Lior) | After the agents finish a story or two, look at the structure, decide how modules should be partitioned and how they should communicate, then write that down as rules (37:50–38:13). Also: learn an unfamiliar code base quickly (49:24). | Fast to launch, zero setup for the default case, drill-down in a few clicks, cycles and violations impossible to miss. |
| AI coding agents (Claude Code and friends) | (a) Obey the rules: run the checker, read the failures, fix them by inverting a dependency / inserting an interface / splitting a module (27:48). (b) Answer questions about the structure with ground truth instead of guesses (26:18). | Non-zero exit codes; terse, actionable, machine-readable output with `file:line`; a query CLI (optionally an MCP server later) so agents ask the tool instead of the human. |
| CI / pre-commit | Block merges that break the declared architecture. | Deterministic, quick (seconds), no network, no code execution, stable output. |

## 3. Glossary

- **Module** — one Python file (`app/services/pricing.py` → `app.services.pricing`). Leaf in the tree.
- **Package** — a directory with modules (`app.services`). Non-leaf. Nested arbitrarily deep.
- **Root** — the package currently being viewed; its direct children are the boxes on screen.
- **Component** — an architectural unit named in the rules file. By default the direct children of the project's top-level package (DC: "second namespace segment"), optionally defined explicitly by patterns (AV `:component-rules`).
- **Dependency / edge** — module A imports something from module B (statically). Aggregated edges between children of the root carry a count and the list of concrete module-level imports behind them.
- **Dependency direction** — edges point from the importer to the imported. Bob's rule: low-level (near IO) depends on high-level (far from IO), never the reverse (swarm-forge architect prompt).
- **Layer** — the vertical rank a box gets from the topological order of the dependency graph (AV). Not to be confused with a *declared* layer in a rules file.
- **Cycle** — a strongly connected set of two or more nodes at the current level.
- **Abstract module** — a module that defines an abstraction (`typing.Protocol`, `abc.ABC`/`ABCMeta`, `@abstractmethod`; in TypeScript an `abstract class`, or an `interface` with a function in it) (AV/DC: `defprotocol`, `defmulti`).
- **Violation** — an actual dependency the rules do not allow (or forbid), or a cycle when cycles are forbidden.

## 4. Functional requirements — analysis core (shared by viewer and checker)

| ID | Requirement | Pri | Source |
|---|---|---|---|
| A1 | Build the module-level import graph of a Python project **statically** (no importing/executing the target code), from `import x`, `from x import y`, relative imports, imports nested in functions/classes, and `__init__.py` re-exports attributed to the package. | MVP | AV, LH |
| A2 | Resolve `from pkg import name` correctly whether `name` is a submodule or an attribute (the edge goes to `pkg.name` only if it is a module). | MVP | research (pyreverse/pytestarch get this wrong) |
| A3 | Ignore third-party and stdlib imports by default; optionally include them as squashed nodes ("externals") for a boundary view. | MVP / V2 | AV (project namespaces only) |
| A4 | Treat `if TYPE_CHECKING:` imports as configurable: excluded by default from rule checking, visible in the viewer as a distinct edge style. | V2 | research (grimp/tach offer the toggle) |
| A5 | Detect dynamic imports (`importlib.import_module("...")`, `__import__`) on a best-effort basis and report them as **warnings**, never silently drop them. | V2 | DC (dynamic lookups → warnings) |
| A6 | Represent the package tree (root → packages → modules) so any node can be a root; aggregate edges between the children of any root from all imports in their subtrees, with counts and the underlying module-level imports (`importer`, `imported`, `file`, `line`, source text). | MVP | AV drill-down; 27:12 |
| A7 | Find cycles at every level (strongly connected components among the children of a root) and mark nodes and edges that take part in them. | MVP | AV legend; 27:54 |
| A8 | Compute layers: inside a tangle (boxes that import each other in circles), find an order that leaves few imports going up, set those edges aside, and rank the boxes by the rest: high-level importers at the top, most depended-upon at the bottom, peers side by side. Imports that run decide the order; type-only ones, then a plan's, go up only when they close a loop. No edge is lost: each one says whether it goes `against` the flow and whether it is a `main` line, one that points down and that no longer chain already makes. Deterministic ordering (ties by name). | MVP | AV layer rationale; ADR 0040 |
| A9 | Mark modules/packages whose every definition that counts is abstract (data and exceptions do not count, ADR 0048), and classify edges as `direct` or `abstract` (target is an abstract module, see glossary) (ADR 0045). | V2 | AV/DC |
| A10 | Compute Bob's component metrics: fan-in, fan-out, instability `I`, abstractness `A`, distance `D = |A + I − 1|`, zone (healthy / pain / useless) with a configurable threshold (default 0.3). `A` is the share of public classes, interfaces and functions that are abstract (ADR 0045), leaving out exceptions and data without a method; with nothing left to count there is no `A` and no zone (ADR 0048). `I` counts the whole project at every level, in the viewer and in nested rules files (ADR 0046). | V2 | DC |
| A11 | Exclusions: configurable directories/patterns (tests, migrations, generated code) and ignored components. | MVP | DC `:ignored-components` |
| A12 | Export the full model as JSON (tree, edges with details, cycles, layers, components, metrics, violations) — the single interchange format the viewer, the checker, exports and agents all consume. | MVP | AV `--out/--in-edn`, `--no-gui` |
| A13 | Language-agnostic model: nothing in the JSON schema or the viewer is Python-specific; a second extractor (TypeScript for the frontend repo) must be pluggable later. A third needs only an extractor and a description of the language (ADR 0047). | MVP (design), V2 (built, ADR 0010) | LH |
| A14 | Speed: full analysis of a few thousand modules in seconds; per-view aggregation instantaneous. Optional on-disk cache. | MVP | 16:18 (checks must not make agents slower than humans) |
| A15 | TypeScript extractor: tsc's own resolution (paths, extends, references), ids that keep file extensions split by '/', type-only and lazy flags, unresolved-import warnings. Needs Node and the project's installed typescript. | V2 | LH |
| A16 | Read the package the user pointed at and no other, whatever else on the machine has its name. A file that cannot be read (not valid Python 3, or not decodable) costs only its own imports: the module stays, a warning names the file, the line and the reason, and `check` does not end like a clean pass. Anything else that stops the analysis is one sentence and exit 2, never a traceback. | MVP | first-run trials; ADR 0034 |

## 5. Functional requirements — viewer

| ID | Requirement | Pri | Source |
|---|---|---|---|
| V1 | Show the children of the current root as UML component-style boxes, laid out in layers (A8), with the package name and module count. | MVP | 27:03–27:10; AV |
| V2 | Show where dependencies run between those boxes: direction and count. AV uses top/bottom "triangles" plus hover popups instead of drawing every arrow; the Python version may draw arrows for small views and fall back to indicators when the view is dense. | MVP | 27:10; AV legend |
| V3 | Inspect an edge: list the concrete module→module imports behind it with `file:line`, click to open the source at that line. | MVP | AV hover popup; agents need the same data |
| V4 | Drill down: click a package → it becomes the root. Breadcrumb / back button restores the previous root **and its scroll/zoom position**. Unlimited depth. | MVP | 27:12–27:25; AV navigation |
| V5 | Leaf → code: click a module → its source opens in a panel (read-only, syntax-highlighted, import lines highlighted). | MVP | 27:16–27:20 |
| V6 | Cycles are unmissable: red names for subtrees containing a cycle, red names and outlines for the boxes in one, and a list of the view's cycles: `a → b → a` for two boxes, and for more the members and how many lines go up. Only the lines that go up, against the flow (A8), are red; the rest of a tangle looks like any other line. A view of more than 30 lines hides the ones a longer chain already makes, so a big tangle can be read. The header says how many, and one click, or Show every line in the View menu, draws them; pointing at a box, or any other focus, brings its own back. A red line, a line a plan changes and the line whose panel is open are never hidden. The cycle count opens a panel that breaks each cycle (a tangle) into its loops, shortest first, with the import count of each step (the first 30 of a large tangle); hovering a loop lights up its boxes and lines, a click pins it, and Highlight all pins every cycle. | MVP | AV legend; LH; ADR 0040 |
| V7 | Violations overlay: edges that break the rules file are styled distinctly (orange and dashed), always drawn whatever the size of the view, and listed; optionally show allowed-but-unused rules. | V2 | 27:31; AV V2 "guidance vs actual diff" |
| V8 | Abstract modules/packages are visually distinct: an italic name under every colour scheme, and the green fill (AV) under None. Edges to abstractions use the UML closed-triangle arrowhead. | V2 | AV legend; ADR 0017 |
| V9 | Reanalyze: a button (and/or file watching) rescans and redraws the current view without losing navigation state. | V2 | AV `Reanalyze` |
| V10 | Filters and focus: hide tests/externals, focus a node and its neighbours, "what reaches X" (impact), collapse/expand packages in place. | V2 | dependency-cruiser `--focus/--reaches`; Nx graph |
| V11 | Metrics panel per node (A10), with zone colouring (one of V16's schemes), and a panel that explains I, A, D and the zones with the view's boxes plotted by instability and abstractness. | V2 | DC; ADR 0017 |
| V12 | Export the current view as SVG/PNG (for PRs and docs) and as Mermaid/DOT (for markdown). SVG and PNG are the picture on screen, and say how many lines they leave out when some are hidden; Mermaid and DOT always list every line. | V2 | AV V2 "export and CI"; ADR 0040 |
| V13 | Launch with one command from the project root (`archkeep .` / `uv run archkeep`), or from a package's folder or any folder inside one (ADR 0034), opens in the browser, works offline, no accounts, no telemetry. | MVP | LH (Claude Code workflow) |
| V14 | Handles a view of a few hundred boxes interactively; larger views are automatically collapsed to packages. | MVP | — |
| V15 | File drawer: a hideable panel on the left lists the packages (folders) and modules (files) under the current root, with a `..` row to go up. Clicking a folder makes it the root, clicking a file opens its source; folders expand in place. Follows Hide tests. | V2 | LH |
| V16 | Colour by: boxes are coloured by role in the view (entry point, in between, foundation, on its own; the default), instability, zone, or none. The legend chooses the scheme, counts the boxes in each class, and a click on a class picks out its boxes. | V2 | LH; lm17918/archkeep; ADR 0017 |
| V17 | Drag boxes: a dropped box stays where it was put and Graphviz routes the lines again around it (straight lines past 100 boxes). An import count that a box or another count would cover takes another place beside its line. Moved boxes are remembered per view in the browser, never in the repo, and Reset layout puts the Graphviz layout back. | V2 | LH; ADR 0017 |
| V18 | A line's width grows with its import count; while a box is focused, what it imports is blue and what imports it violet (lines against the flow and rule-break lines keep their colours); a hover card shows a box's import counts, metrics and zone. | V2 | ADR 0017 |
| V19 | Quick find: `/` searches every package and module of the project (every member's at a workspace's top level), following Hide tests, and opens the level that draws the match and flashes it. | V2 | ADR 0017 |
| V20 | Zoom and pan as in Figma and Miro: the wheel and two-finger scrolling pan; Cmd or Ctrl with the wheel, and a trackpad pinch, zoom around the pointer; Cmd/Ctrl +, − and 0 zoom and fit without zooming the page. Dragging the background, dragging with Space held (a hand cursor) or with the middle button pans, as far as leaving one whole box on the stage, in any corner. A "?" card lists the shortcuts, which never fire in a text field. | V2 | LH; ADR 0026 |
| V21 | The viewer runs from a static snapshot: every answer the UI can ask one project for, baked into JSON beside a copy of the UI, with an optional note in the side panel and an optional title and link-preview tags. The public demo is the shop, built this way on every push to `main` and published to GitHub Pages. | V2 | LH; ADR 0022 |
| V22 | At a phone's width (760px and under) the toolbar is one row with a ⋯ menu for the rest, the file drawer and the legend start closed, and the demo's note waits behind About. The header shows no numbers there, so the strip under the map says how many lines are hidden, with a button that shows them all. Above that width, a header that does not fit on one row puts its buttons on a second one. | V2 | LH |
| V23 | Every box and line describes itself in one sentence, readable on its own: the short name first, then what it is with its full id, its lines in the current view, and whether it is in a cycle (and, for a line, goes against the flow), breaks a rule or sits in a zone. The sentence is the element's accessible name, so whatever is handed a selected element (a screen reader, or an agent in a browser) reads it as a person would. Lines also carry `data-count` and `data-status`. | V2 | LH; ADR 0023 |
| V24 | A plan shows on the real graph before it is built: a TOML file outside the repo lists the components and imports an agent will add (`[[component]]`, `[[import]]`) and the imports it will remove (`[[remove]]`). `archkeep serve --plan PATH` draws code plus plan, planned boxes and lines purple and dashed, removals faded and struck through, each element saying "will be added" or "will be removed" and carrying `data-plan`. Layers, cycles and rules run on code plus plan, so a planned import that breaks a rule shows as broken, and `archkeep check --plan PATH` exits 1 for it. The Plan panel adds boxes and lines kept only in the URL hash. Two servers on one repo never see each other's plan. | V2 | LH; ADR 0025 |
| V25 | A hosted viewer draws any public Python repo on GitHub: swap `github.com` for the service's address in a repo's link and the normal viewer opens on its map, with nothing to install and no account. It is a separate service in `hosted/`, never part of the installed tool. It reads only the `.py` files of the default branch, parses them and never runs them, and stores no file text (the page loads a file from GitHub). A repo that cannot be drawn gets a plain sentence saying why. Its home page says what archkeep is for, the checker first, and keeps the box for a repo in the first screen (ADR 0051). It has limits on size, time and use, no cookies or accounts, a count of visits that is never given the name of a repo without a map (ADR 0053), and a block list for owners who ask. | V2 | LH; ADRs 0042, 0053 |

## 6. Functional requirements — checker

| ID | Requirement | Pri | Source |
|---|---|---|---|
| C1 | A small, human- and agent-writable **rules file** in the repo (working name `archkeep.toml`, or a `[tool.archkeep]` table in `pyproject.toml`) declaring: `allowed` dependencies per component (with `"all"` wildcard), `forbidden` edges, `exceptions` at module level, `ignored` components, `fail_on_violations`, `fail_on_cycles`. | MVP | 27:34–27:46; DC config |
| C2 | Components default to the direct sub-packages of the project package; optional explicit mapping (pattern → component) for flat layouts or grouping. | MVP | DC discovery; AV `:component-rules` |
| C3 | `archkeep check` compares actual aggregated edges with the rules and exits non-zero on any violation (and on cycles when `fail_on_cycles`). Self-dependencies are always allowed. | MVP | 27:48; DC |
| C4 | Every violation names the rule, the components, the count, and at least one concrete `importer_module:line → imported_module`, plus a one-line remedy hint (invert the dependency, introduce an interface owned by the higher-level module, split the module, move the code). | MVP | 27:54–28:00; swarm-forge architect prompt |
| C5 | Output formats: coloured text for humans, `--format json` for agents/CI, optionally GitHub Actions annotations. | MVP (text+json) / V2 | DC `--format edn`, deptrac formatters |
| C6 | `archkeep init` infers a starter rules file from the current dependencies (like DC `--init` / tach `sync`), so adoption on an existing repo takes one command; re-running with `--force` regenerates. | MVP | DC `--init` |
| C7 | Baseline mode: record known violations so legacy debt does not block, while any *new* violation fails. | V2 | dependency-cruiser / deptrac baselines |
| C8 | Optional ordered `layers` rule ("api → services → domain → infra…") and `independent` sibling rules as sugar over allowed/forbidden. | V2 | import-linter contracts; ArchUnit |
| C9 | Metrics report with optional thresholds (e.g. fail if a component enters the zone of pain). | V2 | DC metrics |
| C10 | Runs in < a few seconds on a typical service repo so it can sit in a pre-commit hook and in the agent's fix-it loop. | MVP | 16:52–17:25 |
| C11 | Config evolution: unknown/legacy keys produce a clear error with a hint, not silent acceptance. | V2 | DC |
| C12 | `allowed`/`forbidden`/`exceptions` can name a package outside the project (a PyPI/npm dependency, or a workspace sibling until workspace mode tells them apart) via a new `[archkeep.externals]` allow-list; `forbidden` needs no new syntax. A stdlib target is a config error, not a silent no-op, unless a `forbidden` rule means a component of that name. | MVP | GitHub issue #1; ADR 0011 |
| C13 | A `[archkeep.workspace]` table at a repo's root lists several packages (Python and/or TypeScript), each opened with its own rules file when it has one; `check` runs every package's own check plus a declared `allowed`/`forbidden`/`exceptions` table for the imports *between* them, with one exit code. A cross-package import is attributed to its sibling by the outside name it already produces (ADR 0011). | MVP | GitHub issue #2; ADR 0012 |
| C14 | A package declares its contract with `public` in its own rules file; a sibling may reach only those components, and the workspace tables accept qualified `package.component` targets. The component an import reaches is resolved, not guessed: the sibling packages are analysed together for Python, and `Import.resolved` carries tsc's resolution for TypeScript. A grant naming an unpublished component is a config error; an import that cannot be placed is reported, never assumed public. | MVP | GitHub issue #4; ADR 0013 |
| C15 | `check` says what it is not checking. `type_checking_imports` defaults to `"include"`, and the key is a `ConfigError` where it cannot take effect (a workspace root's bare `[archkeep]` table). A `[archkeep.externals]` table that covers one component and not a neighbour reaching the same package says so, by name (`partial_externals`). `externals_undeclared = "error"` closes the table, failing a component that reaches outside without a key (`undeclared_externals`). A `source_roots` entry that contributes no modules to the package says so (`empty_source_root`). | MVP | GitHub issues #5, #8, #10; ADR 0014 |
| C16 | A `source_roots` entry outside `package` contributes its top-level packages as components, so a rule can reach test code; `[[archkeep.exceptions]]` gains an optional `kind = "type_only"`, exempting only an import whose `type_checking` flag is set (a value import between the same pair still fails). | MVP | GitHub issues #8, #10; ADR 0015 |
| C17 | An `archkeep.toml` inside a package below the project package holds rules between that package's children (`allowed`, `forbidden`, `layers`, `independent`, `exceptions`, `components`, `ignored`, the fail switches, `metrics`, `baseline`). `check` reports each such scope as its own section with its own baseline, `init --root X` infers the file, and `serve` draws a scope's failing imports in the drill-down. A key that shapes the model is a `ConfigError` in a nested file, and a nested file that no analysed package owns gets an `unchecked_rules_file` notice. | MVP | GitHub issue #14; ADR 0016 |
| C18 | Outside workspace mode too, a rules file may name a part of a component with a qualified name, `component.part` (a module or sub-package inside it), in an `allowed` value and in `forbidden`'s `from` and `to`. A grant that names parts admits only imports into those parts' subtrees; a plain grant still admits the whole component; the meaning matches the workspace's qualified grant. A qualified name archkeep cannot place (no such component, no such module, or a module that belongs to another component) is a `ConfigError`, never a rule that silently cannot fire. So is a rule with both ends in one component, which belongs in a rules file inside it, and a component granted a part of itself. | MVP (0.5.1) | GitHub issue #17; ADRs 0018, 0037 |
| C19 | The commands read components the way `check` does. `cycles` reads a level that has a rules file, the project's or a nested scope's, by that file's components and names the file. In a nested rules file, the module patterns in `components` and `exceptions` are read below the scope, and a pattern that starts with the scope's own name is read in full. A component left with only the `__init__` of a package whose modules went to other components counts only when it imports or is imported. `graph --root` takes a name relative to the package, as the queries do. `cycles --fold-root-modules` and `graph --fold-root-modules` count a package's own modules as one member named after the package, at every level. | MVP (0.6.0) | GitHub issues #21, #22, #23, #24, #25; ADR 0019 |
| C20 | In workspace mode, `[[archkeep.workspace.forbidden]]` takes a qualified name, `package.component`, on either side: `from` matches the importing module's component and `to` the component the import reaches, in Python and TypeScript alike. A qualified name in the workspace's `allowed` or `forbidden` whose package or component does not exist is a `ConfigError`, as is a rule with both ends in one package, and a plain `forbidden` name that is no package gets a notice. | MVP (0.6.0) | GitHub issue #19; ADRs 0020, 0037 |
| C21 | A nested rules file may hold `[archkeep.externals]` and `externals_undeclared`, keyed by the scope's children, and the scope sees what its children import from outside the project. An import must pass every rules file that covers it, so a nested file can only narrow what the root allows. A root `externals` key that names a part of a component is a `ConfigError` that points to the nested file. `init --root X --externals` writes the table. | MVP (0.6.0) | GitHub issue #18; ADR 0021 |
| C22 | A component or a package outside the project may state its one reason to change in `[archkeep.change_reason]` (one string, never a list); nested rules files and `[archkeep.workspace.change_reason]` take it too. It allows and forbids nothing. When a rule breaks, `check` composes why it matters from the two ends' reasons (a cycle: its members'), in the text report (`why:`), `--format json` (`reason`), the viewer's rules panel and a broken line's hover card and sentence. Optional: once a file has the table, a warning names its components without one, and a key that names nothing is a warning. | MVP | LH (2026-12-18); Single Responsibility Principle; ADR 0031 |
| C23 | A `[[archkeep.forbidden]]` rule with `indirect = true` also fails on each import that leaves `from` and leads to `to` through other code, and shows the shortest chain of imports: in the text report, in `--format json` (`chains`), and in the viewer on the line that starts it. Exceptions cut a chain, a baseline records the import that starts it, and a nested rules file follows chains through the whole project. It is a `ConfigError` where it cannot work: both ends in one component, and the rules between a workspace's packages. | MVP | LH (2026-12-19); import-linter's `forbidden`; ADR 0035 |

## 7. Agent integration

| ID | Requirement | Pri | Source |
|---|---|---|---|
| G1 | A query CLI agents can call: `archkeep graph --root pkg --json`, `archkeep why A B` (the direct imports, else the shortest import chain), `archkeep deps M` / `archkeep rdeps M` (direct dependencies / dependents), `archkeep cycles`. | MVP (built, ADR 0009) | 26:18–26:32 (interrogating agents about structure) |
| G2 | Optional: an MCP server exposing the same queries, for agents without a shell or if repeated CLI queries prove too slow. Claude Code uses the G1 CLI. See ADR 0005. | Later | LH (Claude Code workflow) |
| G3 | A ready-made snippet for `CLAUDE.md` / a hook so that `archkeep check` must pass before an agent hands off; checker messages are written to be read by an agent with a small context budget (terse, no decoration in `--format json`). | MVP | 12:33–15:14 (deterministic tools beat steering) |
| G4 | The checker never auto-fixes; it reports. The agent (or human) decides how to restore the dependency direction. | MVP | 27:48–28:06 |
| G5 | Another repo runs `archkeep check` in one step: a pre-commit hook (`id: archkeep`), a GitHub Action (`uses: LiorHalfon/archkeep@latest`) and a Claude Code plugin with G3's Stop hook, its paragraph as a skill, and a skill that sets archkeep up in a repo with the human. All three ship from this repository. | MVP | LH (2026-12-19); ADR 0036 |
| G6 | The names from before the rename keep working: `archview.toml`, `[archview]`, `[tool.archview]`, `archview-baseline.json`, the pre-commit id `archview`, and `arch-viewer` on PyPI with its two commands. `check` lists the files to rename (`old_name`) and does not fail for them. | MVP | Rename, ADR 0049 |

## 8. Non-functional requirements

- **N1 Deterministic.** Same source → byte-identical JSON and identical layout; sorting is by name everywhere ties exist. Required for CI diffs and for agents.
- **N2 Static only.** Never import or execute the analysed project's own source (safety, speed, no side effects). One carve-out: to read TypeScript, archkeep loads and runs the **compiler** from the analysed repo's `node_modules` (`typescript`), because tsc's resolution is what makes a tsconfig mean what it says. The repo's sources are parsed, never executed, but analysing an untrusted repo does run that repo's installed `typescript`.
- **N3 Local & offline.** The installed tool makes no network calls. The hosted viewer is a separate service that reads public GitHub repos only, and the installed tool never contacts it.
- **N4 Python target.** Analyse Python 3.11+ code; the tool itself runs on 3.12+. Install from PyPI as `archkeep` with `uv tool install` / `uvx` or as a dev dependency; the command is `archkeep` (ADR 0049).
- **N5 Permissive dependencies only** (MIT/BSD/Apache/EPL-2.0 for ELK); no GPL/AGPL/non-commercial libraries in the runtime path.
- **N6 Tested the way Bob builds tools**: unit tests for the core, a small fixture project with relative imports, re-exports, `TYPE_CHECKING` imports, a dynamic import and a cycle; golden JSON tests; high coverage; small functions (his notes: cyclomatic complexity ≤ 5 where practical), and no function over 8 CRAP, in Python or JavaScript, which CI checks (ADRs 0038 and 0041).
- **N7 Dogfooding.** Run it on real repos, read-only, like Bob's empire-2025, and on `examples/shop`, the demo the README's video is made from.
- **N8 Clean separation** inside the tool itself: extraction (Python-specific) → model (language-agnostic) → analysis (layers, cycles, metrics, rules) → presentation (CLI, JSON, DOT, web). The tool must pass its own checker.

## 9. Out of scope (for now)

Call graphs and class diagrams (pyan3/pyreverse territory), runtime tracing, git history/hotspots (CodeCharta/CodeScene territory), multi-repo graphs, LLM-generated descriptions of components (CodeBoarding does this; not deterministic), auto-refactoring.

## 10. Open decisions for the Claude Code sessions

1. **Viewer stack**: Graphviz-in-the-browser (fastest, matches import-linter's `explore`) vs React + ELK + React Flow (more app-like, better for V2 interactions). See `05-architecture.md`.
2. **Rules format**: a minimal `allowed`-map (DC style, agent-friendly) vs adopting import-linter contract semantics so existing `.importlinter` files work. Recommendation: DC-style first, import-linter import/export later.
3. **Edge granularity for `__init__` re-exports**: attribute to the package (grimp default) vs resolve to the defining module (needs symbol resolution, e.g. scip-python). Start with grimp's behaviour; revisit if re-exports hide real dependencies.
4. **Name**: decided in ADR 0049. Everything is called `archkeep`; before 0.12.0 it was `archview`, and `arch-viewer` on PyPI (ADR 0029).
5. **Component definition for flat packages**: default = sub-packages; decide on the pattern syntax for explicit components (glob vs regex).

## 11. Acceptance for the MVP (definition of done)

- `uvx archkeep .` on a real Python backend opens a browser view of the top-level packages in layers, with dependency counts, drill-down to files, source panel, and any cycles listed — in under 10 seconds from cold.
- `archkeep init` writes a rules file that `archkeep check` passes; deleting one allowed edge makes `archkeep check` fail with exit code 1 and a message pointing at a `file:line`.
- `archkeep check --format json` output is stable across runs and parseable by a script.
- `archkeep graph --root shop --json` and `archkeep why a.b c.d` work from the command line.
- The tool's own package passes `archkeep check` with a rules file committed in the repo.

## 12. Implementation status

| Area | Built | Not yet |
|---|---|---|
| Analysis | A1–A16. A3 externals are opt-in boxes. A9 "abstract" is defined in ADRs 0008, 0045 and 0048 | — |
| Viewer | V1–V9, V11–V13, V15–V24. V10: hide tests, show externals, focus neighbours, what reaches / is reached. A workspace root's top level is the packages, drilling into each (ADR 0012). The UI draws its own SVG from Graphviz's layout (ADR 0017) | V10 collapse/expand in place (now possible on ADR 0017's drawing); V14 auto-collapse of very large views; V25 the hosted viewer runs on Railway but has no domain of its own yet |
| Checker | C1–C4, C6–C23. C5 text + JSON | C5 GitHub Actions annotations |
| Agents | G1 `graph`, `why`, `deps`, `rdeps`, `cycles`; G3 (docs/guide/, `check --stop-hook`); G4; G5 | G2 is optional (ADR 0005); transitive `deps`/`rdeps` |

Clarified with the metrics and the baseline (ADR 0008): `layers` peers listed together are independent of
each other; TYPE_CHECKING imports are drawn but not checked by default; a baseline
records imports, not line numbers.

Clarified with the agent queries (ADR 0009): the queries run on the filtered model, not on grimp;
`why` prefers direct imports over a chain; `deps` leaves out third-party packages
unless asked.

TypeScript (2026-09-17): read through the compiler API (ADR 0010); accepted on a real Expo app.

0.6.0 (2026-10-10): five issues from a component refactor of a real backend (C19,
ADR 0019). `cycles` agrees with `check` on components, a nested file's module patterns
read like the rest of the file, and a package split into components no longer leaves
its `__init__` behind as a component that needs a rule. `--fold-root-modules` finds
the cycles between a package's root modules and its children, which reproduced the
five root cycles that refactor found with a script of its own.
A workspace's `forbidden` rules take qualified names (C20, ADR 0020), and a
TypeScript member's `public` list is enforced for the first time.
A sub-package's own rules file may say what its children import from outside the
project (C21, ADR 0021).

Public surface (2026-09-22): a package publishes a contract its siblings are checked against
(C14, ADR 0013); the model JSON became schema 4 (6 since ADR 0045), carrying the resolved target of an
import so TypeScript can say which component a cross-package import reaches.

Saying what is not checked (2026-09-22): archkeep says what it is not checking (C15, ADR 0014), closing three
issues that all reported the same failure: a rule that reads as enforced but is not.
`type_checking_imports` now defaults to `"include"`, a breaking change landed while
v0.4.0 is untagged; setting it where it cannot take effect is a `ConfigError`.
`[archkeep.externals]` gets a `partial_externals` notice when it covers a package for
one component and not a neighbour reaching the same package, and an opt-in closed mode
(`externals_undeclared = "error"`) that fails an undeclared reacher outright. A
`source_roots` entry that contributes no modules to the package gets an
`empty_source_root` notice.

Test code and type-only exceptions (2026-09-22): test code under the rules, and
type-only exceptions (C16, ADR 0015), closing the second halves of issues #8 and #10. A `source_roots` entry
outside `package` now contributes its top-level packages as components - the
analysed package is graphed together with them, the multi-package call the public
surface already proved for siblings - so `["src", "."]` makes `tests/test_live.py` a module in a
component named `tests` that a rule can reach; `["src", "tests"]`, the spelling
issue #10 used, still contributes nothing and still warns.
`[[archkeep.exceptions]]` gains `kind = "type_only"`, exempting only an import
whose `type_checking` flag is set, so a value import between the same pair still
fails.

Outside rules (2026-09-20): rules can name a package outside the project (C12, ADR 0011);
`[archkeep.externals]`, `from = "*"`, a viewer overlay for the failing edge, and
`archkeep init --externals`. This repo's own rules gain a live outside rule (`model`
must not reach `grimp`).

Workspace mode (2026-09-20): C13, ADR 0012. A `[archkeep.workspace]` table
federates several packages' own `Project`s rather than merging them into one `Model`;
a cross-package import is an outside edge (ADR 0011) whose name joins one of a sibling's
aliases (its top-level module name; its `package.json` name, scoped or not; a
TypeScript `../` import resolved back to a package directory). `check`, `graph` and
`cycles` run over the whole workspace by default and drill into one package with
`--package`; the viewer's top level is the packages.
