# archview for Claude Code

Runs `archview check` when the agent stops. If a change broke a dependency rule in your
`archview.toml`, the agent gets the file, the line and a way to fix it, and keeps working.

```
/plugin install archview --marketplace LiorHalfon/arch-viewer
```

It needs the `arch-viewer` package (`uv tool install arch-viewer`) and a rules file in the
repo. To get one, ask the agent to "set up archview in this repo". Without either, the hook
does nothing.

- It never traps the agent. The second time in a row, it lets the agent stop.
- It never blocks when the check cannot run, such as on a broken rules file.
- Its skill `set-up-archview` shows you the structure, asks which dependencies should not
  exist, and writes your answers into the rules.
- Its skill `architecture-rules` tells the agent to fix the code rather than the rules,
  to ask archview about the structure instead of guessing, and to show you a plan before
  it changes the architecture.

More in [Using archview in a repo](https://github.com/LiorHalfon/arch-viewer/blob/main/docs/06-using-archview-in-a-repo.md).
