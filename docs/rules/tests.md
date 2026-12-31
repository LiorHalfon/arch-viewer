# Test code under the rules

archkeep leaves `tests/` out of the rules until you add its parent folder as a source root:

```toml
[archkeep]
package = "core"
source_roots = ["src", "."]           # "." is the folder that holds tests/
```

`tests/test_live.py` is now module `tests.test_live` in component `tests`, and rules can name
it. This example lets no test import a vendor's package, except the one that tests the real
vendor:

```toml
[archkeep.allowed]
core  = []
tests = ["core"]

[[archkeep.forbidden]]                # no test may import a plugin
from = "tests"
to = "openai"

[[archkeep.exceptions]]               # except this one, which wires the real vendor
importer = "tests.test_live"
imported = "openai"
reason   = "integration test against the real vendor SDK"
```

Things to know before you add it:

- **Write `"."`, not `"tests"`.** A source root is the folder that holds a package, so
  `["src", "tests"]` adds nothing. archkeep warns about it (`empty_source_root`).
- **Only packages become components.** `tests/` needs an `__init__.py`. A loose `.py` file
  directly under a source root is left out.
- **`"."` brings in more than `tests/`.** Every top-level directory that holds `.py` files
  comes along, such as `scripts/`, `examples/` or `migrations/`, and so do the ones archkeep
  normally skips, such as `venv` and `build`. Keep one out of the rules with
  `ignored = ["scripts"]`, or leave its files out altogether with `exclude`.
- **New components fail as `undeclared`** when `[archkeep.allowed]` already exists. Name them
  there, or run `archkeep init --force` to write the table again and edit it down.

`--hide-tests` still removes the tests from the viewer and from `graph`. It does not change
what `check` enforces
([ADR 0015](https://github.com/LiorHalfon/archkeep/blob/main/docs/decisions/0015-test-code-and-type-only-exceptions.md)).
