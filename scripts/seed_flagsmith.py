"""Create the Agent Black Box flags and segments in a self-hosted Flagsmith.

Usage (from the repository root):

    python scripts/seed_flagsmith.py

The script is idempotent. On a fresh instance it creates the admin user, the
organisation, the project, the environment, the flags and the segments, then
prints the values the app needs. Pass ``--write-env PATH`` to write them to a
file instead (the Docker stack does this).

Environment:
    FLAGSMITH_URL           default http://127.0.0.1:8009
    FLAGSMITH_EMAIL         default admin@agentblackbox.local
    FLAGSMITH_PASSWORD      generated on first run when omitted
    FLAGSMITH_ORGANISATION  default Agent Black Box
"""

from __future__ import annotations

import argparse
import os
import secrets
import sys
import time
from pathlib import Path

import requests

DEFAULT_URL = "http://127.0.0.1:8009"
DEFAULT_EMAIL = "admin@agentblackbox.local"
PROJECT_NAME = "Agent Black Box"
ENVIRONMENT_NAME = "Production"
BETA_SEGMENT = "beta-testers"
FREE_SEGMENT = "free-users"


def rows(response: requests.Response) -> list[dict]:
    data = response.json()
    return data.get("results", []) if isinstance(data, dict) else data


def wait_for_flagsmith(base: str, timeout: float = 180.0) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            response = requests.get(f"{base}/api/v1/health/", timeout=5)
            if response.status_code == 200:
                return
        except requests.RequestException:
            pass
        time.sleep(2)
    raise SystemExit(f"Flagsmith did not become ready at {base}")


