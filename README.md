<h1>
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/LiorHalfon/archkeep/main/docs/images/logo-dark.svg">
    <img src="https://raw.githubusercontent.com/LiorHalfon/archkeep/main/docs/images/logo-light.svg" alt="archkeep" width="320">
  </picture>
</h1>

[![CI](https://github.com/LiorHalfon/archkeep/actions/workflows/ci.yml/badge.svg)](https://github.com/LiorHalfon/archkeep/actions/workflows/ci.yml)
[![PyPI](https://img.shields.io/pypi/v/archkeep)](https://pypi.org/project/archkeep/)
[![Python 3.12+](https://img.shields.io/badge/python-3.12%2B-blue)](pyproject.toml)
[![Typed with mypy](https://img.shields.io/badge/typed-mypy-blue)](pyproject.toml)
[![Coverage 95%+](https://img.shields.io/badge/coverage-95%25%2B-brightgreen)](.github/workflows/ci.yml)
[![Docs](https://img.shields.io/badge/docs-read-blue)](https://liorhalfon.github.io/archkeep/docs/)
[![MIT licence](https://img.shields.io/badge/licence-MIT-green)](LICENSE)

AI agents can't quietly break your architecture.

You write down which parts of your code may import which. `archkeep check` reads the
real imports and fails, with the file and the line, as soon as a change crosses that
line. It holds an agent on its fortieth edit to the same rules as you on your first.

![The demo on examples/shop: the viewer goes from the components into the business rules and their checkout, finds a module, opens its source, shows a box's metrics, colours the graph by zone and lists every component's metrics; then the rules file, archkeep check failing on an import, explained part by part: the import, the reasons from the rules file, what it can cause and the hint; and a public repo's map on archkeep.dev](https://raw.githubusercontent.com/LiorHalfon/archkeep/media/demo.gif)

[Try it in your browser](https://liorhalfon.github.io/archkeep/): the same demo, live,
with nothing to install.

## Why

I built archkeep because my own pull requests got too hard to review. I would add a
feature that belonged in one part of my repo, and the PR would change files all over it.
That is a design smell. When a change to one module spreads across many files, the
components are split in the wrong places.

Agents can add to the problem. They keep getting better, but sometimes one still takes a
shortcut that breaks your architecture, such as importing the payment client into your
domain model to fix a bug in checkout. The fix works, so the import is easy to miss in a
big PR. After enough of those, a change to one part means changing the others too.

While I was struggling with those PRs, I watched Matt Pocock interview Uncle Bob,
[LIVE: Uncle Bob on Software Fundamentals in the Age of AI](https://www.youtube.com/watch?v=zcLPGC-tvgk&t=1615s)
(26:55). Bob codes with agents and barely reads the code they write. He looks at the
architecture instead, in a viewer he had them build for him. He decides how the code is
partitioned and which way dependencies run. That decision goes in a file, and a fast,
deterministic checker keeps the agents inside it.

I liked the idea, so I looked at his two tools for Clojure,
[arch-view](https://github.com/unclebob/arch-view) and
[dependency-checker](https://github.com/unclebob/dependency-checker), and built my own.
I also mapped out the components in my repo and refactored it to follow the component
principles in Bob's book Clean Architecture. archkeep's checks and metrics come from the
same principles: no cycles between components, dependencies that point toward the stable
parts, and stable parts that are abstract.

## Quick start

```bash
uv tool install archkeep
cd your-repo && archkeep .
```

`archkeep .` opens the viewer in your browser. To run it once without installing:
`uvx archkeep .`

archkeep used to be called archview (`arch-viewer` on PyPI). The old names of the rules
files still work: [moving from archview](https://liorhalfon.github.io/archkeep/docs/guide/moving-from-archview/).
For the latest from main, before it is released:
`uv tool install git+https://github.com/LiorHalfon/archkeep`

Python needs nothing else. TypeScript needs Node and the repo's own `npm install`,
because archkeep resolves imports with the repo's `typescript`, exactly as `tsc` does.

The demo from the video is in this repo:

```bash
git clone https://github.com/LiorHalfon/archkeep && cd archkeep
archkeep examples/shop
```

Or open it [in the browser](https://liorhalfon.github.io/archkeep/#/shop.orders.checkout)
at the checkout, where the cycle and the broken rule are.

## Hold agents to it

In Claude Code, install the plugin and ask the agent to "set up archkeep in this repo":

```
/plugin install archkeep --marketplace LiorHalfon/archkeep
```

It opens the viewer, lists the dependencies it doubts and asks which ones to forbid. Then it
writes your answers into the rules and adds the check to your CI. By hand, it is three steps:

1. `archkeep init` writes `archkeep.toml` from the imports as they are today, so the
   check passes straight away.
2. Delete the dependencies that should not exist. From then on `archkeep check` fails
   until the code matches.
3. Run the check where an agent can't skip it. Each of these takes one step:

   **GitHub Actions**, after the checkout:

   ```yaml
   - uses: LiorHalfon/archkeep@latest
   ```

   **pre-commit**, in `.pre-commit-config.yaml`:

   ```yaml
   - repo: https://github.com/LiorHalfon/archkeep
     rev: v0.12.0
     hooks:
       - id: archkeep
   ```

   **Claude Code**, with the plugin above, which hands a failure back to the agent before
   it can finish.

   TypeScript needs Node and an `npm ci` first, and each has a few options:
   [Run the check](https://liorhalfon.github.io/archkeep/docs/guide/run-the-check/).

In the demo, the rules for the checkout say the `receipt` takes the order from
`payment` only, and each step says what makes it change. The code disagrees, and
`discounts` and `shipping` import each other:

```
$ archkeep check examples/shop
shop.orders.checkout (shop/orders/checkout/archkeep.toml)  2 problems
  VIOLATION receipt -> cart (1 import) not allowed by [archkeep.allowed.receipt]
    shop/orders/checkout/receipt.py:3  from shop.orders.checkout.cart import Cart
    why: receipt changes when what we show after payment changes.
         cart changes when how customers pick items changes.
         With this import, receipt may have to change when how customers pick items changes.
    hint: receipt may import only: payment. Move the code that needs cart, go through an allowed component, or ask a human to change the rule.
  CYCLE discounts -> shipping -> discounts (2 edges)
    shop/orders/checkout/discounts.py:3  from shop.orders.checkout import shipping  [shop.orders.checkout.shipping]
    shop/orders/checkout/shipping.py:3   from shop.orders.checkout import discounts  [shop.orders.checkout.discounts]
    why: discounts changes when promotions and coupons change.
         shipping changes when delivery prices or carriers change.
    hint: to break the cycle, start with discounts -> shipping (1 import) - invert that dependency or move the code.
2 problems in 7 components and 1 nested scope. exit 1
```

Each problem names the file, the line and a way out. The hint is written for an agent: fix
the code, or ask a human to change the rule. The `why` lines come from the one reason to
change you give each component, so the agent sees what a broken rule would tie together.

A short paragraph in your `CLAUDE.md` or `AGENTS.md` says the same. It also points the agent
at questions it can ask instead of guessing: `archkeep why A B`, `archkeep deps X`,
`archkeep rdeps X` and `archkeep cycles`. The plugin brings that paragraph as a skill, and you
can copy it from [Work with agents](https://liorhalfon.github.io/archkeep/docs/guide/agents/).

## What the viewer shows

**The map.** Packages and modules are boxes in layers, with arrows from importer to imported
and the import count on each line. Click a package to go inside it, click a module to read
its source, and press `/` to find any module.

**What is wrong.** Red lines are the few imports that go against the flow in a cycle, and a
panel breaks each cycle into its loops. Broken rules are dashed lines: click one to see the
imports behind it. A package with a cycle somewhere inside it has a red name, so you can
follow it down.

**Which parts are risky to change.** Colour the boxes by role, instability or zone
([what those mean](https://liorhalfon.github.io/archkeep/docs/metrics/)).

**A plan before the code.** `archkeep . --plan /tmp/plan-<feature>.toml` draws the components
and imports an agent means to add in purple, and the ones it will remove faded, on the real
graph, with the rules applied. Review it, then let the agent build it
([planning with an agent](https://liorhalfon.github.io/archkeep/docs/guide/agents/#planning-with-an-agent)).

**A way to point at things.** Every box and line describes itself in a sentence, such as
`receipt imports cart: 1 import, breaks a rule (shop.orders.checkout.receipt →
shop.orders.checkout.cart)`. Select one in an agent's browser, say what is wrong with it, and
the agent knows exactly what you mean.

`archkeep serve --watch` redraws as the code changes, and you can export SVG, PNG, Mermaid or
DOT. Moving around, colours and hidden lines are in [Use the viewer](https://liorhalfon.github.io/archkeep/docs/guide/viewer/).

archkeep works at the code level: its boxes are your packages and modules, and its
arrows are their imports. If you want to understand the high-level architecture instead,
such as the services, the databases and how a request moves between them, use something
like [Archify](https://github.com/tt-a1i/archify), where an agent draws that diagram for
you.

## Commands

| Command | What it does |
|---|---|
| `archkeep .` | Open the viewer (short for `archkeep serve .`) |
| `archkeep init` | Write `archkeep.toml` from today's imports |
| `archkeep check` | Exit 0 when the code follows the rules, 1 when it doesn't, 2 when it can't run. `--format json` for scripts, `--plan PATH` to check a plan before it is built |
| `archkeep graph` | The current level as text, `--json`, `--dot` or `--mermaid` |
| `archkeep metrics` | Ca, Ce, instability, abstractness, distance and zone per component |
| `archkeep why A B` | The imports behind A -> B, or the shortest chain |
| `archkeep deps X`, `archkeep rdeps X` | What X imports, what imports X |
| `archkeep cycles` | Every cycle at every level, with its imports |

## Python, TypeScript and monorepos

archkeep reads Python and TypeScript today: Python with
[grimp](https://github.com/seddonym/grimp) and an `ast` pass, TypeScript with the repo's
own compiler. The viewer and the rules work the same way for both.

A monorepo can check several packages as one architecture, each with its own rules file and a
list of the parts it publishes ([workspace mode](https://liorhalfon.github.io/archkeep/docs/rules/workspaces/)).

archkeep never runs your code and never touches the network. The one exception is
TypeScript, where it runs the repo's installed `typescript` package to resolve imports.

## What's next

Comments on the architecture, in the viewer: click a component or a dependency, write
down a decision or a problem, and have it reach the agent directly, for example through
an MCP server.

## Feedback and contributing

Tried it on your code? Tell me what it got right and wrong in an
[issue](https://github.com/LiorHalfon/archkeep/issues/new/choose): a bug, a missing
language, a view that did not make sense. Questions, and maps of your own code, go in
[Discussions](https://github.com/LiorHalfon/archkeep/discussions).
[CONTRIBUTING.md](CONTRIBUTING.md) has the setup and the checks a pull request has to pass.

## Docs

[**Read the docs**](https://liorhalfon.github.io/archkeep/docs/). Good places to start:

- [Get started](https://liorhalfon.github.io/archkeep/docs/guide/getting-started/): install it, write your first rules, and set a
  baseline for legacy code
- [Rules reference](https://liorhalfon.github.io/archkeep/docs/rules/reference/): every key in `archkeep.toml`
- [Metrics](https://liorhalfon.github.io/archkeep/docs/metrics/): instability, abstractness, distance and the zones
- [Comparison](https://liorhalfon.github.io/archkeep/docs/comparison/): tach, import-linter, Ruff and Grimp, and when to use which

How archkeep itself is built is in this repo: the [architecture](docs/05-architecture.md), the
[decisions](docs/decisions/) and the [requirements](docs/02-requirements.md).

## Credits

The idea comes from Uncle Bob's [arch-view](https://github.com/unclebob/arch-view) and
[dependency-checker](https://github.com/unclebob/dependency-checker), and the rules and
metrics from the component principles in his book Clean Architecture. Imports come from
[grimp](https://github.com/seddonym/grimp), and Graphviz lays out every view through
[viz-js](https://github.com/mdaines/viz-js). archkeep checks its own architecture in
CI, with its own `archkeep.toml`.

MIT licence.
