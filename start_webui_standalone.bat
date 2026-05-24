@echo off
chcp 65001 >nul
title Task Branch Optimization v2.0 - WebUI

echo ========================================
echo  Task Branch Optimization v2.0
echo  WebUI Launcher
echo ========================================
echo.

REM 设置工作目录
cd /d "%~dp0"

REM 检查 Python
python --version >nul 2>&1
if errorlevel 1 (
    echo [错误] 未找到 Python，请先安装 Python 3.8+
    pause
    exit /b 1
)

REM 检查依赖
echo [1/3] 检查依赖...
pip show fastapi >nul 2>&1
if errorlevel 1 (
    echo [安装] 正在安装依赖...
    pip install fastapi uvicorn litellm -q
)

REM 设置 API Key
echo [2/3] 配置 API Key...
if not defined DEEPSEEK_API_KEY (
    if not defined OPENAI_API_KEY (
        echo [警告] 未设置 DEEPSEEK_API_KEY 或 OPENAI_API_KEY
        echo [提示] 请设置环境变量后再启动
        echo.
        echo 示例:
        echo   set DEEPSEEK_API_KEY=sk-your-key
        echo   start_webui_standalone.bat
        echo.
        pause
        exit /b 1
    )
)

REM 启动服务
echo [3/3] 启动 Web UI...
echo.
echo 服务地址: http://localhost:8000
echo API 文档: http://localhost:8000/api/docs
echo.
echo 按 Ctrl+C 停止服务
echo ========================================
echo.

python webui\start.py

pause
