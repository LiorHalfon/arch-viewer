# 47. A language is an extractor and a description

Date: 2026-12-24

## Status

Accepted. Builds on ADR 0010, which added the second language.

## Context

The model never depended on a language, but the code around it did. Ten files outside
`extract` had an `if language == "typescript"` or a list of the two names: opening a repo,
the rules file, `init`, the standard library check, Hide tests, plans, workspaces, the
watched files and the command line. The two extractors shared no interface, so `project.py`
had a function to open each.

Whoever added a third language had to find all of that first. Nothing would tell them about
the place they missed.

## Decision

- **`model/language.py` describes each language as plain data:** its file extensions, the
  names its tests have, the file that marks a repo as that language, how a module's id
  becomes a file, and its standard library. `LANGUAGES` holds one entry per language.
- **`extract/extractor.py` is the interface.** An `Extractor` is one function. It gets a
  `Source`, which is the repo and what the rules file and the flags say about it, and
  returns an `Extraction`. Only the model in it is required.
- **`extract/registry.py` says which extractor reads which language.**
- **The rest of the code asks for the fact it needs,** such as `module_suffix`, and not for
  the language's name.
- **A fake language in the tests holds this in place.** `tests/test_new_language.py` adds
  "notes" to the two tables, changes nothing else, and takes it through `graph`, `check`,
  `init`, a plan, a workspace and the viewer.

The descriptions are in `model` because `rules` needs them to read a rules file, and `rules`
may import only `model`. So `model` has one file that says how Python and TypeScript differ.
Three of its files did before.

### What we did not do

- **A top-level `languages` component.** `model`, `rules`, `extract`, `project`, `server`
  and `cli` would all need permission to import it, and `model` would no longer import
  nothing.
- **Extractors that register themselves when they are imported.** `rules` would then need
  `extract` loaded before it can read a rules file, and `archview check` could not see that
  dependency.

### What still names a language

- **`--tsconfig` and the `tsconfig` key.** Only TypeScript has them, and giving one means
  TypeScript.
- **Opening a folder inside a package (ADR 0034).** Only for a Python package does the
  folder say which project it is in. Any other language opens the folder it is given.
- **`extract/siblings.py`.** It works around grimp, which forgets which module an import of
  another package reaches. A new extractor puts that in `Import.resolved`, as TypeScript's
  does.
- **Python is the default.** A repo that nothing marks is read as Python, and `init` writes
  `language =` for every other language.
- **`fileSuffix` in the viewer's `state.js`.** Sending the suffix from the server would
  change the JSON for one line of JavaScript.

## Adding a language

1. **Describe it.** Add an entry to `LANGUAGES` in `src/archview/model/language.py`. The
   comments there say what each field means.
2. **Read it.** Write `src/archview/extract/<language>.py` with one function that takes a
   `Source` and returns an `Extraction`. Use the language's own tools to resolve imports,
   as grimp and tsc do here; do not write a resolver. Never run the project's code. Raise
   `ExtractionError` with one sentence when it cannot be read.
3. **Register it.** Add a line to `EXTRACTORS` in `src/archview/extract/registry.py`.
4. **Choose the ids.** Either they are paths that keep the extension, split by `/`, or they
   have dots and drop it, and then `module_suffix` says what was dropped. In the second
   case, add the language to `fileSuffix` in `src/archview/ui/state.js`.
5. **Count definitions.** Decide which are public, which are abstract (ADR 0045) and which
   are data or exceptions (ADR 0048). Note them as `Definition`s and let
   `extract/definitions.py` count them. Say what you chose in `docs/metrics.md` and in the viewer's help, in `src/archview/ui/widgets.js`.
6. **Prove it.** Add a small project under `tests/fixtures/` with a cycle, a type-only
   import if the language has them, and an import that cannot be resolved. Add its golden
   files, as `tests/test_golden.py` does for `ts-sample`.
7. **Let pre-commit see it.** Add its extensions to `files:` in `.pre-commit-hooks.yaml`.
8. **Tell people.** The README, `docs/06-using-archview-in-a-repo.md`, and an ADR for what
   you chose in steps 2, 4 and 5.

`archview check` needs no new rule: the extractor is part of `extract`.

## Consequences

- Nothing changes for someone who uses archview: the same flags, rules file, exit codes,
  JSON and messages.
- `--language`, its help text, and the errors for an unknown language and for a repo with no
  code list whatever is in `LANGUAGES`.
- A repo can have the marker of two languages. The first in `LANGUAGES` wins, and
  `language =` in the rules file or `--language` picks the other.
- The interface has two real users and a fake one. A language that does not fit it, for
  example one where a file holds several modules, may need to change it.
