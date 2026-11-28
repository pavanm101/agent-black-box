"""Write a segment override through the Flagsmith admin API.

This is the part that makes revocation real: the next SDK read sees the new
value, with no deploy and no restart.
"""

from __future__ import annotations

from urllib.parse import urlsplit, urlunsplit

import requests


def future_api_base(api_url: str) -> str:
    """Turn ``http://host/api/v1/`` into ``http://host/api/__future__/``."""
    parts = urlsplit(api_url)
    path = parts.path.rstrip("/")
    if path.endswith("/api/v1"):
        path = path[: -len("/api/v1")] + "/api/__future__/"
    else:
        path = path + "/__future__/"
    return urlunsplit((parts.scheme, parts.netloc, path, "", ""))


class SegmentRevoker:
    """Flips a feature's segment override on or off, then verifies the write."""

    def __init__(
        self,
        api_url: str,
        admin_token: str,
        environment_key: str,
        feature_id: int,
        segment_id: int,
        segment_name: str = "beta-testers",
        timeout: float = 10.0,
    ) -> None:
        self.base = future_api_base(api_url.rstrip("/") + "/")
        self.environment_key = environment_key
        self.feature_id = feature_id
        self.segment_id = segment_id
        self.segment_name = segment_name
        self.timeout = timeout
        self.headers = {"Authorization": f"Token {admin_token}"}

    @property
    def url(self) -> str:
        return (
            f"{self.base}environments/{self.environment_key}"
            f"/features/{self.feature_id}/"
        )

    def _set(self, enabled: bool) -> bool:
        response = requests.patch(
            self.url,
            headers=self.headers,
            json={
                "segment_overrides": [
                    {"segment": {"id": self.segment_id}, "enabled": enabled}
                ]
            },
            timeout=self.timeout,
        )
        response.raise_for_status()

        # Confirm the write landed, rather than assuming a 200 means the
        # override changed.
        state = requests.get(self.url, headers=self.headers, timeout=self.timeout)
        state.raise_for_status()
        for override in state.json().get("segment_overrides", []):
            if override.get("segment", {}).get("id") == self.segment_id:
                return bool(override.get("enabled")) is enabled
        return False

    def revoke(self, segment: str | None = None) -> bool:
        """Turn the segment override off. Returns True when it took effect."""
        if segment is not None and segment != self.segment_name:
            return False
        return self._set(False)

    def restore(self) -> bool:
        """Turn the segment override back on, for a repeatable demo."""
        return self._set(True)
