"""What the API tracks about its visitors: the event names, and the Tracker interface that
analytics implements with the service it tracks with."""

from typing import Protocol

REQUEST = "api request"
ORDER_PLACED = "order placed"


class Tracker(Protocol):
    def track(
        self, visitor: str, event: str, properties: dict[str, object] | None = None
    ) -> None: ...

    def visitors(self, year: int, month: int) -> int:
        """How many visitors made a request to the API that month."""
        ...
