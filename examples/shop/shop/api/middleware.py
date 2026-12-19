"""Track every request."""

from collections.abc import Awaitable, Callable

from fastapi import Request, Response

from shop.api.dependencies import visitor
from shop.api.tracking import REQUEST


async def track_requests(
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    path = {"path": request.url.path}
    request.app.state.tracker.track(visitor(request), REQUEST, path)
    return await call_next(request)