def sign_in(base: str, email: str, password: str) -> requests.Session:
    session = requests.Session()
    login = session.post(
        f"{base}/api/v1/auth/login/",
        json={"email": email, "password": password},
        timeout=20,
    )
    if login.status_code == 200:
        session.headers["Authorization"] = f"Token {login.json()['key']}"
        return session

    # A fresh self-hosted instance has no users. Register one, then log in.
    signup = session.post(
        f"{base}/api/v1/auth/users/",
        json={
            "email": email,
            "password": password,
            "first_name": "Agent",
            "last_name": "Black Box",
            "marketing_consent_given": False,
        },
        timeout=20,
    )
    if signup.status_code not in {200, 201}:
        print("Login failed:", login.status_code, login.text, file=sys.stderr)
        print("Signup failed:", signup.status_code, signup.text, file=sys.stderr)
        raise SystemExit(1)

    login = session.post(
        f"{base}/api/v1/auth/login/",
        json={"email": email, "password": password},
        timeout=20,
    )
    login.raise_for_status()
    session.headers["Authorization"] = f"Token {login.json()['key']}"
    return session


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--write-env",
        metavar="PATH",
        help="Write the generated FLAGSMITH_* values to this file.",
    )
    args = parser.parse_args(argv)

    base = os.getenv("FLAGSMITH_URL", DEFAULT_URL).rstrip("/")
    email = os.getenv("FLAGSMITH_EMAIL") or DEFAULT_EMAIL
    password = os.getenv("FLAGSMITH_PASSWORD") or ""
    organisation_name = os.getenv("FLAGSMITH_ORGANISATION") or PROJECT_NAME

    env_path = Path(args.write_env) if args.write_env else None
    if not password and env_path and env_path.exists():
        for line in env_path.read_text(encoding="utf-8").splitlines():
            if line.startswith("FLAGSMITH_ADMIN_PASSWORD="):
                password = line.split("=", 1)[1]
    if not password:
        password = secrets.token_urlsafe(24)

    wait_for_flagsmith(base)
    session = sign_in(base, email, password)

    organisations = rows(session.get(f"{base}/api/v1/organisations/", timeout=20))
    if organisations:
        organisation = organisations[0]
    else:
        response = session.post(
            f"{base}/api/v1/organisations/",
            json={"name": organisation_name},
            timeout=20,
        )
        response.raise_for_status()
        organisation = response.json()

    projects = rows(
        session.get(
            f"{base}/api/v1/projects/",
            params={"organisation": organisation["id"]},
            timeout=20,
        )
    )
    project = next((p for p in projects if p["name"] == PROJECT_NAME), None)
    if project is None:
        project = session.post(
            f"{base}/api/v1/projects/",
            json={"name": PROJECT_NAME, "organisation": organisation["id"]},
            timeout=20,
        ).json()

    environments = rows(
        session.get(
            f"{base}/api/v1/environments/",
            params={"project": project["id"]},
            timeout=20,
        )
    )
    environment = next((e for e in environments if e["name"] == ENVIRONMENT_NAME), None)
    if environment is None:
        environment = session.post(
            f"{base}/api/v1/environments/",
            json={"name": ENVIRONMENT_NAME, "project": project["id"]},
            timeout=20,
        ).json()

    def list_named(path: str, name: str):
        candidates = rows(session.get(f"{base}{path}", timeout=20))
        return next((row for row in candidates if row["name"] == name), None)

    def create_feature(name: str, description: str, enabled: bool, value=None):
        feature = list_named(f"/api/v1/projects/{project['id']}/features/", name)
        if feature:
            return feature
        payload = {
            "name": name,
            "description": description,
            "default_enabled": enabled,
            "type": "STANDARD",
        }
        if value is not None:
            payload["initial_value"] = value
        response = session.post(
            f"{base}/api/v1/projects/{project['id']}/features/", json=payload, timeout=20
        )
        response.raise_for_status()
        return response.json()

    def create_segment(name: str, description: str, beta_value: str):
        segment = list_named(f"/api/v1/projects/{project['id']}/segments/", name)
        if segment:
            return segment
        payload = {
            "name": name,
            "description": description,
            "rules": [
                {
                    "type": "ALL",
                    "conditions": [
                        {
                            "operator": "EQUAL",
                            "property": "beta",
                            "value": beta_value,
                            "description": f"beta trait is {beta_value}",
                        }
                    ],
                }
            ],
        }
        response = session.post(
            f"{base}/api/v1/projects/{project['id']}/segments/", json=payload, timeout=20
        )
        response.raise_for_status()
        return response.json()

    agent_enabled = create_feature(
        "agent_enabled", "Global kill switch for the support agent", True
    )
    write_access = create_feature(
        "agent_tool_write_access", "Allow the agent to execute write tools", False
    )
    autonomy = create_feature(
        "agent_autonomy", "suggest or execute", True, "suggest"
    )
    beta = create_segment(
        BETA_SEGMENT, "Internal beta users with write access", "true"
    )
    free = create_segment(
        FREE_SEGMENT, "Free users with read-only agent tools", "false"
    )

    def override(feature: dict, segment: dict, enabled: bool, value=None, value_type=None):
        url = (
            f"{base}/api/v1/environments/{environment['api_key']}"
            f"/features/{feature['id']}/create-segment-override/"
        )
        existing = session.get(
            f"{base}/api/__future__/environments/{environment['api_key']}"
            f"/features/{feature['id']}/",
            timeout=20,
        ).json()
        if any(
            item.get("segment", {}).get("id") == segment["id"]
            for item in existing.get("segment_overrides", [])
        ):
            return
        payload = {
            "enabled": enabled,
            "feature_segment": {"segment": segment["id"]},
        }
        if value is not None:
            payload["feature_state_value"] = {
                "type": value_type,
                "string_value": value if value_type == "unicode" else None,
                "boolean_value": value if value_type == "bool" else None,
            }
        response = session.post(url, json=payload, timeout=20)
        response.raise_for_status()

    override(write_access, beta, True, True, "bool")
    override(autonomy, beta, True, "execute", "unicode")

    keys = rows(
        session.get(
            f"{base}/api/v1/environments/{environment['api_key']}/api-keys/",
            timeout=20,
        )
    )
    server_key = keys[0]["key"] if keys else None
    if server_key is None:
        response = session.post(
            f"{base}/api/v1/environments/{environment['api_key']}/api-keys/",
            json={"name": "server"},
            timeout=20,
        )
        response.raise_for_status()
        server_key = response.json()["key"]

    values = {
        "FLAGSMITH_API_URL": f"{base}/api/v1/",
        "FLAGSMITH_SERVER_KEY": server_key,
        "FLAGSMITH_ADMIN_TOKEN": session.headers["Authorization"].split(" ", 1)[1],
        "FLAGSMITH_ENVIRONMENT_KEY": environment["api_key"],
        "FLAGSMITH_WRITE_FEATURE_ID": write_access["id"],
        "FLAGSMITH_BETA_SEGMENT_ID": beta["id"],
        "FLAGSMITH_ADMIN_EMAIL": email,
        "FLAGSMITH_ADMIN_PASSWORD": password,
    }

    if env_path:
        env_path.parent.mkdir(parents=True, exist_ok=True)
        env_path.write_text(
            "\n".join(f"{key}={value}" for key, value in values.items()) + "\n",
            encoding="utf-8",
        )
        print(f"Wrote {env_path}")
    else:
        print("Flagsmith setup complete.")
        for key, value in values.items():
            print(f"{key}={value}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
