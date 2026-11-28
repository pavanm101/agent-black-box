from typing import Protocol

from agent_gate import Capabilities, FlagsmithFlagReader, SegmentRevoker


class FlagBackend(Protocol):
    def evaluate(self, user_id: str, traits: dict) -> Capabilities: ...
    def revoke_write(self, segment: str = "beta-testers") -> bool: ...
    def reset(self) -> None: ...
    def describe(self, user_id: str, traits: dict) -> dict: ...


def _describe(mode: str, flags: Capabilities, user_id: str, traits: dict) -> dict:
    return {
        "mode": mode,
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


class LocalFlagBackend:
    """Offline demo backend used when no Flagsmith instance is configured."""

    def __init__(self) -> None:
        self.reset()

    def reset(self) -> None:
        self.agent_enabled = True
        self.beta_write_access = True
        self.beta_autonomy = "execute"

    def evaluate(self, user_id: str, traits: dict) -> Capabilities:
        is_beta = bool(traits.get("beta"))
        return Capabilities(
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
        return _describe("local-demo", self.evaluate(user_id, traits), user_id, traits)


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
        self.reader = FlagsmithFlagReader(server_key=server_key, api_url=api_url)
        self.revoker = SegmentRevoker(
            api_url=api_url,
            admin_token=admin_token,
            environment_key=environment_key,
            feature_id=write_feature_id,
            segment_id=beta_segment_id,
            segment_name=beta_segment_name,
        )

    def evaluate(self, user_id: str, traits: dict) -> Capabilities:
        return self.reader.evaluate(user_id, traits)

    def revoke_write(self, segment: str = "beta-testers") -> bool:
        return self.revoker.revoke(segment)

    def reset(self) -> None:
        """Restore the beta segment's write override for a repeatable demo."""
        self.revoker.restore()

    def describe(self, user_id: str, traits: dict) -> dict:
        return _describe(
            "flagsmith-self-hosted",
            self.evaluate(user_id, traits),
            user_id,
            traits,
        )
