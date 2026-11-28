from __future__ import annotations

import pytest

from agent_gate import (
    Capabilities,
    CapabilityDenied,
    CapabilityGate,
    JsonlRecorder,
    MemoryRecorder,
    RepeatedWriteGuardrail,
    Tool,
    future_api_base,
)
from agent_gate.integrations.base import authorize_tool, resolve_capabilities


def gate(**guardrail) -> CapabilityGate:
    return CapabilityGate(
        tools=[
            Tool("lookup_order"),
            Tool("issue_refund", write=True),
        ],
        guardrail=RepeatedWriteGuardrail(**guardrail) if guardrail else None,
    )


def caps(enabled=True, write=True, autonomy="execute") -> Capabilities:
    return Capabilities(enabled=enabled, write_access=write, autonomy=autonomy)


def test_read_tool_is_allowed_without_write_access():
    decision = gate().authorize(caps(write=False), "lookup_order")
    assert decision.allowed
    assert decision.reason == "allowed"


def test_write_tool_is_denied_when_the_flag_is_off():
    decision = gate().authorize(caps(write=False), "issue_refund")
    assert decision.denied
    assert decision.reason == "write_access_off"
    assert decision.write


def test_agent_kill_switch_blocks_every_tool():
    decision = gate().authorize(caps(enabled=False), "lookup_order")
    assert decision.reason == "agent_disabled"


def test_suggest_mode_stops_a_write_for_approval():
    decision = gate().authorize(caps(autonomy="suggest"), "issue_refund")
    assert decision.reason == "approval_required"


def test_unknown_tool_is_denied():
    decision = gate().authorize(caps(), "drop_database")
    assert decision.denied
    assert decision.reason == "unknown_tool"


def test_guardrail_trips_on_the_second_write():
    gate_ = gate(threshold=2, window_seconds=60)
    first = gate_.observe_write("beta-testers", "issue_refund")
    assert first is not None
    assert first.attempts == 1
    assert first.trip is None

    second = gate_.observe_write("beta-testers", "issue_refund")
    assert second is not None
    assert second.trip is not None
    assert second.trip.action == "revoke_write_access"
    assert second.trip.attempts == 2


def test_guardrail_ignores_read_tools_and_other_segments():
    gate_ = gate(threshold=1)
    assert gate_.observe_write("beta-testers", "lookup_order") is None
    assert gate_.observe_write("beta-testers", "issue_refund").trip is not None
    assert gate_.observe_write("free-users", "issue_refund").trip is not None


def test_guardrail_forgets_attempts_outside_the_window():
    now = [0.0]
    guardrail = RepeatedWriteGuardrail(threshold=2, window_seconds=10, clock=lambda: now[0])
    guardrail.observe("beta-testers")
    now[0] = 11.0
    observation = guardrail.observe("beta-testers")
    assert observation.attempts == 1
    assert observation.trip is None


def test_guardrail_reset_clears_state():
    guardrail = RepeatedWriteGuardrail(threshold=1)
    guardrail.observe("beta-testers")
    guardrail.reset()
    assert guardrail.count("beta-testers") == 0


def test_jsonl_recorder_round_trips(tmp_path):
    recorder = JsonlRecorder(tmp_path / "events.jsonl")
    recorder.record("policy_decision", "gateway", {"allowed": False})
    recorder.record("flag_change", "watcher", {"new_value": False})

    events = recorder.read()
    assert [event["type"] for event in events] == ["policy_decision", "flag_change"]
    assert events[0]["payload"] == {"allowed": False}
    assert events[1]["id"] == 2


def test_memory_recorder_numbers_events():
    recorder = MemoryRecorder()
    assert recorder.record("a", "b", {})["id"] == 1
    assert recorder.record("a", "b", {})["id"] == 2
    recorder.reset()
    assert recorder.events == []


def test_future_api_base_handles_the_standard_prefix():
    assert (
        future_api_base("http://127.0.0.1:8009/api/v1/")
        == "http://127.0.0.1:8009/api/__future__/"
    )
    assert (
        future_api_base("https://flags.example.com/api/v1")
        == "https://flags.example.com/api/__future__/"
    )


def test_guardrail_rejects_nonsense_configuration():
    with pytest.raises(ValueError):
        RepeatedWriteGuardrail(threshold=0)
    with pytest.raises(ValueError):
        RepeatedWriteGuardrail(window_seconds=0)


def test_protect_stops_a_denied_tool_before_it_runs():
    gate_ = gate()
    calls: list[str] = []

    @gate_.protect("issue_refund", caps(write=False))
    def refund() -> str:
        calls.append("ran")
        return "sent"

    with pytest.raises(CapabilityDenied) as caught:
        refund()
    assert caught.value.decision.reason == "write_access_off"
    assert calls == []


def test_protect_reads_capabilities_at_call_time():
    gate_ = gate()
    state = {"caps": caps(write=False)}

    @gate_.protect("issue_refund", lambda: state["caps"])
    def refund() -> str:
        return "sent"

    with pytest.raises(CapabilityDenied):
        refund()
    state["caps"] = caps(write=True)
    assert refund() == "sent"


def test_adapter_reads_capabilities_at_call_time():
    gate_ = gate()
    assert authorize_tool(gate_, lambda: caps(write=True), "issue_refund").allowed
    assert (
        authorize_tool(gate_, lambda: caps(write=False), "issue_refund").reason
        == "write_access_off"
    )


def test_resolve_capabilities_accepts_a_value():
    value = caps()
    assert resolve_capabilities(value) is value
