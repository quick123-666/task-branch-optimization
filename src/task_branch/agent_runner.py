"""带 Tool Calling 的分支对话 Agent"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

import litellm

from .tool_registry import ToolContext, ToolRegistry


@dataclass
class ToolCallRecord:
    name: str
    arguments: Dict[str, Any]
    result_preview: str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "arguments": self.arguments,
            "result_preview": self.result_preview[:200],
        }


@dataclass
class AgentResult:
    content: str
    tool_calls: List[ToolCallRecord] = field(default_factory=list)
    used_tools: bool = False

    def format_tools_footer(self) -> str:
        if not self.tool_calls:
            return ""
        names = []
        for tc in self.tool_calls:
            arg_str = ", ".join(f"{k}={v}" for k, v in tc.arguments.items() if v)
            names.append(f"{tc.name}({arg_str})" if arg_str else tc.name)
        return "\n\n---\n🔧 **工具调用**: " + " · ".join(names)


def _max_tool_rounds() -> int:
    return max(1, int(os.getenv("AGENT_MAX_TOOL_ROUNDS", "5")))


def _serialize_assistant_message(message: Any) -> Dict[str, Any]:
    payload: Dict[str, Any] = {
        "role": "assistant",
        "content": message.content or "",
    }
    if getattr(message, "tool_calls", None):
        payload["tool_calls"] = [
            {
                "id": tc.id,
                "type": getattr(tc, "type", "function") or "function",
                "function": {
                    "name": tc.function.name,
                    "arguments": tc.function.arguments,
                },
            }
            for tc in message.tool_calls
        ]
    return payload


async def run_agent_chat(
    *,
    model: str,
    messages: List[Dict[str, Any]],
    registry: ToolRegistry,
    context: ToolContext,
    tools_enabled: bool = True,
    max_rounds: Optional[int] = None,
) -> AgentResult:
    """LLM 对话 + 多轮 tool calling"""
    rounds = max_rounds or _max_tool_rounds()
    tools = registry.to_openai_tools() if tools_enabled and registry.list_tools() else []
    records: List[ToolCallRecord] = []

    for _ in range(rounds):
        kwargs: Dict[str, Any] = {
            "model": model,
            "messages": messages,
            "max_tokens": 2048,
            "temperature": 0.7,
        }
        if tools:
            kwargs["tools"] = tools
            kwargs["tool_choice"] = "auto"

        response = await litellm.acompletion(**kwargs)
        message = response.choices[0].message
        tool_calls = getattr(message, "tool_calls", None) or []

        if not tool_calls:
            content = message.content or ""
            return AgentResult(
                content=content,
                tool_calls=records,
                used_tools=bool(records),
            )

        messages.append(_serialize_assistant_message(message))

        for tc in tool_calls:
            fn = tc.function
            try:
                args = json.loads(fn.arguments or "{}")
            except json.JSONDecodeError:
                args = {}

            result = await registry.execute(fn.name, args, context)
            preview = result[:300] + ("…" if len(result) > 300 else "")
            records.append(
                ToolCallRecord(name=fn.name, arguments=args, result_preview=preview)
            )
            messages.append(
                {
                    "role": "tool",
                    "tool_call_id": tc.id,
                    "content": result,
                }
            )

    fallback = "已达到工具调用轮次上限，请简化问题后重试。"
    return AgentResult(content=fallback, tool_calls=records, used_tools=True)
