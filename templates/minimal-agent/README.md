# Minimal agent starter

A 40-line agent with a capability gate, a repeated-write guardrail and a JSONL
flight recorder. It runs with no Flagsmith instance, then swaps in live flags
by changing one function.

## Run it

From the repository root:

```bash
pip install -r requirements.txt
python templates/minimal-agent/agent.py
```

Output:

```text
ALLOWED send_email: email sent (sandbox)
ALLOWED send_email: email sent (sandbox)
DENIED  send_email: write_access_off
```

Every decision and tool call is appended to `templates/minimal-agent/blackbox.jsonl`.
Replay it with the CLI:

```bash
agent-gate replay templates/minimal-agent/blackbox.jsonl
```

## Switch to live Flagsmith

Replace `current_capabilities` in `agent.py` with:

```python
from agent_gate import FlagsmithFlagReader

reader = FlagsmithFlagReader(
    server_key="ser.xxx",
    api_url="http://127.0.0.1:8009/api/v1/",
)

def current_capabilities(user_id, traits):
    return reader.evaluate(user_id, traits)
```

Then add a revoker where the comment sits in `run()`:

```python
from agent_gate import SegmentRevoker

revoker = SegmentRevoker(
    api_url="http://127.0.0.1:8009/api/v1/",
    admin_token="...",
    environment_key="...",
    feature_id=2,
    segment_id=1,
)
# on a trip:
revoker.revoke("beta-testers")
```

The full working version is `backend/agent.py` in this repository.
