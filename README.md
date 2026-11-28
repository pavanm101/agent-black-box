# Agent Black Box

**Toggle Wars 2026 · Track 03 — Build on Open Source Flagsmith**

Agent Black Box is a self-hosted Flagsmith-controlled runtime for an AI support agent. The model proposes tool calls; Flagsmith flags decide whether the tool gateway may execute them; a guardrail revokes write access when the agent misbehaves; and a flight recorder replays every flag check, decision, tool call and denial.

The point is simple: **the model is not the security boundary.** The flag is.

![Agent Black Box after the automatic revocation](frontend-effect/docs/effect-ui-scenario.png)

## What happens in the demo

1. `beta-user` asks for a £49 sandbox refund. `agent_tool_write_access` is **on** through the `beta-testers` segment.
2. The same user asks again. The second write trips the repeated-write guardrail.
3. The guardrail writes `agent_tool_write_access = off` for `beta-testers` through the Flagsmith Admin API.
4. A third refund is denied by the tool gateway **before** the sandbox tool runs.
5. The Black Box shows the causal chain: 23 events, including `guardrail_check`, `guardrail_trigger`, `flag_change` and `policy_decision`.
6. `free-user` never had write access, so the same refund is denied from the start.

## Architecture

```text
User message
   │
   ▼
Model proposer ── proposes issue_refund / lookup_order
   │
   ▼
Tool gateway ── reads Flagsmith identity flags for the user's traits
   │                 agent_enabled
   │                 agent_tool_write_access
   │                 agent_autonomy
   ├── allowed ──► sandbox tool ──► result
   └── denied  ──► policy_decision(reason)
   │
   ▼
Black Box event store (SQLite)
   user_message · model_proposal · flag_evaluation · policy_decision
   tool_call · tool_result · guardrail_check · guardrail_trigger
   flag_change · assistant_message
```

The guardrail watches write attempts per segment. On the second write inside 60 seconds it revokes the segment's write override. The next request reads the changed flag through the Flagsmith SDK and is refused by the gateway.

## Flags and segments

Created in the self-hosted Flagsmith project **Agent Black Box**, environment **Production**:

| Flag | Type | Default | `beta-testers` override |
|---|---|---|---|
| `agent_enabled` | boolean | on | — |
| `agent_tool_write_access` | boolean | off | **on** |
| `agent_autonomy` | string | `suggest` | `execute` |

| Segment | Rule |
|---|---|
| `beta-testers` | trait `beta` equals `true` |
| `free-users` | trait `beta` equals `false` |

## How Flagsmith is used

- The backend reads identity flags with the **Flagsmith Python SDK** (`get_identity_flags`) using the user's traits.
- The `beta-testers` segment supplies the write-access and autonomy overrides.
- The guardrail revokes write access with the **Flagsmith Admin API** (`/api/__future__/.../features/{id}/`), updating the segment override. No deploy and no model retrain.
- The next SDK read sees `agent_tool_write_access = off`; the gateway refuses the tool call.
- The dashboard shows the same flag values and segment override that the agent is using.

If you delete Flagsmith from this project, the revocation and denial disappear. That is deliberate: the flag is the mechanism.

## Run it

Prerequisites: Docker Desktop, Python 3.10+, and a browser.

### 1. Start self-hosted Flagsmith

```powershell
docker compose -f infra/flagsmith/docker-compose.yml up -d
```

Open `http://localhost:8009`. Register an admin user, then create an organisation if the fresh instance does not create one.

> The compose file maps Flagsmith to **8009** rather than 8000, so it does not collide with other local apps.

### 2. Seed the flags and segments

```powershell
$env:FLAGSMITH_URL="http://127.0.0.1:8009"
$env:FLAGSMITH_EMAIL="you@example.com"
$env:FLAGSMITH_PASSWORD="your-password"
python scripts/seed_flagsmith.py
```

The script is idempotent. It prints the values for `.env`.

### 3. Configure and run the app

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
# Paste the seed output into .env, then:
python -m uvicorn main:app --app-dir backend --reload --port 8010
```

Open `http://127.0.0.1:8010`.

### 4. Run the scenario

Click **Run scenario**. It resets the backend, selects `beta-user`, sends two refunds, trips the guardrail, sends the third refund, and leaves the incident in the Black Box.

Use **Reset** to re-enable the beta write override and clear the event log.

## Frontend

The app UI is built with [Effect UI](https://github.com/Effect-TS/ui) (`@effect/ui`) and served as static assets by FastAPI.

```powershell
cd frontend-effect
npx pnpm install
npx pnpm build
```

The Effect UI repository's only skill, `port-base-ui-component`, is for contributing a Base UI component to `packages/ui-kit`; it is not an app scaffold. The app follows the repository's `LLMS.md` and the skill's naming conventions.

## Tests

Backend (the test suite uses the offline flag backend, so it runs without Docker):

```powershell
python -m pytest
```

Browser smoke test (server must be running):

```powershell
cd frontend-effect
node smoke.mjs
```

It verifies the real scenario, the incident summary, the revoked write access and the free-user denial, and writes screenshots to `frontend-effect/`.

## Demo video and slides

- Walkthrough: [`demo/agent-black-box-demo.mp4`](demo/agent-black-box-demo.mp4) (1:33)
- Live video: https://pavanm101.github.io/agent-black-box/demo/agent-black-box-demo.mp4
- Poster: [`demo/agent-black-box-demo.jpg`](demo/agent-black-box-demo.jpg)
- Captions: [`demo/agent-black-box-demo.srt`](demo/agent-black-box-demo.srt)
- Slides: [`demo/slides.html`](demo/slides.html) — open in a browser; use arrow keys or space
- Live deck: https://pavanm101.github.io/agent-black-box/demo/slides.html
- 21.5-second launch teaser: [`demo/launch-teaser.mp4`](demo/launch-teaser.mp4)

The walkthrough shows the problem, the architecture, the live app, the Flagsmith dashboard before and after the override change, the denied request, the 23-event replay, and the real/local boundary. Narration is a zero-shot clone of the author's own voice, generated locally with Reverb-TTS from a consented reference recording.

## What is real, what is local

**Real:**

- Self-hosted Flagsmith with a project, environment, server SDK key and two segments.
- Flagsmith Python SDK evaluation and Admin API segment override.
- Real chat loop, tool gateway, guardrail, event store and replay.
- Effect UI frontend, FastAPI backend and automated tests.
- Sandbox refunds and order lookups.

**Local for the demo:**

- The refund tool is a sandbox. No real money moves.
- The default proposer is deterministic. `USE_MODEL_PROPOSER=true` switches to the optional local model endpoint.
- The demo runs a single app instance and a single self-hosted Flagsmith stack.

## Voice model

Narration was generated with [Reverb-TTS](https://huggingface.co/software-mansion/Reverb-TTS) by Software Mansion AI Labs, using the author's own reference recording with consent. The model weights are CC BY-NC 4.0; this project uses them for a non-commercial hackathon demo.

## Submission

Detailed submission notes: [`SUBMISSION.md`](SUBMISSION.md)

- Public repository: https://github.com/pavanm101/agent-black-box
- Track: **03 — Build on Open Source Flagsmith**
- Demo video: `demo/agent-black-box-demo.mp4`
- Flagsmith: self-hosted via `infra/flagsmith/docker-compose.yml`
- Setup: `.env.example`, `scripts/seed_flagsmith.py`, and the steps above.
