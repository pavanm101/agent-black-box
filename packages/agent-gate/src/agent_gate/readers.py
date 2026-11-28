"""Flag readers. Swap the reader, keep the gate."""

from __future__ import annotations

from typing import Protocol

from flagsmith import Flagsmith

from .types import Capabilities


class FlagReader(Protocol):
    """Anything that can turn an identity into capabilities."""

    def evaluate(self, user_id: str, traits: dict) -> Capabilities: ...


class FlagsmithFlagReader:
    """Reads identity flags from Flagsmith with the server-side SDK key.

    Traits drive the segments, so the same flag can be on for a beta segment
    and off for everyone else without a deploy.
    """

    def __init__(self, server_key: str, api_url: str) -> None:
        self.client = Flagsmith(
            environment_key=server_key,
            api_url=api_url.rstrip("/") + "/",
        )

    @staticmethod
    def _source(flag) -> str:
        reason = (flag.reason if flag else "") or ""
        if "segment=" in reason:
            segment = reason.split("segment=", 1)[1].split(";", 1)[0].strip()
            return f"segment:{segment}"
        return "flagsmith"

    def evaluate(self, user_id: str, traits: dict) -> Capabilities:
        flags = self.client.get_identity_flags(identifier=user_id, traits=traits)
        enabled = flags.get_flag("agent_enabled")
        write_access = flags.get_flag("agent_tool_write_access")
        autonomy = flags.get_flag("agent_autonomy")

        return Capabilities(
            enabled=bool(enabled and enabled.enabled),
            write_access=bool(write_access and write_access.enabled),
            autonomy=str(autonomy.value) if autonomy and autonomy.value else "suggest",
            sources={
                "agent_enabled": self._source(enabled),
                "agent_tool_write_access": self._source(write_access),
                "agent_autonomy": self._source(autonomy),
            },
        )
