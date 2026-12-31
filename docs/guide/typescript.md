# TypeScript

archkeep reads a repo as TypeScript when there is a `tsconfig.json` at its root, or when you
say so with `language = "typescript"` or `--language typescript`. It needs Node.js on the
PATH and the project's own dependencies (`npm install`), because it uses the repo's
`typescript` package to resolve imports exactly as `tsc` does.

- **Another tsconfig:** `tsconfig = "server/tsconfig.json"` or `--tsconfig`.
- **Monorepos:** point archkeep at one package (`archkeep packages/core`), or check them
  together in [workspace mode](../rules/workspaces.md).
- **Names are paths**, with the file's extension: `archkeep why components/ui utils`,
  `archkeep graph --root myapp/components`. Patterns in `[archkeep.components]` look like
  `"myapp/features/**"`, and a file is a quoted key: `"i18n.ts" = []`.
- **Type-only imports:** `type_checking_imports` applies to `import type`.

## When something looks wrong

- **A Python repo is read as TypeScript.** A stray `tsconfig.json` at the root is enough to
  cause that, for example in a monorepo with a JS frontend. Set `language = "python"` or pass
  `--language python`.
- **A file is missing.** archkeep reads only what the tsconfig's `include` covers, as `tsc`
  does. Build scripts and sandboxes are often outside it.
- **Most components are in the "zone of pain".** That is normal for a React app, which has
  few interfaces with functions in them. Look at the direction of the dependencies and at the
  cycles instead ([what the zones mean](../metrics.md#distance-and-the-zones)).

## It runs the repo's `typescript`

archkeep parses your sources and never executes them. But loading the `typescript` package
does run code from the repo's `node_modules`, or from a parent directory's in a hoisted
monorepo. So analyse only repos you trust, as you would before running `npm install` or `tsc`
in them.
