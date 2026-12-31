# 52. The docs are a site of short pages

Date: 2026-12-31

## Status

Accepted. Adds to ADR 0022.

## Context

The guide for people who use archkeep was one file of 1,000 lines on GitHub. It had no list of
contents, no search, and the rename from archview came before how to adopt the tool.

## Decision

- The guide is short pages in `docs/guide/` and `docs/rules/`, one per subject. Together with
  `docs/index.md`, `docs/metrics.md` and `docs/comparison.md` they are the docs site.
- [Zensical](https://zensical.org) builds it, from `zensical.toml`. Its authors also make
  Material for MkDocs, which gets no fixes after May 2027 and points its users to Zensical. It
  is MIT, and a dependency group of its own, `docs`, so it never reaches a user of archkeep.
- The Pages workflow publishes it under `docs/` next to the demo, at
  <https://liorhalfon.github.io/archkeep/docs/>. Read the Docs would host it as well, but it is
  one more account and service for something Pages already does.
- The numbered files and the decisions stay out of the site. They are for people working on
  archkeep, and would crowd the search of people using it.
- `docs/06-using-archkeep-in-a-repo.md` stays as a signpost. Installed plugins, releases on
  PyPI and other sites link to its headings.

## Consequences

- CI builds the site in strict mode, so a broken link or anchor between its pages fails.
- A page of the site links to an ADR by its full GitHub address, which that check does not
  follow.
- Zensical is young, before 1.0. The pages are plain Markdown that GitHub shows too, so moving
  to another generator means rewriting `zensical.toml` only.
- `docs-theme/partials/header.html` is a copy of Zensical's header with two links added, since
  no setting does it. After an upgrade of Zensical, compare it with the new original.
- The site shows the docs of `main`, not of a release.
