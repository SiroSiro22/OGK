#!/usr/bin/env bash
set -euo pipefail

PROJECT_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$PROJECT_ROOT"

if [[ -x .venv/bin/python ]]; then
  PYTHON=".venv/bin/python"
elif command -v python3 >/dev/null 2>&1; then
  PYTHON="python3"
else
  echo "Khong tim thay Python (.venv/bin/python hoac python3)." >&2
  exit 1
fi

export PYTHONUTF8=1
if [[ -z "${OGK_CACHE_KEY:-}" ]]; then
  export OGK_CACHE_KEY="$("$PYTHON" -c 'import secrets; print(secrets.token_hex(32))')"
fi

"$PYTHON" -m pytest -q

if command -v node >/dev/null 2>&1; then
  node --test tests/countdown.test.cjs
else
  echo "Bo qua test JavaScript: chua cai Node.js 18+."
fi
