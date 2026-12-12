#!/usr/bin/env bash
# KritaGIMP Image Studio: FastAPI backend + static JS frontend.
# Usage: ./run_app.sh   then open http://127.0.0.1:8765/
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")"
exec uv run --with mcp --with fastapi --with uvicorn --with httpx \
  --with pillow --with python-multipart python -m app.main
