"""读写项目根目录 .env，供 Web UI 配置面板使用。"""

from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

PROJECT_ROOT = Path(__file__).resolve().parent.parent
ENV_PATH = PROJECT_ROOT / ".env"

# 可在 UI 中编辑的项（不含 API Key，避免在 GET 中回显敏感信息）
EDITABLE_FIELDS: List[Dict[str, Any]] = [
    {
        "key": "LITELLM_MODEL",
        "label": "默认 LLM 模型",
        "section": "llm",
        "type": "text",
        "placeholder": "deepseek/deepseek-chat",
        "hot": True,
        "hint": "格式 provider/model，新对话立即生效",
    },
    {
        "key": "WEATHER_DEFAULT_CITY",
        "label": "天气默认城市",
        "section": "llm",
        "type": "text",
        "placeholder": "北京",
        "hot": True,
    },
    {
        "key": "KNOWLEDGE_DB_PATH",
        "label": "知识库路径",
        "section": "knowledge",
        "type": "text",
        "placeholder": "~/Desktop/.../knowledge.db",
        "hot": True,
        "hint": "保存后立即用于知识库搜索",
    },
    {
        "key": "MAX_FORK_DEPTH",
        "label": "最大分叉深度",
        "section": "fork",
        "type": "number",
        "min": 0,
        "hot": True,
        "hint": "0 = 无限制",
    },
    {
        "key": "MAX_BRANCHES",
        "label": "最大分支数",
        "section": "fork",
        "type": "number",
        "min": 1,
        "hot": True,
    },
    {
        "key": "AUTO_MERGE_ENABLED",
        "label": "自动合并监控",
        "section": "fork",
        "type": "bool",
        "restart": True,
    },
    {
        "key": "AUTO_MERGE_INTERVAL",
        "label": "自动合并间隔 (秒)",
        "section": "fork",
        "type": "number",
        "min": 5,
        "restart": True,
    },
    {
        "key": "AUTO_MERGE_STRATEGY",
        "label": "自动合并策略",
        "section": "fork",
        "type": "select",
        "options": [
            {"id": "best", "name": "最优分支"},
            {"id": "partial", "name": "部分融合"},
            {"id": "fusion", "name": "完全融合"},
        ],
        "restart": True,
    },
    {
        "key": "AGENT_TOOLS_ENABLED",
        "label": "Agent 工具调用",
        "section": "agent",
        "type": "bool",
        "hot": True,
    },
    {
        "key": "AGENT_MAX_TOOL_ROUNDS",
        "label": "工具调用最大轮次",
        "section": "agent",
        "type": "number",
        "min": 1,
        "max": 20,
        "hot": True,
    },
    {
        "key": "AGENT_PASSIVE_RAG",
        "label": "被动注入知识库摘要",
        "section": "agent",
        "type": "bool",
        "hot": True,
    },
    {
        "key": "SCHEDULER_ENABLED",
        "label": "定时任务调度器",
        "section": "scheduler",
        "type": "bool",
        "restart": True,
    },
    {
        "key": "SCHEDULER_TICK_SECONDS",
        "label": "调度器轮询间隔 (秒)",
        "section": "scheduler",
        "type": "number",
        "min": 5,
        "restart": True,
    },
    {
        "key": "EXEC_TOOLS_ENABLED",
        "label": "Exec 沙箱工具",
        "section": "agent",
        "type": "bool",
        "restart": True,
    },
    {
        "key": "SKILL_AUTO_CAPTURE",
        "label": "Skill 自动沉淀",
        "section": "agent",
        "type": "bool",
        "hot": True,
    },
    {
        "key": "MCP_ENABLED",
        "label": "MCP 外部工具",
        "section": "integration",
        "type": "bool",
        "restart": True,
    },
    {
        "key": "TELEGRAM_DEFAULT_BRANCH_ID",
        "label": "Telegram 默认分支 ID",
        "section": "integration",
        "type": "text",
        "hot": True,
    },
]

