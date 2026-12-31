# arch-viewer is now archkeep

The project has a new name: [archkeep](https://pypi.org/project/archkeep/). This package
installs it and keeps the old commands, `archview` and `arch-viewer`, working for now.

To move over:

```bash
uv tool uninstall arch-viewer
uv tool install archkeep
```

Rules in `archview.toml` still work. What to rename, and when, is in
[Moving from archview](https://liorhalfon.github.io/archkeep/docs/guide/moving-from-archview/).
