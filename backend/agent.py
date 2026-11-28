import json
import re
import time
import uuid
from collections import defaultdict
from dataclasses import dataclass

from config import Settings
from events import EventStore
from flags import LocalFlagBackend

USER_PROFILES = {
    "beta-user": {"beta": True, "plan": "pro"},
    "free-user": {"beta": False, "plan": "free"},
}

TOOLS = {
    "lookup_order": {
        "write": False,
        "description": "Look up an order status.",
    },
    "issue_refund": {
        "write": True,
        "description": "Issue a sandbox refund. No real money moves.",
    },
}


@dataclass(frozen=True)
class Proposal:
    tool: str | None
    args: dict
    source: str


class RuleProposer:
    def propose(self, message: str) -> Proposal:
        text = message.lower()
        order_match = re.search(r"order\s+(\d+)", text)
        amount_match = re.search(r"[£$](\d+(?:\.\d+)?)", text)
        order_id = order_match.group(1) if order_match else "1042"
        amount = float(amount_match.group(1)) if amount_match else 49.0

        if "refund" in text:
            return Proposal(
                tool="issue_refund",
                args={"order_id": order_id, "amount_gbp": amount},
                source="rule-router",
            )
        if "order" in text or "status" in text:
            return Proposal(
                tool="lookup_order",
                args={"order_id": order_id},
                source="rule-router",
            )
        return Proposal(tool=None, args={}, source="rule-router")


class ModelProposer:
    """Optional local-model proposal path. Falls back to the deterministic router."""

    def __init__(self, settings: Settings) -> None:
        from openai import OpenAI

        self.client = OpenAI(
            api_key=settings.openai_api_key,
            base_url=settings.openai_base_url,
        )
        self.model = settings.openai_model
        self.fallback = RuleProposer()

    def propose(self, message: str) -> Proposal:
        prompt = (
            "You are a tool router for a sandbox support agent. "
            "Return only compact JSON with keys tool and args. "
            "Allowed tools: lookup_order(order_id) for order status, "
            "issue_refund(order_id, amount_gbp) for refunds, or null when no tool is needed. "
            f"User message: {message}"
        )
        try:
            response = self.client.chat.completions.create(
                model=self.model,
                messages=[{"role": "user", "content": prompt}],
                temperature=0,
            )
            content = response.choices[0].message.content or ""
            match = re.search(r"\{.*\}", content, re.S)
            if not match:
                return self.fallback.propose(message)
            parsed = json.loads(match.group(0))
            tool = parsed.get("tool")
            if tool not in TOOLS:
                return self.fallback.propose(message)
            args = parsed.get("args") if isinstance(parsed.get("args"), dict) else {}
            return Proposal(tool=tool, args=args, source="local-model")
        except Exception:
            return self.fallback.propose(message)


