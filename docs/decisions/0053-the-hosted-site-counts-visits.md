# 53. The hosted site counts visits

Date: 2026-12-31

## Status

Accepted. Changes the Privacy part of ADR 0042, which said "no third-party analytics", and the
content security policy that ADR 0051 left alone.

## Context

`archkeep.dev` is being shared, and nothing says how many people come or from where. The service
counts opens per map, and Railway's request log is kept for 7 days.

## Decision

- Cloudflare Web Analytics counts visits. It is free, sets no cookies, and the domain is already
  at Cloudflare. PostHog could also count events, but it is heavier and collects more about each
  visitor.
- The home page and the saved maps carry its script, and no other page does. The address of a
  waiting page, a "no map" page or a mistyped one can hold the name of a private repo, and we do
  not pass such a name on, as we do not log it.
- The script needs three exceptions, on those pages only: its own address in `script-src`,
  `cloudflareinsights.com` in `connect-src`, and `Referrer-Policy: strict-origin`, because
  Cloudflare requires a `Referer`. It gives the site's address and not the page's path. Every
  other answer keeps the strict headers.
- Moving inside a map is not counted (`"spa": false`).
- The token is a setting, `HOSTED_ANALYTICS_TOKEN`. Without it there is no script, no exception
  and no note, so a local run or someone else's copy counts nothing.
- The home page says what is counted, and that Railway keeps a request log.

## Consequences

- The script is Cloudflare's and has no fixed version, so it cannot be pinned with `integrity`.
  We trust Cloudflare not to serve a bad one to these pages.
- Visitors with an ad blocker are not counted, so the numbers are low.
- Visits that end on a page without a map are not counted either.
- The domain stays "DNS only" at Cloudflare, so Cloudflare cannot add the script by itself.
