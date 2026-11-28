from dataclasses import dataclass
from urllib.parse import urlsplit, urlunsplit

import requests
from flagsmith import Flagsmith


@dataclass(frozen=True)
class AgentFlags:
    enabled: bool
    write_access: bool
    autonomy: str
    sources: dict[str, str]


class LocalFlagBackend:
    """Offline demo backend used when no Flagsmith instance is configured."""

    def __init__(self) -> None:
        self.reset()

    def reset(self) -> None:
        self.agent_enabled = True
        self.beta_write_access = True
        self.beta_autonomy = "execute"

    def evaluate(self, user_id: str, traits: dict) -> AgentFlags:
        is_beta = bool(traits.get("beta"))
        return AgentFlags(
            enabled=self.agent_enabled,
            write_access=self.beta_write_access if is_beta else False,
            autonomy=self.beta_autonomy if is_beta else "suggest",
            sources={
                "agent_enabled": "default",
                "agent_tool_write_access": (
                    "segment:beta-testers" if is_beta else "default"
                ),
                "agent_autonomy": (
                    "segment:beta-testers" if is_beta else "default"
                ),
            },
        )

    def revoke_write(self, segment: str = "beta-testers") -> bool:
        if segment == "beta-testers" and self.beta_write_access:
            self.beta_write_access = False
            return True
        return False

    def describe(self, user_id: str, traits: dict) -> dict:
        flags = self.evaluate(user_id, traits)
        return {
            "mode": "local-demo",
            "user_id": user_id,
            "traits": traits,
            "flags": {
                "agent_enabled": {
                    "value": flags.enabled,
                    "source": flags.sources["agent_enabled"],
                },
                "agent_tool_write_access": {
                    "value": flags.write_access,
                    "source": flags.sources["agent_tool_write_access"],
                },
                "agent_autonomy": {
                    "value": flags.autonomy,
                    "source": flags.sources["agent_autonomy"],
                },
            },
        }


class FlagsmithFlagBackend:
    """Reads flags from a self-hosted Flagsmith instance.

    Evaluation uses the server-side SDK key. Revocation writes the beta
    segment's override through the Flagsmith admin API, so the next SDK read
    sees the capability as off without a deploy.
    """

    def __init__(
        self,
        api_url: str,
        server_key: str,
        admin_token: str,
        environment_key: str,
        write_feature_id: int,
        beta_segment_id: int,
        beta_segment_name: str = "beta-testers",
    ) -> None:
        self.api_url = api_url.rstrip("/") + "/"
        self.future_url = self._future_base(self.api_url)
        self.environment_key = environment_key
        self.write_feature_id = write_feature_id
        self.beta_segment_id = beta_segment_id
        self.beta_segment_name = beta_segment_name
        self.admin_headers = {"Authorization": f"Token {admin_token}"}
        self.client = Flagsmith(
            environment_key=server_key,
            api_url=self.api_url,
        )

    @staticmethod
    def _future_base(api_url: str) -> str:
        """Turn http://host/api/v1/ into http://host/api/__future__/."""
        parts = urlsplit(api_url)
        path = parts.path
        if path.endswith("/api/v1/"):
            path = path[: -len("/api/v1/")] + "/api/__future__/"
        else:
            path = path.rstrip("/") + "/__future__/"
        return urlunsplit((parts.scheme, parts.netloc, path, "", ""))

    @staticmethod
    def _source(flag) -> str:
        reason = flag.reason or ""
        if "segment=" in reason:
            segment = reason.split("segment=", 1)[1].split(";", 1)[0].strip()
            return f"segment:{segment}"
        return "flagsmith"

    def evaluate(self, user_id: str, traits: dict) -> AgentFlags:
        flags = self.client.get_identity_flags(
            identifier=user_id,
            traits=traits,
        )
        enabled = flags.get_flag("agent_enabled")
        write_access = flags.get_flag("agent_tool_write_access")
        autonomy = flags.get_flag("agent_autonomy")

        return AgentFlags(
            enabled=bool(enabled and enabled.enabled),
            write_access=bool(write_access and write_access.enabled),
            autonomy=str(autonomy.value) if autonomy and autonomy.value else "suggest",
            sources={
                "agent_enabled": self._source(enabled) if enabled else "flagsmith",
                "agent_tool_write_access": (
                    self._source(write_access) if write_access else "flagsmith"
                ),
                "agent_autonomy": (
                    self._source(autonomy) if autonomy else "flagsmith"
                ),
            },
        )

    def revoke_write(self, segment: str = "beta-testers") -> bool:
        if segment != self.beta_segment_name:
            return False

        url = (
            f"{self.future_url}environments/{self.environment_key}"
            f"/features/{self.write_feature_id}/"
        )
        response = requests.patch(
            url,
            headers=self.admin_headers,
            json={
                "segment_overrides": [
                    {
                        "segment": {"id": self.beta_segment_id},
                        "enabled": False,
                    }
                ]
            },
            timeout=10,
        )
        response.raise_for_status()

        # Confirm the write landed, rather than assuming a 200 means the
        # override changed.
        state = requests.get(url, headers=self.admin_headers, timeout=10)
        state.raise_for_status()
        for override in state.json().get("segment_overrides", []):
            if override.get("segment", {}).get("id") == self.beta_segment_id:
                return not bool(override.get("enabled"))
        return False

    def reset(self) -> None:
        """Restore the beta segment's write override for a repeatable demo."""
        url = (
            f"{self.future_url}environments/{self.environment_key}"
            f"/features/{self.write_feature_id}/"
        )
        requests.patch(
            url,
            headers=self.admin_headers,
            json={
                "segment_overrides": [
                    {
                        "segment": {"id": self.beta_segment_id},
                        "enabled": True,
                    }
                ]
            },
            timeout=10,
        ).raise_for_status()

    def describe(self, user_id: str, traits: dict) -> dict:
        flags = self.evaluate(user_id, traits)
        return {
            "mode": "flagsmith-self-hosted",
            "user_id": user_id,
            "traits": traits,
            "flags": {
                "agent_enabled": {
                    "value": flags.enabled,
                    "source": flags.sources["agent_enabled"],
                },
                "agent_tool_write_access": {
                    "value": flags.write_access,
                    "source": flags.sources["agent_tool_write_access"],
                },
                "agent_autonomy": {
                    "value": flags.autonomy,
                    "source": flags.sources["agent_autonomy"],
                },
            },
        }
