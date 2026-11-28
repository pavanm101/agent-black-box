"""A minimal agent with a capability gate. No config needed.

Swap ``current_capabilities`` for a FlagsmithFlagReader to make the same gate
read live flags from Flagsmith:

    reader = FlagsmithFlagReader(server_key="ser.xxx", api_url="http://127.0.0.1:8009/api/v1/")
    capabilities = reader.evaluate(user_id, traits)
"""

from __future__ import annotations

from pathlib import Path

from agent_gate import (
    Capabilities,
    CapabilityGate,
    JsonlRecorder,
    RepeatedWriteGuardrail,
    Tool,
)

recorder = JsonlRecorder(Path(__file__).with_name("blackbox.jsonl"))
gate = CapabilityGate(
    tools=[
        Tool("search_docs", write=False, description="Read documentation."),
        Tool("send_email", write=True, description="Send an email (sandbox here)."),
    ],
    guardrail=RepeatedWriteGuardrail(threshold=2, window_seconds=60),
)


def current_capabilities(user_id: str, traits: dict) -> Capabilities:
    # Replace this function with FlagsmithFlagReader(...).evaluate(user_id, traits).
    return Capabilities(
        enabled=True,
        write_access=bool(traits.get("beta")),
        autonomy="execute",
    )


def run(user_id: str, traits: dict, tool: str, action) -> None:
    capabilities = current_capabilities(user_id, traits)
    decision = gate.authorize(capabilities, tool)

    recorder.record(
        "policy_decision",
        "tool-gateway",
        {"user_id": user_id, "tool": tool, "allowed": decision.allowed, "reason": decision.reason},
    )
    if decision.denied:
        print(f"DENIED  {tool}: {decision.reason}")
        return

    result = action()
    recorder.record("tool_call", "agent", {"tool": tool, "result": result})

    observation = gate.observe_write("beta-testers", tool)
    if observation and observation.trip:
        recorder.record("guardrail_trip", "watcher", observation.trip.__dict__)
        # With Flagsmith: SegmentRevoker(...).revoke("beta-testers")

    print(f"ALLOWED {tool}: {result}")


if __name__ == "__main__":
    run("demo-user", {"beta": True}, "send_email", lambda: "email sent (sandbox)")
    run("demo-user", {"beta": True}, "send_email", lambda: "email sent (sandbox)")
    run("free-user", {"beta": False}, "send_email", lambda: "email sent (sandbox)")
