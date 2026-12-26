#!/bin/bash
set -eu
cd "$(dirname "$0")"
if [ ! -x .venv/bin/python ]; then
  if ! command -v python3.12 >/dev/null; then
    echo "Please install Python 3.12 from python.org or run brew install python@3.12."
    exit 1
  fi
  python3.12 -m venv .venv
fi
if ! cmp -s requirements.txt .venv/installed.txt; then
  .venv/bin/python -m pip install -r requirements.txt
  cp requirements.txt .venv/installed.txt
fi
if [ "${1:-}" = "--ai" ]; then
  if ! cmp -s ai-requirements.txt .venv/installed-ai.txt; then
    .venv/bin/python -m pip install -r ai-requirements.txt
    cp ai-requirements.txt .venv/installed-ai.txt
  fi
  .venv/bin/python local_ai.py
  export FOLIO_AI=1
else
  export FOLIO_AI=0
fi
echo "Open http://127.0.0.1:8000 in your browser. Press Control+C to stop."
exec .venv/bin/python -m uvicorn app:app --host 127.0.0.1 --port 8000
