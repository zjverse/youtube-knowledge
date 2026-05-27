#!/bin/bash
set -e

cd "$(dirname "$0")"

echo "=== 安装后端依赖 ==="
pip install -r requirements.txt -q

echo "=== 启动后端 (端口 4021) ==="
python3 -m uvicorn app.main:app --host 0.0.0.0 --port 4021 --reload
