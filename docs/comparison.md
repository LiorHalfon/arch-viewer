# archkeep, tach, import-linter, Ruff and Grimp

Checked on 19 December 2026 with archkeep 0.9.0, tach 0.35.3, import-linter 2.18, Ruff
0.17.8 and Grimp 3.21. The first four ran on the same small Python package, which has an
import in the wrong direction, a cycle, a third-party import and a package no rule
mentions. One thing here came after 0.9.0, in archkeep 0.10.0: its rule for indirect
imports.

The archkeep project wrote this page, so claims about the other tools link to their own
docs. If one is wrong or out of date, please
[open an issue](https://github.com/LiorHalfon/archkeep/issues/new/choose).

## Which one should I use?

- **Ruff**, to ban an import everywhere: "never import `requests`". It takes a few
  lines of config, and you may already run Ruff.
- **import-linter**, for Python when your rules must also hold through other modules: "`api`
  must not reach `db`, even through `billing`". Three of its contract types check that by
  default. archkeep checks it only in a `forbidden` rule that asks for it. import-linter is
  also the oldest of these checkers, first released in 2019.
- **tach**, for Python when a module should expose only certain functions and classes.
  archkeep's rules stop at the module.
- **archkeep**, for TypeScript or a mix of Python and TypeScript, for a diagram that shows
  the broken rules, or when agents write much of the code and a new package should wait
  for a human's decision. It is the newest of these tools and still before 1.0.
- **Grimp**, to write your own analysis in Python.

Ruff works well next to any of the other three. If your code is only JavaScript or
TypeScript, look at [dependency-cruiser](https://github.com/sverweij/dependency-cruiser)
too.

## Side by side

| | archkeep | tach | import-linter | Ruff |
|---|---|---|---|---|
| Who may import what, and in which direction | Yes: [`allowed`](06-using-archkeep-in-a-repo.md#rules-reference) lists what each component may import | Yes: [`depends_on` and `cannot_depend_on`](https://docs.gauge.sh/usage/configuration/#modules) per module | Yes: [`forbidden`](https://import-linter.readthedocs.io/en/stable/contract_types/forbidden/) names both sides, [`protected`](https://import-linter.readthedocs.io/en/stable/contract_types/protected/) lists who may import a module | Partly: [`TID251`](https://docs.astral.sh/ruff/rules/banned-api/) names only the banned module. Scope it by folder with a [nested `ruff.toml`](https://docs.astral.sh/ruff/configuration/#config-file-discovery) or [`per-file-ignores`](https://docs.astral.sh/ruff/settings/#lint_per-file-ignores) |
| Indirect imports (A imports B, B imports C) | Checked in a [`forbidden` rule with `indirect = true`](06-using-archkeep-in-a-repo.md#forbidding-indirect-imports-too), not in `layers` (since 0.10.0) | Not checked | Checked by default in [`forbidden`](https://import-linter.readthedocs.io/en/stable/contract_types/forbidden/), [`layers`](https://import-linter.readthedocs.io/en/stable/contract_types/layers/) and [`independence`](https://import-linter.readthedocs.io/en/stable/contract_types/independence/) | Not checked |
| Cycles | Fail by default, between components; `archkeep init` switches this off if there are cycles already | Fail with [`forbid_circular_dependencies`](https://docs.gauge.sh/usage/configuration/#tachtoml), off by default | Fail with an [`acyclic_siblings`](https://import-linter.readthedocs.io/en/stable/contract_types/acyclic_siblings/) contract, which also checks inside each package | No rule ([open request](https://github.com/astral-sh/ruff/issues/2914)) |
| A new package nobody declared | Fails, once the rules file has an `allowed` table | Passes by default; with [`root_module = "forbid"`](https://docs.gauge.sh/usage/configuration/#the-root-module), imports to and from it fail | Fails in a `layers` contract marked [`exhaustive`](https://import-linter.readthedocs.io/en/stable/contract_types/layers/#exhaustive-contracts); contracts that list modules by name skip it | Bans cover every file, new ones included |
| Third-party packages | An allow list per component, or a ban | [`tach check-external`](https://docs.gauge.sh/usage/commands/#tach-check-external) checks that each one is declared in `pyproject.toml` or `requirements.txt`; module rules do not cover them | `forbidden` and `protected` can name them | `TID251` bans a package, or one function or class in it |
| Public interfaces | By module: a rule can [name part of a component](06-using-archkeep-in-a-repo.md#naming-part-of-a-component), and a workspace package lists its [`public`](06-using-archkeep-in-a-repo.md#what-a-package-publishes) parts | By function or class: [`interfaces`](https://docs.gauge.sh/usage/interfaces/), which can differ per importer | By module: `protected`, and [`private_modules`](https://import-linter.readthedocs.io/en/stable/contract_types/private_modules/) for names that start with `_` | Not inside one package; a preview rule, [`PLC2701`](https://docs.astral.sh/ruff/rules/import-private-name/), flags `_private` names imported from another top-level package |
| Layers | Yes | [Yes](https://docs.gauge.sh/usage/layers/), and a closed layer cannot be skipped | [Yes](https://import-linter.readthedocs.io/en/stable/contract_types/layers/), and one contract can repeat across packages | No |
| Languages | Python and TypeScript | Python | Python | Python |
| Starting on a messy code base | `archkeep init` writes rules from today's imports; a [baseline](06-using-archkeep-in-a-repo.md#legacy-code-baseline) lets known problems pass | [`tach sync`](https://docs.gauge.sh/usage/commands/#tach-sync) writes `depends_on` from today's imports; modules can be [`unchecked`](https://docs.gauge.sh/usage/unchecked-modules/) and dependencies [`deprecated`](https://docs.gauge.sh/usage/deprecate/) | You write the contracts, and list known violations in [`ignored_imports`](https://import-linter.readthedocs.io/en/stable/contract_types/#options-used-by-multiple-contracts) | `ruff check --add-noqa` marks today's violations |
| Output for agents and CI | Text or JSON | Text or JSON | Text; [no JSON option](https://import-linter.readthedocs.io/en/stable/get_started/run/) | [JSON, SARIF, GitHub, GitLab, JUnit and others](https://docs.astral.sh/ruff/settings/#output-format) |
| Viewer | Local web page: packages, modules and their source, with cycles and broken rules marked | [`tach show`](https://docs.gauge.sh/usage/commands/#tach-show) writes a DOT or Mermaid file locally; `--web` draws the graph [remotely](https://github.com/tach-org/tach#extras) | [Local web page](https://import-linter.readthedocs.io/en/stable/ui/): packages and modules, with the imports to cut to remove cycles; it does not show contracts | None |
| Licence | MIT | [MIT](https://github.com/tach-org/tach/blob/main/LICENSE) | [BSD 2-Clause](https://github.com/import-linter/import-linter/blob/main/LICENSE) | [MIT](https://github.com/astral-sh/ruff/blob/main/LICENSE) |
| Releases | [0.11.0](https://pypi.org/project/arch-viewer/) on 29 December 2026, under its old name, arch-viewer; on PyPI since December 2026 | [0.35.3](https://pypi.org/project/tach/) on 6 October 2026; on PyPI since 2024 | [2.18](https://pypi.org/project/import-linter/) on 17 December 2026; on PyPI since 2019 | [0.17.8](https://pypi.org/project/ruff/) on 17 December 2026; on PyPI since 2022 |

All four exit with a non-zero code when a rule breaks, so any of them can fail a CI job.

## archkeep

You declare what each component may import, and `archkeep check` fails on anything else.
Each failure gives the file, the line and a hint on how to fix it. The viewer draws the
same rules on the real imports.

Its limits today: only a `forbidden` rule can follow indirect imports, and not from one
workspace package into another. A public interface stops at the module, and there is no
editor extension.

## tach

[tach](https://github.com/tach-org/tach) also has you declare what each module may
import, and adds the most precise public interfaces of the four. It has a
[VS Code extension](https://docs.gauge.sh/usage/vscode/) and can
[run only the tests a change affects](https://docs.gauge.sh/usage/commands/#tach-test),
which archkeep cannot.

tach began at a company called Gauge, as `gauge-sh/tach`. It now lives at `tach-org/tach`,
where the releases continue. [Gauge's site](https://www.gauge.sh/) has a banner that says
"This product is discontinued."

## import-linter

[import-linter](https://github.com/import-linter/import-linter) has you write contracts,
each about one thing: these layers, these independent modules, this forbidden import. You
can add one contract without describing the rest of the code, and write
[your own contract types](https://import-linter.readthedocs.io/en/stable/custom_contract_types/)
in Python. When a module is reached indirectly, it prints the whole chain.

## Ruff

[Ruff](https://github.com/astral-sh/ruff) is a linter. Its import bans look at one file
at a time, so it has no idea of a component. A nested `ruff.toml` can ban `app.db` inside
`app/domain` only, which is enough for one or two such rules. Set `extend` and use
[`extend-banned-api`](https://docs.astral.sh/ruff/settings/#lint_flake8-tidy-imports_extend-banned-api)
there, or the folder loses the bans from the root. `per-file-ignores` works the other
way round, but it lifts every `TID251` ban for that folder.

`ruff analyze graph` prints which file imports which as JSON. Ruff marks it experimental.

## Grimp

[Grimp](https://github.com/python-grimp/grimp) is not a competitor. It is the Python
library that archkeep and import-linter both use to read Python imports, so it is not in
the table. It has no command and no rules file. You
[call it from Python](https://grimp.readthedocs.io/en/stable/usage.html) to ask what
imports what, directly or through a chain. Its licence is BSD 2-Clause, and 3.21 came out
on 11 December 2026.
