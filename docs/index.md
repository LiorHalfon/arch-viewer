# archkeep

AI agents can't quietly break your architecture.

archkeep draws your code as a map of its parts and their imports. You write down which part
may import which, and `archkeep check` fails, with the file and the line, as soon as a change
crosses that line. It reads Python and TypeScript, never runs your code and never touches the
network. ([One exception](guide/typescript.md#it-runs-the-repos-typescript): for TypeScript it
runs the repo's own compiler.)

![The viewer on the demo shop, then archkeep check failing on a broken rule](https://raw.githubusercontent.com/LiorHalfon/archkeep/media/demo.gif)

See your own code in two commands:

```bash
uv tool install archkeep
cd your-repo && archkeep .
```

Or [try the demo in your browser](https://liorhalfon.github.io/archkeep/), with nothing to
install.

## Where to go next

- **New to archkeep?** [Get started](guide/getting-started.md) takes you from installing it
  to your first rules, and [Run the check](guide/run-the-check.md) puts them where nobody can
  skip them.
- **Working with an agent?** [Work with agents](guide/agents.md) has the paragraph for your
  `CLAUDE.md` and shows how to review a plan before the code is written.
- **Writing rules?** The [rules reference](rules/reference.md) lists every key.
- **Comparing tools?** [archkeep next to tach, import-linter and Ruff](comparison.md).

## Three words you will meet

- A **component** is a part of your code that rules can name. By default, that is each package
  or module directly inside your project's package.
- A **rules file** is `archkeep.toml`, or `[tool.archkeep]` in `pyproject.toml`.
- A **`ConfigError`** means the rules file itself is wrong. The check stops with exit code 2
  and says where.
