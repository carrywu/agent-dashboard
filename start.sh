#!/usr/bin/env bash
set -euo pipefail

DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$DIR"

# Use venv if available
if [ -d "$DIR/.venv" ]; then
    export PATH="$DIR/.venv/bin:$PATH"
fi

# Kill existing dashboard on port 8765
if lsof -ti:8765 >/dev/null 2>&1; then
    echo "[*] 停止旧进程..."
    kill $(lsof -ti:8765) 2>/dev/null || true
    sleep 1
fi

# Check Python deps
if ! python3 -c "import fastapi" 2>/dev/null; then
    echo "[*] 安装依赖..."
    python3 -m pip install -r requirements.txt --quiet
fi

# Build frontend if needed
if [ ! -d frontend/dist ]; then
    echo "[*] 构建前端..."
    cd frontend
    npm install --silent 2>/dev/null
    npm run build --silent 2>/dev/null
    cd "$DIR"
fi

# Init database
python3 -c "
import asyncio, sys
sys.path.insert(0, '.')
from backend.app.db import init_db
asyncio.run(init_db())
"

echo ""
echo "=========================================="
echo "  Agent Runtime Dashboard"
echo "  http://127.0.0.1:8765"
echo "=========================================="
echo ""

# Start server
cd "$DIR"
exec python3 -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8765 --reload
