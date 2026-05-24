"""
Task Branch Optimization - Web UI 启动脚本

用法:
    python webui/start.py

访问:
    http://localhost:8000
"""

import os
import sys
import platform
from pathlib import Path

WEBUI_DIR = Path(__file__).parent
PROJECT_ROOT = WEBUI_DIR.parent
sys.path.insert(0, str(PROJECT_ROOT / "src"))

# 加载 .env（若存在）
env_file = PROJECT_ROOT / ".env"
if env_file.exists():
    try:
        from dotenv import load_dotenv
        load_dotenv(env_file)
    except ImportError:
        pass

if __name__ == "__main__":
    import uvicorn

    if not any(os.getenv(k) for k in ("DEEPSEEK_API_KEY", "OPENAI_API_KEY", "ANTHROPIC_API_KEY", "LITELLM_MODEL")):
        print("[WARN] 未检测到 LLM API Key，聊天/评估/合并可能降级运行")
        print("       请设置 DEEPSEEK_API_KEY 或 OPENAI_API_KEY 等环境变量")
        print()

    print("=" * 56)
    print("  Task Branch Optimization - Web UI v3")
    print("=" * 56)
    print("  界面:  http://localhost:8000")
    print("  文档:  http://localhost:8000/api/docs")
    print("  按 Ctrl+C 停止")
    print("=" * 56)

    os.chdir(WEBUI_DIR)

    # Windows 上 reload 容易留下孤儿 worker，仍跑旧代码导致 404
    reload_default = "false" if platform.system() == "Windows" else "true"
    reload_enabled = os.getenv("WEBUI_RELOAD", reload_default).lower() in ("1", "true", "yes")

    uvicorn.run(
        "app:app",
        host="0.0.0.0",
        port=8000,
        reload=reload_enabled,
        reload_dirs=[str(WEBUI_DIR), str(PROJECT_ROOT / "src")] if reload_enabled else None,
    )
