# flagsmith-agent-gate

Capability gating for AI agents, controlled by [Flagsmith](https://flagsmith.com).

The model proposes a tool call. This package decides whether the gateway may
execute it, watches for repeated writes, and can revoke a capability through
the Flagsmith admin API so the next read sees it off.

The demo app in this repository is the reference implementation.

## Install

```bash
pip install -e packages/agent-gate
```

## Use it

```python
from agent_gate import (
    Capabilities,
    CapabilityGate,
    RepeatedWriteGuardrail,
    Tool,
)

gate = CapabilityGate(
    tools=[
        Tool("lookup_order"),
        Tool("issue_refund", write=True),
    ],
    guardrail=RepeatedWriteGuardrail(threshold=2, window_seconds=60),
)

# Whatever your flag source returns for this identity.
capabilities = Capabilities(enabled=True, write_access=True, autonomy="execute")

decision = gate.authorize(capabilities, "issue_refund")
if decision.allowed:
    issue_refund()
    observation = gate.observe_write("beta-testers", "issue_refund")
    if observation and observation.trip:
        revoker.revoke("beta-testers")  # flip the Flagsmith segment override
```

`Decision.reason` is one of `allowed`, `agent_disabled`, `write_access_off`,
`approval_required` or `unknown_tool`. Log it next to the tool call and you have
the causal chain a reviewer needs.

## Reading flags from Flagsmith

```python
from agent_gate import FlagsmithFlagReader

reader = FlagsmithFlagReader(
    server_key="ser.xxx",
    api_url="http://127.0.0.1:8009/api/v1/",
)
capabilities = reader.evaluate("beta-user", {"beta": True, "plan": "pro"})
```

## Revoking a capability

```python
from agent_gate import SegmentRevoker

revoker = SegmentRevoker(
    api_url="http://127.0.0.1:8009/api/v1/",
    admin_token="...",
    environment_key="...",
    feature_id=2,
    segment_id=1,
    segment_name="beta-testers",
)
revoker.revoke()      # segment override -> off, verified by read-back
revoker.restore()     # segment override -> on
```

`revoke()` reads the feature back after the PATCH and returns `True` only when
the override actually changed.

## Recording

`MemoryRecorder` keeps events in a list. `JsonlRecorder` appends one JSON
object per line, so a run can be replayed or shipped to a log store.

## Design notes

- The gate is framework-free: it takes capabilities and a tool name, and
  returns a decision. No HTTP, no model SDK, no globals.
- The guardrail reports a trip; it does not revoke. The caller decides which
  flag to change, so policy stays testable and the side effect stays explicit.
- Revocation is verified, not assumed.
