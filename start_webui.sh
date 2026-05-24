#!/bin/bash
# Task Branch Optimization v2.0 - Web UI 启动脚本 (Linux/Mac)

echo "============================================================"
echo "Task Branch Optimization v2.0 - Web UI"
echo "============================================================"
echo ""

# 请通过 .env 或环境变量配置 API Key，例如:
# export DEEPSEEK_API_KEY=your_key
# export OPENAI_API_KEY=your_key

# 检查依赖
python3 -c "import fastapi, uvicorn" 2>/dev/null
if [ $? -ne 0 ]; then
    echo "[INFO] 安装依赖..."
    pip install fastapi uvicorn websockets python-multipart
fi

echo ""
echo "启动信息:"
echo "  - Web UI: http://localhost:8000"
echo "  - API 文档: http://localhost:8000/api/docs"
echo "  - API 文档: http://localhost:8000/api/redoc"
echo ""
echo "按 Ctrl+C 停止服务"
echo "============================================================"
echo ""

cd "$(dirname "$0")"
python3 webui/start.py
