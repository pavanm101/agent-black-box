"""LangChain adapter: ``wrap_tool_call`` middleware backed by the gate.

Install with ``pip install -e 'packages/agent-gate[langchain]'``.

Usage::

    from langchain.agents import create_agent
    from agent_gate.integrations.langchain import capability_middleware

    agent = create_agent(model, tools, middleware=[capability_middleware(gate, caps)])
"""

from __future__ import annotations

from collections.abc import Callable

from langchain.agents.middleware import wrap_tool_call
from langchain_core.messages import ToolMessage

from ..gate import CapabilityGate
from ..types import Capabilities
from .base import authorize_tool


def capability_middleware(
    gate: CapabilityGate,
    capabilities: Capabilities | Callable[[], Capabilities],
):
    """Build middleware that refuses a tool call before its handler runs."""

    @wrap_tool_call
    def middleware(request, handler):
        call = request.tool_call
        tool_name = call.get("name", "") if isinstance(call, dict) else getattr(call, "name", "")
        decision = authorize_tool(gate, capabilities, tool_name)
        if decision.denied:
            call_id = call.get("id", "") if isinstance(call, dict) else getattr(call, "id", "")
            return ToolMessage(
                content=f"Capability denied for {tool_name}: {decision.reason}.",
                tool_call_id=call_id,
            )
        return handler(request)

    return middleware
