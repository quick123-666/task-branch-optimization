"""
Task Branch Optimization v2.0 - 启动脚本 v2
启动重构后的任务分支系统

启动方式:
    python webui/start_v2.py
    
访问地址:
    http://localhost:8000
"""

import sys
import os
from pathlib import Path

# 添加项目路径
sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

import uvicorn

if __name__ == "__main__":
    # 设置 API Key（如果需要）
    if not os.getenv("DEEPSEEK_API_KEY") and not os.getenv("OPENAI_API_KEY"):
        print("⚠️  警告: 未设置 API Key")
        print("请设置环境变量:")
        print("  export DEEPSEEK_API_KEY=your_key")
        print("  或")
        print("  export OPENAI_API_KEY=your_key")
        print()
    
    print("=" * 60)
    print("  Task Branch Optimization v2.0 - 任务分支系统")
    print("=" * 60)
    print()
    print("  访问地址: http://localhost:8000")
    print("  API 文档: http://localhost:8000/api/docs")
    print()
    print("  按 Ctrl+C 停止服务")
    print("=" * 60)
    print()
    
    # 启动服务
    uvicorn.run(
        "backend_v2:app",
        host="0.0.0.0",
        port=8000,
        reload=True,
        reload_dirs=[str(Path(__file__).parent)]
    )
