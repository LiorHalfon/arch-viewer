# Which folder to point it at

The project's folder, usually `.`. A package's own folder works too, and means the same
([ADR 0034](https://github.com/LiorHalfon/archkeep/blob/main/docs/decisions/0034-a-path-inside-a-package-means-the-package.md)):

```bash
archkeep ~/git/some-repo                  # the package in it, or in its src/
archkeep ~/git/some-repo/src/shop         # the same package, with the repo's rules
archkeep ~/git/some-repo/src/shop/orders  # all of shop, opened at shop.orders
```

- **Several packages in one folder:** `--package NAME` picks one. It also finds the ones
  archkeep does not look for by itself: `tests`, `docs`, and names that start with an
  underscore, such as pytest's `_pytest`.
- **A repo with an `__init__.py` at its root** is read as a project when it has a
  `pyproject.toml`, `setup.py`, `setup.cfg` or `.git`. Without one, the folder is taken
  for a package; `--package NAME` names the one inside.
- **A file that is not valid Python 3, or that cannot be decoded,** is left out: its module
  is drawn with no imports, and a warning names the file, the line and the reason. `check`
  still exits 0 when nothing else is wrong, and its last line says how many files it could
  not read. For a file you mean to keep as it is, add it to `exclude`.
