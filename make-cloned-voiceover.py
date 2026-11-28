from reverb_tts import TTS
import soundfile as sf

REFERENCE_TEXT = (
    "Also, there are certain things I haven't mentioned in this repo. "
    "There are a lot of technical things which I need to make sure it works well."
)

NARRATION = """
AI agents are getting real permissions. They can issue refunds, change records, and call internal tools. But the model is not a security boundary.

Agent Black Box is a support agent controlled by self-hosted Flagsmith. The model proposes a tool call. The tool gateway reads three flags for the user's segment: agent enabled, write access, and autonomy. If the flags allow it, a sandbox tool runs. If they do not, the gateway refuses before the tool is called. Every step is recorded.

Here is the demo. The beta user has write access through the beta-testers segment. The first refund is allowed. The second refund trips a repeated-write guardrail. The guardrail calls the Flagsmith Admin API and flips agent tool write access off for the beta segment. No deploy. The third refund is denied by the gateway, before the sandbox tool runs.

In the Flagsmith dashboard, you can see the same segment override change. This is the actual flag the agent read, not a mock.

The Black Box replays the whole chain: the flag evaluation, the policy decisions, the two tool calls, the guardrail trigger, the flag change, and the denial.

Free users never had write access. The same refund is refused from the start.

The result is a working control plane: self-hosted Flagsmith, a Python SDK and Admin API adapter, a FastAPI tool gateway, a SQLite flight recorder, an Effect UI frontend, and automated tests.

This is Track 03: Build on Open Source Flagsmith. The flag is the mechanism. Delete Flagsmith, and the revocation disappears. The model proposes. Policy disposes.
"""

print("loading model...", flush=True)
tts = TTS.from_pretrained("software-mansion/Reverb-TTS", variant="int8", device="cpu")
print("encoding reference...", flush=True)
voice = tts.voice("demo/voice-reference.wav", REFERENCE_TEXT, language="en")
print("generating narration...", flush=True)
audio = tts.generate(NARRATION, voice, language="en")
sf.write("demo/voiceover-cloned.wav", audio, tts.sample_rate)
print("wrote demo/voiceover-cloned.wav", len(audio), tts.sample_rate, flush=True)
