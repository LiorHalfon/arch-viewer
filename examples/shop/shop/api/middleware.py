"""Record every request in analytics."""

from collections.abc import Awaitable, Callable

from fastapi import Request, Response

from shop.analytics import events
from shop.api.dependencies import visitor


async def track_requests(
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    path = {"path": request.url.path}
    request.app.state.analytics.track(visitor(request), events.REQUEST, path)
    return await call_next(request)
