#!/bin/zsh
set -e
cd "$(dirname "$0")"

if [[ ! -x .venv/bin/python ]]; then
  echo "Chưa có môi trường Python. Tạo .venv và cài requirements.txt trước; xem mục macOS trong README."
  exit 1
fi

mkdir -p .local
if [[ ! -f .local/mac.env ]]; then
  .venv/bin/python -c 'import secrets; print("OGK_CACHE_KEY=" + secrets.token_hex(32))' > .local/mac.env
  chmod 600 .local/mac.env
  echo "Đã tạo khóa mã hóa cục bộ tại .local/mac.env"
fi

set -a
source .local/mac.env
set +a
export OGK_LOOPBACK_ONLY=1
exec .venv/bin/python -m uvicorn server.app.main:app --host 127.0.0.1 --port 8000
