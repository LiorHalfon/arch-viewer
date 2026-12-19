"""The API's Tracker on PostHog: record events, and count a month's visitors."""

import json
from urllib.request import Request, urlopen

from posthog import Posthog

from shop.api.tracking import REQUEST, Tracker


class PostHogAnalytics(Tracker):
    def __init__(
        self,
        project_key: str,
        host: str,
        project_id: str,
        personal_key: str,
        disabled: bool = False,
    ) -> None:
        self.client = Posthog(project_key, host=host, disabled=disabled)
        self.host, self.project_id, self.personal_key = host, project_id, personal_key
        self.disabled = disabled

    def track(self, visitor: str, event: str, properties: dict[str, object] | None = None) -> None:
        self.client.capture(event, distinct_id=visitor, properties=properties or {})

    def visitors(self, year: int, month: int) -> int:
        """How many visitors made a request to the API that month."""
        if self.disabled:
            return 0
        query = (
            f"SELECT count(DISTINCT distinct_id) FROM events WHERE event = '{REQUEST}'"
            f" AND toYear(timestamp) = {year} AND toMonth(timestamp) = {month}"
        )
        request = Request(
            f"{self.host}/api/projects/{self.project_id}/query/",
            data=json.dumps({"query": {"kind": "HogQLQuery", "query": query}}).encode(),
            headers={
                "Authorization": f"Bearer {self.personal_key}",
                "Content-Type": "application/json",
            },
        )
        with urlopen(request) as response:
            return int(json.load(response)["results"][0][0])
