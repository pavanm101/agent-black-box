from __future__ import annotations

from collections.abc import Callable

from ..gate import CapabilityGate
from ..types import Capabilities, Decision


def resolve_capabilities(
    capabilities: Capabilities | Callable[[], Capabilities],
) -> Capabilities:
    """Allow a fresh flag read on every tool call when a callable is passed."""
    return capabilities() if callable(capabilities) else capabilities


def authorize_tool(
    gate: CapabilityGate,
    capabilities: Capabilities | Callable[[], Capabilities],
    tool_name: str,
) -> Decision:
    """The framework-independent core of every adapter."""
    decision = gate.authorize(resolve_capabilities(capabilities), tool_name)
    if decision.denied and tool_name not in gate.tools:
        # Unknown tools are never allowed; frameworks may pass wrapper names.
        return decision
    return decision
