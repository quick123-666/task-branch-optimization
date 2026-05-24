"""
LLM 配置模块

支持多模型自动检测和配置：
- OpenAI: GPT-4o, GPT-4o-mini
- Anthropic: Claude Sonnet, Claude Haiku
- DeepSeek: deepseek-chat
- 通义千问: qwen-plus, qwen-turbo
- Ollama: llama3, qwen2, mistral

特性：
- 自动识别 API Key 厂商
- 支持环境变量覆盖
- 支持本地 Ollama 检测
"""

import os
import re
from typing import Optional, Tuple


# ==================== 代理配置 ====================

# 支持的代理环境变量
PROXY_ENV_VARS = [
    "HTTP_PROXY", "http_proxy",
    "HTTPS_PROXY", "https_proxy",
    "ALL_PROXY", "all_proxy"
]


def get_proxy_config() -> Optional[dict]:
    """
    获取系统代理配置
    
    Returns:
        dict: {"http": "...", "https": "..."} 或 None
    """
    proxies = {}
    
    for env_var in PROXY_ENV_VARS:
        proxy = os.getenv(env_var)
        if proxy:
            # 根据环境变量名称确定协议
            if "HTTPS" in env_var.upper() or env_var.lower() == "https_proxy":
                proxies["https"] = proxy
            else:
                proxies["http"] = proxy
    
    return proxies if proxies else None


def setup_litellm_proxy():
    """
    为 litellm 设置代理
    
    LiteLLM 会自动读取 HTTP_PROXY/HTTPS_PROXY 环境变量
    此函数用于验证代理配置是否正确
    """
    proxy_config = get_proxy_config()
    
    if proxy_config:
        # LiteLLM 自动使用环境变量中的代理
        # 这里只是验证和日志
        return proxy_config
    
    return None


# 主流模型默认配置
DEFAULT_MODELS = {
    "openai": "openai/gpt-4o-mini",  # OpenAI 默认（性价比高）
    "anthropic": "anthropic/claude-sonnet-4-20250514",  # Claude 默认
    "deepseek": "deepseek/deepseek-chat",  # DeepSeek 默认
    "qwen": "openai/qwen-plus",  # 通义千问（通过 OpenAI 兼容接口）
    "ollama": "ollama/llama3",  # Ollama 本地模型
}


# API Key 前缀识别规则
API_KEY_PATTERNS = {
    # OpenAI: sk- 开头，通常是 48-51 字符
    r"^sk-[a-zA-Z0-9]{48,}$": "openai",
    r"^sk-proj-[a-zA-Z0-9]{48,}$": "openai",
    r"^sk-svcacct-[a-zA-Z0-9]{48,}$": "openai",
    
    # Anthropic: sk-ant- 开头
    r"^sk-ant-[a-zA-Z0-9-]{80,}$": "anthropic",
    
    # DeepSeek: sk- 开头，通常较短（32-40 字符）
    r"^sk-[a-zA-Z0-9]{32,40}$": "deepseek",
    
    # 通义千问（DashScope）: sk- 开头，通常 32 字符
    r"^sk-[a-zA-Z0-9]{32}$": "qwen",
    
    # Google AI (Gemini): AIza 开头
    r"^AIza[a-zA-Z0-9_-]{35}$": "google",
    
    # Moonshot (月之暗面): sk- 开头
    r"^sk-[a-zA-Z0-9]{32,35}$": "moonshot",
    
    # Zhipu AI (智谱): 开头多样
    r"^[a-f0-9]{32}$": "zhipu",
}


