#!/bin/bash
set -e

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"

echo "========================================="
echo "  YouTube Knowledge MVP"
echo "========================================="

# Start backend
echo ""
echo ">>> 启动后端 (端口 4021) ..."
cd "$SCRIPT_DIR/backend"
pip install -r requirements.txt -q 2>/dev/null
python3 -m uvicorn app.main:app --host 0.0.0.0 --port 4021 &
BACKEND_PID=$!

# Wait for backend to be ready
sleep 2
if ! kill -0 $BACKEND_PID 2>/dev/null; then
    echo "❌ 后端启动失败"
    exit 1
fi
echo "✅ 后端已启动: http://localhost:4021"

# Start frontend
echo ""
echo ">>> 启动前端 (端口 4020) ..."
cd "$SCRIPT_DIR/frontend"
if [ ! -d "node_modules" ]; then
    echo "   安装前端依赖..."
    npm install
fi
npx vite --port 4020 &
FRONTEND_PID=$!

sleep 2
echo "✅ 前端已启动: http://localhost:4020"

echo ""
echo "========================================="
echo "  打开浏览器: http://localhost:4020"
echo "  按 Ctrl+C 停止所有服务"
echo "========================================="
echo ""

# Cleanup on exit
trap "kill $BACKEND_PID $FRONTEND_PID 2>/dev/null; exit" INT TERM
wait
