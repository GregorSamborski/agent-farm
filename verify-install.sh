#!/usr/bin/env bash
# Real checks of the running stack, without LLM inference or external API calls.
set -euo pipefail
cd "$(dirname "$0")"

echo "Checking API and database..."
docker compose exec -T api python -c 'import json,urllib.request; assert "agents" in json.load(urllib.request.urlopen("http://127.0.0.1:8000/health",timeout=10))'

echo "Checking Ollama and worker..."
docker compose exec -T ollama ollama list
docker compose exec -T worker python -m celery -A jobs:queue inspect ping --timeout=10

echo "Checking worker storage..."
docker compose exec -T worker python - <<'PYTHON'
from pathlib import Path
import tempfile
from farm_memory import root

for directory in (Path("/workspaces"), root() / "global", root() / "projects"):
    with tempfile.TemporaryFile(dir=directory) as probe:
        probe.write(b"ok")
PYTHON

echo "Checking real offline browser and Python runtime..."
docker compose exec -T worker python smoke_browser.py
docker compose exec -T worker python smoke_developer.py
docker compose exec -T worker python smoke_python.py

echo "Installation smoke checks passed. Model inference has not been tested."
