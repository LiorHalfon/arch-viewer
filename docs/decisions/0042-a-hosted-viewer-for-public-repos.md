# 42. A hosted viewer for public repos

Date: 2026-12-21

## Status

Accepted. Amends N3 (local and offline) and adds V25. Host and Privacy corrected on 2026-12-29, after the first deploy. ADR 0053 changes "no third-party analytics".

## Context

Trying archview means installing it first. A stranger cannot see their own repo in one step.

Swapping `github.com` for a service's address in a repo's link has spread tools such as gitdiagram, gitingest and GitMCP. archview can do the same, with a difference: its map comes from the repo's real imports, so it is the same every time, and every line opens the import statements behind it.

N3 said "no hosted viewer". The tool stays local. The service is a separate program.

## Decision

- **A small service, in `hosted/`.** It is a FastAPI app, `archview_hosted`, run as `archview-hosted`. It downloads a public repo's archive, keeps the `.py` files, reads one package with archview, saves the map on disk and serves it in the normal viewer, the way the public demo does (ADR 0022). `hosted/` has its own `pyproject.toml`, `archview.toml` and CI job. It depends on archview and archview does not know it. It is not in the package on PyPI.

- **N3 becomes:** "Local and offline. The installed tool makes no network calls. The hosted viewer is a separate service that reads public GitHub repos only, and the installed tool never contacts it." V25 describes the service.

- **Only `.py` files are kept, and only while the map is made.** The reader parses them and never imports or runs them (N2). Every other file in the archive is skipped, so nothing that could run, such as a script, a binary or a link, ever reaches the disk. Names are checked before anything is written, and sizes are counted while unpacking, not read from headers.

- **File text stays on GitHub.** When a visitor opens a file, their browser loads it from `raw.githubusercontent.com` at the saved commit. The service stores module names, import lines and the graph. Storing less keeps the maps small (networkx is 0.23 MB, against 1.51 MB with the text), keeps other people's code off our disk, and leaves a takedown simple. If GitHub no longer has the file, the panel says so and the map still works.

- **The analysis runs in its own short-lived process.** It starts with an empty environment, so it is handed no GitHub token. It runs as the same user as the server, so it could still read the server's `/proc/<pid>/environ`; no repo code runs in it, because the reader only parses. It runs in its own temporary folder, with 60 seconds and 1 GB, and is killed beyond that. A repo that is slow or huge costs one process and not the service.

- **Limits.** Archive 150 MB. 10,000 `.py` files, 100 MB in total, 2 MB each. Saved map 10 MB compressed, and 4 GB of saved maps (`HOSTED_MAPS_GB`; Railway's Hobby volume holds 5 GB, and the counts and temporary files come on top), oldest-opened first. 2 jobs at once, 20 waiting. 10 new maps an hour per visitor, counted in memory by address and never stored. A repo over a limit gets a plain sentence that names the limit, and a visitor over the hourly limit is told how many minutes are left.

- **Host: Railway.** One Docker image, built from the top of the repo (`hosted/Dockerfile`), one service, one disk. The service has its own cap, 1 vCPU and 3 GB, which bounds processor and memory but not traffic. It has no hard spending limit: Railway's covers a whole workspace, and reaching it takes every other service there offline. No database and no queue: the jobs are threads in the one process, and only the bake runs in a process of its own. The address is a setting, `HOSTED_ADDRESS`.

- **Privacy.** No cookies, accounts or third-party analytics. The service keeps no access log, but Railway's own request log holds each visitor's address and the path they opened for 7 days, and nothing in our code can turn that off. Per repo the service stores the number of opens, the last open and the last outcome. When GitHub has renamed a repo, the old name leads to the new one for a day, and then GitHub is asked again. A repo's owner can ask for it to be hidden: the names on `blocked.txt` show a "not shown" page. A repo that turns private or is deleted loses its maps at the next check.

- **Captions say what a map shows.** They never score or rank a repo.

## Rejected approaches

- **Everything in the visitor's browser.** grimp has no browser build. GitHub's archive download refuses other sites' pages. The visitor has 60 API requests an hour. It would need a resolver of our own, which AGENTS.md rules out.
- **A fixed gallery built by GitHub Actions.** It is free and needs no service, but a stranger cannot open their own repo, and that was the point.
- **Keeping the file text too.** The maps would be several times bigger, and the service would hold copies of other people's code.
- **Analysing in the web process.** A hostile or huge repo would take the service with it, and the token would sit in the same environment.
- **Other hosts.** Cloud Run needs a new account and separate storage. Cloudflare has the best edge cache, but the container's price could not be confirmed and the service would be split in two. Nothing in the code depends on Railway beyond its settings, so moving stays cheap.

## Left out of the first version

Private repos and sign-in. Rules, `check` results and plans. Branches, tags and pull requests: the default branch only. TypeScript. Text written by a model.

## Checked

- A trial of 20 well-known repos was judged by looking at each map on opening. 18 gave a correct map: 13 readable at once, 2 busy and 3 too much for one view. One was wrong: googleapis/python-storage is a namespace package (`google/` and `google/cloud/` have no `__init__.py`), so it was drawn with no lines. One was refused plainly: home-assistant, with 21,276 Python files. The gate was 15 sensible results of 20, and it passed with 18 correct maps and the clear refusal.
- It also moved the file limits: 8,196 files in airflow and 86 MB in transformers showed that the first limits were too tight, so they were raised to the ones above.
- A repo with a package named `fastapi`, which the service itself uses, whose every module writes a file when run: nothing ran, the right package was read, and no path from our machine appeared in the answers.
- A browser test draws a map, opens a file and exports a PNG with the content security policy on.

## Consequences

- N3 is true of the tool and no longer of the project. The installed tool never contacts the service, and no local code leaves anyone's machine because of it.
- The site runs archview as it is on `main`, which can be newer than PyPI.
- A new release bumps the version that `hosted/uv.lock` records, so the release steps lock `hosted/` too.
- Someone answers for a public service: the host, the token, takedown requests and the bill.
- A service with a disk is down briefly at each deploy: a few seconds in the first ones. A page that is waiting for a map asks again by itself.
- Railway's settings live on the service, not in the repo: `railway.toml` is closed to new services and stops working on 2027-01-01. `hosted/README.md` lists them.
