# Toggle Wars 2026 submission

## Track

**03 — Build on Open Source Flagsmith**

## One line

Agent Black Box is a self-hosted, Flagsmith-controlled runtime for AI agents: the model proposes tool calls, Flagsmith flags decide what the gateway may execute, and a causal flight recorder proves every decision.

## Links

- Repository: https://github.com/pavanm101/agent-black-box
- Demo video: https://github.com/pavanm101/agent-black-box/blob/main/demo/agent-black-box-demo.mp4
- Live slides: https://pavanm101.github.io/agent-black-box/demo/slides.html
- Launch teaser: https://github.com/pavanm101/agent-black-box/blob/main/demo/launch-teaser.mp4

## What it does

1. A support agent proposes `issue_refund`.
2. The tool gateway reads `agent_enabled`, `agent_tool_write_access` and `agent_autonomy` from Flagsmith for the user's traits.
3. Allowed write tools run in a sandbox. Denied tools never run.
4. A guardrail watches repeated writes. On the second write in 60 seconds it revokes the `beta-testers` write override through the Flagsmith Admin API.
5. The next request reads the changed flag through the Flagsmith SDK and is refused by the gateway.
6. Every message, proposal, flag check, decision, tool call, guardrail event and denial is stored in SQLite and replayed in the Black Box.

## Why Track 03

The flag is the mechanism. Delete Flagsmith and the revocation and denial disappear. The project is a reusable capability gateway and audit layer built around self-hosted Flagsmith, not a UI wrapper.

## Judge path (about two minutes)

1. Open the live slide deck.
2. Watch the 1:33 walkthrough.
3. Read `README.md` for the exact flags, segments and setup.
4. Run the app with `infra/flagsmith/docker-compose.yml` and `scripts/seed_flagsmith.py`.

## Stack

- Self-hosted Flagsmith: project, environment, server SDK key, `beta-testers` and `free-users` segments.
- Flagsmith Python SDK for identity evaluation.
- Flagsmith Admin API for segment override revocation.
- FastAPI tool gateway and event API.
- SQLite flight recorder.
- Effect UI frontend.
- Reverb-TTS voice clone for the walkthrough (author's own voice, consented).