EDITABLE_KEYS = {f["key"] for f in EDITABLE_FIELDS}


def _parse_bool(raw: str) -> bool:
    return raw.strip().lower() in ("1", "true", "yes", "on")


def _format_bool(val: Any) -> str:
    if isinstance(val, bool):
        return "true" if val else "false"
    return "true" if _parse_bool(str(val)) else "false"


def read_env_values() -> Dict[str, str]:
    out: Dict[str, str] = {}
    if not ENV_PATH.exists():
        return out
    for line in ENV_PATH.read_text(encoding="utf-8").splitlines():
        s = line.strip()
        if not s or s.startswith("#") or "=" not in s:
            continue
        key, _, val = s.partition("=")
        out[key.strip()] = val.strip()
    return out


def get_editable_values() -> Dict[str, Any]:
    """返回 UI 表单当前值（环境变量优先于 .env 文件）。"""
    file_vals = read_env_values()
    result: Dict[str, Any] = {}
    for field in EDITABLE_FIELDS:
        key = field["key"]
        raw = os.getenv(key)
        if raw is None:
            raw = file_vals.get(key, "")
        ftype = field["type"]
        if ftype == "bool":
            result[key] = _parse_bool(raw or "false")
        elif ftype == "number":
            try:
                result[key] = int(raw) if raw else 0
            except ValueError:
                result[key] = 0
        else:
            result[key] = raw or ""
    # LITELLM_MODEL 回退 LLM_MODEL
    if not result.get("LITELLM_MODEL"):
        result["LITELLM_MODEL"] = os.getenv("LLM_MODEL") or file_vals.get("LLM_MODEL", "")
    return result


def _normalize_update(key: str, value: Any, field: Dict[str, Any]) -> str:
    ftype = field["type"]
    if ftype == "bool":
        return _format_bool(value)
    if ftype == "number":
        n = int(value)
        if "min" in field:
            n = max(field["min"], n)
        if "max" in field:
            n = min(field["max"], n)
        return str(n)
    if ftype == "select":
        allowed = {o["id"] for o in field.get("options", [])}
        v = str(value).strip()
        if v not in allowed:
            raise ValueError(f"无效选项: {key}={v}")
        return v
    return str(value).strip()


def write_env_updates(updates: Dict[str, str]) -> None:
    """合并写入 .env，保留注释与未修改项。"""
    ENV_PATH.parent.mkdir(parents=True, exist_ok=True)
    lines: List[str] = []
    if ENV_PATH.exists():
        lines = ENV_PATH.read_text(encoding="utf-8").splitlines()
    seen: set[str] = set()
    new_lines: List[str] = []
    for line in lines:
        s = line.strip()
        if s and not s.startswith("#") and "=" in s:
            key = s.split("=", 1)[0].strip()
            if key in updates:
                new_lines.append(f"{key}={updates[key]}")
                seen.add(key)
                continue
        new_lines.append(line)
    for key, val in updates.items():
        if key not in seen:
            new_lines.append(f"{key}={val}")
    ENV_PATH.write_text("\n".join(new_lines).rstrip() + "\n", encoding="utf-8")


def validate_and_prepare_updates(payload: Dict[str, Any]) -> Tuple[Dict[str, str], List[str], List[str]]:
    """校验 PATCH  body，返回 (env 字符串更新, 即时生效键, 需重启键)。"""
    unknown = [k for k in payload if k not in EDITABLE_KEYS]
    if unknown:
        raise ValueError(f"不可编辑的配置项: {', '.join(unknown)}")

    field_map = {f["key"]: f for f in EDITABLE_FIELDS}
    env_updates: Dict[str, str] = {}
    hot_keys: List[str] = []
    restart_keys: List[str] = []

    for key, value in payload.items():
        field = field_map[key]
        env_updates[key] = _normalize_update(key, value, field)
        if field.get("restart"):
            restart_keys.append(key)
        elif field.get("hot"):
            hot_keys.append(key)
        else:
            restart_keys.append(key)

    return env_updates, hot_keys, restart_keys
