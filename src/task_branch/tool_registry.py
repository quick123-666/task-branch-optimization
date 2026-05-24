"""运行时工具注册表（OpenAI function calling 格式）"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any, Awaitable, Callable, Dict, List, Optional

from .models import TaskBranch
from .storage import TaskStorage


@dataclass
class ToolContext:
    """工具执行上下文"""

    branch: TaskBranch
    task_storage: TaskStorage
    extras: Dict[str, Any] = field(default_factory=dict)


ToolHandler = Callable[[Dict[str, Any], ToolContext], Awaitable[str]]


@dataclass
class ToolDefinition:
    name: str
    description: str
    parameters: Dict[str, Any]
    handler: ToolHandler
    source: str = "builtin"

    def to_openai_tool(self) -> Dict[str, Any]:
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": self.parameters,
            },
        }

    def to_dict(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "description": self.description,
            "parameters": self.parameters,
            "source": self.source,
        }


class ToolRegistry:
    def __init__(self) -> None:
        self._tools: Dict[str, ToolDefinition] = {}

    def register(
        self,
        name: str,
        description: str,
        parameters: Dict[str, Any],
        handler: ToolHandler,
        *,
        source: str = "builtin",
    ) -> None:
        if name in self._tools:
            raise ValueError(f"工具已存在: {name}")
        self._tools[name] = ToolDefinition(
            name=name,
            description=description,
            parameters=parameters,
            handler=handler,
            source=source,
        )

    def list_tools(self) -> List[Dict[str, Any]]:
        return [t.to_dict() for t in self._tools.values()]

    def to_openai_tools(self) -> List[Dict[str, Any]]:
        return [t.to_openai_tool() for t in self._tools.values()]

    def get(self, name: str) -> Optional[ToolDefinition]:
        return self._tools.get(name)

    async def execute(
        self,
        name: str,
        arguments: Dict[str, Any],
        context: ToolContext,
    ) -> str:
        tool = self._tools.get(name)
        if not tool:
            return json.dumps({"ok": False, "error": f"未知工具: {name}"}, ensure_ascii=False)

        try:
            result = await tool.handler(arguments, context)
            if not isinstance(result, str):
                result = json.dumps(result, ensure_ascii=False, default=str)
            return result
        except Exception as exc:
            return json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False)


default_registry = ToolRegistry()
