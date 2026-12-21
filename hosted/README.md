# archview-hosted

A service that draws the architecture map of any public Python repo on GitHub. Swap
`github.com` for the service's address in a repo's link and the viewer opens on it.

It downloads the repo's archive, keeps the `.py` files, reads their imports with archview
and saves the map on disk. It never runs the repo's code.

## Run it

```
cd hosted
uv sync
uv run archview-hosted            # same as: uv run archview-hosted serve
uv run archview-hosted stats      # the counts, as JSON
```

At the start it queues a map for each repo on the home page that has none.

## Settings

All come from the environment.

| Name | Default | What it is |
| --- | --- | --- |
| `HOSTED_ADDRESS` | `http://localhost:<port>` | The service's public address, used in links and badges. |
| `HOSTED_DATA` | `./data` | Where saved maps and counts are kept. |
| `GITHUB_TOKEN` | none | A token for GitHub's API, to raise its rate limit. Never logged. |
| `PORT` | `8000` | The port to listen on. |
| `HOSTED_HOST` | `127.0.0.1` | The address to listen on. The Docker image sets `0.0.0.0`. |
| `HOSTED_VISITOR_HEADER` | none | A header that holds the visitor's address, when a proxy sits in front. |

The service contacts `api.github.com` and `codeload.github.com` only. Those addresses are
not settings.

The access log is off: it would write visitors' addresses and every repo name they type.

## Tests

```
uv run pytest --cov
```

`tests/test_browser.py` drives the real service in a real browser, against a local fake
GitHub. It uses Playwright's own Chromium if it is installed, else the installed Chrome,
else it skips. `HOSTED_REQUIRE_BROWSER=1` turns that skip into a failure; CI sets it.
To install Chromium: `uv run playwright install chromium`.
