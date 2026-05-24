#!/usr/bin/env python3
"""
诊断 API Key 识别问题
"""

import sys
import os

# 添加项目路径
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.task_branch.llm_config import identify_api_key_provider, get_default_model


def diagnose_api_key(api_key: str):
    """诊断单个 API Key"""
    
    print("API Key 诊断")
    print("=" * 60)
    
    if not api_key:
        print("ERROR: 未提供 API Key")
        return
    
    # 显示基本信息
    print(f"Key 长度: {len(api_key)}")
    print(f"Key 前缀: {api_key[:10]}...")
    print(f"完整 Key: {api_key}")
    
    # 识别厂商
    provider, confidence = identify_api_key_provider(api_key)
    print(f"\n识别结果: {provider or '未知'}")
    print(f"置信度: {confidence:.2f}")
    
    # 推荐模型
    if provider:
        from src.task_branch.llm_config import DEFAULT_MODELS
        recommended_model = DEFAULT_MODELS.get(provider, "未知")
        print(f"\n推荐模型: {recommended_model}")
        print(f"\n建议使用:")
        print(f"  export LITELLM_MODEL={recommended_model}")
    
    print("\n" + "=" * 60)


if __name__ == "__main__":
    # 从环境变量或命令行参数获取
    api_key = os.getenv("OPENAI_API_KEY") or os.getenv("ANTHROPIC_API_KEY") or os.getenv("DEEPSEEK_API_KEY")
    
    if len(sys.argv) > 1:
        api_key = sys.argv[1]
    
    diagnose_api_key(api_key)
