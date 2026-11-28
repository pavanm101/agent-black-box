"""Create the Agent Black Box flags and segments in a self-hosted Flagsmith.

Usage (from the repository root):

    python scripts/seed_flagsmith.py

Set FLAGSMITH_URL, FLAGSMITH_EMAIL and FLAGSMITH_PASSWORD first. The script is
idempotent: existing projects, environments, flags and segments are reused.
It prints the environment values to put in .env.
"""

from __future__ import annotations

import os
import sys

import requests

BASE = os.getenv("FLAGSMITH_URL", "http://127.0.0.1:8009").rstrip("/")
EMAIL = os.getenv("FLAGSMITH_EMAIL")
PASSWORD = os.getenv("FLAGSMITH_PASSWORD")
PROJECT_NAME = "Agent Black Box"
ENVIRONMENT_NAME = "Production"
BETA_SEGMENT = "beta-testers"
FREE_SEGMENT = "free-users"


def rows(response: requests.Response) -> list[dict]:
    data = response.json()
    return data.get("results", []) if isinstance(data, dict) else data


def main() -> int:
    if not EMAIL or not PASSWORD:
        print(
            "Set FLAGSMITH_EMAIL and FLAGSMITH_PASSWORD before running this script.",
            file=sys.stderr,
        )
        return 1

    session = requests.Session()
    login = session.post(
        f"{BASE}/api/v1/auth/login/",
        json={"email": EMAIL, "password": PASSWORD},
        timeout=20,
    )
    if login.status_code != 200:
        print("Login failed:", login.status_code, login.text, file=sys.stderr)
        return 1
    token = login.json()["key"]
    session.headers["Authorization"] = f"Token {token}"

    organisations = rows(session.get(f"{BASE}/api/v1/organisations/", timeout=20))
    if not organisations:
        print("No organisation found. Create one in the Flagsmith UI first.", file=sys.stderr)
        return 1
    organisation = organisations[0]

    projects = rows(
        session.get(
            f"{BASE}/api/v1/projects/",
            params={"organisation": organisation["id"]},
            timeout=20,
        )
    )
    project = next((p for p in projects if p["name"] == PROJECT_NAME), None)
    if project is None:
        project = session.post(
            f"{BASE}/api/v1/projects/",
            json={"name": PROJECT_NAME, "organisation": organisation["id"]},
            timeout=20,
        ).json()

    environments = rows(
        session.get(
            f"{BASE}/api/v1/environments/",
            params={"project": project["id"]},
            timeout=20,
        )
    )
    environment = next((e for e in environments if e["name"] == ENVIRONMENT_NAME), None)
    if environment is None:
        environment = session.post(
            f"{BASE}/api/v1/environments/",
            json={"name": ENVIRONMENT_NAME, "project": project["id"]},
            timeout=20,
        ).json()

    def list_named(path: str, name: str):
        candidates = rows(session.get(f"{BASE}{path}", timeout=20))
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
            f"{BASE}/api/v1/projects/{project['id']}/features/", json=payload, timeout=20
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
            f"{BASE}/api/v1/projects/{project['id']}/segments/", json=payload, timeout=20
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
            f"{BASE}/api/v1/environments/{environment['api_key']}"
            f"/features/{feature['id']}/create-segment-override/"
        )
        existing = session.get(
            f"{BASE}/api/__future__/environments/{environment['api_key']}"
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
            f"{BASE}/api/v1/environments/{environment['api_key']}/api-keys/",
            timeout=20,
        )
    )
    server_key = keys[0]["key"] if keys else None
    if server_key is None:
        response = session.post(
            f"{BASE}/api/v1/environments/{environment['api_key']}/api-keys/",
            json={"name": "server"},
            timeout=20,
        )
        response.raise_for_status()
        server_key = response.json()["key"]

    print("Flagsmith setup complete.")
    print(f"FLAGSMITH_API_URL={BASE}/api/v1/")
    print(f"FLAGSMITH_SERVER_KEY={server_key}")
    print(f"FLAGSMITH_ADMIN_TOKEN={token}")
    print(f"FLAGSMITH_ENVIRONMENT_KEY={environment['api_key']}")
    print(f"FLAGSMITH_WRITE_FEATURE_ID={write_access['id']}")
    print(f"FLAGSMITH_BETA_SEGMENT_ID={beta['id']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
