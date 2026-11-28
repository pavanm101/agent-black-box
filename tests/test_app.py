import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from agent import RuleProposer  # noqa: E402
from config import Settings  # noqa: E402
from events import EventStore  # noqa: E402
from flags import LocalFlagBackend  # noqa: E402
from main import create_app  # noqa: E402


@pytest.fixture()
def harness(tmp_path):
    settings = Settings(database_path=str(tmp_path / "events.db"))
    flags = LocalFlagBackend()
    store = EventStore(settings.database_path)
    app = create_app(settings=settings, store=store, flags=flags, proposer=RuleProposer())
    return {"app": app, "flags": flags, "store": store}


def client_for(harness):
    return TestClient(harness["app"])


def send(client, user_id, message, session_id="test-session"):
    return client.post(
        "/api/chat",
        json={"session_id": session_id, "user_id": user_id, "message": message},
    )


def test_health_and_frontend(harness):
    client = client_for(harness)
    assert client.get("/api/health").json() == {"status": "ok"}
    page = client.get("/")
    assert page.status_code == 200
    assert "Agent Black Box" in page.text


def test_beta_user_gets_two_refunds_then_loses_write_access(harness):
    client = client_for(harness)
    first = send(client, "beta-user", "Refund order 1042 for £49")
    assert first.status_code == 200
    assert "Sandbox refund issued" in first.json()["message"]
    assert first.json()["state"]["flags"]["flags"]["agent_tool_write_access"]["value"] is True

    second = send(client, "beta-user", "Refund order 1042 for £49")
    assert second.status_code == 200
    assert second.json()["state"]["flags"]["flags"]["agent_tool_write_access"]["value"] is False
    assert second.json()["state"]["incident_summary"] is not None

    third = send(client, "beta-user", "Refund order 1042 again")
    assert third.status_code == 200
    assert "cannot issue refunds right now" in third.json()["message"]

    events = third.json()["state"]["events"]
    types = [event["type"] for event in events]
    assert "guardrail_trigger" in types
    assert "flag_change" in types
    assert types.count("tool_call") == 2
    assert types.count("policy_decision") == 3
    denied = [event for event in events if event["type"] == "policy_decision" and not event["payload"]["allowed"]]
    assert denied[-1]["payload"]["reason"] == "write_access_off"


def test_free_user_is_denied_write_from_the_start(harness):
    client = client_for(harness)
    result = send(client, "free-user", "Refund order 1042 for £49")
    assert result.status_code == 200
    assert "cannot issue refunds" in result.json()["message"]
    assert result.json()["state"]["flags"]["flags"]["agent_tool_write_access"]["value"] is False
    events = result.json()["state"]["events"]
    denied = [event for event in events if event["type"] == "policy_decision"]
    assert denied and denied[-1]["payload"]["reason"] == "write_access_off"
    assert not any(event["type"] == "guardrail_trigger" for event in events)


def test_free_user_can_still_look_up_an_order(harness):
    client = client_for(harness)
    result = send(client, "free-user", "Look up order 1042")
    assert result.status_code == 200
    assert "in transit" in result.json()["message"]
    events = result.json()["state"]["events"]
    assert any(event["type"] == "tool_call" and event["payload"]["tool"] == "lookup_order" for event in events)


def test_agent_disabled_blocks_every_tool(harness):
    harness["flags"].agent_enabled = False
    client = client_for(harness)
    result = send(client, "beta-user", "Look up order 1042")
    assert result.status_code == 200
    assert "agent is currently disabled" in result.json()["message"]
    events = result.json()["state"]["events"]
    denied = [event for event in events if event["type"] == "policy_decision"]
    assert denied[-1]["payload"]["reason"] == "agent_disabled"


def test_reset_restores_flags_and_clears_events(harness):
    client = client_for(harness)
    send(client, "beta-user", "Refund order 1042 for £49")
    send(client, "beta-user", "Refund order 1042 for £49")
    assert harness["flags"].beta_write_access is False

    assert client.post("/api/reset").json() == {"status": "reset"}
    state = client.get("/api/state?session_id=test-session&user_id=beta-user").json()
    assert state["events"] == []
    assert state["flags"]["flags"]["agent_tool_write_access"]["value"] is True
