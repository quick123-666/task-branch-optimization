#!/usr/bin/env python3
"""
诊断 API Key 和代理配置
"""

import sys
import os

# 添加项目路径
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.task_branch.llm_config import (
    identify_api_key_provider, 
    get_default_model,
    get_provider_from_env,
    get_proxy_config
)


def diagnose():
    """诊断 API Key 和代理配置"""
    
    print("=" * 60)
    print("Task Branch Optimization v2.0 - API 诊断工具")
    print("=" * 60)
    
    # 1. 检查环境变量
    print("\n[1] 环境变量检查")
    print("-" * 60)
    
    env_vars = [
        "LITELLM_MODEL",
        "OPENAI_API_KEY",
        "ANTHROPIC_API_KEY",
        "DEEPSEEK_API_KEY",
        "DASHSCOPE_API_KEY",
        "GOOGLE_API_KEY",
    ]
    
    found_keys = []
    for var in env_vars:
        value = os.getenv(var)
        if value:
            # 部分隐藏
            if len(value) > 20:
                masked = value[:10] + "..." + value[-10:]
            else:
                masked = value[:5] + "..."
            
            print(f"  {var}: {masked}")
            found_keys.append(var)
    
    if not found_keys:
        print("  未找到任何 API Key 环境变量")
    
    # 2. 识别厂商
    print("\n[2] 厂商识别")
    print("-" * 60)
    
    provider = get_provider_from_env()
    if provider:
        print(f"  环境变量识别: {provider}")
    else:
        print("  环境变量识别: 未找到")
    
    # 3. 默认模型
    print("\n[3] 默认模型")
    print("-" * 60)
    
    model = get_default_model()
    print(f"  自动选择: {model}")
    
    # 4. 代理配置
    print("\n[4] 代理配置")
    print("-" * 60)
    
    proxy_config = get_proxy_config()
    if proxy_config:
        for proto, addr in proxy_config.items():
            print(f"  {proto.upper()}: {addr}")
    else:
        print("  未配置代理（LiteLLM 会自动读取环境变量）")
        print("  如需代理，请设置：")
        print("    export HTTP_PROXY=http://127.0.0.1:7890")
        print("    export HTTPS_PROXY=http://127.0.0.1:7890")
    
    # 5. 测试建议
    print("\n[5] 测试建议")
    print("-" * 60)
    
    if found_keys:
        print(f"  运行测试: pytest tests/ -v")
        print(f"  或者指定模型: LITELLM_MODEL={model} pytest tests/ -v")
    else:
        print("  请先配置 API Key：")
        print("    export OPENAI_API_KEY=your_key")
        print("    或者")
        print("    export ANTHROPIC_API_KEY=your_key")
    
    print("\n" + "=" * 60)


if __name__ == "__main__":
    diagnose()
