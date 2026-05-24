@echo off
chcp 65001 >nul
REM 启动 Web UI（请先在系统环境变量或 .env 中配置 API Key）
call "%~dp0start_webui.bat"
