#!/bin/sh
set -e

# The seed container writes the live keys to a shared volume. Source them
# before the app starts so uvicorn sees the real self-hosted Flagsmith.
if [ -f /run/abb/env ]; then
  set -a
  . /run/abb/env
  set +a
fi

exec python -m uvicorn main:app --app-dir backend --host 0.0.0.0 --port 8010