def identify_api_key_provider(api_key: str) -> Tuple[Optional[str], float]:
    """
    智能识别 API Key 所属厂商
    
    Args:
        api_key: API Key 字符串
    
    Returns:
        Tuple[provider, confidence]: (厂商名称, 置信度 0-1)
    """
    if not api_key:
        return None, 0.0
    
    # 去除前后空格
    api_key = api_key.strip()
    
    # 1. 精确匹配模式
    for pattern, provider in API_KEY_PATTERNS.items():
        if re.match(pattern, api_key):
            return provider, 0.95
    
    # 2. 前缀识别（置信度较低）
    if api_key.startswith("sk-ant-"):
        return "anthropic", 0.9
    elif api_key.startswith("sk-proj-"):
        return "openai", 0.85
    elif api_key.startswith("sk-svcacct-"):
        return "openai", 0.85
    elif api_key.startswith("AIza"):
        return "google", 0.9
    elif api_key.startswith("sk-"):
        # 通用的 sk- 开头，需要根据长度判断
        length = len(api_key)
        if length >= 80:
            return "anthropic", 0.7
        elif length >= 48:
            return "openai", 0.6
        elif length >= 32:
            return "deepseek", 0.5
    
    # 3. 无法识别
    return None, 0.0


def get_provider_from_env() -> Optional[str]:
    """
    从环境变量中识别当前配置的厂商
    
    优先级：
    1. 环境变量名称（OPENAI_API_KEY → openai）
    2. API Key 格式识别（辅助验证）
    
    Returns:
        str: 厂商名称（openai/anthropic/deepseek/qwen/google/ollama）
    """
    # 检查各个 API Key（环境变量名称优先）
    api_keys = [
        ("OPENAI_API_KEY", "openai"),
        ("ANTHROPIC_API_KEY", "anthropic"),
        ("DEEPSEEK_API_KEY", "deepseek"),
        ("DASHSCOPE_API_KEY", "qwen"),
        ("GOOGLE_API_KEY", "google"),
        ("MOONSHOT_API_KEY", "moonshot"),
        ("ZHIPU_API_KEY", "zhipu"),
    ]
    
    # 只返回第一个找到的 API Key 对应的厂商
    for env_var, provider in api_keys:
        key = os.getenv(env_var)
        if key:
            # 环境变量名称优先，不进行格式验证
            return provider
    
    return None


def get_default_model() -> str:
    """
    自动检测默认模型
    
    优先级：
    1. 环境变量 LITELLM_MODEL 或 LLM_MODEL
    2. 智能识别 API Key 厂商
    3. 检测本地 Ollama 服务
    4. 默认使用 OpenAI（最常见）
    
    Returns:
        str: 模型标识符（格式: provider/model-name）
    """
    # 1. 环境变量优先
    env_model = os.getenv("LITELLM_MODEL") or os.getenv("LLM_MODEL")
    if env_model:
        return env_model
    
    # 2. 智能识别 API Key
    provider = get_provider_from_env()
    if provider and provider in DEFAULT_MODELS:
        return DEFAULT_MODELS[provider]
    
    # 3. 检查 Ollama 本地服务
    try:
        import httpx
        response = httpx.get("http://localhost:11434/api/tags", timeout=1.0)
        if response.status_code == 200:
            return DEFAULT_MODELS["ollama"]
    except:
        pass
    
    # 4. 默认使用 OpenAI（最常见）
    return DEFAULT_MODELS["openai"]


def validate_model(model: str) -> bool:
    """
    验证模型格式是否有效
    
    Args:
        model: 模型标识符
    
    Returns:
        bool: 是否有效
    """
    if not model:
        return False
    
    # 检查格式: provider/model-name
    if "/" not in model:
        return False
    
    provider, model_name = model.split("/", 1)
    
    # 支持的提供商
    supported_providers = [
        "openai",
        "anthropic", 
        "deepseek",
        "ollama",
        "azure",
        "vertex",
        "bedrock",
        "huggingface",
        "together",
        "replicate",
    ]
    
    return provider.lower() in supported_providers


def get_model_info(model: str) -> dict:
    """
    获取模型信息
    
    Args:
        model: 模型标识符
    
    Returns:
        dict: 模型信息
    """
    if "/" not in model:
        return {"provider": "unknown", "model": model}
    
    provider, model_name = model.split("/", 1)
    
    return {
        "provider": provider,
        "model": model_name,
        "full_name": model,
    }