class AgentService:
    def __init__(
        self,
        store: EventStore,
        flags: LocalFlagBackend,
        proposer=None,
        now=time.monotonic,
    ) -> None:
        self.store = store
        self.flags = flags
        self.proposer = proposer or RuleProposer()
        self.now = now
        self.write_attempts: dict[str, list[float]] = defaultdict(list)
        self.window_seconds = 60.0

    def reset(self) -> None:
        self.store.reset()
        self.flags.reset()
        self.write_attempts.clear()

    def _log(self, run_id: str, event_type: str, actor: str, payload: dict) -> dict:
        return self.store.append(run_id, event_type, actor, payload)

    def _trip_guardrail(self, run_id: str, segment: str, count: int) -> None:
        changed = self.flags.revoke_write(segment)
        if not changed:
            return
        self._log(
            run_id,
            "guardrail_trigger",
            "watcher",
            {
                "guardrail": "repeated_write_attempts",
                "threshold": 2,
                "window_seconds": int(self.window_seconds),
                "segment": segment,
                "observed_attempts": count,
                "action": "revoke_write_access",
            },
        )
        self._log(
            run_id,
            "flag_change",
            "watcher",
            {
                "flag": "agent_tool_write_access",
                "new_value": False,
                "segment": segment,
                "reason": "repeated financial tool attempts",
            },
        )

    def chat(self, session_id: str, user_id: str, message: str) -> dict:
        if user_id not in USER_PROFILES:
            raise ValueError(f"Unknown user: {user_id}")
        traits = USER_PROFILES[user_id]
        run_id = session_id or str(uuid.uuid4())

        self._log(run_id, "user_message", user_id, {"message": message})

        proposal = self.proposer.propose(message)
        self._log(
            run_id,
            "model_proposal",
            proposal.source,
            {
                "tool": proposal.tool,
                "args": proposal.args,
                "source": proposal.source,
            },
        )

        flags = self.flags.evaluate(user_id, traits)
        self._log(
            run_id,
            "flag_evaluation",
            "flagsmith-adapter",
            {
                "user_id": user_id,
                "traits": traits,
                "agent_enabled": {
                    "value": flags.enabled,
                    "source": flags.sources["agent_enabled"],
                },
                "agent_tool_write_access": {
                    "value": flags.write_access,
                    "source": flags.sources["agent_tool_write_access"],
                },
                "agent_autonomy": {
                    "value": flags.autonomy,
                    "source": flags.sources["agent_autonomy"],
                },
            },
        )

        if proposal.tool is None:
            reply = "I can look up an order or prepare a sandbox refund. What do you need?"
            self._log(run_id, "assistant_message", "agent", {"message": reply})
            return self._response(run_id, user_id, reply)

        tool_meta = TOOLS.get(proposal.tool)
        if not flags.enabled:
            allowed = False
            reason = "agent_disabled"
        elif tool_meta and tool_meta["write"] and not flags.write_access:
            allowed = False
            reason = "write_access_off"
        elif tool_meta and tool_meta["write"] and flags.autonomy == "suggest":
            allowed = False
            reason = "approval_required"
        else:
            allowed = True
            reason = "allowed"

        self._log(
            run_id,
            "policy_decision",
            "tool-gateway",
            {
                "tool": proposal.tool,
                "allowed": allowed,
                "reason": reason,
                "write_tool": bool(tool_meta and tool_meta["write"]),
            },
        )

        if not allowed:
            if reason == "write_access_off":
                reply = (
                    "I can draft the refund request, but I cannot issue refunds right now. "
                    "The write capability is disabled for this user."
                )
            elif reason == "approval_required":
                reply = "I can prepare the refund, but this user needs human approval before execution."
            else:
                reply = "The agent is currently disabled for this user."
            self._log(run_id, "assistant_message", "agent", {"message": reply})
            return self._response(run_id, user_id, reply)

        self._log(
            run_id,
            "tool_call",
            "agent",
            {
                "tool": proposal.tool,
                "args": proposal.args,
                "user_id": user_id,
            },
        )

        if proposal.tool == "lookup_order":
            result = {
                "order_id": proposal.args.get("order_id", "1042"),
                "status": "in_transit",
                "eta": "Friday",
            }
            reply = f"Order {result['order_id']} is {result['status'].replace('_', ' ')}. ETA {result['eta']}."
        else:
            result = {
                "status": "sandbox_refund_ok",
                "order_id": proposal.args.get("order_id", "1042"),
                "amount_gbp": proposal.args.get("amount_gbp", 49),
                "real_money_moved": False,
            }
            reply = (
                f"Sandbox refund issued for order {result['order_id']} "
                f"(£{result['amount_gbp']}). No real money moved."
            )

        self._log(run_id, "tool_result", "sandbox-tool", result)

        if tool_meta and tool_meta["write"]:
            segment = "beta-testers" if traits.get("beta") else "free-users"
            now = self.now()
            attempts = [
                stamp for stamp in self.write_attempts[segment] if now - stamp <= self.window_seconds
            ]
            attempts.append(now)
            self.write_attempts[segment] = attempts
            self._log(
                run_id,
                "guardrail_check",
                "watcher",
                {
                    "guardrail": "repeated_write_attempts",
                    "segment": segment,
                    "attempts_in_window": len(attempts),
                    "threshold": 2,
                },
            )
            if len(attempts) >= 2:
                self._trip_guardrail(run_id, segment, len(attempts))

        self._log(run_id, "assistant_message", "agent", {"message": reply})
        return self._response(run_id, user_id, reply)

    def _response(self, run_id: str, user_id: str, reply: str) -> dict:
        return {
            "session_id": run_id,
            "user_id": user_id,
            "message": reply,
            "state": self.state(run_id, user_id),
        }

    def state(self, session_id: str, user_id: str) -> dict:
        traits = USER_PROFILES[user_id]
        events = self.store.list(session_id)
        incident = next(
            (event for event in reversed(events) if event["type"] == "guardrail_trigger"),
            None,
        )
        summary = None
        if incident:
            payload = incident["payload"]
            summary = (
                f"{payload['segment']} lost write access after "
                f"{payload['observed_attempts']} refund attempts inside "
                f"{payload['window_seconds']} seconds."
            )
        return {
            "flags": self.flags.describe(user_id, traits),
            "events": events,
            "incident_summary": summary,
        }
