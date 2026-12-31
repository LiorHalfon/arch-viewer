# archkeep-hosted

A service that draws the architecture map of any public Python repo on GitHub. Swap
`github.com` for the service's address in a repo's link and the viewer opens on it.

It downloads the repo's archive, keeps the `.py` files, reads their imports with archkeep
and saves the map on disk. It never runs the repo's code.

## Run it

```
cd hosted
uv sync
uv run archkeep-hosted            # same as: uv run archkeep-hosted serve
uv run archkeep-hosted stats      # the counts, as JSON
```

At the start it queues a map for each repo on the home page that has none.

## The home page

`src/archkeep_hosted/site/home.html` holds its words and `site.css` its looks. Its pictures
come from the real viewer on `examples/shop`. When the viewer or the shop looks different, take
them again and look at them:

```
uv run scripts/capture_home.py
```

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
| `HOSTED_MAPS_GB` | `4` | The most saved maps (`.json.gz`) to keep, in GB. Oldest-opened go first. Leave room on the disk for the counts and temporary files. |
| `HOSTED_ANALYTICS_TOKEN` | none | The site's token from Cloudflare Web Analytics. With it, the home page and the saved maps count visits (ADR 0053). It is not a secret: it is in the page. |

The service contacts `api.github.com` and `codeload.github.com` only. Those addresses are
not settings.

The access log is off: it would write visitors' addresses and every repo name they type. A
host in front can still keep one. Railway does, for 7 days on its Hobby plan: the visitor's
address and the path of each request.

`/_health` answers `ok` while the service runs.

## Tests

```
uv run pytest --cov
```

`tests/test_browser.py` drives the real service in a real browser, against a local fake
GitHub. It uses Playwright's own Chromium if it is installed, else the installed Chrome,
else it skips. `HOSTED_REQUIRE_BROWSER=1` turns that skip into a failure; CI sets it.
To install Chromium: `uv run playwright install chromium`.

## The image

`hosted/Dockerfile` builds the service. Build from the repo's top, since it installs
archkeep from the folder above `hosted/`:

```
docker build -f hosted/Dockerfile .
```

`hosted/Dockerfile.dockerignore` keeps everything but the package's sources out of the
build. The container starts as root only to give `/data` to the user `app`, then runs the
service as `app`. `bash hosted/scripts/check_image.sh` builds the image and runs it with a
root-owned volume and no network; CI runs it as the `image` job.

### On Railway

`railway.toml` is closed to new services, so set these on the service:

| Setting | Value |
| --- | --- |
| Source | this repo, branch `main`, root directory left empty |
| Wait for CI | on, so a push deploys only after its checks pass |
| Dockerfile path | `hosted/Dockerfile` |
| Watch paths | `/src/**`, `/hosted/**`, `/pyproject.toml` |
| Healthcheck path | `/_health` |
| Replica limits | 1 vCPU and 3 GB: two analyses of 1 GB each, and the server |
| Volume | mounted at `/data` |

The replica limits are the cap on cost, and they cover processor and memory but not traffic.
Railway's hard spending limit covers the whole workspace, and reaching it takes every service
in the workspace offline. Set it only where nothing else runs.

Then set these variables:

- `HOSTED_ADDRESS=https://archkeep.dev`. It goes into every saved map's About badge, so a new
  address needs a higher `FORMAT` in `store.py` too, which redraws each map when it is next
  opened.
- `HOSTED_VISITOR_HEADER=X-Real-IP`: without it every visitor looks like one visitor.
- `GITHUB_TOKEN`: a token that can read public data only.
- `HOSTED_DATA=/data`.
- `HOSTED_ANALYTICS_TOKEN`: from the snippet Cloudflare shows for `archkeep.dev` under Web
  Analytics. Remove it to stop counting; the privacy note goes with it.
- `HOSTED_MAPS_GB`: the default of `4` suits Railway's Hobby volume, which is capped at 5 GB.

The domain's DNS is at Cloudflare. Keep its record for the site on "DNS only": behind
Cloudflare's proxy, `X-Real-IP` may hold Cloudflare's address instead of the visitor's, and
many visitors would then share one hourly limit.
