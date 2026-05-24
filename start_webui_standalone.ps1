# Task Branch Optimization v2.0 - WebUI 独立启动器
# PowerShell 版本

$Host.UI.RawUI.WindowTitle = "Task Branch Optimization v2.0 - WebUI"

Write-Host "========================================"  -ForegroundColor Cyan
Write-Host " Task Branch Optimization v2.0"         -ForegroundColor Cyan
Write-Host " WebUI Launcher"                         -ForegroundColor Cyan
Write-Host "========================================"  -ForegroundColor Cyan
Write-Host ""

# 设置工作目录
Set-Location $PSScriptRoot

# 检查 Python
Write-Host "[1/3] 检查 Python..." -ForegroundColor Yellow
try {
    $pythonVersion = python --version 2>&1
    Write-Host "  ✓ $pythonVersion" -ForegroundColor Green
} catch {
    Write-Host "  ✗ 未找到 Python，请先安装 Python 3.8+" -ForegroundColor Red
    Read-Host "按回车键退出"
    exit 1
}

# 检查依赖
Write-Host "[2/3] 检查依赖..." -ForegroundColor Yellow
$fastapi = pip show fastapi 2>$null
if (-not $fastapi) {
    Write-Host "  正在安装依赖..." -ForegroundColor Yellow
    pip install fastapi uvicorn litellm -q
    Write-Host "  ✓ 依赖安装完成" -ForegroundColor Green
} else {
    Write-Host "  ✓ 依赖已就绪" -ForegroundColor Green
}

# 检查 API Key
Write-Host "[3/3] 检查 API Key..." -ForegroundColor Yellow
$hasApiKey = $false
if ($env:DEEPSEEK_API_KEY) {
    Write-Host "  ✓ DEEPSEEK_API_KEY 已设置" -ForegroundColor Green
    $hasApiKey = $true
} elseif ($env:OPENAI_API_KEY) {
    Write-Host "  ✓ OPENAI_API_KEY 已设置" -ForegroundColor Green
    $hasApiKey = $true
}

if (-not $hasApiKey) {
    Write-Host ""
    Write-Host "  ✗ 未设置 API Key" -ForegroundColor Red
    Write-Host ""
    Write-Host "  请先设置环境变量:" -ForegroundColor Yellow
    Write-Host "    `$env:DEEPSEEK_API_KEY = 'sk-your-key'" -ForegroundColor White
    Write-Host "    .\start_webui_standalone.ps1" -ForegroundColor White
    Write-Host ""
    Read-Host "按回车键退出"
    exit 1
}

# 启动服务
Write-Host ""
Write-Host "========================================"  -ForegroundColor Green
Write-Host " 启动 Web UI..."                         -ForegroundColor Green
Write-Host "========================================"  -ForegroundColor Green
Write-Host ""
Write-Host "  服务地址: " -NoNewline
Write-Host "http://localhost:8000" -ForegroundColor Cyan
Write-Host "  API 文档: " -NoNewline
Write-Host "http://localhost:8000/api/docs" -ForegroundColor Cyan
Write-Host ""
Write-Host "  按 Ctrl+C 停止服务" -ForegroundColor Yellow
Write-Host "========================================"  -ForegroundColor Green
Write-Host ""

# 启动 Python 服务
try {
    python webui\start.py
} catch {
    Write-Host ""
    Write-Host "服务已停止" -ForegroundColor Yellow
    Read-Host "按回车键退出"
}
