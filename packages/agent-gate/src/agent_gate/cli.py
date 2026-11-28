"""``agent-gate``: inspect and revoke an agent's capabilities from a terminal."""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from .gate import CapabilityGate
from .guardrail import RepeatedWriteGuardrail
from .readers import FlagsmithFlagReader
from .recorder import JsonlRecorder
from .revoker import SegmentRevoker
from .types import Capabilities, Tool

DEFAULT_TOOLS = [
    Tool("lookup_order", write=False, description="Read order state."),
    Tool("issue_refund", write=True, description="Issue a refund."),
]


def _env(name: str, fallback: str | None = None) -> str | None:
    return os.getenv(name) or fallback


def _parse_traits(values: list[str]) -> dict:
    traits: dict[str, object] = {}
    for item in values:
        if "=" not in item:
            raise SystemExit(f"Trait must be KEY=VALUE, got {item!r}")
        key, raw = item.split("=", 1)
        lowered = raw.strip().lower()
        if lowered in {"true", "false"}:
            traits[key.strip()] = lowered == "true"
        else:
            traits[key.strip()] = raw.strip()
    return traits


def _reader(args):
    server_key = args.server_key or _env("FLAGSMITH_SERVER_KEY")
    api_url = args.api_url or _env("FLAGSMITH_API_URL", "http://127.0.0.1:8009/api/v1/")
    if not server_key:
        raise SystemExit("Set FLAGSMITH_SERVER_KEY or pass --server-key.")
    return FlagsmithFlagReader(server_key=server_key, api_url=api_url)


def _revoker(args) -> SegmentRevoker:
    api_url = args.api_url or _env("FLAGSMITH_API_URL", "http://127.0.0.1:8009/api/v1/")
    admin_token = args.admin_token or _env("FLAGSMITH_ADMIN_TOKEN")
    environment_key = args.environment_key or _env("FLAGSMITH_ENVIRONMENT_KEY")
    feature_id = args.feature_id or int(_env("FLAGSMITH_WRITE_FEATURE_ID", "0") or 0)
    segment_id = args.segment_id or int(_env("FLAGSMITH_BETA_SEGMENT_ID", "0") or 0)
    missing = [
        name
        for name, value in [
            ("admin token", admin_token),
            ("environment key", environment_key),
            ("feature id", feature_id),
            ("segment id", segment_id),
        ]
        if not value
    ]
    if missing:
        raise SystemExit(
            "Missing " + ", ".join(missing) + ". Set the FLAGSMITH_* variables or pass flags."
        )
    return SegmentRevoker(
        api_url=api_url,
        admin_token=admin_token,
        environment_key=environment_key,
        feature_id=feature_id,
        segment_id=segment_id,
        segment_name=args.segment_name,
    )


def _print_capabilities(user: str, traits: dict, caps: Capabilities, tools: list[Tool], gate: CapabilityGate) -> None:
    print(f"user    {user}")
    print(f"traits  {json.dumps(traits, sort_keys=True)}")
    print()
    print(f"{'capability':26} {'value':10} source")
    print(f"{'agent_enabled':26} {'on' if caps.enabled else 'off':10} {caps.sources.get('agent_enabled', '?')}")
    print(
        f"{'agent_tool_write_access':26} "
        f"{'on' if caps.write_access else 'off':10} "
        f"{caps.sources.get('agent_tool_write_access', '?')}"
    )
    print(f"{'agent_autonomy':26} {caps.autonomy:10} {caps.sources.get('agent_autonomy', '?')}")
    print()
    print(f"{'tool':18} {'kind':6} decision")
    for tool in tools:
        decision = gate.authorize(caps, tool.name)
        verdict = "allowed" if decision.allowed else f"denied ({decision.reason})"
        print(f"{tool.name:18} {'write' if tool.write else 'read':6} {verdict}")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="agent-gate",
        description="Inspect and revoke an AI agent's capabilities, controlled by Flagsmith.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    def connection_flags(p: argparse.ArgumentParser) -> None:
        p.add_argument("--api-url")
        p.add_argument("--server-key")
        p.add_argument("--admin-token")
        p.add_argument("--environment-key")
        p.add_argument("--feature-id", type=int)
        p.add_argument("--segment-id", type=int)
        p.add_argument("--segment-name", default="beta-testers")

    def identity_flags(p: argparse.ArgumentParser) -> None:
        p.add_argument("--user", required=True)
        p.add_argument("--trait", action="append", default=[], metavar="KEY=VALUE")

    status = sub.add_parser("status", help="Show the capabilities and tool decisions for one identity.")
    identity_flags(status)
    connection_flags(status)
    status.add_argument("--json", action="store_true")

    check = sub.add_parser("check", help="Authorize one tool call. Exit 1 when denied.")
    identity_flags(check)
    connection_flags(check)
    check.add_argument("--tool", required=True)
    check.add_argument("--json", action="store_true")

    revoke = sub.add_parser("revoke", help="Turn the segment override off through the admin API.")
    connection_flags(revoke)

    restore = sub.add_parser("restore", help="Turn the segment override back on.")
    connection_flags(restore)

    replay = sub.add_parser("replay", help="Summarise a JSONL flight recorder file.")
    replay.add_argument("path")

    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    gate = CapabilityGate(
        tools=DEFAULT_TOOLS,
        guardrail=RepeatedWriteGuardrail(threshold=2, window_seconds=60),
    )

    if args.command in {"status", "check"}:
        traits = _parse_traits(args.trait)
        caps = _reader(args).evaluate(args.user, traits)
        if args.command == "status":
            if args.json:
                print(
                    json.dumps(
                        {
                            "user": args.user,
                            "traits": traits,
                            "capabilities": {
                                "agent_enabled": caps.enabled,
                                "agent_tool_write_access": caps.write_access,
                                "agent_autonomy": caps.autonomy,
                                "sources": caps.sources,
                            },
                            "tools": {
                                tool.name: gate.authorize(caps, tool.name).__dict__
                                for tool in DEFAULT_TOOLS
                            },
                        },
                        indent=2,
                    )
                )
            else:
                _print_capabilities(args.user, traits, caps, DEFAULT_TOOLS, gate)
            return 0

        decision = gate.authorize(caps, args.tool)
        if args.json:
            print(json.dumps(decision.__dict__, indent=2))
        else:
            print(f"{args.tool}: {'allowed' if decision.allowed else 'denied'} ({decision.reason})")
        return 0 if decision.allowed else 1

    if args.command == "revoke":
        changed = _revoker(args).revoke()
        print("segment override is now off" if changed else "no change")
        return 0 if changed else 1

    if args.command == "restore":
        changed = _revoker(args).restore()
        print("segment override is now on" if changed else "no change")
        return 0 if changed else 1

    if args.command == "replay":
        events = JsonlRecorder(Path(args.path)).read()
        for event in events:
            payload = event.get("payload", {})
            detail = (
                payload.get("reason")
                or payload.get("tool")
                or payload.get("flag")
                or payload.get("message")
                or ""
            )
            print(f"{event['id']:>3}  {event['type']:<20} {event['actor']:<16} {detail}")
        print(f"\n{len(events)} events")
        return 0

    return 2


if __name__ == "__main__":
    sys.exit(main())
