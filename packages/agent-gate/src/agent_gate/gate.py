"""The tool gateway: every proposed call passes through here first."""

from __future__ import annotations

import functools
from collections.abc import Callable, Iterable

from .guardrail import RepeatedWriteGuardrail, WriteObservation
from .types import Capabilities, Decision, Tool


class CapabilityDenied(PermissionError):
    """Raised by :meth:`CapabilityGate.protect` when a call is refused."""

    def __init__(self, decision: Decision) -> None:
        self.decision = decision
        super().__init__(f"{decision.tool} denied: {decision.reason}")


class CapabilityGate:
    """Decides whether a proposed tool call may execute.

    The gate is deliberately framework-free. It takes the capabilities that
    apply to the caller and a tool name, and returns a decision with a reason
    you can log, show to a user, or replay later.
    """

    def __init__(
        self,
        tools: Iterable[Tool],
        guardrail: RepeatedWriteGuardrail | None = None,
    ) -> None:
        self.tools = {tool.name: tool for tool in tools}
        self.guardrail = guardrail

    def tool(self, name: str) -> Tool | None:
        return self.tools.get(name)

    def authorize(self, capabilities: Capabilities, tool_name: str) -> Decision:
        tool = self.tools.get(tool_name)
        if tool is None:
            return Decision(tool=tool_name, allowed=False, reason="unknown_tool", write=False)

        if not capabilities.enabled:
            return Decision(tool_name, False, "agent_disabled", tool.write)

        if tool.write and not capabilities.write_access:
            return Decision(tool_name, False, "write_access_off", True)

        if tool.write and capabilities.autonomy == "suggest":
            return Decision(tool_name, False, "approval_required", True)

        return Decision(tool_name, True, "allowed", tool.write)

    def observe_write(self, segment: str, tool_name: str) -> WriteObservation | None:
        """Record a completed write, or return ``None`` for read-only tools."""
        tool = self.tools.get(tool_name)
        if tool is None or not tool.write or self.guardrail is None:
            return None
        return self.guardrail.observe(segment)

    def protect(
        self,
        tool_name: str,
        capabilities: Capabilities | Callable[[], Capabilities],
    ) -> Callable:
        """Wrap a function so it cannot run when the gate denies the tool.

        ``capabilities`` may be a callable when the flags should be read at
        call time rather than at decoration time.
        """

        def decorator(function: Callable) -> Callable:
            @functools.wraps(function)
            def wrapper(*args, **kwargs):
                current = capabilities() if callable(capabilities) else capabilities
                decision = self.authorize(current, tool_name)
                if decision.denied:
                    raise CapabilityDenied(decision)
                return function(*args, **kwargs)

            return wrapper

        return decorator
