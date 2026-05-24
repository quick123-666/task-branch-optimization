@echo off
chcp 65001 >nul
title Task Branch Optimization - Web UI

cd /d "%~dp0"

if not defined DEEPSEEK_API_KEY if not defined OPENAI_API_KEY (
    echo [WARN] 未设置 LLM API Key，请在环境变量中配置 DEEPSEEK_API_KEY 或 OPENAI_API_KEY
    echo.
)

echo ========================================
echo  Task Branch Optimization v3
echo ========================================
echo  界面: http://localhost:8000
echo  文档: http://localhost:8000/api/docs
echo ========================================
echo.

python webui\start.py
