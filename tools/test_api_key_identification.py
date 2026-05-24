#!/usr/bin/env python3
"""
测试 API Key 识别功能
"""

import sys
import os

# 添加项目路径
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.task_branch.llm_config import identify_api_key_provider, get_default_model


def test_identify_api_key():
    """测试 API Key 识别"""
    
    # 测试样本
    test_cases = [
        # OpenAI Keys
        ("sk-proj-abcdefghijklmnopqrstuvwxyz1234567890ABCD", "openai", 0.85),
        ("sk-svcacct-abcdefghijklmnopqrstuvwxyz1234567890ABCD", "openai", 0.85),
        ("sk-abcdefghijklmnopqrstuvwxyz1234567890ABCDEFGHIJKLMN", "openai", 0.6),
        
        # Anthropic Keys
        ("sk-ant-api03-abcdefghijklmnopqrstuvwxyz1234567890ABCDEFGHIJKLMNOPQRSTUVWXYZ1234567890", "anthropic", 0.95),
        ("sk-ant-abcdefghijklmnopqrstuvwxyz1234567890ABCDEFGHIJKLMNOPQRSTUVWXYZ1234567890", "anthropic", 0.95),
        
        # DeepSeek Keys
        ("sk-abcdefghijklmnopqrstuvwxyz123456", "deepseek", 0.5),
        
        # Google Keys
        ("AIzaSyDaGmWKa4JsXZ-HjGw7ISLn_3namBGewQe", "google", 0.9),
        
        # 无效 Key
        ("", None, 0.0),
        ("invalid-key", None, 0.0),
    ]
    
    print("API Key 识别测试\n")
    print("=" * 60)
    
    for api_key, expected_provider, min_confidence in test_cases:
        provider, confidence = identify_api_key_provider(api_key)
        
        # 显示 Key（部分隐藏）
        if len(api_key) > 20:
            masked_key = api_key[:10] + "..." + api_key[-10:]
        else:
            masked_key = api_key
        
        # 验证结果
        status = "PASS" if provider == expected_provider and confidence >= min_confidence else "FAIL"
        
        print(f"{status} Key: {masked_key}")
        print(f"   识别结果: {provider or '未知'} (置信度: {confidence:.2f})")
        print(f"   预期: {expected_provider} (最小置信度: {min_confidence:.2f})")
        print()


def test_get_default_model():
    """测试模型自动检测"""
    
    print("\n模型自动检测测试\n")
    print("=" * 60)
    
    # 测试不同环境变量配置
    test_scenarios = [
        {
            "name": "使用 LITELLM_MODEL 环境变量",
            "env": {"LITELLM_MODEL": "openai/gpt-4o"},
            "expected": "openai/gpt-4o"
        },
        {
            "name": "使用 OPENAI_API_KEY",
            "env": {"OPENAI_API_KEY": "sk-test-key-1234567890abcdefghijklmnopqrstuvwxyz"},
            "expected": "openai/gpt-4o-mini"
        },
        {
            "name": "使用 ANTHROPIC_API_KEY",
            "env": {"ANTHROPIC_API_KEY": "sk-ant-api03-test-key-1234567890abcdefghijklmnopqrstuvwxyz"},
            "expected": "anthropic/claude-sonnet-4-20250514"
        },
        {
            "name": "使用 DEEPSEEK_API_KEY",
            "env": {"DEEPSEEK_API_KEY": "sk-test-deepseek-key-123456789012"},
            "expected": "deepseek/deepseek-chat"
        },
        {
            "name": "无 API Key（默认 OpenAI）",
            "env": {},
            "expected": "openai/gpt-4o-mini"
        }
    ]
    
    for scenario in test_scenarios:
        # 清除现有环境变量
        for key in ["LITELLM_MODEL", "LLM_MODEL", "OPENAI_API_KEY", "ANTHROPIC_API_KEY", 
                    "DEEPSEEK_API_KEY", "DASHSCOPE_API_KEY"]:
            if key in os.environ:
                del os.environ[key]
        
        # 设置测试环境变量
        for key, value in scenario["env"].items():
            os.environ[key] = value
        
        # 获取默认模型
        model = get_default_model()
        status = "PASS" if model == scenario["expected"] else "FAIL"
        
        print(f"{status} {scenario['name']}")
        print(f"   结果: {model}")
        print(f"   预期: {scenario['expected']}")
        print()


if __name__ == "__main__":
    test_identify_api_key()
    test_get_default_model()
    
    print("\n测试完成！")
