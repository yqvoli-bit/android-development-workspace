#!/usr/bin/env bash
# Small helper for running Lailu from Termux or Ubuntu proot.
#
# Usage:
#   ./run.sh test     run the automated test suite
#   ./run.sh serve    start the backend on 127.0.0.1:8000
#   ./run.sh start    run the tests, then start the backend
#
# Override the interpreter with LAILU_PYTHON if your venv lives elsewhere.
set -euo pipefail

PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PYTHON="${LAILU_PYTHON:-/root/lailu-venv/bin/python}"

if [ ! -x "$PYTHON" ]; then
  echo "Python not found at $PYTHON" >&2
  echo "Set LAILU_PYTHON to your interpreter, e.g. LAILU_PYTHON=.venv/bin/python ./run.sh test" >&2
  exit 1
fi

cd "$PROJECT_DIR"

case "${1:-serve}" in
  test)
    "$PYTHON" -m unittest discover -s backend/tests
    ;;
  serve)
    exec "$PYTHON" -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000
    ;;
  start)
    "$PYTHON" -m unittest discover -s backend/tests
    exec "$PYTHON" -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000
    ;;
  *)
    echo "Usage: $0 [test|serve|start]" >&2
    exit 2
    ;;
esac
