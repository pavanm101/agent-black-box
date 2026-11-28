"""OpenAI Agents SDK adapter: a tool input guardrail backed by the gate.

Install with ``pip install -e 'packages/agent-gate[openai]'``.

Usage::

    from agents import Agent, function_tool
    from agent_gate.integrations.openai_agents import capability_guardrail

    @function_tool(tool_input_guardrails=[capability_guardrail(gate, reader.evaluate)])
    def issue_refund(amount: float) -> str: ...
"""

from __future__ import annotations

from collections.abc import Callable

from ..gate import CapabilityGate
from ..types import Capabilities
from .base import authorize_tool


def capability_guardrail(
    gate: CapabilityGate,
    capabilities: Capabilities | Callable[[], Capabilities],
):
    """Build a tool input guardrail that blocks denied tools before execution."""
    from agents import ToolGuardrailFunctionOutput
    from agents.decorators import tool_input_guardrail

    @tool_input_guardrail(name="agent_gate_capability")
    def guardrail(data):
        tool_name = getattr(data.context, "tool_name", None)
        if tool_name is None:
            tool = getattr(data.context, "tool", None)
            tool_name = getattr(tool, "name", None)
        if tool_name is None:
            return ToolGuardrailFunctionOutput.allow(
                output_info={"skipped": "no tool name in context"}
            )

        decision = authorize_tool(gate, capabilities, tool_name)
        if decision.denied:
            return ToolGuardrailFunctionOutput.reject_content(
                f"Capability denied for {tool_name}: {decision.reason}.",
                output_info=decision.__dict__,
            )
        return ToolGuardrailFunctionOutput.allow(output_info=decision.__dict__)

    return guardrail
